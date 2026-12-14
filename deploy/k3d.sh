#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cluster=scenario-studio
bash scripts/assets.sh Linux
docker build \
  --target web \
  -t scenario-studio:0.1.0 \
  -f deploy/Dockerfile \
  .
if ! k3d cluster list --no-headers |
  awk -v cluster="$cluster" '$1 == cluster { found = 1 } END { exit !found }'; then
  k3d cluster create "$cluster" \
    --no-lb \
    --kubeconfig-update-default=false \
    --kubeconfig-switch-context=false
fi
k3d kubeconfig get "$cluster" >.runtime/kubeconfig
export KUBECONFIG="$PWD/.runtime/kubeconfig"
k3d image import -c "$cluster" scenario-studio:0.1.0
kubectl create configmap scenario-model \
  --from-literal="STUDIO_MODEL_URL=${STUDIO_MODEL_URL:-http://host.docker.internal:11434/v1}" \
  --from-literal="STUDIO_MODEL=${STUDIO_MODEL:-qwen2.5-coder:3b}" \
  --dry-run=client \
  -o yaml |
  kubectl apply -f -
kubectl apply -f deploy/kubernetes.yaml
kubectl rollout restart deploy/scenario-studio
kubectl rollout status deploy/scenario-studio \
  --timeout=180s
port=${PORT:-8080}
pid_file=".runtime/port-forward-$port.pid"
if [[ -f "$pid_file" ]]; then
  read -r previous <"$pid_file"
  if [[ "$previous" =~ ^[0-9]+$ ]]; then
    process_command=$(ps -p "$previous" -o command= || true)
    expected_command="kubectl port-forward svc/scenario-studio $port:8000"
    if [[ "$process_command" == "$expected_command" ]]; then
      kill -TERM "$previous" 2>/dev/null || true
      for _ in {1..20}; do
        if ! kill -0 "$previous" 2>/dev/null; then break; fi
        sleep 0.1
      done
    fi
  fi
fi
echo "$$" >"$pid_file"
exec kubectl port-forward svc/scenario-studio "$port:8000"
