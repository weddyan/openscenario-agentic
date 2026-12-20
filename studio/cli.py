# SPDX-License-Identifier: MPL-2.0

"""Command-line entry point for Scenario Studio."""

import argparse
import json
import sys
from pathlib import Path


def main():
    """Parse CLI arguments and dispatch to the requested operation."""
    parser = argparse.ArgumentParser(prog="scenario-studio")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    index = cmds.add_parser("index")
    index.add_argument("directory", type=Path)
    index.add_argument("--source", required=True)
    cmds.add_parser("document").add_argument("doc_id")
    retrieve = cmds.add_parser("search")
    retrieve.add_argument("prompt")
    validate = cmds.add_parser("validate")
    validate.add_argument("scenario", type=Path)
    validate.add_argument("road", type=Path)
    simulate = cmds.add_parser("simulate")
    simulate.add_argument("scenario", type=Path)
    simulate.add_argument("road", type=Path)
    simulate.add_argument("--prompt", required=True)
    analyze = cmds.add_parser("analyze")
    analyze.add_argument("trace", type=Path)
    analyze.add_argument("road", type=Path)
    generate = cmds.add_parser("generate")
    generate.add_argument("prompt")
    generate.add_argument("--version", choices=["1.2", "1.3"], default="1.2")
    generate.add_argument(
        "--weather",
        choices=["auto", "day", "rain", "fog", "night"],
        default="auto",
    )
    generate.add_argument("--mode", choices=["auto", "xml"], default="auto")
    web = cmds.add_parser("web")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8000)
    mcp = cmds.add_parser("mcp")
    mcp.add_argument("service", choices=["validator", "simulator"])
    mcp.add_argument(
        "--transport", choices=["stdio", "streamable-http"], default="stdio"
    )
    mcp.add_argument("--host", default="127.0.0.1")
    mcp.add_argument("--port", type=int, default=8001)
    cmds.add_parser("launch").add_argument("uri")
    args = parser.parse_args()
    if args.cmd == "web":
        import uvicorn

        uvicorn.run("studio.web.app:app", host=args.host, port=args.port)
        return
    if args.cmd == "mcp":
        from studio.mcp_server import serve

        return serve(
            args.service,
            transport=args.transport,
            host=args.host,
            port=args.port,
        )
    if args.cmd == "launch":
        from studio.launcher import launch

        return launch(args.uri)
    if args.cmd == "index":
        from studio.retrieval import ingest

        result = ingest(args.directory, args.source)
    elif args.cmd == "document":
        from studio.retrieval import indexed_document

        result = indexed_document(args.doc_id)
    elif args.cmd == "search":
        from studio.retrieval import search

        result = search(args.prompt)
    elif args.cmd == "validate":
        from studio.validation import validate

        result = validate(args.scenario.read_text(), args.road.read_text())
    elif args.cmd == "analyze":
        from studio.simulation.analysis import analyze

        result = analyze(args.trace, args.road.read_text())
    elif args.cmd == "simulate":
        from studio.agent import new_run
        from studio.simulation.service import run_trace

        run = new_run(args.prompt)
        attempt = run / "1"
        attempt.mkdir()
        (attempt / "scenario.xosc").write_bytes(args.scenario.read_bytes())
        (attempt / "road.xodr").write_bytes(args.road.read_bytes())
        result = run_trace(run.name, 1, args.prompt)
        result["directory"] = str(attempt)
    else:
        from studio.agent import generate, new_run
        from studio.agent.options import Options

        result = generate(
            new_run(
                args.prompt,
                options=Options(
                    version=args.version, weather=args.weather, mode=args.mode
                ),
            )
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if isinstance(result, dict) and result.get("stage") == "needs_input":
        sys.exit(2)
    if isinstance(result, dict) and result.get("stage") == "failed":
        sys.exit(1)
