# SPDX-License-Identifier: MPL-2.0

"""Regression cases for corpus structures and serialized documents."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio.retrieval import indexed_document, ingest, xml_reference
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

    def test_external_backend_reference_does_not_read_sqlite(self):
        """Use plugin-owned excerpts and templates with source metadata."""
        hit = {
            "source": "plugin",
            "path": "example.xosc",
            "metadata": {"source_repo": "external"},
            "xml": "<Storyboard/>",
        }
        with patch.dict("os.environ", {"STUDIO_RETRIEVER": "external"}):
            self.assertEqual(xml_reference(hit, "driving"), "<Storyboard/>")
            hit["xosc_template"] = "<OpenSCENARIO/>"
            self.assertEqual(xml_reference(hit, "driving"), "<OpenSCENARIO/>")

    def test_reference_budget(self):
        """Preserve whole XML elements within a caller's smaller budget."""
        template = (
            "<OpenSCENARIO><Entities><ScenarioObject name='Ego'/></Entities>"
            "<Storyboard><Event><Action name='Brake'/></Event></Storyboard>"
            "</OpenSCENARIO>"
        )
        hit = {"source": "plugin", "path": "a", "xosc_template": template}
        self.assertEqual(xml_reference(hit, "Ego", 0), "")
        excerpt = xml_reference(hit, "Ego", 32)
        self.assertLessEqual(len(excerpt), 32)
        self.assertEqual(parse(excerpt).get("name"), "Ego")

    def test_replace_one_source(self):
        """Remove stale terms and retain other sources across row ID reuse."""
        from studio.retrieval import connect, search

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "index.sqlite"
            scenario = root / "example.xosc"
            for source, word in [
                ("a", "obsolete"),
                ("b", "retained"),
                ("a", "updated"),
            ]:
                scenario.write_text(
                    f'<OpenSCENARIO><FileHeader description="{word}"/>'
                    '<Entities><ScenarioObject name="Ego"/></Entities>'
                    "<Storyboard/></OpenSCENARIO>"
                )
                ingest(root, source, db)
            with connect(db) as conn:
                self.assertIsNone(
                    conn.execute(
                        "SELECT 1 FROM terms WHERE terms MATCH 'obsolete'"
                    ).fetchone()
                )
            for term, source in [("retained", "b"), ("updated", "a")]:
                hit = search(term, db, 1)[0]
                self.assertEqual(hit["source"], source)
                self.assertIn(term, xml_reference(hit, term, db=db))
            self.assertEqual(search("unrelatedword", db), [])

    def test_joint_parameters_preserve_pairs(self):
        """Keep correlated alternatives in source order without mixing rows."""
        from studio.retrieval import search
        from studio.retrieval.cards import reference

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "index.sqlite"
            (root / "base.xosc").write_text(
                "<OpenSCENARIO><FileHeader/><Storyboard/></OpenSCENARIO>"
            )
            pairs = [{"speed": "10", "gap": "20"}, {"speed": "40", "gap": "80"}]
            rows = "".join(
                "<ParameterValueSet>"
                + "".join(
                    f'<ParameterAssignment parameterRef="{k}" value="{v}"/>'
                    for k, v in pair.items()
                )
                + "</ParameterValueSet>"
                for pair in pairs
            )
            (root / "sweep.xosc").write_text(
                "<OpenSCENARIO><ParameterValueDistribution>"
                '<ScenarioFile filepath="base.xosc"/>'
                "<Deterministic><DeterministicMultiParameterDistribution>"
                f"<ValueSetDistribution>{rows}</ValueSetDistribution>"
                "</DeterministicMultiParameterDistribution></Deterministic>"
                "</ParameterValueDistribution></OpenSCENARIO>"
            )
            ingest(root, "lab", db)
            doc = indexed_document("lab/sweep.xosc", db)
            self.assertEqual(doc["payload"]["parameter_groups"], [pairs])
            example = reference(search("sweep", db, 1)[0])
            self.assertIn(example["joint_parameter_example"], pairs)
            self.assertNotIn("parameters", example)

    def test_migrate_hashed_vectors(self):
        """Rebuild old vectors using distinct terms with sublinear weights."""
        import json

        from studio.retrieval import connect, vector

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "index.sqlite"
            with connect(db) as conn:
                conn.execute(
                    "INSERT INTO docs(source,path,tags,vec) "
                    "VALUES('demo','a.xosc','car car brake','{}')"
                )
                conn.execute("PRAGMA user_version=4")
            with connect(db) as conn:
                v = json.loads(
                    conn.execute("SELECT vec FROM docs").fetchone()[0]
                )
            self.assertEqual(v, vector(["car", "car", "brake"]))
            self.assertLess(v["car"] / v["brake"], 2)
            self.assertAlmostEqual(sum(x * x for x in v.values()), 1)

    def test_event_reference_keeps_trigger_and_action_together(self):
        """Do not assemble a trigger from one event and action from another."""
        events = "".join(
            f'<Event name="{name}"><Action name="{name}"/>'
            f'<StartTrigger><ConditionGroup><Condition name="{cue}"/>'
            "</ConditionGroup></StartTrigger></Event>"
            for name, cue in [("Speed", "Distance"), ("Brake", "Time")]
        )
        template = (
            f"<OpenSCENARIO><Storyboard>{events}</Storyboard></OpenSCENARIO>"
        )
        result = xml_reference(
            {"xosc_template": template}, "Brake Distance", 190
        )
        event = parse(result)
        self.assertEqual(event.get("name"), "Brake")
        self.assertEqual(event.find(".//Condition").get("name"), "Time")
