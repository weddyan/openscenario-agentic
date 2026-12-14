"""Contract tests for the MCP, HTTP, replay, and launcher interfaces."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from studio.agent import new_run, tool
from studio.agent.highway import Highway, render
from studio.launcher import launch
from studio.web.app import app


class InterfaceTests(unittest.TestCase):
    """Exercise public interface validation and artifact access rules."""

    def test_validator_mcp(self):
        """Validate a generated scenario through the validator MCP service."""
        a, b = render(
            Highway(behavior="free_drive", lanes_per_direction=1, ego_kmh=50)
        )
        self.assertEqual(
            tool("validator", "validate", xosc=a, xodr=b)["OpenSCENARIO"], "1.2"
        )

    def test_download_gate(self):
        """Reject downloads until a generated artifact is available."""
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("studio.agent.DATA", Path(tmp)),
            patch("studio.web.app.DATA", Path(tmp)),
        ):
            run = new_run("test", 80)
            client = TestClient(app)
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(
                client.get(
                    f"/api/runs/{run.name}/files/scenario.xosc"
                ).status_code,
                409,
            )
            self.assertEqual(
                client.get(f"/api/runs/{uuid4()}").status_code, 404
            )
            self.assertEqual(
                client.post(
                    "/api/runs", json={"prompt": " ", "threshold": 80}
                ).status_code,
                422,
            )

    def test_interrupted_worker_exposes_safe_draft_and_hides_internal_logs(
        self,
    ):
        """Expose safe drafts without leaking internal worker diagnostics."""
        from studio.agent import save

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("studio.agent.DATA", Path(tmp)),
            patch("studio.web.app.DATA", Path(tmp)),
        ):
            run = new_run("example")
            save(
                run,
                dict(
                    id=run.name,
                    prompt="example",
                    worker_id="previous",
                    stage="validate",
                    attempt=1,
                    events=[dict(stage="validate", message="internal error")],
                ),
            )
            (run / "1").mkdir()
            (run / "1" / "scenario.xosc").write_text("<script>")
            client = TestClient(app)
            path = "/api/runs/" + run.name
            response = client.get(path)
            self.assertEqual(response.json()["stage"], "failed")
            self.assertNotIn("internal error", response.text)
            self.assertEqual(client.post(path + "/replay").status_code, 409)
            self.assertEqual(
                client.get(path + "/files/scenario.xosc").headers[
                    "x-content-type-options"
                ],
                "nosniff",
            )

    def test_replay_stream_rejects_cross_origin_and_unknown_runs(self):
        """Reject replay connections from foreign origins and unknown runs."""
        client = TestClient(app)
        path = f"/api/runs/{uuid4()}/stream"
        for origin in ("https://other.example", "http://testserver"):
            with self.assertRaises(WebSocketDisconnect) as error:
                with client.websocket_connect(path, headers={"origin": origin}):
                    self.fail("An unknown run cannot start a viewer")
            self.assertEqual(error.exception.code, 1008)

    def test_launcher_rejects_host_and_path(self):
        """Reject replay URIs that contain arbitrary hosts or paths."""
        for value in [
            "https://example.com",
            "scenario-studio://replay/../foo",
            "scenario-studio://replay/" + uuid4().hex + "?url=http://other",
        ]:
            with self.assertRaises(ValueError):
                launch(value)
