"""Service boundary for scenario validation and simulation."""

import asyncio
import json
import os
import sys
from typing import NotRequired, Protocol, TypedDict

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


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
        await session.initialize()
        result = await session.call_tool(name, args)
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
