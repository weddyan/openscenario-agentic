"""Regression tests for scoped XML revisions and recorded model payloads."""

import unittest
from unittest.mock import patch

import httpx

from studio.agent.model import ask
from studio.agent.revision import AttributeEdit, Revision


class RevisionTests(unittest.TestCase):
    """Verify revisions preserve unrelated documents and request content."""

    def test_scoped_edit_preserves_other_document(self):
        """Apply one attribute edit without changing the other XML document."""
        files = {
            "scenario.xosc": '<Root><Speed value="10"/></Root>',
            "road.xodr": "<Road/>",
        }
        edit = AttributeEdit(
            file="scenario.xosc",
            xpath="/Root/Speed",
            attribute="value",
            value="12",
        )
        scenario, road = Revision(edits=[edit]).apply(files)
        self.assertIn('value="12"', scenario)
        self.assertEqual(road, files["road.xodr"])
        self.assertIn('value="10"', files["scenario.xosc"])
        shorthand = edit.model_copy(update={"xpath": "/Speed"})
        self.assertEqual(
            Revision(edits=[shorthand]).apply(files), (scenario, road)
        )
        with self.assertRaisesRegex(ValueError, "must select one element"):
            Revision(
                edits=[edit.model_copy(update={"xpath": "/Root/Missing"})]
            ).apply(files)

    def test_recorded_messages_match_network_payload_even_on_failure(self):
        """Record the exact messages sent when a model request fails."""
        sent = []
        response = httpx.Response(
            500, request=httpx.Request("POST", "http://localhost")
        )
        with patch(
            "studio.agent.model.httpx.post", return_value=response
        ) as post:
            with self.assertRaises(httpx.HTTPStatusError):
                ask(
                    "Revise the scenario",
                    {"revision": "Change the speed"},
                    Revision,
                    on_messages=sent.append,
                )
        self.assertEqual(sent, [post.call_args.kwargs["json"]["messages"]])
        self.assertIn("Change the speed", sent[0][1]["content"])
