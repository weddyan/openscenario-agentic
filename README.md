# Scenario Studio

Turn a driving brief into **OpenSCENARIO XML and an OpenDRIVE road**, run them in esmini, and inspect what the simulated actors actually did. Use the browser workspace for interactive review or the CLI and HTTP API for repeatable checks.

[Quickstart](#quickstart) · [Documentation](docs/README.md) · [CLI](docs/cli.md) · [API](studio/web/README.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

> [!NOTE]
> These instructions follow `main`. For the tagged version, see [v0.1.0](https://github.com/weddyan/openscenario-agentic/tree/v0.1.0). Upgrading an existing index or polling client? Read the [migration guide](docs/upgrading.md).

## Quickstart

The native setup targets Apple Silicon macOS and Ubuntu 24.04 x86-64. Install the [platform prerequisites](docs/install.md#native-prerequisites) first. These examples use Python 3.12. The package requires Python 3.11 or later.

```bash
git clone https://github.com/weddyan/openscenario-agentic.git
cd openscenario-agentic
```

### 1. Verify a fixed cut-in without a model

```bash
PYTHON=python3.12 bash scripts/bootstrap.sh --fixture-only
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/first-cut-in
```

The first command downloads Python dependencies, schemas and the pinned esmini runtime. The second runs the shipped XML through validation, simulation and OSI GroundTruth analysis. Neither command needs an API key, model or scenario corpus.

A successful check exits with code 0 and prints JSON. Open `.studio/first-cut-in/evidence.json` to see the measurements. Use a fresh output directory for another run.

| Check | Expected evidence |
| --- | --- |
| Road and actors | Motorway, three driving lanes in each direction, one car besides Ego |
| Initial conditions | Ego at 100 ± 2 km/h, car 100 ± 3 m ahead and to the right |
| Cut-in | Car enters Ego's lane with measured onset at 5 ± 1 s |
| Traffic speed and duration | Initial and final speeds at 92 ± 2 km/h, duration 13 ± 0.1 s |

[Read back the trace independently](docs/evaluation.md#reproduce-the-fixed-fixture) or [troubleshoot a failed check](docs/troubleshooting.md).

### 2. Generate from a brief with a model

Run the full bootstrap with the same Python interpreter to add the ALKS and NCAP collections. You can try retrieval before configuring a model.

```bash
PYTHON=python3.12 bash scripts/bootstrap.sh
.venv/bin/scenario-studio search "a car cuts in from the right"
```

Install [Ollama](docs/install.md#run-a-local-ollama-model) or [configure an OpenAI-compatible provider](docs/configuration.md#model-endpoint). With `STUDIO_MODEL_URL` unset, the launcher can start Ollama and pull `qwen2.5-coder:3b`.

```bash
bash scripts/local.sh native
```

Open [the local workspace](http://127.0.0.1:8000), paste the [cut-in brief](examples/cut-in.txt) and choose **Generate scenario**. The brief asks for a slight slowdown, while the fixed example keeps the traffic car at 92 km/h. Stop the launcher with Ctrl+C.

![Scenario Studio generating XML and opening a desktop replay](docs/demo-run.gif)

### 3. Run locally on k3d or deploy to Kubernetes

Follow the [deployment guide](deploy/README.md) for platform prerequisites, model networking, separate MCP services and replay. Once configured, start the local cluster with `bash scripts/local.sh k3d`.

> [!IMPORTANT]
> Studio has no built-in authentication. Keep the workspace on loopback or use authenticated HTTPS for shared deployments. A remote model receives the brief, selected corpus excerpts, generation or repair inputs and summarized evidence. Protect [stored runs and model messages](studio/web/README.md#access-and-data-handling).

## How to read a result

| Outcome | What to do |
| --- | --- |
| `needs_input` | Answer the question in a revised brief and submit it as a new run. |
| `matched` | Inspect the recording and evidence. The implemented checks and grading threshold passed. |
| `review` | Examine the recording, discrepancies and any missing assessment before accepting it. |
| `failed` | Inspect the diagnostic and any draft XML. Check the [troubleshooting guide](docs/troubleshooting.md). |

The standalone profile accepts OpenSCENARIO XML 1.2 or 1.3 and OpenDRIVE 1.7. Built-in planners cover straight-road traffic, straight-through junctions and a specific occluded pedestrian crossing. [Full XML mode](studio/agent/README.md#generation-routes) can attempt other layouts. Simulator support varies. Check the [verification matrix](docs/evaluation.md#verification-matrix) for tested environments. Results support authoring and review. Certification and real-vehicle safety require independent assessment.

## Architecture and workflow

![Native workflow from retrieval to XML, simulation, assessment and bounded repair](docs/rag-openscenario-workflow.svg)

Studio checks for recognized ambiguities, retrieves scenario and road references, then compiles a typed plan or requests XML from the model. The validator and simulator run as separate MCP services. The agent compares measured motion with the brief and can retry within a fixed budget. It keeps a runnable recording when later repairs fail.

See [retrieval](studio/retrieval/README.md), [generation](studio/agent/README.md), [MCP contracts](docs/contributing-mcp.md) and [verification results](docs/evaluation.md).

## Contributing and licensing

[Contribute a fix, scenario or test](CONTRIBUTING.md) · [Report a bug](https://github.com/weddyan/openscenario-agentic/issues/new?template=bug_report.yml) · [Report a vulnerability privately](SECURITY.md)

Scenario Studio is an independent project licensed under the [Mozilla Public License 2.0](LICENSE). Third-party software, scenario collections, simulator binaries and model weights retain their own licenses. Preserve the [upstream notices and attribution](THIRD_PARTY_NOTICES.md) when redistributing them.
