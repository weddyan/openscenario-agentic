# Configuration

Environment variables are read when the process starts. Defaults shown here match the current implementation.

| Setting                | Default                                                                                           | Description                                                                                              |
|------------------------|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| `STUDIO_MODEL_URL`     | `http://127.0.0.1:11434/v1`                                                                       | Base URL for the OpenAI-compatible chat-completions API.                                                 |
| `STUDIO_MODEL`         | `qwen2.5-coder:3b`                                                                                | Model name sent to the configured endpoint.                                                              |
| `STUDIO_API_KEY`       | Unset                                                                                             | Optional bearer token for model providers that require one. Store it as a secret, not in source control. |
| `STUDIO_VALIDATOR_MCP_URL` | Unset | Validator Streamable HTTP endpoint. Configure both MCP URLs to use HTTP. |
| `STUDIO_SIMULATOR_MCP_URL` | Unset | Simulator Streamable HTTP endpoint. Leave both MCP URLs unset to use stdio. |
| `STUDIO_RECORDING_DIR` | Unset | Existing shared directory for HTTP recording exchange. Mount the same volume in Studio and the simulator. The Kubernetes manifest uses `/recordings`. |
| `STUDIO_MCP_ALLOWED_HOSTS` | Unset | Space-separated extra Host header values, including the port, accepted by an HTTP MCP server. Loopback hosts on the listening port are included automatically. |
| `STUDIO_JSON_MODE`     | Unset                                                                                             | Set to `object` for providers that support JSON-object output but not JSON Schema output.                |
| `STUDIO_MODEL_TIMEOUT` | `60` seconds                                                                                      | Model request timeout; accepts a numeric number of seconds.                                              |
| `STUDIO_SIM_TIMEOUT`   | `45` seconds                                                                                      | Simulator wall-clock timeout per attempt, in seconds.                                                    |
| `STUDIO_ATTEMPTS`      | `3`                                                                                               | Repair/generation attempt budget; the effective range is 1–20.                                           |
| `STUDIO_RUNTIME`       | `.runtime`                                                                                        | Runtime assets, including schemas and the simulator source checkout.                                     |
| `STUDIO_DATA`          | `.studio`                                                                                         | Persistent index and run-data directory.                                                                 |
| `ESMINI_BIN`           | `.runtime/mac/esmini-demo/bin/esmini` on macOS, `.runtime/linux/esmini-demo/bin/esmini` otherwise | Override the simulator executable path.                                                                  |
| `STUDIO_RETRIEVER`     | `sqlite`                                                                                          | Retrieval backend name; third-party backends use the `scenario_studio.retrievers` entry point group.     |
| `STUDIO_SIMULATOR`     | `esmini`                                                                                          | Simulator adapter name; third-party adapters use `scenario_studio.simulators`.                           |
| `STUDIO_NATIVE_REPLAY` | Unset                                                                                             | Set to `1` only for loopback desktop use to launch native replay.                                        |
| `STUDIO_SLOWDOWN_MIN`  | `1` km/h                                                                                          | Minimum accepted speed reduction for the built-in slight-slowdown check.                                 |
| `STUDIO_SLOWDOWN_MAX`  | `15` km/h                                                                                         | Maximum accepted speed reduction for that check.                                                         |
| `PYTHON`               | `python3`                                                                                         | Interpreter selected by bootstrap. Requires Python 3.11 or newer.                                        |
| `PORT`                 | `8000` native / `8080` k3d                                                                        | Port used by `scripts/local.sh`; on k3d this is the host-side forwarded port.                            |

The `scenario-studio web` command also accepts `--host` and `--port`; its defaults are `127.0.0.1` and `8000`. The [Kubernetes manifest](../deploy/kubernetes.yaml) sets both MCP URLs to the internal Services. Keep `STUDIO_SIM_TIMEOUT` consistent on the Studio and simulator Deployments if overriding it. In Kubernetes, model settings are supplied through the `scenario-model` ConfigMap and `STUDIO_API_KEY` through the optional `scenario-model-key` Secret.

## Storage and process scope

Run commands from the repository root for consistent default paths. Set `STUDIO_DATA` to an absolute directory when the indexing process and worker have different working directories. The built-in retriever stores `index.sqlite` there and each run gets a subdirectory under `runs/`. See [upgrading](upgrading.md) before sharing an existing data directory with a newer build.

The bootstrap scripts download into `.runtime/` in the checkout. `STUDIO_RUNTIME` changes the paths the application reads. If you override it, make the required assets available at that location. The native launcher checks for the default `.studio/index.sqlite` when deciding whether to bootstrap.

## Model endpoint

Leave `STUDIO_MODEL_URL` unset for the native launcher to manage Ollama. Setting it explicitly, even to the default URL, skips automatic startup and model downloads. For a manually managed endpoint, use its OpenAI-compatible API base URL, typically ending in `/v1`. The application adds `/chat/completions` to the base URL. Set `STUDIO_API_KEY` only when the selected provider requires a bearer token.

A remote provider must support OpenAI-compatible chat completions and structured JSON output. For endpoints running outside the pod, follow the [deployment networking steps](../deploy/README.md#ports-restarts-and-remote-models).

## Timeouts and failures

A model transport failure ends the current run. If simulation already produced a recording, the run retains it for review. Tune the model timeout for your endpoint and the simulator timeout for the size of your scenarios.
