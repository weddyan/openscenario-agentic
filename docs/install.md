# Install and run locally

Choose [fixture-only setup](#install-the-fixed-example) to run the shipped XML or [full setup](#install-python-dependencies-and-runtime-assets) for generation and stock retrieval. Both paths use the same virtual environment. If you already have an index from v0.1.0, read the [upgrade guide](upgrading.md) first.

## Native prerequisites

Use Python 3.11 or newer, Git, curl, unzip, shasum, and a platform supported by the bundled esmini download. Install Ollama if you plan to use a local model. For Docker and Kubernetes, follow the deployment guide for [macOS](../deploy/README.md#local-k3d-on-macos), [Linux](../deploy/README.md#local-k3d-on-linux), or a [managed cluster](../deploy/README.md#deploy-to-a-managed-kubernetes-cluster).

### macOS

These commands use Homebrew. If needed, follow the [Homebrew installation instructions](https://brew.sh/) first and add Homebrew to your shell path.

```bash
brew install python@3.12 git curl unzip
```

macOS includes `shasum`. To use a local model, install it with `brew install ollama`.

### Ubuntu 24.04

Install the native prerequisites and simulator libraries:

```bash
sudo apt-get update
sudo apt-get install -y \
  python3.12 python3.12-venv git curl unzip perl \
  libgl1 libxrandr2 libxinerama1 libfontconfig1 libstdc++6
```

For local model generation, install Ollama using its official Linux installer:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

On other Linux distributions, use the system package manager to install the native prerequisites and simulator libraries. Native esmini supports macOS Apple Silicon and Linux x86-64. For Linux ARM64, see the [container deployment instructions](../deploy/README.md#local-k3d-on-linux).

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

### Install the fixed example

Use the matching command from the repository root. This installs esmini and
its schemas, with no corpus download, model, or API key. Initial setup requires
network access.

On macOS:

```bash
PYTHON="$(brew --prefix python@3.12)/bin/python3.12" bash scripts/bootstrap.sh --fixture-only
```

On Ubuntu 24.04:

```bash
PYTHON=python3.12 bash scripts/bootstrap.sh --fixture-only
```

Continue with the [fixed cut-in verification](../README.md#1-verify-a-fixed-cut-in-without-a-model).
The full bootstrap prepares the retrieval index for model generation.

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

## Start the native web workspace

Leave `STUDIO_MODEL_URL` unset to let the launcher manage Ollama.

```bash
unset STUDIO_MODEL_URL
bash scripts/local.sh native
```

Open [the local workspace](http://127.0.0.1:8000). The launcher runs bootstrap when the CLI or default index file is missing and enables native replay for loopback use. If you started with fixture-only setup, run the full bootstrap with the same Python interpreter first. To change the port, run `PORT=8081 bash scripts/local.sh native`.

To shut down from another terminal, run this from the repository root:

```bash
bash scripts/local.sh native stop
```

Ctrl-C also shuts down the native services. Both methods stop the web server,
its native esmini replay windows, and Ollama if the launcher started it.
An existing Ollama server or configured model endpoint stays running.

For a manually managed Ollama server or a remote provider, [configure the model endpoint](configuration.md#model-endpoint) before launching. The local script expects a configured endpoint and model to be available.
