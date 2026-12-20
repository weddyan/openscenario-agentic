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
| `simulator` / `simulate_xml` (HTTP) | `xosc: str`, `xodr: str`, `prompt: str`, `exchange_id: str` | Same evidence or analysis error, plus relative `path`, `size_bytes`, and `sha256` for `trace.osi` and `replay.dat` in `recordings`. |

Validator, simulation, and transport failures reach the pipeline as tool or
client errors. The stdio simulator expects a 32-character lowercase hexadecimal run
ID, an attempt from 1 through 20, and a nonempty prompt. It reads
`scenario.xosc` and `road.xodr` under
`STUDIO_DATA/runs/<run-id>/<attempt>/`, validates the XML, runs the simulator,
and analyzes the OSI trace. The stdio client forwards configured `STUDIO_*`
and `ESMINI_*` environment settings, excluding `STUDIO_API_KEY`.

The HTTP simulator writes the submitted pair to a temporary directory, validates
it, and runs the same simulation and analysis logic. Studio creates a
`recordings-*` exchange directory under the shared `STUDIO_RECORDING_DIR`.
The simulator writes the two files there and returns their manifest. Studio
checks each expected relative path, byte count, and SHA-256 digest before
publishing either file to the attempt, then removes the exchange directory.

## Response examples

The examples show the decoded tool payload. MCP carries it inside the
JSON-RPC `result` envelope. Studio reads `structuredContent` when present
and otherwise parses the JSON string in the first text block. A tool execution
error uses `isError: true` and a diagnostic text block.

Validator success:

```json
{
  "OpenSCENARIO": "1.2",
  "OpenDRIVE": "1.7"
}
```

HTTP simulator success, with abbreviated evidence and illustrative file
metadata:

```json
{
  "prompt": "Ego drives alone at 50 km/h.",
  "evidence": {
    "motion": {
      "free_drive": true,
      "actors": []
    }
  },
  "recordings": {
    "trace.osi": {
      "path": "recordings-k8t2j9_a/trace.osi",
      "size_bytes": 24576,
      "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    },
    "replay.dat": {
      "path": "recordings-k8t2j9_a/replay.dat",
      "size_bytes": 8192,
      "sha256": "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
    }
  }
}
```

The stdio simulator returns the same `prompt` and `evidence` fields and
writes recordings directly to the attempt directory. When simulation succeeds
but OSI analysis fails, both tools return `evidence: null` and
`analysis_error`. The HTTP response still includes the recording manifest.

## How MCP results reach the model

Studio orchestrates the model and both MCP services. The LLM receives model
requests assembled by Studio over HTTP. Studio invokes the MCP tools itself.

1. **Generate.** Studio prepares the original request and retrieved examples.
   Depending on the generation route, the model returns a typed plan or an
   XML pair. Studio compiles typed plans to XML.
2. **Validate and simulate.** Studio sends the XML pair to the validator, checks
   the returned version, and invokes the simulator. If validation or simulation
   fails and another attempt is eligible, Studio puts the diagnostic in the
   next generation request's `repair` field.
3. **Assess.** Studio applies deterministic checks to the measured evidence
   before removing per-frame `motion.tracks`. It submits `request` (the
   original brief), `observed` (the filtered evidence), and
   `execution_discrepancies` (the check failures). Recording files and their
   manifest stay with Studio. The model returns `score` (0–100) and
   `explanation`. If analysis failed, Studio keeps the recordings available
   for review and skips grading.
4. **Decide.** Studio combines the score with its checks and attempt budget.
   If a behavioral mismatch triggers another attempt, the `repair` object
   carries `observed`, `duration_s`, `issues` and `assessment` from the last
   attempt. The observed data can be plan summaries, junction measurements
   or actor records from the motion analyzer.

See the [generation pipeline](../studio/agent/pipeline.py) for the exact
payloads. In the web workspace, expand **Model messages** to inspect the
messages sent to the model for each stage and attempt.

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

After [bootstrap](install.md#install-python-dependencies-and-runtime-assets), use the [CLI reference](cli.md) for standalone validation, simulation, and starting the stdio servers. Run the interface tests to exercise stdio, HTTP, and recording verification:

```bash
.venv/bin/python -m unittest discover -s tests -p test_interfaces.py -v
```

Use a valid persisted attempt when calling `run_trace` from an external MCP client.


To run a standalone HTTP MCP server for local testing, add
`--transport streamable-http --port 8001` to the MCP CLI command. The HTTP
endpoint defaults to `http://127.0.0.1:8001/mcp`. See [Deployment](../deploy/README.md)
for Kubernetes service wiring.
