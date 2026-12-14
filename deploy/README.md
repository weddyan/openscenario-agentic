# Deployment

The deployment uses a multi-stage [Dockerfile](Dockerfile) and the [Kubernetes manifest](kubernetes.yaml). The `web` image contains the API, SQLite seed index, validator and esmini simulator/replayer. Kubernetes stores the mutable index and run artifacts under `/data`.

## Local k3d on macOS

### 1. Install the tools

Install [Homebrew](https://brew.sh/) if needed. Follow the installer's instructions to add `brew` to your shell before continuing.

```bash
brew install git curl unzip k3d kubectl ollama
brew install --cask docker
open -a Docker
```

Finish Docker Desktop's first-run setup and wait for the engine to start. k3d creates its own Kubernetes cluster.

```bash
docker info
k3d version
kubectl version --client
```

### 2. Clone and deploy

Skip the clone if you already have the repository. Run the deployment command from its root.

```bash
git clone https://github.com/weddyan/openscenario-agentic.git
cd openscenario-agentic
```

```bash
unset STUDIO_MODEL_URL STUDIO_API_KEY
STUDIO_MODEL=qwen2.5-coder:3b PORT=8080 bash scripts/local.sh k3d
```

The launcher starts Ollama if needed, pulls the model, builds the Linux image, and deploys to the `scenario-studio` k3d cluster. The pod reaches host Ollama at `http://host.docker.internal:11434/v1`. Leave this terminal open for port forwarding, then follow [Verify the local deployment](#verify-the-local-deployment).

## Local k3d on Linux

The commands below target Ubuntu 24.04 with Docker Engine.

### 1. Install the tools

```bash
sudo apt-get update
sudo apt-get install -y git curl unzip perl docker.io snapd
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

Sign out and back in to apply Docker group membership. The Docker group grants root-equivalent access.

```bash
curl -fsSL https://raw.githubusercontent.com/k3d-io/k3d/main/install.sh | bash
sudo snap install kubectl --classic
curl -fsSL https://ollama.com/install.sh | sh
docker info
k3d version
kubectl version --client
```

### 2. Clone the repository and create the cluster

Skip the clone if you already have the repository. For a fresh deployment, create the cluster first so you can bind Ollama to its Docker bridge gateway.

```bash
git clone https://github.com/weddyan/openscenario-agentic.git
cd openscenario-agentic
```

```bash
k3d cluster create scenario-studio \
  --no-lb \
  --kubeconfig-update-default=false \
  --kubeconfig-switch-context=false
```

### 3. Start Ollama on the cluster's Docker bridge

Run this in a dedicated terminal and leave it open. Port `11435` allows the usual Ollama service on `11434` to keep running.

```bash
gateway="$(docker network inspect k3d-scenario-studio \
  --format '{{(index .IPAM.Config 0).Gateway}}')"
OLLAMA_HOST="$gateway:11435" ollama serve
```

### 4. Pull the model and deploy

From the repository root in another terminal, pull the model through the same endpoint. The deployment script reuses the cluster created above.

```bash
gateway="$(docker network inspect k3d-scenario-studio \
  --format '{{(index .IPAM.Config 0).Gateway}}')"
OLLAMA_HOST="$gateway:11435" ollama pull qwen2.5-coder:3b
curl -fsS "http://$gateway:11435/api/tags"
```

```bash
unset STUDIO_API_KEY
STUDIO_MODEL_URL="http://$gateway:11435/v1" \
  STUDIO_MODEL=qwen2.5-coder:3b PORT=8080 bash deploy/k3d.sh
```

Leave this terminal open for port forwarding. The container runs the Linux x86-64 esmini runtime through QEMU on ARM64. Native desktop replay requires macOS Apple Silicon or Linux x86-64.

## Verify the local deployment

From the repository root in another terminal, check the pod, persistent storage, HTTP service, and model connectivity from inside the pod.

```bash
kubectl --kubeconfig .runtime/kubeconfig get pods,svc,pvc
curl -fsS -o /dev/null http://127.0.0.1:8080/
kubectl --kubeconfig .runtime/kubeconfig exec deployment/scenario-studio -- \
  python -c '
import os
from urllib.request import urlopen

url = os.environ["STUDIO_MODEL_URL"].rstrip("/") + "/models"
with urlopen(url, timeout=10) as response:
    print(response.read().decode())
'
```

A ready pod and an HTTP response verify startup. For a full smoke test, open [Scenario Studio](http://127.0.0.1:8080), copy the prompt printed by the command below into the editor, and generate a scenario. Check that the run reaches a result and that both XML files can be previewed and downloaded.

```bash
cat examples/cut-in.txt
```

### Ports, restarts, and remote models

The deployment script writes its kubeconfig to `.runtime/kubeconfig`. Ctrl-C stops port forwarding. To reconnect, run:

```bash
kubectl --kubeconfig .runtime/kubeconfig \
  port-forward svc/scenario-studio 8080:8000
```

If port 8080 is occupied, use a free port such as 8081. Set `PORT=8081` on the deployment command, or change the reconnect mapping to `8081:8000`. Use the same port for the browser and desktop launcher.

For an existing OpenAI-compatible endpoint, set `STUDIO_MODEL_URL` to its API base URL and `STUDIO_MODEL` to the model ID, then run `bash deploy/k3d.sh`. The endpoint must be reachable from the pod. For an endpoint that requires a key, create the optional `scenario-model-key` Secret using the [managed deployment example](#deploy-to-a-managed-kubernetes-cluster) and target the local cluster's kubeconfig and deployment namespace.

## Build and run individual image targets

Prepare the pinned assets before building:

```bash
bash scripts/assets.sh Linux
```

The Dockerfile exposes these targets:

| Target      | Contents and entry point                                                                                                                        |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `validator` | Python app, XML schemas, and `scenario-studio mcp validator`.                                                                                   |
| `simulator` | Validator plus esmini and OSI bindings; starts `scenario-studio mcp simulator`. Mount run data at `/data` when the service needs existing runs. |
| `retrieval` | Python app and indexed corpus; starts the `scenario-studio` CLI.                                                                                |
| `web`       | Full web app, seed index, simulator, and replay utilities.                                                                      |

Build and start the validator MCP service, for example:

```bash
docker build -f deploy/Dockerfile --target validator \
  -t scenario-studio-validator:local .
docker run --rm -i scenario-studio-validator:local
```

The image entry point runs the validator over stdio. The `simulator` target also uses stdio for MCP and reads run files from `/data`; mount a directory containing `runs/<run-id>/<attempt>/` when running it independently. The `web` target is the usual choice for a complete application.

## Deploy to a managed Kubernetes cluster

The manifest creates a single-replica `Deployment`, a `ClusterIP` service, and a 2 GiB `ReadWriteOnce` PVC. It assumes that the cluster has a default storage class. If it does not, edit the PVC in `kubernetes.yaml` to select an available class and suitable capacity.

1. Build the image after preparing Linux assets.
2. Push it to a registry the cluster can access.
3. Edit the image in `kubernetes.yaml` to use the pushed tag or digest.
4. Create the model ConfigMap and, if required, the model API-key Secret in the same namespace.
5. Apply the manifest and verify the rollout.
6. Configure an authenticated HTTPS Ingress or an equivalent protected gateway before making the service available to other users.

Example build and push:

```bash
bash scripts/assets.sh Linux
docker build --target web -f deploy/Dockerfile \
  -t registry.example.com/scenario-studio:0.1.0 .
docker push registry.example.com/scenario-studio:0.1.0
```

After updating `image:` in `kubernetes.yaml`, create the model configuration. The model endpoint must be routable from the pod; a developer's loopback address is not reachable from a remote cluster.

```bash
kubectl create namespace scenario-studio
kubectl -n scenario-studio create configmap scenario-model \
  --from-literal=STUDIO_MODEL_URL=https://model.example/v1 \
  --from-literal=STUDIO_MODEL=your-model
```

If the provider needs an API key, create a protected environment file outside the repository with a single `STUDIO_API_KEY=...` entry, then create the optional Secret:

```bash
kubectl -n scenario-studio create secret generic scenario-model-key \
  --from-env-file=/secure/path/model.env
```

Do not commit the environment file or paste credentials into a tracked manifest. For a provider that does not require a key, skip the Secret; the manifest marks it optional.

Apply and check the deployment in the same namespace:

```bash
kubectl -n scenario-studio apply -f deploy/kubernetes.yaml
kubectl -n scenario-studio rollout status deployment/scenario-studio
kubectl -n scenario-studio get service,pvc
```

The image uses the `scenario-model` ConfigMap for model settings and the optional `scenario-model-key` Secret for the API key. The PVC mounted at `/data` retains generated runs and the writable SQLite index. The app seeds the stock index on first start and refreshes the bundled stock sources while retaining custom sources.

The service has no built-in authentication. Run it behind authenticated HTTPS access control; do not expose it directly to the public internet. Run IDs are capability-like identifiers, and run data can contain prompts, retrieved corpus excerpts, generated XML, and model messages. Apply your organization's access, retention, and logging policies.

## Interactive replay and desktop launcher

The browser previews XML. **Open in esmini** in a Kubernetes deployment uses the optional launcher on the user's desktop. It downloads the selected XML pair, runs esmini locally, and loops the recording at real-time speed.

From the repository root, install the native prerequisites and bootstrap using the [installation guide](../docs/install.md#install-python-dependencies-and-runtime-assets). This prepares the local Python environment and desktop esmini binary.

### macOS launcher

```bash
.venv/bin/python scripts/install-launcher.py \
  --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/mac/esmini-demo/bin/esmini"
```

### Linux launcher

Run this on an x86-64 desktop with `xdg-mime` available. On Ubuntu, install it with `sudo apt-get install -y xdg-utils` if needed.

```bash
.venv/bin/python scripts/install-launcher.py \
  --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/linux/esmini-demo/bin/esmini"
```

Use the same origin in the browser and launcher configuration. For a hosted deployment, use its HTTPS origin. The launcher supports trusted networks and direct HTTPS downloads. Interactive SSO is outside the launcher scope.
