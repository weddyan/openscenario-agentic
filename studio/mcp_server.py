"""Two independent stdio MCP services, also callable from Python."""

import re
import sys

from mcp.server.fastmcp import FastMCP

from studio.settings import DATA, SIM_TIMEOUT
from studio.simulation import simulator
from studio.simulation.analysis import analyze
from studio.validation import validate


def run_trace(run_id: str, attempt: int, prompt: str) -> dict:
    """Validate, simulate, and analyze one persisted generation attempt."""
    if (
        not re.fullmatch("[0-9a-f]{32}", run_id)
        or not 1 <= attempt <= 20
        or not prompt.strip()
    ):
        raise ValueError("Invalid run, attempt or prompt")
    directory = DATA / "runs" / run_id / str(attempt)
    scenario, road = [
        (directory / name).read_text()
        for name in ("scenario.xosc", "road.xodr")
    ]
    validate(scenario, road)
    trace = simulator().run(directory, SIM_TIMEOUT)
    try:
        evidence = analyze(trace, road)
    except Exception as exc:
        return {"prompt": prompt, "evidence": None, "analysis_error": str(exc)}
    return {"prompt": prompt, "evidence": evidence}


def serve(service):
    """Run the requested validator or simulator MCP service."""
    server = FastMCP("Scenario Studio " + service)
    if service == "validator":
        server.tool()(validate)
    elif service == "simulator":
        server.tool()(run_trace)
    else:
        raise ValueError("Expected validator or simulator")
    server.run()


if __name__ == "__main__":
    serve(sys.argv[1])
