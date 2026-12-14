# Scenario Studio

Describe a driving test in English and generate a matching OpenSCENARIO XML file and OpenDRIVE road. Scenario Studio runs the pair in esmini, measures what happened in the OSI recording, and returns the best runnable recording or a draft for inspection. The browser workspace and Python CLI use the same pipeline.

## How a run works

![Flow from an English request through retrieval, generation, schema validation, simulation and evidence checks to downloads or repair.](docs/workflow.svg)

The retriever searches separate scenario and map collections. English protocol descriptions connect everyday language to ALKS and NCAP terminology. The index includes parameter variations and linked road geometry. It ranks scenario and road examples from ALKS, Euro NCAP and local collections. The model receives the request and retrieved example cards together. For supported highway maneuvers it fills a typed XML generator. For other scenes it can generate the two XML documents directly. Two local MCP services validate the documents and record the simulation. Each failed attempt sends diagnostics back to the generator. Each accepted run retains the exact recording used to evaluate it.

## Quick start on macOS or Ubuntu

Install Python 3.11+, Git, curl, unzip and Ollama. On Ubuntu x86-64, native esmini requires libgl1, libxrandr2, libxinerama1 and libfontconfig1. The macOS demo package supports Apple Silicon. Start Ollama and run these commands from the repository root.

```bash
ollama pull qwen2.5-coder:3b
bash scripts/bootstrap.sh
source .venv/bin/activate
STUDIO_NATIVE_REPLAY=1 scenario-studio web
```

Open [the workspace](http://127.0.0.1:8000), describe the scene and select **Generate scenario**. For example, try “Two cars are ahead of Ego on a highway in different lanes, both traveling at least 80 km/h. The left car performs emergency braking.” The result includes measured speeds and distances, file versions, both XML previews, and a button to open the recording on your desktop.

```bash
scenario-studio generate "$(cat examples/cut-in.txt)"
scenario-studio generate "$(cat examples/emergency-braking.txt)"
scenario-studio search 'lead vehicle emergency braking'
scenario-studio index /path/to/scenarios --source my-lab
scenario-studio validate scenario.xosc road.xodr
scenario-studio simulate scenario.xosc road.xodr --prompt 'A car follows a lead vehicle'
scenario-studio analyze trace.osi road.xodr
```

Bootstrap downloads the pinned corpora, schemas, OSI bindings and esmini 3.12.2 demo into `.runtime`. Generated runs and the persistent index live in `.studio`. For subsequent starts, use `bash scripts/local.sh native`.

## What acceptance means

The target profile is **OpenSCENARIO XML 1.2 (default) or 1.3 and OpenDRIVE 1.7**. The validator uses the ASAM XSDs shipped in the pinned esmini source. Every accepted pair has also passed a simulator run. See [esmini feature coverage](https://github.com/esmini/esmini/blob/v3.12.2/README.md), [OpenSCENARIO documentation](https://publications.pages.asam.net/standards/ASAM_OpenSCENARIO/ASAM_OpenSCENARIO_XML/v1.4.0/index.html) and [OpenDRIVE documentation](https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.9.0/specification/index.html).

Auto mode composes up to 16 traffic vehicles with independently scheduled speed and lane changes. Proximity conditions can delay actions until two participants close a longitudinal gap. The typed generator uses a straight bidirectional road. The analyzer compares individual OSI tracks with the plan and checks unambiguous English requests for traffic categories and signed gaps. A plan can itself misinterpret a brief. Confirm critical behaviors in the recording.

For other layouts, actors and event types, the model can author both XML documents. Select **Use full XML generation** or pass `--mode xml` to force this route. Its coverage depends on the model, the standalone validator profile and esmini. A larger model with a long context is useful for complex road geometry. Weather controls write environment settings into the XML. Visual effects depend on the simulator.

The service adjusts its repair target to the specificity of the brief. The browser reports confidence and review guidance. A weak score or unavailable assessment still permits replay of a successful run. If every attempt fails, inspect any draft XML and the failing stage. Treat drafts as unvalidated.

The default simulator wall-clock timeout is 45 seconds. The model HTTP timeout defaults to 60 seconds and can be set with `STUDIO_MODEL_TIMEOUT` and the default repair budget is three attempts. Inspect the measured evidence when reviewing a model judgment. Complex junctions, simultaneous maneuvers and protocol-specific certification require additional checks.

## Local and cloud models

The default endpoint is Ollama's OpenAI-compatible chat completions API. To use a cloud provider, configure the backend before starting the CLI or web worker.

```bash
export STUDIO_MODEL_URL=https://your-model-endpoint.example/v1
export STUDIO_MODEL=your-model-name
read -rs STUDIO_API_KEY && export STUDIO_API_KEY
scenario-studio web
```

Models must support structured JSON output. Set `STUDIO_JSON_MODE=object` for JSON-object-only providers. Pydantic validates returned data in both modes. Use `STUDIO_RUNTIME`, `STUDIO_DATA` and `ESMINI_BIN` to override paths. Configure retry count with `STUDIO_ATTEMPTS` (1–20) and simulator timeout in seconds with `STUDIO_SIM_TIMEOUT`.

## Docker Desktop, k3s and cloud deployment

Start Docker Desktop and install kubectl and k3d. From the repository root run `bash scripts/local.sh k3d`. The script starts the local model if needed, builds the image, imports it into a dedicated k3d cluster and forwards [the web service](http://127.0.0.1:8080). With an existing model endpoint, `bash deploy/k3d.sh` runs the deployment alone.

The containerized web workspace includes an interactive esmini replay. Select **Play 3D replay** in the Simulation tab. To also open recordings in a separate desktop window, install the launcher and bind it to the origin serving the recorded artifacts.

```bash
.venv/bin/python scripts/install-launcher.py --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/mac/esmini-demo/bin/esmini"
```

On Linux use the corresponding path in `.runtime/linux`. For a hosted service use its HTTPS origin. The browser can request permission to open the registered launcher. The launcher downloads the selected DAT and road from its configured origin and opens the simulator's native replay window. Registry, secrets, storage and ingress configuration are covered in the [deployment guide](deploy/README.md).

## Modules

- [Generation agent](studio/agent/README.md) handles model calls, repair and acceptance.
- [Retrieval](studio/retrieval/README.md) builds the SQLite vector and FTS5 indexes.
- [XML validation](studio/validation/README.md) checks syntax, schemas and cross-file references.
- [Simulation and analysis](studio/simulation/README.md) defines simulator and streaming OSI analyzer interfaces.
- [Web workspace](studio/web/README.md) serves progress, downloads and replay requests.

## Tests and contributions

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8080
```

Bootstrap first so integration tests can run real esmini scenarios. The acceptance script exercises the cut-in example with a live model, verifies the observed conditions, and downloads all four artifacts. Use `--case bus-deceleration`, `--case convoy`, `--case open-road` or `--case lead-braking` to exercise other briefs. Pass `--run-id ID` to recheck an existing recording. Include regression cases for new analyzers, keep CLI and MCP behavior consistent, format and check Python with Ruff, and follow Conventional Commits (for example, `feat(simulation): add headway analyzer`).

The project uses MPL-2.0. Third-party assets retain their own licenses and notices. Sources include [ALKS](https://github.com/openMSL/sl-3-1-osc-alks-scenarios), [Euro NCAP](https://github.com/vectorgrp/OSC-NCAP-scenarios), [esmini 3.12.2](https://github.com/esmini/esmini/releases/tag/v3.12.2), [OSI protobuf](https://github.com/OpenSimulationInterface/open-simulation-interface) and [OSI Python](https://github.com/OpenSimulationInterface/osi-python).
