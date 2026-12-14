# SPDX-License-Identifier: MPL-2.0

"""Regression coverage for the occluded pedestrian crossing generator."""

import tempfile
import unittest
from pathlib import Path

from studio.agent.crossing import (
    check_crossing,
    render_occluded_crossing,
    supports_occluded_crossing,
)
from studio.agent.options import Options, configure
from studio.simulation import Esmini
from studio.simulation.analysis import analyze
from studio.validation import validate


class CrossingTests(unittest.TestCase):
    """Check support detection, fog settings, and measured crossing evidence."""

    def test_occluded_crossing_with_fog(self):
        """Render and simulate an occluded crossing with a fog environment."""
        prompt = (
            "give me a scenario where a pedestrian is darting out from "
            "behind a parked car while ego is driving"
        )
        self.assertTrue(supports_occluded_crossing(prompt))
        self.assertFalse(
            supports_occluded_crossing(prompt + " at an intersection")
        )
        scenario, road = render_occluded_crossing()
        scenario = configure(
            scenario, Options(weather="fog"), prompt, composed=True
        )
        validate(scenario, road)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "scenario.xosc").write_text(scenario)
            (path / "road.xodr").write_text(road)
            evidence = analyze(Esmini().run(path), road)
        self.assertEqual(check_crossing(evidence), [])
