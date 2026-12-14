# SPDX-License-Identifier: MPL-2.0

"""Contract tests for the MCP, HTTP, replay, and launcher interfaces."""

import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from mcp.client.streamable_http import streamablehttp_client
from starlette.websockets import WebSocketDisconnect

from studio.agent import new_run, tool
from studio.agent.highway import Highway, render
from studio.launcher import launch
from studio.mcp_server import create_server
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

    def test_simulator_mcp_contract(self):
        """Pass a persisted attempt through the actual stdio adapter."""
        from studio.agent.mcp_client import StdioScenarioServices

        with tempfile.TemporaryDirectory() as tmp:
            run_id = uuid4().hex
            directory = Path(tmp) / "runs" / run_id / "1"
            directory.mkdir(parents=True)
            xosc, xodr = render(
                Highway(
                    behavior="free_drive", lanes_per_direction=1, ego_kmh=50
                )
            )
            (directory / "scenario.xosc").write_text(xosc)
            (directory / "road.xodr").write_text(xodr)
            prompt = "Ego drives alone at 50 km/h"
            with patch.dict("os.environ", {"STUDIO_DATA": tmp}):
                result = StdioScenarioServices().run_trace(
                    run_id=run_id, attempt=1, prompt=prompt
                )
            self.assertEqual(result["prompt"], prompt)
            self.assertTrue(result["evidence"]["motion"]["free_drive"])
            self.assertEqual(result["evidence"]["road_sections"][0]["right"], 1)
            self.assertTrue((directory / "replay.dat").is_file())

    def test_split_mcp_services_verify_shared_recordings(self):
        """Use HTTP MCP contracts without sharing the Studio run directory."""
        from studio.agent.mcp_client import configured_services

        services_by_url = {
            "http://127.0.0.1:8001/mcp": ("validator", 8001),
            "http://127.0.0.1:8002/mcp": ("simulator", 8002),
        }

        @asynccontextmanager
        async def connect(url, **kwargs):
            role, port = services_by_url[url]
            server = create_server(
                role, transport="streamable-http", port=port
            ).streamable_http_app()

            def client_factory(**client_args):
                return AsyncClient(
                    transport=ASGITransport(app=server), **client_args
                )

            async with (
                server.router.lifespan_context(server),
                streamablehttp_client(
                    url, httpx_client_factory=client_factory, **kwargs
                ) as client,
            ):
                yield client

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("studio.agent.mcp_client.streamablehttp_client", connect),
            patch.dict(
                "os.environ",
                {
                    "STUDIO_VALIDATOR_MCP_URL": "http://127.0.0.1:8001/mcp",
                    "STUDIO_SIMULATOR_MCP_URL": "http://127.0.0.1:8002/mcp",
                },
            ),
            patch("studio.simulation.service.DATA", Path(tmp) / "missing"),
            patch.dict("os.environ", {"STUDIO_RECORDING_DIR": tmp}),
        ):
            run = Path(tmp) / uuid4().hex
            directory = run / "1"
            directory.mkdir(parents=True)
            xosc, xodr = render(
                Highway(
                    behavior="free_drive", lanes_per_direction=1, ego_kmh=50
                )
            )
            (directory / "scenario.xosc").write_text(xosc, encoding="utf-8")
            (directory / "road.xodr").write_text(xodr, encoding="utf-8")
            services = configured_services(run)
            self.assertEqual(
                services.validate(xosc=xosc, xodr=xodr)["OpenSCENARIO"], "1.2"
            )
            with self.assertRaisesRegex(ValueError, "Start Tag broken"):
                services.validate(xosc="<broken", xodr=xodr)
            result = services.run_trace(
                run_id=run.name, attempt=1, prompt="Ego drives alone at 50 km/h"
            )
            self.assertTrue(result["evidence"]["motion"]["free_drive"])
            self.assertGreater((directory / "trace.osi").stat().st_size, 0)
            self.assertGreater((directory / "replay.dat").stat().st_size, 0)
            self.assertFalse(list(Path(tmp).glob("recordings-*")))

    def test_reject_corrupt_shared_recording(self):
        """Reject a changed recording before publishing any run artifacts."""
        from studio.simulation.recordings import (
            import_recordings,
            publish_recordings,
        )

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"STUDIO_RECORDING_DIR": tmp}),
        ):
            root = Path(tmp)
            exchange = root / "recordings-test"
            destination = root / "attempt"
            exchange.mkdir()
            destination.mkdir()
            (root / "trace.osi").write_bytes(b"trace")
            (root / "replay.dat").write_bytes(b"original")
            manifest = publish_recordings(root, exchange.name)
            self.assertEqual(
                manifest["replay.dat"]["path"], "recordings-test/replay.dat"
            )
            (exchange / "replay.dat").write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "integrity"):
                import_recordings(exchange, manifest, destination)
            self.assertEqual(list(destination.iterdir()), [])

    def test_download_gate(self):
        """Reject downloads until a generated artifact is available."""
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("studio.agent.run_store.DATA", Path(tmp)),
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
            patch("studio.agent.run_store.DATA", Path(tmp)),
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
