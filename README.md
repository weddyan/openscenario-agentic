# Scenario Studio

Scenario Studio turns a natural-language driving brief into an [OpenSCENARIO](https://www.asam.net/standards/detail/openscenario/) scenario and an [OpenDRIVE](https://www.asam.net/standards/detail/opendrive/) road. It validates the XML, runs the pair in esmini, measures the resulting OSI recording, and uses those measurements to decide whether to accept the result or try a repair. The web workspace and command-line interface use the same generation pipeline.

## 1. What this project does

The project is a local-first scenario authoring and evidence-checking tool for developers. A run produces the scenario and road XML, simulator artifacts, and structured evidence such as observed actors, speeds, distances, lanes, and maneuver timing. The browser workspace presents those results, while the CLI supports indexing, generation, validation, simulation, and analysis.

The default generation path retrieves relevant scenario and road examples, then asks a configured language model to produce the pair. Supported highway requests can use a typed generator with measurable actor plans. Other requests can use full XML generation. The supported standalone profile is OpenSCENARIO XML 1.2 or 1.3 and OpenDRIVE 1.7.

This is not a certification tool. Passing this project's profile and simulation checks does not prove that a scenario meets a complete ASAM standard, a regulatory protocol, or a real vehicle's safety requirements. Review the generated XML and recording before using them in other systems.

## 2. System overview and workflow

The web app and CLI call the same Python agent. The agent retrieves examples from a local SQLite index and sends the brief and selected context to an OpenAI-compatible model endpoint. Retrieval is hybrid: it combines SQLite FTS5/BM25 ranking with deterministic, hashed term vectors and protocol synonyms. It does not require a separate vector-database service or a learned embedding model.

The agent can compose a supported highway scene from typed actor, lane, speed, and timing data, or ask the model to author both XML documents. Two MCP services provide validation and simulation tools. Validation checks XML syntax, the bundled XSD schemas, and additional standalone-profile rules before execution. The simulator runs the pair in esmini and emits OSI GroundTruth. The analyzer compares observed behavior with the plan and explicit requirements. Failed checks and diagnostics can be used for another attempt; successful recordings remain available even if a later assessment is weak.

The normal workflow is:

1. **Describe** the requested road and traffic behavior in plain language.
2. **Retrieve** relevant scenario examples and a compatible road from the local index.
3. **Generate** OpenSCENARIO and OpenDRIVE XML using the typed or full-XML route.
4. **Validate** the pair against XML schemas and the project's standalone profile.
5. **Simulate and measure** the valid pair with esmini and OSI GroundTruth.
6. **Check and repair** measurable requirements, retrying within the configured attempt budget.
7. **Inspect** the XML, evidence, and recording in the CLI or browser.

The diagram below shows the same sequence and the repair loop.

![Scenario Studio workflow: retrieval, generation, validation, simulation, evidence checks, and repair.](docs/rag-openscenario-workflow.svg)

## 3. Prerequisites and installation

### Supported ways to run it

| Use                      | Prerequisites                                                                                                                      |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| Native local development | Python 3.11 or newer, Git, `curl`, `unzip`, `shasum`, and a supported esmini runtime.                                              |
| Default local model      | Ollama and enough disk/RAM for the selected model. The local launcher downloads `qwen2.5-coder:3b` if it is not already available. |
| Remote model             | An OpenAI-compatible chat-completions endpoint and, if required, its API key.                                                      |
| Local Kubernetes         | Docker, `k3d`, `kubectl`, plus either Ollama or a model endpoint reachable from the cluster.                                       |
| Managed Kubernetes       | A Kubernetes cluster, a container registry, a writable `ReadWriteOnce` storage class, and a model endpoint reachable from the pod. |

Install the host tools from their upstream instructions: [Python](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads), [`curl`](https://curl.se/download.html), [`unzip`](https://infozip.sourceforge.net/UnZip.html), and [Ollama](https://ollama.com/download) when using the default local model. For k3d, install [Docker](https://docs.docker.com/get-docker/), [`k3d`](https://k3d.io/stable/#installation), and [`kubectl`](https://kubernetes.io/docs/tasks/tools/). On Linux, `shasum` is supplied by Perl on most distributions. A remote model provider must expose an OpenAI-compatible chat-completions API and support structured JSON output.

Native esmini is supported on macOS Apple Silicon and Linux x86-64. On Ubuntu, install these system libraries before using the native simulator:

```bash
sudo apt-get update
sudo apt-get install -y \
  libgl1 libxrandr2 libxinerama1 libfontconfig1 libstdc++6 perl
```

The Linux container image can run the x86-64 esmini runtime on non-amd64 hosts using QEMU. Use the container/k3d route rather than the native Linux runtime on an unsupported architecture.

### Install Python dependencies and runtime assets

From the repository root, run:

```bash
bash scripts/bootstrap.sh
```

The bootstrap script requires network access to GitHub and the Python package index. It downloads the pinned ALKS and NCAP scenario collections, the esmini source/schema checkout and the platform demo archive; verifies the demo archive's SHA-256 checksum; creates `.venv`; installs the project and its Python dependencies; and indexes the stock scenario and road collections. Generated/downloaded runtime assets live under `.runtime/`; the persistent SQLite index and run artifacts default to `.studio/`. These are generated local data, not source files to edit by hand.

The direct Python runtime dependencies are declared in [`pyproject.toml`](pyproject.toml): PyYAML, FastAPI, Uvicorn, websockets, lxml, protobuf, MCP, and HTTPX. The bootstrap command installs them; no separate database or embedding server is needed. It does not install system packages, Docker, Kubernetes tools, Ollama, or a model API account.

To activate the environment and check the available commands:

```bash
source .venv/bin/activate
scenario-studio --help
```

If you are using a remote model instead of Ollama, set `STUDIO_MODEL_URL` and `STUDIO_MODEL` before starting a command or service. See [Configuration](#5-configuration).

## 4. Run locally and deploy

### Use the CLI locally

After bootstrap, the installed `scenario-studio` command exposes these operations:

| Command                                                            | Purpose                                                  |
| ------------------------------------------------------------------ | -------------------------------------------------------- |
| `scenario-studio index DIRECTORY --source NAME`                    | Index or replace one named XML corpus.                   |
| `scenario-studio document DOC_ID`                                  | Inspect an indexed JSON document.                        |
| `scenario-studio search PROMPT`                                    | See which scenarios and road are retrieved.              |
| `scenario-studio validate SCENARIO.xosc ROAD.xodr`                 | Validate a local XML pair.                               |
| `scenario-studio simulate SCENARIO.xosc ROAD.xodr --prompt PROMPT` | Run and analyze a supplied pair.                         |
| `scenario-studio analyze TRACE.osi ROAD.xodr`                      | Analyze an existing OSI recording.                       |
| `scenario-studio generate PROMPT`                                  | Generate, validate, simulate, and assess a new scenario. |
| `scenario-studio web --host HOST --port PORT`                      | Start the browser workspace and API.                     |
| `scenario-studio mcp validator` or `simulator`                     | Start one MCP service over stdio.                        |
| `scenario-studio launch URI`                                       | Open an artifact using the registered desktop launcher.  |

For example:

```bash
scenario-studio search "lead vehicle emergency braking"
scenario-studio generate "A car cuts in from the right and slows slightly"
scenario-studio validate scenario.xosc road.xodr
scenario-studio simulate scenario.xosc road.xodr \
  --prompt "A car follows a lead vehicle"
scenario-studio analyze trace.osi road.xodr
```

The generation options include `--version` (`1.2` or `1.3`), `--weather` (`auto`, `day`, `rain`, `fog`, or `night`), and `--mode` (`auto` or `xml`). `auto` selects the typed route when the brief is representable; `xml` asks the model to author the pair directly.

To start the local browser workspace:

```bash
bash scripts/local.sh native
```

The script starts the configured local Ollama model when no `STUDIO_MODEL_URL` is set, bootstraps missing assets/index data, and serves the app at `http://127.0.0.1:8000` by default. It enables native replay, so keep this mode bound to loopback and do not expose it as a shared service. To set a different local port, use `PORT=8081 bash scripts/local.sh native`.

Run unit tests with:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Run bootstrap first so the local schemas, simulator assets, and indexed collections required by integration tests are available.

The end-to-end acceptance script requires a running web service, a working model endpoint, and the simulator assets:

```bash
.venv/bin/python scripts/acceptance.py \
  --origin http://127.0.0.1:8000 \
  --case cut-in
```

Other named cases include `bus-deceleration`, `convoy`, `open-road`, and `lead-braking`. See `scripts/acceptance.py --help` for all options.

### Run the complete web app in a local k3d cluster

Install Docker, `k3d`, and `kubectl`, then run:

```bash
bash scripts/local.sh k3d
```

This builds the `web` image, creates or reuses the `scenario-studio` k3d cluster, imports the image, applies the Kubernetes manifest, waits for the deployment, and forwards the service to `http://127.0.0.1:8080`. `PORT` changes the host-side forwarded port. With no custom model URL, the script starts or uses local Ollama and configures the cluster to reach it at `http://host.docker.internal:11434/v1` (the default assumes Docker Desktop). For another endpoint, export `STUDIO_MODEL_URL` and `STUDIO_MODEL` before running the script, and ensure the cluster can reach that endpoint.

For k3d prerequisites, image targets, and recovery commands, see the [deployment guide](deploy/README.md).

### Deploy to a managed Kubernetes cluster

Build and push the `web` image to a registry accessible by your cluster, set the image in `deploy/kubernetes.yaml` to that registry reference, configure the model ConfigMap and optional API-key Secret, and apply the manifest in the target namespace. The manifest creates one application replica, a ClusterIP service, and a 2 GiB `ReadWriteOnce` PVC. It does not create an Ingress, authentication, TLS, or a storage class.

Follow the complete [managed-cluster deployment steps](deploy/README.md#deploy-to-a-managed-kubernetes-cluster). The service has no built-in user authentication; put it behind authenticated HTTPS access control before sharing it.

## 5. Configuration

Environment variables are read when the process starts. Defaults shown here match the current implementation.

| Setting                | Default                          | Description                                                                                              |
| ---------------------- | -------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `STUDIO_MODEL_URL`     | `http://127.0.0.1:11434/v1`      | Base URL for the OpenAI-compatible chat-completions API.                                                 |
| `STUDIO_MODEL`         | `qwen2.5-coder:3b`               | Model name sent to the configured endpoint.                                                              |
| `STUDIO_API_KEY`       | Unset                            | Optional bearer token for model providers that require one. Store it as a secret, not in source control. |
| `STUDIO_JSON_MODE`     | Unset                            | Set to `object` for providers that support JSON-object output but not JSON Schema output.                |
| `STUDIO_MODEL_TIMEOUT` | `60` seconds                     | Model request timeout; accepts a numeric number of seconds.                                              |
| `STUDIO_SIM_TIMEOUT`   | `45` seconds                     | Simulator wall-clock timeout per attempt, in seconds.                                                    |
| `STUDIO_ATTEMPTS`      | `3`                              | Repair/generation attempt budget; the effective range is 1–20.                                           |
| `STUDIO_RUNTIME`       | `.runtime`                       | Runtime assets, including schemas and the simulator source checkout.                                     |
| `STUDIO_DATA`          | `.studio`                        | Persistent index and run-data directory.                                                                 |
| `ESMINI_BIN`           | Platform-specific esmini wrapper | Override the simulator executable path.                                                                  |
| `STUDIO_RETRIEVER`     | `sqlite`                         | Retrieval backend name; third-party backends use the `scenario_studio.retrievers` entry point group.     |
| `STUDIO_SIMULATOR`     | `esmini`                         | Simulator adapter name; third-party adapters use `scenario_studio.simulators`.                           |
| `STUDIO_NATIVE_REPLAY` | Unset                            | Set to `1` only for loopback desktop use to launch native replay.                                        |
| `STUDIO_SLOWDOWN_MIN`  | `1` km/h                         | Minimum accepted speed reduction for the built-in slight-slowdown check.                                 |
| `STUDIO_SLOWDOWN_MAX`  | `15` km/h                        | Maximum accepted speed reduction for that check.                                                         |
| `PORT`                 | `8000` native / `8080` k3d       | Port used by `scripts/local.sh`; on k3d this is the host-side forwarded port.                            |

The `scenario-studio web` command also accepts `--host` and `--port`; its defaults are `127.0.0.1` and `8000`. In Kubernetes, model settings are supplied through the `scenario-model` ConfigMap and `STUDIO_API_KEY` through the optional `scenario-model-key` Secret.

## 6. Contributing

Contributions should include focused tests for behavior changes, update related documentation, and preserve the upstream license/attribution for any new data or code. Python is linted and format-checked with Ruff using Google-style docstrings and an 80-column limit. Shell scripts are checked with ShellCheck and format-checked with shfmt using two-space indentation. The current unit-test command is shown above. For design boundaries and extension points, start with the [agent](studio/agent/README.md), [retrieval](studio/retrieval/README.md), [validator](studio/validation/README.md), and [simulation](studio/simulation/README.md) module guides.

### Contribute scenario and road data to retrieval

The default SQLite index is built from XML corpora. Add OpenSCENARIO `.xosc` and OpenDRIVE `.xodr` files to a source directory and index it with a stable source name:

```bash
scenario-studio index /path/to/my-corpus --source my-lab
scenario-studio search "the maneuver or protocol terms to find"
```

Optional `<file>.xosc.yaml` sidecars add structured example-card metadata; `<file>.xosc.txt` sidecars add free-text terms to retrieval. The same suffix convention applies to `.xodr` files. Re-index the source after adding, changing, or removing files; indexing replaces that source's rows. Keep upstream license and attribution files with contributed corpora. For schema fields, plugin interfaces, and the distinction between term vectors and learned embeddings, see the [retrieval contribution guide](studio/retrieval/README.md).

### Contribute validation rules

The standalone validator checks XML schemas and project-specific safety and cross-file constraints. Add project rules as a callable under the `scenario_studio.xml_checks` Python entry point group. The callable receives the parsed scenario and road as lxml roots; raise `ValueError` with a diagnostic that helps a generator or developer correct the XML. Add a regression test for each new rule.

For measured behavioral requirements, contribute an analyzer or an acceptance check instead of an XML-only rule. The [validator guide](studio/validation/README.md) and [simulation guide](studio/simulation/README.md) explain the distinction.

## 7. Open-source software and licensing

This repository's source is licensed under [Mozilla Public License 2.0](LICENSE). Third-party software, scenario collections, simulator binaries, and model weights are not relicensed by that statement; their own notices and terms continue to apply.

The [third-party notices and data provenance](THIRD_PARTY_NOTICES.md) document records the pinned asset sources, direct Python dependencies, container components, and attribution/redistribution guidance. Keep that document and the upstream license files with any redistribution. Scenario Studio is not affiliated with or endorsed by the listed upstream projects.
