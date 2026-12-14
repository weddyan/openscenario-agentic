import tempfile
import unittest
from pathlib import Path

from studio.agent.junction import check_junction, render_basic_junction, supports_basic_junction
from studio.agent.options import Options, configure
from studio.simulation import Esmini
from studio.simulation.analysis import analyze
from studio.validation import validate


class JunctionTests(unittest.TestCase):
    def test_generic_junction_prompt_runs_with_daylight(self):
        prompt = "Give me any test scenario for junction/intersection"
        self.assertTrue(supports_basic_junction(prompt))
        self.assertFalse(supports_basic_junction(prompt + " with a pedestrian"))
        scenario, road = render_basic_junction()
        scenario = configure(scenario, Options(weather="day"), prompt, composed=True)
        self.assertEqual(validate(scenario, road), {"OpenSCENARIO": "1.2", "OpenDRIVE": "1.7"})
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "scenario.xosc").write_text(scenario)
            (directory / "road.xodr").write_text(road)
            evidence = analyze(Esmini().run(directory), road)
        self.assertFalse(check_junction(evidence))
