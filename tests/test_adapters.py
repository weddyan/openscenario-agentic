# SPDX-License-Identifier: MPL-2.0

"""Compatibility tests for the CLI, model, and simulator adapters."""

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from studio import cli
from studio.agent.highway import Highway, render
from studio.agent.model import Grade, ask
from studio.launcher import launch
from studio.simulation import Esmini


class AdapterTests(unittest.TestCase):
    """Verify adapters preserve their external request and artifact behavior."""

    def test_cloud_request(self):
        """Send credentials and JSON-object mode to a model endpoint."""
        response = MagicMock()
        response.json.return_value = {
            "choices": [
                {"message": {"content": '{"score":87,"explanation":"ok"}'}}
            ]
        }
        with (
            patch(
                "studio.agent.model.httpx.post", return_value=response
            ) as post,
            patch.dict(
                "os.environ",
                {"STUDIO_API_KEY": "unit-test", "STUDIO_JSON_MODE": "object"},
            ),
        ):
            result = ask("score evidence", {"observed": True}, Grade)
        self.assertEqual(result.score, 87)
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer unit-test",
        )
        self.assertEqual(
            post.call_args.kwargs["json"]["response_format"],
            {"type": "json_object"},
        )

    def test_cli_validate(self):
        """Dispatch XML validation through the installed CLI entry point."""
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            a, b = render(
                Highway(behavior="following", lanes_per_direction=2, ego_kmh=70)
            )
            paths = [directory / "scenario.xosc", directory / "road.xodr"]
            for p, xml in zip(paths, (a, b)):
                p.write_text(xml)
            with (
                patch(
                    "sys.argv",
                    ["scenario-studio", "validate", *map(str, paths)],
                ),
                redirect_stdout(io.StringIO()) as out,
            ):
                cli.main()
            self.assertEqual(json.loads(out.getvalue())["OpenSCENARIO"], "1.2")

    def test_timeout(self):
        """Propagate simulator timeouts to the caller."""
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "studio.simulation.subprocess.run",
                side_effect=subprocess.TimeoutExpired("esmini", 1),
            ),
        ):
            with self.assertRaises(subprocess.TimeoutExpired):
                Esmini().run(Path(tmp), timeout=1)

    def test_replay_downloads_only_from_configured_origin(self):
        """Download replay artifacts from the saved server origin only."""
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            config = directory / "launcher.json"
            config.write_text('{"origin":"https://studio.example"}')
            with (
                patch("studio.launcher.CONFIG", config),
                patch("studio.launcher.mkdtemp", return_value=tmp),
                patch("studio.launcher.httpx.Client") as http,
                patch("studio.launcher.simulator") as simulator,
            ):
                get = http.return_value.__enter__.return_value.get
                get.return_value.content = b"artifact"
                key = uuid4().hex
                launch("scenario-studio://replay/" + key)
                self.assertEqual(
                    http.call_args.kwargs["base_url"], "https://studio.example"
                )
                self.assertEqual(
                    [c.args[0] for c in get.call_args_list],
                    [
                        f"/api/runs/{key}/files/{name}"
                        for name in ("road.xodr", "replay.dat")
                    ],
                )
                simulator.return_value.replay.assert_called_once_with(directory)
