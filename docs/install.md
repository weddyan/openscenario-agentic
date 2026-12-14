# Install and run locally

## Supported ways to run it

| Use                      | Prerequisites                                                                                                                      |
|--------------------------|------------------------------------------------------------------------------------------------------------------------------------|
| Native local development | Python 3.11 or newer, Git, `curl`, `unzip`, `shasum`, and a supported esmini runtime.                                              |
| Default local model      | Ollama and enough disk/RAM for the selected model. The local launcher downloads `qwen2.5-coder:3b` if it is not already available. |
| Remote model             | An OpenAI-compatible chat-completions endpoint and, if required, its API key.                                                      |
| Local Kubernetes         | Docker, `k3d`, `kubectl`, plus either Ollama or a model endpoint reachable from the cluster.                                       |
| Managed Kubernetes       | A Kubernetes cluster, a container registry, a writable `ReadWriteOnce` storage class, and a model endpoint reachable from the pod. |

The commands below cover the native prerequisites and Ollama. For other supported versions and distributions, see the upstream [Python](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads), [`curl`](https://curl.se/download.html), [`unzip`](https://infozip.sourceforge.net/UnZip.html), and [Ollama](https://ollama.com/download) instructions. Docker, k3d, and kubectl are optional and are only needed for a local Kubernetes deployment.

### macOS

These commands use Homebrew. If Homebrew is not installed, install it using its [official instructions](https://brew.sh/). If the installer prints instructions for adding Homebrew to `PATH`, complete them or open a new terminal before running `brew install`:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install python@3.12 git curl unzip ollama
```

For a local k3d cluster, install Docker Desktop and the Kubernetes tools, then start Docker Desktop:

```bash
brew install --cask docker
brew install k3d kubectl
open -a Docker
```

Wait for Docker Desktop to finish starting before creating the cluster. macOS includes `shasum`.

### Ubuntu 24.04

Install the native prerequisites and simulator libraries:

```bash
sudo apt-get update
sudo apt-get install -y \
  python3.12 python3.12-venv git curl unzip perl \
  libgl1 libxrandr2 libxinerama1 libfontconfig1 libstdc++6
```

Install Ollama using its official Linux installer:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

For a local k3d cluster, install Docker Engine, k3d, and kubectl:

```bash
sudo apt-get install -y docker.io snapd
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
curl -fsSL https://raw.githubusercontent.com/k3d-io/k3d/main/install.sh | bash
sudo snap install kubectl --classic
```

Sign out and back in after adding your user to the `docker` group; membership grants root-equivalent privileges. For other Linux distributions, use their package manager to install Python 3.11 or newer, Git, curl, unzip, Perl, and the simulator libraries. Follow the upstream [Docker](https://docs.docker.com/get-docker/), [`k3d`](https://k3d.io/stable/#installation), and [`kubectl`](https://kubernetes.io/docs/tasks/tools/) instructions if those packages are not available in your repositories.

A remote model provider must expose an OpenAI-compatible chat-completions API and support structured JSON output.

Native esmini is supported on macOS Apple Silicon and Linux x86-64. The Ubuntu command above installs the required native simulator libraries. The Linux container image can run the x86-64 esmini runtime on non-amd64 hosts using QEMU; use the container/k3d route rather than the native Linux runtime on an unsupported architecture.

## Install Python dependencies and runtime assets

Use Python 3.11 or newer. On macOS with Homebrew or Ubuntu 24.04, run the matching command from the repository root to ensure the supported interpreter is used:

```bash
PYTHON="$(brew --prefix python@3.12)/bin/python3.12" bash scripts/bootstrap.sh
```

On Ubuntu, use:

```bash
PYTHON=python3.12 bash scripts/bootstrap.sh
```

On another platform, set `PYTHON` to the path of any installed Python 3.11 or newer. If `.venv` already exists and was created with a different Python minor version, remove it before rerunning bootstrap.

The bootstrap script requires network access to GitHub and the Python package index. It downloads the pinned ALKS and NCAP scenario collections, the esmini source/schema checkout and the platform demo archive; verifies the demo archive's SHA-256 checksum; creates `.venv`; installs the project and its Python dependencies; and indexes the stock scenario and road collections. Generated/downloaded runtime assets live under `.runtime/`; the persistent SQLite index and run artifacts default to `.studio/`. These are generated local data, not source files to edit by hand.

The direct Python runtime dependencies are declared in [`pyproject.toml`](../pyproject.toml): PyYAML, FastAPI, Uvicorn, websockets, lxml, protobuf, MCP, and HTTPX. The bootstrap command installs them; no separate database or embedding server is needed. It does not install system packages, Docker, Kubernetes tools, Ollama, or a model API account.

To activate the environment and check the available commands:

```bash
source .venv/bin/activate
scenario-studio --help
```

If you are using a remote model instead of Ollama, set `STUDIO_MODEL_URL` and `STUDIO_MODEL` before starting a command or service. See [Configuration](configuration.md).

## Run a local Ollama model

The default model is `qwen2.5-coder:3b`. The project launcher can start Ollama and download that model automatically when `STUDIO_MODEL_URL` is unset. To choose another installed Ollama model, set `STUDIO_MODEL` before starting the launcher.

Ollama may already be running after installation. If it is not, start the server in a separate terminal and leave it running:

```bash
ollama serve
```

Download and test the default model.

```bash
ollama pull qwen2.5-coder:3b
ollama run qwen2.5-coder:3b
```

Exit the interactive model prompt with Ctrl+D. Check that the local Ollama API is responding:

```bash
curl -fsS http://127.0.0.1:11434/api/tags
```

To run the local web workspace, leave `STUDIO_MODEL_URL` unset so the launcher can manage Ollama, then run:

```bash
unset STUDIO_MODEL_URL
export STUDIO_MODEL=qwen2.5-coder:3b
bash scripts/local.sh native
```

For a manually managed Ollama server or another OpenAI-compatible endpoint, set the API base URL and model before running a CLI command or starting the web app:

```bash
export STUDIO_MODEL_URL=http://127.0.0.1:11434/v1
export STUDIO_MODEL=qwen2.5-coder:3b
scenario-studio generate "A car follows a lead vehicle"
```

`STUDIO_MODEL_URL` is the API base URL: the application appends `/chat/completions`, so do not include that path in the value. The local Ollama endpoint does not require `STUDIO_API_KEY`; leave it unset. When `STUDIO_MODEL_URL` is set, `scripts/local.sh` assumes that endpoint and model are already running and available.

The native app uses `http://127.0.0.1:11434/v1`. A k3d pod cannot use its own `127.0.0.1` to reach Ollama on the host; `deploy/k3d.sh` defaults to `http://host.docker.internal:11434/v1` for Docker Desktop. On Linux or another setup where that hostname does not resolve, set `STUDIO_MODEL_URL` to a host address reachable from the pod before starting `bash scripts/local.sh k3d`.

To start the local browser workspace:

```bash
bash scripts/local.sh native
```

The script starts the configured local Ollama model when no `STUDIO_MODEL_URL` is set, bootstraps missing assets/index data, and serves the app at `http://127.0.0.1:8000` by default. It enables native replay, so keep this mode bound to loopback and do not expose it as a shared service. To set a different local port, use `PORT=8081 bash scripts/local.sh native`.

See the [deployment guide](../deploy/README.md) for k3d and managed Kubernetes.
