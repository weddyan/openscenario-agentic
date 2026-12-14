# SPDX-License-Identifier: MPL-2.0

"""Tests for model message capture."""

import unittest
from unittest.mock import patch

import httpx

from studio.agent.model import XmlPair, ask


class ModelMessageTests(unittest.TestCase):
    """Verify recorded request content."""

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
                    {"request": "Change the speed"},
                    XmlPair,
                    on_messages=sent.append,
                )
        self.assertEqual(sent, [post.call_args.kwargs["json"]["messages"]])
        self.assertIn("Change the speed", sent[0][1]["content"])
