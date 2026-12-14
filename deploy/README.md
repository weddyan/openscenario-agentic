# Deployment

Prepare assets with `bash scripts/assets.sh Linux`. The shared multi-stage Dockerfile exposes separately buildable targets validator, simulator, retrieval and web. For example, `docker build -f deploy/Dockerfile --target validator -t scenario-validator .` and `docker run -i --rm scenario-validator` starts the validator MCP. The simulator MCP needs a volume at /data containing the prepared run directory. The web target embeds both tools as distinct local MCP processes and includes the initial SQLite corpus. Override the entry point with scenario-studio for CLI work. The Linux release of esmini is x86-64. The ARM image runs it through QEMU with its x86-64 libraries.

For Docker Desktop run deploy/k3d.sh with k3d, docker and kubectl in PATH. STUDIO_MODEL_URL defaults to http://host.docker.internal:11434/v1. The script keeps kubeconfig in .runtime and forwards localhost:8080. PORT overrides the forwarded port. Stop forwarding with Ctrl-C. Reconnect with `kubectl --kubeconfig .runtime/kubeconfig port-forward svc/scenario-studio 8080:8000`.

For a managed cluster, build and push the web target to your registry, set the manifest image to that immutable reference, and create config in the target namespace:

```bash
kubectl create configmap scenario-model --from-literal=STUDIO_MODEL_URL=https://model.example/v1 --from-literal=STUDIO_MODEL=your-model
kubectl create secret generic scenario-model-key --from-env-file=/secure/path/model.env
kubectl apply -f deploy/kubernetes.yaml
kubectl rollout status deployment/scenario-studio
```

The optional secret file contains STUDIO_API_KEY. The manifest uses a ClusterIP service, one replica and a ReadWriteOnce PVC. Configure an authenticated HTTPS ingress with your cluster's ingress controller before sharing the service. Provision a default storage class or select one on the PVC. For restricted deployments provide the launcher with a network path to its configured artifact endpoint. The launcher currently supports trusted networks and direct HTTPS; interactive SSO is outside its download flow. Keep the public service isolated from trusted host files and credentials. Use the same namespace and persistent data path when extending the index, e.g. copy XML into a pod temporary directory and run scenario-studio index with a new source name.

## Interactive replay

The web image includes the pinned esmini replayer, Xvfb, x11vnc and noVNC.
The Simulation tab opens a private display through the application's same-origin
WebSocket. Forward websocket upgrades at your ingress and allow the same
15-minute connection lifetime if you want long review sessions. Each web worker
allows one active replay. Stopping playback or leaving the page releases the
display. The native desktop launcher remains available for downloaded recordings.
