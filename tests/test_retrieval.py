# SPDX-License-Identifier: MPL-2.0

"""Offline ranking checks against the pinned ALKS and NCAP corpora."""

import tempfile
import unittest
from pathlib import Path

from studio.retrieval import ingest, search
from studio.settings import RUNTIME


@unittest.skipUnless(
    all((RUNTIME / name).is_dir() for name in ("alks", "ncap")),
    "Full bootstrap required for stock corpus ranking",
)
class RankingTests(unittest.TestCase):
    """Check the first scenario and map actually used in generation."""

    def test_stock_briefs(self):
        """Keep protocol, maneuver and junction requests grounded together."""
        examples = Path(__file__).resolve().parents[1] / "examples"
        cases = [
            ((examples / "cut-in.txt").read_text(), "ALKS-CutIn", False),
            (
                (examples / "emergency-braking.txt").read_text(),
                "ALKS-Follow",
                False,
            ),
            ("cut out to reveal stopped car", "ALKS-CutOut", False),
            ("child darting from behind parked car", "CPNCO", False),
            ("Ego turns left at intersection", "CCFtap", True),
            ("ccrb", "CCRb", False),
            ("CPNA-75", "CPNA-75", False),
        ]
        bilingual = [
            ("右侧车辆切入自车道", {"ALKS-CutIn"}),
            ("前车突然急刹", {"CCRb", "ALKS-Follow"}),
            ("儿童从停放车辆后冲出", {"CPNCO"}),
            ("车辆在交叉路口左转", {"CCFtap"}),
            ("高速公路跟车", {"ALKS-Follow", "CCRm"}),
            ("行人沿着道路行走", {"CPLA"}),
            ("car cuts in from right", {"ALKS-CutIn"}),
            ("a vehicle merges in front of ego", {"ALKS-CutIn"}),
            ("a child runs out from behind a parked car", {"CPNCO"}),
            ("turn left at junction", {"CCFtap"}),
            (
                "the leading car leaves the lane "
                "revealing a stationary vehicle",
                {"ALKS-CutOut"},
            ),
            ("lead car suddenly brakes", {"CCRb", "ALKS-Follow"}),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "index.sqlite"
            for name in ("alks", "ncap"):
                ingest(RUNTIME / name, name, db)
            for prompt, code, junction in cases:
                with self.subTest(prompt=prompt):
                    hit, road = search(prompt, db, limit=1)
                    self.assertEqual(hit["metadata"]["protocol_code"], code)
                    self.assertEqual(road["metadata"]["has_junction"], junction)
                    self.assertEqual(hit["source"], road["source"])
                    self.assertIn(road["path"], hit["card"]["resolved_roads"])

            for prompt, expected in bilingual:
                with self.subTest(prompt=prompt):
                    hit = search(prompt, db, limit=1)[0]
                    meta = hit["metadata"]
                    code = meta["protocol_code"]
                    self.assertIn(
                        code.split("-")[0] if code.startswith("CP") else code,
                        expected,
                    )
                    if prompt == "高速公路跟车":
                        self.assertNotIn("Braking", meta["maneuver_tags"])
                    if "急刹" in prompt or "brakes" in prompt:
                        self.assertIn("Braking", meta["maneuver_tags"])

            for prompt, tag in [
                ("不要变道，保持跟车", "Following"),
                ("A cyclist rides along the road", "Longitudinal"),
                ("小朋友从路边停着的车后面跑出来", "Obstructed"),
                ("邻道的车突然并入我的车道", "CutIn"),
            ]:
                with self.subTest(prompt=prompt):
                    hit = search(prompt, db, limit=1)[0]
                    self.assertIn(tag, hit["metadata"]["maneuver_tags"])
