"""Regression cases for corpus structures and serialized documents."""

import tempfile
import unittest
from pathlib import Path

from studio.retrieval import indexed_document, ingest
from studio.validation import parse


class IngestionDocumentTests(unittest.TestCase):
    """Verify variations retain their base scenario and own parameters."""

    def test_variation_inherits_structure_and_retains_its_own_parameter_values(
        self,
    ):
        """Keep inherited structure while indexing variation-specific values."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / "CPNCO.xosc"
            base.write_text(
                '<OpenSCENARIO><FileHeader revMajor="1" revMinor="2" '
                'description="Child crossing"/>'
                "<ParameterDeclarations><ParameterDeclaration "
                'name="EgoSpeed" value="10"/></ParameterDeclarations>'
                '<RoadNetwork><LogicFile filepath="$Road"/></RoadNetwork>'
                '<Entities><ScenarioObject name="VRU">'
                '<CatalogReference entryName="NCAP_Child"/>'
                "</ScenarioObject></Entities><Storyboard><Init/></Storyboard>"
                "</OpenSCENARIO>"
            )
            (root / "variation.xosc").write_text(
                "<OpenSCENARIO><ParameterValueDistribution><ScenarioFile "
                'filepath="CPNCO.xosc"/>'
                "<Deterministic><DeterministicSingleParameterDistribution "
                'parameterName="EgoSpeed">'
                '<DistributionSet><Element value="20"/></DistributionSet>'
                "</DeterministicSingleParameterDistribution>"
                "</Deterministic></ParameterValueDistribution>"
                "</OpenSCENARIO>"
            )
            db = root / "test.sqlite"
            self.assertEqual(ingest(root, "ncap", db), 2)
            doc = indexed_document("vectorgrp-NCAP/variation.xosc", db)
            self.assertEqual(
                doc["metadata"]["key_parameters"], {"EgoSpeed": "20"}
            )
            self.assertEqual(doc["metadata"]["referenced_xodr"], "$Road")
            self.assertEqual(doc["metadata"]["template_path"], base.name)
            self.assertIn("VRU", doc["metadata"]["actor_types"])
            self.assertEqual(
                parse(doc["payload"]["xosc_template"])
                .find("Storyboard/Init")
                .tag,
                "Init",
            )
