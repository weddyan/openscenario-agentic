# Deployment

The deployment uses a multi-stage [Dockerfile](Dockerfile) and the [Kubernetes manifest](kubernetes.yaml). The `web` image contains the API, SQLite seed index, validator and esmini simulator/replayer. Kubernetes stores the mutable index and run artifacts under `/data`.

## Local k3d cluster

Install Docker, `k3d`, and `kubectl` using the [platform instructions](../docs/install.md). Run from the repository root.

```bash
bash scripts/local.sh k3d
```

The local launcher starts Ollama if no `STUDIO_MODEL_URL` is configured, then calls `deploy/k3d.sh`. The deployment script prepares Linux assets, builds the `web` image, creates or reuses a cluster named `scenario-studio`, imports the image, applies the manifest, waits for the rollout, and forwards the service to `127.0.0.1:8080`. Use `PORT=8081 bash scripts/local.sh k3d` to select a different host port. Stop forwarding with Ctrl-C.

The default model URL in k3d is `http://host.docker.internal:11434/v1`, which is suitable for Docker Desktop. If you use another model endpoint, export `STUDIO_MODEL_URL` and `STUDIO_MODEL` before launching. The endpoint must be reachable from inside the cluster. To deploy without the local model-startup logic, configure an endpoint first and run `bash deploy/k3d.sh` directly.

The script writes kubeconfig to `.runtime/kubeconfig`. To reconnect the port-forward after deployment:

```bash
kubectl --kubeconfig .runtime/kubeconfig \
  port-forward svc/scenario-studio 8080:8000
```

On Linux ARM64, the container runs the x86-64 esmini runtime through QEMU. Native esmini execution is intended for macOS Apple Silicon or Linux x86-64.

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
| `web`       | Full web app, seed index, simulator, and browser-based interactive replay.                                                                      |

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

The `web` image includes the pinned esmini replayer, Xvfb, x11vnc, and noVNC. The replay streaming API uses a same-origin WebSocket. The browser workspace previews XML and runs generated scenarios through the desktop launcher. An Ingress or reverse proxy must support WebSocket upgrades and allow the application's 15-minute replay connection. Each web worker supports one active interactive replay; stopping playback or leaving the page releases it.

The optional desktop launcher downloads the selected generated XML pair, records it locally, and loops the recording at real-time speed. Install it on the user's desktop and configure its artifact origin:

```bash
.venv/bin/python scripts/install-launcher.py \
  --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/mac/esmini-demo/bin/esmini"
```

On Linux, use the matching executable under `.runtime/linux`. For a hosted deployment, use its HTTPS origin. The launcher supports trusted networks and direct HTTPS downloads; it does not implement interactive SSO.
