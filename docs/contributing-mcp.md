# Contribute MCP services

The agent calls validation and simulation through the
[`ScenarioServices` protocol](../studio/agent/mcp_client.py).
`generate(run, services=...)` accepts a compatible implementation for Python
integrations and tests. With no MCP URLs configured, `StdioScenarioServices` launches one
`python -m studio.mcp_server` child per call, initializes an MCP session, and
reads the tool result. Kubernetes uses `HttpScenarioServices` and two independent
MCP Streamable HTTP endpoints. The model endpoint is called separately over HTTP.

## Tool contracts

| Service and tool | Arguments | Result |
| --- | --- | --- |
| `validator` / `validate` | `xosc: str`, `xodr: str` containing the full XML documents | Standard versions, for example `{"OpenSCENARIO": "1.2", "OpenDRIVE": "1.7"}` |
| `simulator` / `run_trace` (stdio) | `run_id: str`, `attempt: int`, `prompt: str` | The prompt and an `evidence` object. An analysis failure after simulation returns `evidence: null` and `analysis_error`. |
| `simulator` / `simulate_xml` (HTTP) | `xosc: str`, `xodr: str`, `prompt: str` | Same evidence or analysis error, plus Base64-encoded `trace.osi` and `replay.dat` in `recordings`. |

Validator, simulation, and transport failures reach the pipeline as tool or
client errors. The stdio simulator expects a 32-character lowercase hexadecimal run
ID, an attempt from 1 through 20, and a nonempty prompt. It reads
`scenario.xosc` and `road.xodr` under
`STUDIO_DATA/runs/<run-id>/<attempt>/`, validates the XML, runs the simulator,
and analyzes the OSI trace. The stdio client forwards configured `STUDIO_*`
and `ESMINI_*` environment settings, excluding `STUDIO_API_KEY`.

The HTTP simulator writes the submitted pair to a temporary directory, validates
it, and runs the same simulation and analysis logic. Studio persists the two
recordings with the original attempt. Remote recordings have a combined 32 MiB
limit before Base64 encoding.

## Choose the extension point

| Contribution | Interface | Implementation guide |
| --- | --- | --- |
| XML rules and cross-file checks | `scenario_studio.xml_checks` callable | [XML validator](../studio/validation/README.md#add-project-specific-xml-rules) |
| Simulator integration | `scenario_studio.simulators` factory implementing the `Simulator` protocol | [Simulator adapters](../studio/simulation/README.md#add-a-simulator-adapter) |
| New measurements from OSI | `scenario_studio.analyzers` factory | [Analyzers](../studio/simulation/README.md#add-an-analyzer) |
| Decide whether measured behavior meets the brief | `scenario_studio.checks` callable | [Acceptance checks](../studio/agent/README.md#requirements-and-acceptance-checks) |
| Alternate service wiring in Python | `ScenarioServices` implementation | [MCP client](../studio/agent/mcp_client.py) |

Install plugin packages in the environment that runs the MCP child. Put
domain changes in the relevant validator, simulator, or analyzer module.
[`mcp_server.py`](../studio/mcp_server.py) registers the tools with FastMCP.
[`simulation/service.py`](../studio/simulation/service.py) owns the simulator
tool's file lookup, validation, execution, and evidence handoff.

## Test locally

After [bootstrap](install.md#install-python-dependencies-and-runtime-assets), use the [CLI reference](cli.md) for standalone validation, simulation, and starting the stdio servers. Run the interface tests to exercise the stdio boundary:

```bash
.venv/bin/python -m unittest discover -s tests -p test_interfaces.py -v
```

Use a valid persisted attempt when calling `run_trace` from an external MCP client.


To run a standalone HTTP MCP server for local testing, add
`--transport streamable-http --port 8001` to the MCP CLI command. The HTTP
endpoint defaults to `http://127.0.0.1:8001/mcp`. See [Deployment](../deploy/README.md)
for Kubernetes service wiring.
