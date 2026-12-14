# Contribute MCP services

The agent calls validation and simulation through the
[`ScenarioServices` protocol](../studio/agent/mcp_client.py).
`generate(run, services=...)` accepts a compatible implementation for Python
integrations and tests. The default `StdioScenarioServices` launches one
`python -m studio.mcp_server` child per call, initializes an MCP session, and
reads the tool result. The model endpoint is called separately over HTTP.

## Tool contracts

| Service and tool | Arguments | Result |
| --- | --- | --- |
| `validator` / `validate` | `xosc: str`, `xodr: str` containing the full XML documents | Standard versions, for example `{"OpenSCENARIO": "1.2", "OpenDRIVE": "1.7"}` |
| `simulator` / `run_trace` | `run_id: str`, `attempt: int`, `prompt: str` | The prompt and an `evidence` object. An analysis failure after simulation returns `evidence: null` and `analysis_error`. |

Validator, simulation, and transport failures reach the pipeline as tool or
client errors. The simulator expects a 32-character lowercase hexadecimal run
ID, an attempt from 1 through 20, and a nonempty prompt. It reads
`scenario.xosc` and `road.xodr` under
`STUDIO_DATA/runs/<run-id>/<attempt>/`, validates the XML, runs the simulator,
and analyzes the OSI trace. The stdio client forwards configured `STUDIO_*`
and `ESMINI_*` environment settings, excluding `STUDIO_API_KEY`.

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

After bootstrap, use the direct CLI to test the implementation and the
interface tests to exercise the stdio boundary.

```bash
scenario-studio validate scenario.xosc road.xodr
scenario-studio simulate scenario.xosc road.xodr --prompt "Ego drives alone"
.venv/bin/python -m unittest discover -s tests -p test_interfaces.py -v
```

Start either tool server with `scenario-studio mcp validator` or
`scenario-studio mcp simulator` when connecting an external stdio MCP
client. Use a valid persisted attempt when calling `run_trace`.
