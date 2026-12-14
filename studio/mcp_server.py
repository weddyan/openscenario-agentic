"""Two independent stdio MCP services, also callable from Python."""

import sys

from mcp.server.fastmcp import FastMCP

from studio.simulation.service import run_trace
from studio.validation import validate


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
