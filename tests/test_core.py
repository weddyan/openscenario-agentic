import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml.etree import DocumentInvalid, XMLSyntaxError

from studio.agent import generate, new_run, requirements
from studio.agent.checks import Requirements, verify
from studio.agent.highway import Highway, render
from studio.agent.model import Draft, Grade
from studio.retrieval import ingest, search, tokens
from studio.simulation import Esmini
from studio.simulation.analysis import analyze, frames
from studio.validation import validate


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = Highway(behavior="cut_in", lanes_per_direction=3, ego_kmh=100, slowdown_kmh=8)
        self.scenario, self.road = render(self.spec)

    def test_schemas_and_reference(self):
        self.assertEqual(validate(self.scenario, self.road)["OpenDRIVE"], "1.7")
        with self.assertRaises(XMLSyntaxError):
            validate("<broken", self.road)
        with self.assertRaises(DocumentInvalid):
            validate(self.scenario.replace("maxSteering=", "typo="), self.road)
        with self.assertRaisesRegex(ValueError, "road.xodr"):
            validate(self.scenario.replace("road.xodr", "/tmp/other.xodr"), self.road)
        with self.assertRaisesRegex(ValueError, "DOCTYPE"):
            validate("<!DOCTYPE OpenSCENARIO>" + self.scenario, self.road)

    def test_english_hybrid_index_and_source_replacement(self):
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
        prompt = (
            Path(__file__).resolve().parents[1] / "examples/emergency-braking.txt"
        ).read_text()
        req = requirements(prompt, [])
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
            self.assertTrue(verify(req.model_copy(update={"minimum_initial_kmh": 90}), evidence))

    def test_english_terms_and_emergency_brake_spelling(self):
        terms = tokens("An emergency break on the highway " + chr(0x9053))
        self.assertIn("brake", terms)
        self.assertIn("motorway", terms)
        self.assertTrue(all(term.isascii() for term in terms))

    def test_bad_trace(self):
        path = self.root / "broken.osi"
        for contents in (b"x", struct.pack("<I", 10) + b"12", bytes(4)):
            path.write_bytes(contents)
            with self.assertRaises(ValueError):
                list(frames(path))

    def test_real_simulator_behaviors(self):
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
                req = Requirements(behavior=mode, lanes_per_direction=3, ego_kmh=100)
                self.assertEqual(verify(req, evidence), [])
                if mode == "cut_in":
                    req = Requirements(
                        behavior=mode, side="right", start_s=5, slight_slowdown=True, gap_m=100
                    )
                    self.assertFalse(verify(req, evidence))
                    req.side = "left"
                    self.assertTrue(verify(req, evidence))
                    req.side, req.traffic_type = "right", "bus"
                    self.assertTrue(verify(req, evidence))

    def test_ego_lane_change_is_not_a_traffic_cut_in(self):
        scenario = self.scenario.replace(
            '<EntityRef entityRef="Traffic"/>', '<EntityRef entityRef="Ego"/>'
        )
        scenario = scenario.replace(
            '<AbsoluteTargetLane value="-2"/>', '<AbsoluteTargetLane value="-3"/>'
        )
        self.assertNotEqual(scenario, self.scenario)
        (self.root / "scenario.xosc").write_text(scenario)
        (self.root / "road.xodr").write_text(self.road)
        evidence = analyze(Esmini().run(self.root), self.road)
        (actor,) = evidence["motion"]["actors"]
        self.assertIsNotNone(actor["start_s"])  # relative lateral displacement occurred
        self.assertFalse(actor["cut_in"])
        self.assertTrue(verify(Requirements(behavior="cut_in"), evidence))

    def test_repair_and_strict_threshold(self):
        grade80 = Grade(score=80, explanation="On boundary")
        grade90 = Grade(score=90, explanation="Passed")
        with (
            patch("studio.agent.DATA", self.root),
            patch("studio.agent.ATTEMPTS", 3),
            patch("studio.agent.search", return_value=[]),
            patch("studio.agent.requirements", return_value=Requirements()),
            patch(
                "studio.agent.ask",
                side_effect=[
                    Draft(xosc="bad", xodr="bad"),
                    Draft(xosc=self.scenario, xodr=self.road),
                    grade80,
                    Draft(xosc=self.scenario, xodr=self.road),
                    grade90,
                ],
            ),
            patch(
                "studio.agent.tool",
                side_effect=[ValueError("Invalid XML"), {}, {"evidence": {}}, {}, {"evidence": {}}],
            ),
            patch("studio.agent.verify", return_value=[]),
        ):
            run = new_run("test", 80)
            result = generate(run)
            self.assertEqual(result["stage"], "complete")
            self.assertEqual(result["attempt"], 3)
            self.assertEqual(json.loads((run / "status.json").read_text())["grade"]["score"], 90)

    def test_high_score_cannot_override_missing_maneuver(self):
        with (
            patch("studio.agent.DATA", self.root),
            patch("studio.agent.ATTEMPTS", 1),
            patch("studio.agent.search", return_value=[]),
            patch("studio.agent.requirements", return_value=Requirements()),
            patch(
                "studio.agent.ask",
                side_effect=[
                    Draft(xosc=self.scenario, xodr=self.road),
                    Grade(score=100, explanation="ok"),
                ],
            ),
            patch("studio.agent.tool", side_effect=[{}, {"evidence": {}}]),
            patch("studio.agent.verify", return_value=["cut_in"]),
        ):
            self.assertEqual(generate(new_run("merge", 80))["stage"], "failed")


if __name__ == "__main__":
    unittest.main()
