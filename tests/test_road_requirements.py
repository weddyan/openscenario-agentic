# SPDX-License-Identifier: MPL-2.0

"""Regression coverage for independent road and duration requirements."""

import tempfile
import unittest
from pathlib import Path

from studio.agent.highway import Scene, render_scene
from studio.agent.road_requirements import RoadRequirements
from studio.simulation import Esmini
from studio.simulation.analysis import analyze
from studio.validation import validate


class RoadRequirementTests(unittest.TestCase):
    """Ensure numerical road constraints survive a wrong model plan."""

    def test_correct_lane_count_and_measured_duration(self):
        """Correct a six-per-side estimate and a short simulation."""
        prompt = (
            "Generate a highway where 3 lanes in each direction, totally 6 "
            "lanes. Ego drives in the middle lane. A bus cruises 45 m "
            "ahead of Ego in the left lane. A truck trails Ego by 30 m "
            "in the right lane. The scenario should last at least 10 seconds."
        )
        requirements = RoadRequirements.from_prompt(prompt)
        plan = Scene(
            lanes=6,
            ego_lane=3,
            ego_kmh=65,
            traffic=[
                dict(kind="bus", lane=1, gap_m=45, speed_kmh=72),
                dict(kind="truck", lane=5, gap_m=-30, speed_kmh=60),
            ],
        )
        self.assertEqual(
            len(
                requirements.check(
                    {
                        "road_sections": [{"left": 6, "right": 6}],
                        "motion": {"duration_s": 8.05},
                    }
                )
            ),
            2,
        )
        requirements.apply(plan, prompt)
        self.assertEqual((plan.lanes, plan.ego_lane), (3, 2))
        self.assertEqual([actor.lane for actor in plan.traffic], [1, 3])
        xosc, xodr = render_scene(plan, minimum_duration_s=10)
        validate(xosc, xodr)
        with tempfile.TemporaryDirectory() as path:
            directory = Path(path)
            (directory / "scenario.xosc").write_text(xosc)
            (directory / "road.xodr").write_text(xodr)
            evidence = analyze(Esmini().run(directory), xodr)
        self.assertEqual(requirements.check(evidence), [])
