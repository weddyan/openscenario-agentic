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

    def test_lead_and_left_cross_traffic(self):
        from studio.agent.junction import supports_lead_and_cross_traffic

        prompt = (
            "Give me any test scenario for junction/intersection, with 2 traffic cars totally "
            "in the scenario and one car is driving in front of ego in the same lane, "
            "another car is driving cross the junction from the left side"
        )
        self.assertTrue(supports_lead_and_cross_traffic(prompt))
        self.assertFalse(supports_lead_and_cross_traffic(prompt.replace("left side", "right side")))
        scenario, road = render_basic_junction(lead_and_cross=True)
        validate(scenario, road)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "scenario.xosc").write_text(scenario)
            (directory / "road.xodr").write_text(road)
            evidence = analyze(Esmini().run(directory), road)
        self.assertEqual(evidence["motion"]["vehicle_count_excluding_ego"], 2)
        self.assertFalse(check_junction(evidence, lead_and_cross=True))
