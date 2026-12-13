# Scenario Studio

Describe a driving test in English and generate a matching OpenSCENARIO XML file and OpenDRIVE road. Scenario Studio runs the pair in esmini, measures what happened in the OSI recording, and releases the files when the observed behavior passes validation. The browser workspace and Python CLI use the same pipeline.

## How a run works

![Flow from an English request through retrieval, generation, schema validation, simulation and evidence checks to downloads or repair.](docs/workflow.svg)

The retriever ranks scenario and road examples from ALKS, Euro NCAP and local collections. The model receives the request and retrieved excerpts together. For supported highway maneuvers it fills a typed XML generator. For other scenes it can generate the two XML documents directly. Two local MCP services validate the documents and record the simulation. Each failed attempt sends diagnostics back to the generator. Each accepted run retains the exact recording used to evaluate it.

## Quick start on macOS or Ubuntu

Install Python 3.11+, Git, curl, unzip and Ollama. On Ubuntu x86-64, native esmini requires libgl1, libxrandr2, libxinerama1 and libfontconfig1. The macOS demo package supports Apple Silicon. Start Ollama and run these commands from the repository root.

```bash
ollama pull qwen2.5-coder:3b
bash scripts/bootstrap.sh
source .venv/bin/activate
STUDIO_NATIVE_REPLAY=1 scenario-studio web
```

Open [the workspace](http://127.0.0.1:8000), describe the scene and select **Run scenario**. For example, try “Two cars are ahead of Ego on a highway in different lanes, both traveling at least 80 km/h. The left car performs emergency braking.” The result includes measured speeds and distances, file versions, retrieval sources, and a button to open the recording on your desktop.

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

The target profile is **OpenSCENARIO XML 1.2 and OpenDRIVE 1.7**. The validator uses the ASAM XSDs shipped in the pinned esmini source. Every accepted pair has also passed a simulator run. See [esmini feature coverage](https://github.com/esmini/esmini/blob/v3.12.2/README.md), [OpenSCENARIO documentation](https://publications.pages.asam.net/standards/ASAM_OpenSCENARIO/ASAM_OpenSCENARIO_XML/v1.4.0/index.html) and [OpenDRIVE documentation](https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.9.0/specification/index.html).

The built-in checks target short straight-road scenarios including cut-ins, following, free driving and emergency braking by one of two lead cars. For a two-lead braking request, the analyzer checks the initial longitudinal positions, distinct lane assignments, requested minimum cruising speed and which lead actually decelerated. Left and right are relative to the direction of travel. A speed minimum applies **before** braking. Unspecified speeds, distances and brake timing are generation choices and are visible in the run.

All applicable hard checks must pass. The model score must be **strictly greater** than the selected threshold, which defaults to 80. The default simulator wall-clock timeout is 45 seconds. The model HTTP timeout is 180 seconds and the default repair budget is three attempts. Inspect the measured evidence when reviewing a model judgment. Complex junctions, simultaneous maneuvers and protocol-specific certification require additional checks.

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

For a containerized or remote server, install the launcher once on the visitor's desktop. Bind it to the trusted origin serving the accepted artifacts.

```bash
.venv/bin/python scripts/install-launcher.py --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/mac/esmini-demo/bin/esmini"
```

On Linux use the corresponding path in `.runtime/linux`. For a hosted service use its HTTPS origin. The browser can request permission to open the registered launcher. The launcher downloads the accepted DAT and road from its configured origin and opens the simulator's native replay window. Registry, secrets, storage and ingress configuration are covered in the [deployment guide](deploy/README.md).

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

Bootstrap first so integration tests can run real esmini scenarios. The acceptance script exercises the cut-in example with a live model, verifies the observed conditions, and downloads all four artifacts. Include regression cases for new analyzers, keep CLI and MCP behavior consistent, format and check Python with Ruff, and follow Conventional Commits (for example, `feat(simulation): add headway analyzer`).

The project uses MPL-2.0. Third-party assets retain their own licenses and notices. Sources include [ALKS](https://github.com/openMSL/sl-3-1-osc-alks-scenarios), [Euro NCAP](https://github.com/vectorgrp/OSC-NCAP-scenarios), [esmini 3.12.2](https://github.com/esmini/esmini/releases/tag/v3.12.2), [OSI protobuf](https://github.com/OpenSimulationInterface/open-simulation-interface) and [OSI Python](https://github.com/OpenSimulationInterface/osi-python).
