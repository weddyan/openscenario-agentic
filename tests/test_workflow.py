# SPDX-License-Identifier: MPL-2.0

"""Exercise route selection and repair without a model server."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

from studio.agent import generate, new_run
from studio.agent.highway import Scene, render_scene
from studio.agent.junction import explicit_turn
from studio.agent.model import Grade, XmlPair
from studio.agent.options import Options
from studio.agent.road_requirements import RoadRequirements
from studio.simulation.service import simulate


class WorkflowTests(unittest.TestCase):
    """Check that independent evidence controls retries and selected results."""

    def setUp(self):
        """Keep run artifacts in isolated storage."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch("studio.agent.run_store.DATA", self.root))
        self.search = self.enterContext(
            patch("studio.agent.pipeline.search", return_value=[])
        )

    def test_junction_turn(self):
        """Reject explicit unsupported turns before consuming model calls."""
        prompt = "Ego must turn left through the junction under traffic lights."
        with patch("studio.agent.pipeline.ask") as ask:
            result = generate(new_run(prompt))
        self.assertEqual(result["stage"], "failed")
        self.assertIn("cannot represent: turns", result["diagnostic"])
        self.search.assert_not_called()
        ask.assert_not_called()
        self.assertFalse(explicit_turn("Ego must not turn left."))

    def test_written_lane_count(self):
        """Apply the written number in the bundled cut-in prompt."""
        road = RoadRequirements.from_prompt("Three lanes in each direction.")
        self.assertEqual(road.lanes_per_direction, 3)
        with self.assertRaisesRegex(ValueError, "disagree"):
            RoadRequirements.from_prompt(
                "Three lanes per direction, total 4 lanes"
            )

    def test_braking_on_wrong_side_cannot_pass(self):
        """Reject a high model score when only the right lead brakes."""
        prompt = (
            Path(__file__).resolve().parents[1]
            / "examples/emergency-braking.txt"
        ).read_text()
        plan = Scene(
            lanes=2,
            ego_lane=1,
            ego_kmh=80,
            traffic=[
                dict(lane=1, gap_m=100, speed_kmh=80),
                dict(
                    lane=2,
                    gap_m=100,
                    speed_kmh=80,
                    actions=[dict(at_s=4, speed_kmh=0)],
                ),
            ],
        )
        xosc, xodr = render_scene(plan)
        run = new_run(prompt, options=Options(mode="xml"))
        services = Mock()
        services.validate.return_value = {"OpenSCENARIO": "1.2"}

        def trace(**kwargs):
            return simulate(run / str(kwargs["attempt"]), xosc, xodr, prompt)

        services.run_trace.side_effect = trace
        with (
            patch("studio.agent.pipeline.ATTEMPTS", 1),
            patch(
                "studio.agent.pipeline.ask",
                side_effect=[
                    XmlPair(xosc=xosc, xodr=xodr),
                    Grade(score=100, explanation="Perfect"),
                ],
            ),
        ):
            state = generate(run, services=services)
        self.assertEqual(state["outcome"], "review")
        self.assertIn("left lead emergency braking", state["failures"])

    def test_repair_keeps_better_recording_on_grader_timeout(self):
        """Pass measured XML actors into repair and keep hard-check progress."""
        run = new_run("A bus drives ahead.", options=Options(mode="xml"))
        pair = XmlPair(xosc="<OpenSCENARIO/>", xodr="<OpenDRIVE/>")
        services = Mock()
        services.validate.return_value = {}
        services.run_trace.side_effect = [
            {
                "evidence": {
                    "motion": {"actors": [{"type": kind}]},
                    "road_sections": [],
                }
            }
            for kind in ("car", "bus")
        ]
        repairs = []
        grades = iter([Grade(score=90, explanation="OK")])

        def model(instruction, payload, output, **kwargs):
            if output is XmlPair:
                if "repair" in payload:
                    repairs.append(payload["repair"])
                return pair
            if grade := next(grades, None):
                return grade
            raise httpx.ReadTimeout("timeout")

        with (
            patch("studio.agent.pipeline.ATTEMPTS", 2),
            patch("studio.agent.pipeline.schema_hints", return_value={}),
            patch("studio.agent.pipeline.ask", side_effect=model),
        ):
            state = generate(run, services=services)
        self.assertEqual(state["selected_attempt"], 2)
        self.assertEqual(state["failures"], [])
        self.assertEqual(state["outcome"], "review")
        self.assertIsNone(state["grade"])
        self.assertEqual(
            repairs[0]["observed"],
            [{"type": "car"}],
        )

    def test_ambiguous_prompt_asks_before_retrieval(self):
        """Expose a targeted question through the run API after a restart."""
        from uuid import UUID

        from studio.agent.prompt_context import clarification
        from studio.web.app import result

        for prompt, keyword in [
            ("帮我生成一个危险的驾驶场景", "发生"),
            ("急刹车", "前车"),
            ("Emergency braking", "Ego"),
        ]:
            run = new_run(prompt, worker_id="old")
            state = generate(run)
            self.assertEqual(state["stage"], "needs_input")
            with patch("studio.web.app.DATA", self.root):
                _, view = result(UUID(run.name))
            self.assertEqual(view["stage"], "needs_input")
            self.assertIn(keyword, view["summary"])
            self.assertEqual(view["files"], [])
        self.search.assert_not_called()
        self.assertIsNone(clarification("前车突然急刹"))
        self.assertIsNone(clarification("A car cuts in from the right"))
