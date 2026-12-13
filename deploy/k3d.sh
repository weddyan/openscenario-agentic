#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cluster=scenario-studio
bash scripts/assets.sh Linux
docker build --target web -t scenario-studio:0.1.0 -f deploy/Dockerfile .
if ! k3d cluster list --no-headers | awk '{print $1}' | grep -Fxq "$cluster"; then
  k3d cluster create "$cluster" --no-lb --kubeconfig-update-default=false --kubeconfig-switch-context=false
fi
k3d kubeconfig get "$cluster" > .runtime/kubeconfig
export KUBECONFIG="$PWD/.runtime/kubeconfig"
k3d image import -c "$cluster" scenario-studio:0.1.0
kubectl create configmap scenario-model --from-literal=STUDIO_MODEL_URL="${STUDIO_MODEL_URL:-http://host.docker.internal:11434/v1}" --from-literal=STUDIO_MODEL="${STUDIO_MODEL:-qwen2.5-coder:3b}" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f deploy/kubernetes.yaml
kubectl rollout restart deploy/scenario-studio
kubectl rollout status deploy/scenario-studio --timeout=180s
exec kubectl port-forward svc/scenario-studio "${PORT:-8080}:8000"
