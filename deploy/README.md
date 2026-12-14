# Deployment

The [Dockerfile](Dockerfile) builds the Studio web app and both MCP services. The same [Kubernetes manifest](kubernetes.yaml) runs on k3d and managed clusters.

| Deployment | Responsibility | Storage |
| --- | --- | --- |
| `scenario-studio` | Serves the UI and API, retrieves examples, calls the model and both MCP services, and publishes run results. | PVC at `/data` for the index, run state, XML, and recordings. |
| `scenario-studio-validator` | Validates XML pairs sent over MCP Streamable HTTP. | Bundled local schemas. |
| `scenario-studio-simulator` | Runs esmini, analyzes the OSI trace, and returns evidence and recording references over MCP Streamable HTTP. | Temporary working directory and shared recordings PVC. |

Studio calls the two MCP `ClusterIP` Services over Kubernetes service DNS in the same namespace. The Studio and simulator Pods share a recordings PVC at `/recordings`. The simulator sends file references and SHA-256 digests, and Studio verifies the files before saving them in the run PVC. Their ingress policy allows Studio Pods in the same namespace when the cluster networking plugin enforces NetworkPolicy. Publish only the Studio web Service. Native users can continue with [the local launcher](../docs/install.md#start-the-native-web-workspace), which uses MCP over stdio.

## Local k3d on macOS

### 1. Install the tools

Install [Homebrew](https://brew.sh/) if needed. Follow the installer's instructions to add `brew` to your shell before continuing.

```bash
brew install git curl unzip k3d kubectl ollama python
brew install --cask docker
open -a Docker
```

Finish Docker Desktop's first-run setup and wait for the engine to start. k3d creates its own Kubernetes cluster.

```bash
docker info
k3d version
kubectl version --client
```

### 2. Deploy

Run from the repository root.

```bash
unset STUDIO_MODEL_URL STUDIO_API_KEY
STUDIO_MODEL=qwen2.5-coder:3b PORT=8080 bash scripts/local.sh k3d
```

The launcher starts Ollama if needed, pulls the model, builds and imports the three Linux images, and deploys to the `scenario-studio` k3d cluster. The Studio Pod reaches host Ollama at `http://host.docker.internal:11434/v1`. Leave this terminal open for port forwarding, then follow [Verify the local deployment](#verify-the-local-deployment).

## Local k3d on Linux

The commands below target Ubuntu 24.04 with Docker Engine.

### 1. Install the tools

```bash
sudo apt-get update
sudo apt-get install -y git curl unzip perl docker.io snapd python3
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

### 2. Create the cluster

Run from the repository root. Create the cluster first so you can bind Ollama to its Docker bridge gateway.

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
  STUDIO_MODEL=qwen2.5-coder:3b PORT=8080 bash scripts/local.sh k3d
```

Leave this terminal open for port forwarding. The container runs the Linux x86-64 esmini runtime through QEMU on ARM64. Native desktop replay requires macOS Apple Silicon or Linux x86-64.

## Verify the local deployment

From the repository root in another terminal, check that all three Pods report `1/1` ready. Check persistent storage, the HTTP service, and model connectivity from the Studio Pod.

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

For a full smoke test, open [Scenario Studio](http://127.0.0.1:8080), paste the prompt printed below into the editor, and generate a scenario. A successful simulation and downloadable OSI and DAT files verify the simulator-to-Studio artifact handoff. The UI also previews both XML files.

```bash
cat examples/cut-in.txt
```

### Ports, restarts, and remote models

The deployment script writes its kubeconfig to `.runtime/kubeconfig`. Ctrl-C stops port forwarding and shuts down Ollama if the launcher started it. The cluster stays running. To reconnect to it, run:

```bash
kubectl --kubeconfig .runtime/kubeconfig \
  port-forward svc/scenario-studio 8080:8000
```

If port 8080 is occupied, use a free port such as 8081. Set `PORT=8081` on the deployment command, or change the reconnect mapping to `8081:8000`. Use the same port for the browser and desktop launcher.

For an existing OpenAI-compatible endpoint, set `STUDIO_MODEL_URL` to its API base URL and `STUDIO_MODEL` to the model ID, then run `bash deploy/k3d.sh`. The endpoint must be reachable from the pod. For an endpoint that requires a key, create the optional `scenario-model-key` Secret using the [managed deployment example](#deploy-to-a-managed-kubernetes-cluster) and target the local cluster's kubeconfig and deployment namespace.

## Stop the local deployment

From the repository root, run either command:

```bash
bash deploy/k3d_down.sh
```

```bash
bash scripts/local.sh k3d stop
```

The shutdown script stops the local `scenario-studio` cluster, disconnects its port forwards, and closes Ollama if the k3d launcher started it. The cluster, PVC, downloaded assets, and images remain available for the next start. Other clusters and Docker Desktop stay running.

If you started Ollama in a separate terminal as in the Linux guide, press Ctrl-C there to stop it. Run the same deployment command you used initially to start the cluster again.

## Build and run individual image targets

Prepare the pinned assets before building:

```bash
bash scripts/assets.sh Linux
```

The Dockerfile exposes these targets:

| Target | Contents and default entry point |
| --- | --- |
| `validator` | Python app and XML schemas. Starts `scenario-studio mcp validator` over stdio. |
| `simulator` | Python app, XML schemas, esmini, and OSI bindings. Starts `scenario-studio mcp simulator` over stdio. |
| `retrieval` | Python app and indexed corpus. Starts the `scenario-studio` CLI. |
| `web` | Web app, seed index, and esmini/replay utilities. Starts the Studio web server. |

Build and start the validator MCP service, for example:

```bash
docker build -f deploy/Dockerfile --target validator \
  -t scenario-studio-validator:local .
docker run --rm -i scenario-studio-validator:local
```

For the simulator image in stdio mode, mount `/data` with the persisted run files. The Kubernetes manifest selects Streamable HTTP mode for both MCP images. In that mode the simulator receives XML, publishes recordings to the exchange volume, and returns evidence and a file manifest. See [MCP tool contracts](../docs/contributing-mcp.md#tool-contracts).

## Deploy to a managed Kubernetes cluster

The manifest creates three single-replica Deployments and internal Services. Only Studio mounts the 2 GiB run PVC. Studio and the simulator share a separate 2 GiB `ReadWriteOnce` recordings PVC. For cross-node mounts, provision the recordings claim with `ReadWriteMany` and a compatible storage class before applying the manifest. It assumes that the cluster has a default storage class. If it does not, edit the PVC in `kubernetes.yaml` to select an available class and suitable capacity.

1. Build the three images after preparing Linux assets.
2. Push them to a registry the cluster can access.
3. Update all three `image:` references in `kubernetes.yaml` with the pushed tags or digests.
4. Create the model ConfigMap and, if required, the model API-key Secret in the same namespace.
5. Apply the manifest and verify the rollout.
6. Configure an authenticated HTTPS Ingress or an equivalent protected gateway before making the service available to other users.

Example build and push:

```bash
bash scripts/assets.sh Linux
registry=registry.example.com
for target in web validator simulator; do
  image=scenario-studio
  if [[ "$target" != web ]]; then
    image="$image-$target"
  fi
  docker build --target "$target" -f deploy/Dockerfile \
    -t "$registry/$image:0.1.0" .
  docker push "$registry/$image:0.1.0"
done
```

Replace the example registry and build for your cluster nodes’ architecture. After updating the images in `kubernetes.yaml`, create the model configuration. The model endpoint must be routable from the pod; a developer's loopback address is not reachable from a remote cluster.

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
for deployment in scenario-studio-validator scenario-studio-simulator scenario-studio; do
  kubectl -n scenario-studio rollout status "deployment/$deployment"
done
kubectl -n scenario-studio get pods,svc,pvc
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

Use the same scheme, host, and port in the browser and launcher configuration.
Rerun the installer if the port changes. If a click opens no window, check the
launcher log after trying again:

```bash
tail -n 40 ~/.config/scenario-studio/launcher.log
```

For a hosted deployment, use its HTTPS origin. The launcher supports trusted networks and direct HTTPS downloads. Interactive SSO is outside the launcher scope.
