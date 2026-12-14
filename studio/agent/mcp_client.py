"""Service boundary for scenario validation and simulation."""

import asyncio
import json
import os
import sys
from base64 import b64decode
from pathlib import Path
from typing import NotRequired, Protocol, TypedDict

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

from studio.settings import SIM_TIMEOUT
from studio.simulation.service import MAX_RECORDING_BYTES, RECORDINGS


class TraceResult(TypedDict):
    """JSON result from the simulation service."""

    prompt: str
    evidence: dict | None
    analysis_error: NotRequired[str]


class ScenarioServices(Protocol):
    """Operations required by the generation pipeline."""

    def validate(self, *, xosc: str, xodr: str) -> dict[str, str]:
        """Validate both XML documents and return the standard versions."""
        ...

    def run_trace(
        self, *, run_id: str, attempt: int, prompt: str
    ) -> TraceResult:
        """Simulate a persisted attempt and return its measured evidence."""
        ...


class StdioScenarioServices:
    """Connect to the built-in validator and simulator over MCP stdio."""

    def validate(self, *, xosc: str, xodr: str) -> dict[str, str]:
        """Send complete XML documents to the validator."""
        return tool("validator", "validate", xosc=xosc, xodr=xodr)

    def run_trace(
        self, *, run_id: str, attempt: int, prompt: str
    ) -> TraceResult:
        """Send the persisted attempt identifier to the simulator."""
        return tool(
            "simulator",
            "run_trace",
            run_id=run_id,
            attempt=attempt,
            prompt=prompt,
        )


class HttpScenarioServices:
    """Call independent MCP services and store recordings locally."""

    def __init__(self, validator_url: str, simulator_url: str, run: Path):
        """Configure endpoint URLs and the local run directory."""
        self.validator_url = validator_url
        self.simulator_url = simulator_url
        self.run = run

    def validate(self, *, xosc: str, xodr: str) -> dict[str, str]:
        """Validate the XML pair remotely."""
        return asyncio.run(
            call_http(
                self.validator_url, "validate", {"xosc": xosc, "xodr": xodr}
            )
        )

    def run_trace(
        self, *, run_id: str, attempt: int, prompt: str
    ) -> TraceResult:
        """Submit XML and save the simulator recordings with the attempt."""
        if run_id != self.run.name or not 1 <= attempt <= 20:
            raise ValueError("Invalid run or attempt")
        directory = self.run / str(attempt)
        result = asyncio.run(
            call_http(
                self.simulator_url,
                "simulate_xml",
                {
                    "xosc": (directory / "scenario.xosc").read_text(
                        encoding="utf-8"
                    ),
                    "xodr": (directory / "road.xodr").read_text(
                        encoding="utf-8"
                    ),
                    "prompt": prompt,
                },
                timeout=SIM_TIMEOUT + 30,
            )
        )
        recordings = result.pop("recordings", {})
        if (
            recordings.keys() != set(RECORDINGS)
            or sum(len(encoded) for encoded in recordings.values())
            > 4 * ((MAX_RECORDING_BYTES + 2) // 3) + 4
        ):
            raise ValueError("Unexpected simulator recordings")
        decoded = {
            name: b64decode(encoded, validate=True)
            for name, encoded in recordings.items()
        }
        if sum(map(len, decoded.values())) > MAX_RECORDING_BYTES:
            raise ValueError("Unexpected simulator recordings")
        for name, contents in decoded.items():
            (directory / name).write_bytes(contents)
        return result


def configured_services(run: Path) -> ScenarioServices:
    """Select HTTP for a split deployment and stdio for native execution."""
    validator_url = os.getenv("STUDIO_VALIDATOR_MCP_URL")
    simulator_url = os.getenv("STUDIO_SIMULATOR_MCP_URL")
    if validator_url and simulator_url:
        return HttpScenarioServices(validator_url, simulator_url, run)
    if validator_url or simulator_url:
        raise ValueError("Configure both MCP endpoint URLs or leave both unset")
    return StdioScenarioServices()


async def call_http(url, name, args, *, timeout=30):
    """Call a Streamable HTTP tool with a bounded client deadline."""
    try:
        async with (
            asyncio.timeout(timeout),
            streamablehttp_client(url, timeout=timeout) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            result = await call_tool(session, name, args)
    except TimeoutError as exc:
        raise ValueError(
            f"MCP tool {name} timed out after {timeout} seconds"
        ) from exc

    return tool_payload(result)


async def call_service(service, name, args):
    """Call a tool on a child MCP service."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.startswith(("STUDIO_", "ESMINI_")) and k != "STUDIO_API_KEY"
    }
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "studio.mcp_server", service],
        env=env,
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as session,
    ):
        result = await call_tool(session, name, args)
    return tool_payload(result)


async def call_tool(session, name, args):
    """Initialize an MCP session and call one tool."""
    await session.initialize()
    return await session.call_tool(name, args)


def tool_payload(result):
    """Unwrap a reply after closing transport task groups."""
    if result.isError:
        raise ValueError(
            " ".join(i.text for i in result.content if hasattr(i, "text"))[
                :4000
            ]
        )
    return result.structuredContent or json.loads(result.content[0].text)


def tool(service, name, **args):
    """Run one MCP tool call synchronously."""
    return asyncio.run(call_service(service, name, args))
