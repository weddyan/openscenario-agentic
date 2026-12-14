# Scenario Studio

Scenario Studio turns a natural-language driving brief into OpenSCENARIO and OpenDRIVE XML. The CLI and web workspace share a pipeline that simulates the pair in esmini and returns OSI evidence and a replay.

> [!NOTE]
> The standalone profile accepts OpenSCENARIO XML 1.2 or 1.3 and OpenDRIVE 1.7. Results support scenario authoring and review. Certification, regulatory conformance, and real-vehicle safety require independent assessment.

## Demo

The demo starts with a plain-English brief for a six-lane highway with Ego, a bus, and a truck. The web workspace shows validation progress and lets you inspect the generated XML before opening the scene in esmini.

![Scenario Studio validates and previews a highway scenario with a bus and a truck](docs/demo-run.gif)

## Architecture and workflow

This diagram shows the native workflow. Kubernetes uses the same generation loop with [two independent MCP Pods](deploy/README.md).

![Closed-loop scenario generation and evidence review](docs/rag-openscenario-workflow.svg)

1. **Retrieve** relevant scenario and road examples with SQLite FTS5/BM25, deterministic hashed term vectors, and protocol synonyms.
2. **Generate** from a typed plan for supported scenes, or request full XML from an OpenAI-compatible model.
3. **Validate** XML syntax, XSDs, and standalone-profile rules through the validator MCP service.
4. **Simulate and measure** with the simulator MCP service, esmini, and OSI GroundTruth.
5. **Assess and repair** using validation diagnostics and measured behavior. The attempt budget bounds repairs, and successful recordings remain available for review.

## Quickstart

Install Python 3.11+, Git, curl, unzip, shasum, and Ollama. Run from the repository root on macOS Apple Silicon or Linux x86-64. See the [installation guide](docs/install.md) for platform libraries and interpreter setup.

```bash
bash scripts/bootstrap.sh
bash scripts/local.sh native
```

Open [the local workspace](http://127.0.0.1:8000), submit a brief, and inspect the XML, evidence, replay, and recorded model messages. The launcher can start Ollama and pull `qwen2.5-coder:3b`. Native replay is for loopback use.

For a three-Pod local Kubernetes deployment, run `bash scripts/local.sh k3d` after installing the [k3d prerequisites](deploy/README.md).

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

Run `unittest` for regression coverage and `scripts/acceptance.py` against a running service for end-to-end checks. See [Contributing](docs/contributing.md) for commands, linting, corpus additions, and validator extensions.

This repository's source is licensed under [Mozilla Public License 2.0](LICENSE). Third-party software, scenario collections, simulator binaries, and model weights retain their own licenses and terms.

The project is maintained independently of its upstream projects. Keep the upstream license files and notices with any redistribution. [Third-party notices and data provenance](THIRD_PARTY_NOTICES.md)
