# SPDX-License-Identifier: MPL-2.0

"""Simulation-backed regression tests for junction planning and constraints."""

import tempfile
import unittest
from pathlib import Path

from studio.agent.junction import (
    JunctionPlan,
    bind_junction_constraints,
    check_junction,
    render_junction,
)
from studio.agent.options import Options, configure
from studio.simulation import Esmini
from studio.simulation.analysis import analyze
from studio.validation import validate


class JunctionTests(unittest.TestCase):
    """Verify junction placement, route generation, and numeric constraints."""

    def test_distance_speed_and_direction_compose_independently(self):
        """Keep approach, speed, and distance settings independent per actor."""
        for approach, distance in (("left", 50), ("right", 87)):
            with self.subTest(approach=approach):
                plan = JunctionPlan(
                    ego_distance_m=150,
                    ego_kmh=36,
                    traffic=[
                        dict(
                            approach="ego_approach",
                            gap_from_ego_m=22,
                            speed_kmh=36,
                        ),
                        dict(
                            approach=approach, distance_m=distance, speed_kmh=40
                        ),
                    ],
                )
                scenario, road = render_junction(plan)
                scenario = configure(
                    scenario, Options(weather="day"), "", composed=True
                )
                self.assertEqual(
                    validate(scenario, road),
                    {"OpenSCENARIO": "1.2", "OpenDRIVE": "1.7"},
                )
                with tempfile.TemporaryDirectory() as temporary:
                    directory = Path(temporary)
                    (directory / "scenario.xosc").write_text(scenario)
                    (directory / "road.xodr").write_text(road)
                    failures, observed = check_junction(
                        plan, analyze(Esmini().run(directory), road)
                    )
                self.assertEqual(failures, [])
                self.assertAlmostEqual(
                    observed["Ego"]["initial_distance_m"], 150
                )
                self.assertAlmostEqual(
                    observed["Traffic1"]["initial_distance_m"], 128
                )
                self.assertAlmostEqual(
                    observed["Traffic2"]["initial_distance_m"], distance
                )

    def test_explicit_ego_distance_is_not_assigned_to_lead(self):
        """Keep an explicitly scoped Ego distance off the lead vehicle."""
        plan = JunctionPlan(
            traffic=[dict(approach="ego_approach", distance_m=150)]
        )
        bind_junction_constraints(
            plan,
            "A car is in front of Ego in the same lane. "
            "Ego is 150 meters away from the junction.",
        )
        self.assertEqual(plan.ego_distance_m, 150)
        self.assertIsNone(plan.traffic[0].distance_m)

    def test_numeric_constraints_do_not_create_extra_vehicles(self):
        """Do not infer extra actors from numeric speed and distance details."""
        plan = JunctionPlan(
            traffic=[
                dict(approach="ego_approach", distance_m=78),
                dict(approach="left", distance_m=21),
                dict(approach="right", distance_m=74, speed_kmh=40),
            ]
        )
        bind_junction_constraints(
            plan,
            "Put Ego 96 m before the entrance at 36 km/h. "
            "A car leads Ego in the same lane by 21 m. "
            "Another car approaches from Ego's right. "
            "All three continue straight.",
        )
        self.assertEqual((plan.ego_distance_m, plan.ego_kmh), (96, 36))
        self.assertEqual(
            [(v.approach, v.gap_from_ego_m) for v in plan.traffic],
            [("ego_approach", 21), ("right", None)],
        )
