# Scenario Studio

Scenario Studio turns natural-language driving scenarios into OpenSCENARIO and OpenDRIVE XML, then checks whether the simulated behavior matches the request.

> [!IMPORTANT]
> Run the Web workspace on loopback by default. It has no built-in authentication. Shared deployments require an authenticated HTTPS entry point.
>
> The standalone profile accepts OpenSCENARIO XML 1.2 or 1.3 and OpenDRIVE 1.7. Results support scenario authoring and review. Certification, regulatory conformance, and real-vehicle safety require independent assessment.

## Architecture and workflow

This diagram shows the native workflow. Kubernetes uses the same generation loop with [two independent MCP Pods](deploy/README.md).

![Closed-loop scenario generation and evidence review](docs/rag-openscenario-workflow.svg)

1. **Retrieve** relevant scenario and road examples with SQLite FTS5/BM25, normalized log-frequency term vectors, and protocol synonyms.
2. **Generate** from a typed plan for supported scenes, or request full XML from an OpenAI-compatible model.
3. **Validate** XML syntax, XSDs, and standalone-profile rules through the validator MCP service.
4. **Simulate and measure** with the simulator MCP service, esmini, and OSI GroundTruth.
5. **Assess and repair** using validation diagnostics and measured behavior. The attempt budget bounds repairs, and successful recordings remain available for review.

## Quickstart

### 1. Verify a fixed cut-in without a model

Install the [native prerequisites](docs/install.md#native-prerequisites), then
run the [fixture-only bootstrap for your platform](docs/install.md#install-the-fixed-example).
From the repository root:

```bash
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/first-cut-in
```

This is the fixture and command used by CI. It needs no model, API key, or Ollama. First-time setup downloads dependencies and runtime assets. The command checks XML structure, runs esmini, reads back OSI GroundTruth, and checks the measured maneuver.

| Check | Expected evidence and tolerance |
| --- | --- |
| Road and actors | Motorway, three driving lanes in each direction, one car besides Ego |
| Initial conditions | Ego at 100 ± 2 km/h, car 100 ± 3 m ahead and to the right |
| Cut-in | Car completes a cut-in into Ego's lane, with measured onset at 5 ± 1 s |
| Traffic speed and duration | Initial and final speeds at 92 ± 2 km/h, duration 13 ± 0.1 s |

The output directory contains the XML inputs, `trace.osi`, `replay.dat`, `simulation.log`, and `evidence.json`. Use a new directory for each run. On failure, check the terminal diagnostic, then `simulation.log` and any generated evidence. [Independent evidence readback and evaluation](docs/evaluation.md)

### 2. Generate from a brief with a model

Install Ollama or configure an OpenAI-compatible provider. [Model configuration](docs/configuration.md#model-endpoint)

```bash
bash scripts/local.sh native
```

Open [the local workspace](http://127.0.0.1:8000) and try the brief in [examples/cut-in.txt](examples/cut-in.txt). The launcher can start Ollama and pull `qwen2.5-coder:3b`. Inspect the measured behavior, XML, and replay before using the result. A runnable scene may be marked for review when behavior does not match the brief.

![Scenario Studio demo showing scenario generation, XML preview, and desktop replay](docs/demo-run.gif)

Prompts, retrieved excerpts included in model messages, generated XML, and run evidence are stored under `STUDIO_DATA/runs/`, defaulting to `.studio/runs/` locally and `/data/runs/` in Kubernetes. A remote model provider receives the original request, selected retrieval context and generation or repair inputs, plus summarized measurements for grading. Recordings stay with Studio. [Run data and model requests](studio/web/README.md)

### 3. Run locally on k3d or deploy to Kubernetes

```bash
bash scripts/local.sh k3d
```

Install the platform-specific prerequisites first. The k3d and managed-cluster guides explain model networking, separate MCP Pods, and the optional desktop replay launcher. [Deployment guide](deploy/README.md)

## Support and verification

- Native setup targets macOS Apple Silicon and Ubuntu 24.04 x86-64. Python 3.11+ is required. The fixture uses checksum-pinned esmini v3.12.2. See the [verification matrix](docs/evaluation.md) for environments actually exercised.
- Built-in planners cover straight-road traffic such as following, lead braking, and cut-ins, plus straight-through junction traffic and a supported occluded pedestrian crossing. Turns and signals in the typed junction route and arbitrary custom topology are outside the verified scope. [Generation routes](studio/agent/README.md#generation-routes)
- Windows, Intel macOS, native Linux ARM64, and managed Kubernetes are outside the verified v0.1.0 matrix.

## CLI and configuration

Activate the environment with `source .venv/bin/activate`. Use `scenario-studio --help` for command syntax.

| Command | Purpose |
| --- | --- |
| `scenario-studio generate PROMPT` | Generate, validate, simulate, and assess. |
| `scenario-studio search PROMPT` | Inspect scenario and map retrieval. |
| `scenario-studio validate SCENARIO.xosc ROAD.xodr` | Check an existing XML pair. |
| `scenario-studio web` | Start the browser workspace and API. |

Set `STUDIO_MODEL_URL` and `STUDIO_MODEL` to use another provider. Runtime assets default to `.runtime/` and persistent run data to `.studio/`. See the [CLI reference](docs/cli.md) and [configuration reference](docs/configuration.md).

## Documentation

| Guide | Covers |
| --- | --- |
| [Install and run](docs/install.md) | macOS, Ubuntu, bootstrap, Ollama, remote models |
| [Deploy](deploy/README.md) | Docker, k3d, Kubernetes, replay |
| [Web workspace](studio/web/README.md) | API, model messages, run artifacts |
| [Generation agent](studio/agent/README.md) | Typed plans, XML, repair |
| [MCP services](docs/contributing-mcp.md) | Tool responses, recording verification, LLM inputs |
| [Retrieval](studio/retrieval/README.md) | Corpora, sidecars, indexing |
| [Validation](studio/validation/README.md) and [simulation](studio/simulation/README.md) | XML rules, OSI evidence, extension points |

## Contributing and licensing

Run `unittest` for regression coverage and `scripts/acceptance.py` against a running service for end-to-end checks. See [Contributing](CONTRIBUTING.md) for commands, linting, corpus additions, and validator extensions.

This repository's source is licensed under [Mozilla Public License 2.0](LICENSE). Third-party software, scenario collections, simulator binaries, and model weights retain their own licenses and terms.

The project is maintained independently of its upstream projects. Keep the upstream license files and notices with any redistribution. [Third-party notices and data provenance](THIRD_PARTY_NOTICES.md)
