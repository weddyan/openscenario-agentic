# SPDX-License-Identifier: MPL-2.0

"""Integration and regression tests for core scenario workflows."""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml.etree import DocumentInvalid, XMLSyntaxError

from studio.agent import generate, new_run, specificity_target
from studio.agent.checks import Requirements, verify
from studio.agent.highway import Highway, render
from studio.agent.model import Grade, XmlPair
from studio.agent.options import Options
from studio.retrieval import ingest, search, tokens
from studio.simulation import Esmini
from studio.simulation.analysis import analyze, frames
from studio.validation import validate


class ScenarioTests(unittest.TestCase):
    """Exercise generation, retrieval, validation, and simulation behavior."""

    def setUp(self):
        """Create a temporary directory and baseline highway scenario."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = Highway(
            behavior="cut_in",
            lanes_per_direction=3,
            ego_kmh=100,
            slowdown_kmh=8,
        )
        self.scenario, self.road = render(self.spec)

    def test_schemas_and_reference(self):
        """Reject malformed XML, invalid schemas, and external references."""
        self.assertEqual(validate(self.scenario, self.road)["OpenDRIVE"], "1.7")
        with self.assertRaises(XMLSyntaxError):
            validate("<broken", self.road)
        with self.assertRaises(DocumentInvalid):
            validate(self.scenario.replace("maxSteering=", "typo="), self.road)
        with self.assertRaisesRegex(ValueError, "road.xodr"):
            validate(
                self.scenario.replace("road.xodr", "/tmp/other.xodr"), self.road
            )
        with self.assertRaisesRegex(ValueError, "DOCTYPE"):
            validate("<!DOCTYPE OpenSCENARIO>" + self.scenario, self.road)

    def test_english_hybrid_index_and_source_replacement(self):
        """Index examples idempotently and retrieve linked scenario files."""
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "cut_in.xosc").write_text(self.scenario)
        (corpus / "map.xodr").write_text(self.road)
        db = self.root / "index.db"
        for _ in range(2):
            self.assertEqual(ingest(corpus, "mine", db), 2)
        hits = search("right lane cut in", db)
        self.assertEqual([h["path"] for h in hits], ["cut_in.xosc", "map.xodr"])
        self.assertTrue(hits[0]["xml"])

    def test_two_leads_braking(self):
        """Verify two lead vehicles and identify which one brakes."""
        prompt = (
            Path(__file__).resolve().parents[1]
            / "examples/emergency-braking.txt"
        ).read_text()
        self.assertIn("emergency break", prompt)
        req = Requirements(
            behavior="lead_braking",
            braking_lead="left",
            vehicle_count=2,
            minimum_initial_kmh=80,
        )
        self.assertEqual(req.minimum_initial_kmh, 80)
        for side in ("left", "right"):
            directory = self.root / side
            directory.mkdir()
            spec = Highway(
                behavior="lead_braking",
                lanes_per_direction=2,
                ego_kmh=80,
                traffic_kmh=85,
                side=side,
            )
            scenario, road = render(spec)
            validate(scenario, road)
            (directory / "scenario.xosc").write_text(scenario)
            (directory / "road.xodr").write_text(road)
            evidence = analyze(Esmini().run(directory), road)
            self.assertEqual(bool(verify(req, evidence)), side == "right")
            self.assertTrue(
                verify(
                    req.model_copy(update={"minimum_initial_kmh": 90}), evidence
                )
            )

    def test_english_terms_and_emergency_brake_spelling(self):
        """Normalize alternate spellings and non-ASCII input for search."""
        terms = tokens("An emergency break on the highway " + chr(0x9053))
        self.assertIn("brake", terms)
        self.assertIn("motorway", terms)
        self.assertTrue(all(term.isascii() for term in terms))

    def test_proximity_and_independent_maneuvers(self):
        """Compile proximity triggers and independent actor maneuvers."""
        from studio.agent.checks import verify_plan
        from studio.agent.highway import Scene, render_scene
        from studio.agent.options import Options, configure

        plan = Scene(
            lanes=3,
            ego_lane=2,
            ego_kmh=90,
            traffic=[
                dict(
                    kind="car",
                    lane=3,
                    gap_m=60,
                    speed_kmh=72,
                    actions=[dict(within_m=35, lane=2)],
                ),
                dict(
                    kind="bus",
                    lane=1,
                    gap_m=-30,
                    speed_kmh=65,
                    actions=[
                        dict(at_s=2, speed_kmh=40),
                        dict(at_s=8, speed_kmh=60),
                    ],
                ),
            ],
        )
        scenario, road = render_scene(plan)
        scenario = configure(
            scenario, Options(weather="rain", version="1.3"), "", True
        )
        self.assertIn('frictionScaleFactor="0.45"', scenario)
        self.assertEqual(validate(scenario, road)["OpenSCENARIO"], "1.3")
        (self.root / "scenario.xosc").write_text(scenario)
        (self.root / "road.xodr").write_text(road)
        evidence = analyze(Esmini().run(self.root), road)
        self.assertEqual(verify_plan(plan, evidence)[0], [])
        self.assertAlmostEqual(
            evidence["motion"]["actors"][0]["start_s"], 5, delta=1
        )
        plan.traffic.reverse()
        self.assertTrue(verify_plan(plan, evidence)[0])

    def test_card_annotations_and_linked_map(self):
        """Preserve annotation metadata and rank a scenario's linked map."""
        from studio.retrieval.cards import reference

        db = self.root / "index.sqlite"
        (self.root / "case.xosc").write_text(self.scenario)
        (self.root / "road.xodr").write_text(self.road)
        (self.root / "other.xodr").write_text(self.road)
        sidecar = self.root / "case.xosc.yaml"
        sidecar.write_text(
            "id: EX-017\ntarget: Ego lane\nexample_parameters: {gap_m: 20}\n"
        )
        ingest(self.root, "test", db)
        hit, road = search("other", db)
        self.assertEqual(road["path"], "road.xodr")
        card = reference(hit, "lane change")
        self.assertIn("LaneChangeAction", card["symbols"])
        self.assertIn("gap_m", card["parameters"])
        self.assertEqual(card["verification"], "unverified")
        sidecar.write_text("verified_on: demo")
        with self.assertRaises(ValueError):
            ingest(self.root, "test", db)
        self.assertEqual(search("merge", db)[0]["card"]["id"], "EX-017")

    def test_actor_identity_and_offsets_override_ambiguous_defaults(self):
        """Bind explicit counts, identities, offsets, and speed targets."""
        from studio.agent.highway import Scene
        from studio.agent.placement import (
            braking_actor,
            explicit_gaps,
            named_counts,
            reconcile,
        )

        brief = "A car is 27.5 m behind Ego. A bus starts 60 m ahead."
        plan = Scene(
            lanes=2,
            ego_lane=1,
            ego_kmh=60,
            traffic=[
                dict(lane=2, gap_m=60, speed_kmh=80),
                dict(lane=1, gap_m=27.5, speed_kmh=60),
            ],
        )
        reconcile(plan, explicit_gaps(brief), named_counts(brief))
        self.assertEqual(
            [(v.kind, v.gap_m) for v in plan.traffic],
            [("bus", 60), ("car", -27.5)],
        )
        self.assertEqual(
            braking_actor(plan, "The bus brakes hard."), "Traffic1"
        )
        self.assertFalse(plan.traffic[1].actions)
        from studio.agent.placement import apply_speed_targets

        apply_speed_targets(
            plan, "The car accelerates to 94 km/h after 6.5 seconds."
        )
        self.assertEqual(plan.traffic[1].actions[0].at_s, 6.5)
        self.assertEqual(plan.traffic[1].actions[0].speed_kmh, 94)
        self.assertFalse(
            explicit_gaps("When a truck comes within 30 m ahead of Ego, stop.")
        )
        self.assertEqual(
            named_counts("Two passenger cars and one truck"),
            {"car": 2, "truck": 1},
        )

    def test_versioned_hints_include_open_ended_subjects(self):
        """Include required attributes from both supported schema versions."""
        from studio.validation import schema_hints

        for version in ("1.2", "1.3"):
            hints = schema_hints(
                version, {"pedestrian"}, ["RelativeDistanceCondition"]
            )
            self.assertIn(
                "pedestrianCategory", hints["Pedestrian"]["required_attributes"]
            )
            self.assertIn(
                "entityRef",
                hints["RelativeDistanceCondition"]["required_attributes"],
            )

    def test_web_cut_in_repairs_same_lane_and_changes_lane_in_esmini(self):
        """Compile the cut-in example and verify its recorded behavior."""
        from studio.agent.highway import Scene, render_scene
        from studio.agent.placement import (
            apply_cut_in_lanes,
            apply_speed_targets,
        )

        web = Path(__file__).resolve().parents[1] / "studio/web/studio.js"
        prompt = (
            web.read_text().split("'Highway cut-in': '", 1)[1].split("',", 1)[0]
        )
        plan = Scene(
            lanes=3,
            ego_lane=2,
            ego_kmh=100,
            traffic=[dict(lane=2, gap_m=100, speed_kmh=100)],
        )
        side, kind, start = apply_cut_in_lanes(plan, prompt)
        apply_speed_targets(plan, prompt)
        self.assertEqual((plan.ego_lane, plan.traffic[0].lane), (2, 3))
        scenario, road = render_scene(plan)
        validate(scenario, road)
        (self.root / "scenario.xosc").write_text(scenario)
        (self.root / "road.xodr").write_text(road)
        evidence = analyze(Esmini().run(self.root), road)
        self.assertEqual(
            verify(
                Requirements(
                    behavior="cut_in",
                    side=side,
                    traffic_type=kind,
                    start_s=start,
                    slight_slowdown=True,
                ),
                evidence,
            ),
            [],
        )

    def test_bad_trace(self):
        """Reject truncated and invalid length-prefixed OSI messages."""
        path = self.root / "broken.osi"
        for contents in (b"x", struct.pack("<I", 10) + b"12", bytes(4)):
            path.write_bytes(contents)
            with self.assertRaises(ValueError):
                list(frames(path))

    def test_real_simulator_behaviors(self):
        """Validate cut-in, following, and free-drive behavior in esmini."""
        for mode in ("cut_in", "following", "free_drive"):
            with self.subTest(mode=mode):
                spec = self.spec.model_copy(update={"behavior": mode})
                directory = self.root / mode
                directory.mkdir()
                scenario, road = render(spec)
                validate(scenario, road)
                (directory / "scenario.xosc").write_text(scenario)
                (directory / "road.xodr").write_text(road)
                evidence = analyze(Esmini().run(directory), road)
                req = Requirements(
                    behavior=mode, lanes_per_direction=3, ego_kmh=100
                )
                self.assertEqual(verify(req, evidence), [])
                if mode == "cut_in":
                    req = Requirements(
                        behavior=mode,
                        side="right",
                        start_s=5,
                        slight_slowdown=True,
                        gap_m=100,
                    )
                    self.assertFalse(verify(req, evidence))
                    req.side = "left"
                    self.assertTrue(verify(req, evidence))
                    req.side, req.traffic_type = "right", "bus"
                    self.assertTrue(verify(req, evidence))

    def test_ego_lane_change_is_not_a_traffic_cut_in(self):
        """Do not classify Ego-only movement as another actor cutting in."""
        scenario = self.scenario.replace(
            '<EntityRef entityRef="Traffic1"/>', '<EntityRef entityRef="Ego"/>'
        )
        scenario = scenario.replace(
            '<AbsoluteTargetLane value="-2"/>',
            '<AbsoluteTargetLane value="-3"/>',
        )
        self.assertNotEqual(scenario, self.scenario)
        (self.root / "scenario.xosc").write_text(scenario)
        (self.root / "road.xodr").write_text(self.road)
        evidence = analyze(Esmini().run(self.root), self.road)
        (actor,) = evidence["motion"]["actors"]
        self.assertIsNotNone(
            actor["start_s"]
        )  # relative lateral displacement occurred
        self.assertFalse(actor["cut_in"])
        self.assertTrue(verify(Requirements(behavior="cut_in"), evidence))

    def test_failed_repair_preserves_runnable_attempt(self):
        """Keep a successful recording when a later repair attempt fails."""
        pair = XmlPair(xosc=self.scenario, xodr=self.road)
        evidence = {
            "motion": {"actors": [], "vehicle_count_excluding_ego": 0},
            "road_sections": [],
        }
        with (
            patch("studio.agent.run_store.DATA", self.root),
            patch("studio.agent.pipeline.ATTEMPTS", 2),
            patch("studio.agent.pipeline.search", return_value=[]),
            patch(
                "studio.agent.pipeline.ask",
                side_effect=[
                    pair,
                    Grade(score=15, explanation="Weak match"),
                    pair,
                ],
            ),
            patch(
                "studio.agent.mcp_client.tool",
                side_effect=[
                    {},
                    {"evidence": evidence},
                    ValueError("Invalid XML"),
                ],
            ),
        ):
            run = new_run(
                "At a junction after 2 seconds, exactly 3 cars must stop.",
                options=Options(mode="xml"),
            )
            state = generate(run)
            self.assertEqual(
                (state["stage"], state["outcome"], state["selected_attempt"]),
                ("complete", "review", 1),
            )
            self.assertTrue(state["replayable"])

    def test_model_timeout_ends_run_without_consuming_repair_budget(self):
        """End generation on model timeout without retrying the request."""
        from httpx import ReadTimeout

        with (
            patch("studio.agent.run_store.DATA", self.root),
            patch("studio.agent.pipeline.ATTEMPTS", 3),
            patch("studio.agent.pipeline.search", return_value=[]),
            patch(
                "studio.agent.pipeline.ask",
                side_effect=ReadTimeout("timed out"),
            ) as ask,
        ):
            state = generate(new_run("A junction with a pedestrian"))
        self.assertEqual((state["stage"], state["attempt"]), ("failed", 1))
        self.assertTrue(state["model_unavailable"])
        ask.assert_called_once()

    def test_invalid_xml_is_a_draft(self):
        """Expose invalid generated XML as an unplayable draft."""
        pair = XmlPair(xosc="<broken", xodr=self.road)
        with (
            patch("studio.agent.run_store.DATA", self.root),
            patch("studio.agent.pipeline.ATTEMPTS", 1),
            patch("studio.agent.pipeline.search", return_value=[]),
            patch("studio.agent.pipeline.ask", return_value=pair),
            patch(
                "studio.agent.mcp_client.tool",
                side_effect=ValueError("Invalid XML"),
            ),
        ):
            state = generate(new_run("A junction", options=Options(mode="xml")))
            self.assertEqual(
                (
                    state["stage"],
                    state["selected_attempt"],
                    state["replayable"],
                ),
                ("failed", 1, False),
            )
        self.assertLess(
            specificity_target("some traffic"),
            specificity_target("exactly 2 cars at 30 km/h"),
        )


if __name__ == "__main__":
    unittest.main()
