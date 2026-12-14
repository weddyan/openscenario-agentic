# SPDX-License-Identifier: MPL-2.0

"""Validator and simulator MCP servers for stdio or Streamable HTTP."""

import os
import sys

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from studio.simulation.service import run_trace, simulate_xml
from studio.validation import validate


def create_server(service, *, transport="stdio", host="127.0.0.1", port=8001):
    """Build an MCP server with tools appropriate to its transport."""
    allowed_hosts = [
        f"127.0.0.1:{port}",
        f"localhost:{port}",
        *os.getenv("STUDIO_MCP_ALLOWED_HOSTS", "").split(),
    ]
    server = FastMCP(
        "Scenario Studio " + service,
        host=host,
        port=port,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=allowed_hosts
        ),
    )
    if service == "validator":
        server.tool()(validate)
    elif service == "simulator":
        server.tool()(run_trace if transport == "stdio" else simulate_xml)
    else:
        raise ValueError("Expected validator or simulator")
    return server


def serve(service, *, transport="stdio", host="127.0.0.1", port=8001):
    """Run the requested validator or simulator MCP service."""
    create_server(service, transport=transport, host=host, port=port).run(
        transport=transport
    )


if __name__ == "__main__":
    serve(sys.argv[1])
