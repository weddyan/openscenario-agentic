#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
set -euo pipefail
cd "$(dirname "$0")/.."
cluster=scenario-studio
bash scripts/assets.sh Linux
images=(scenario-studio:0.2.0 scenario-studio-validator:0.2.0 scenario-studio-simulator:0.2.0)
targets=(web validator simulator)
for i in "${!targets[@]}"; do
  docker build --target "${targets[$i]}" -t "${images[$i]}" -f deploy/Dockerfile .
done
cluster_status=$(k3d cluster list --no-headers |
  awk -v cluster="$cluster" '$1 == cluster {print $2}')
if [[ -z "$cluster_status" ]]; then
  k3d cluster create "$cluster" \
    --no-lb \
    --kubeconfig-update-default=false \
    --kubeconfig-switch-context=false
elif [[ "$cluster_status" == 0/* ]]; then
  k3d cluster start "$cluster"
fi
k3d kubeconfig get "$cluster" >.runtime/kubeconfig
export KUBECONFIG="$PWD/.runtime/kubeconfig"
k3d image import -c "$cluster" "${images[@]}"
kubectl create configmap scenario-model \
  --from-literal="STUDIO_MODEL_URL=${STUDIO_MODEL_URL:-http://host.docker.internal:11434/v1}" \
  --from-literal="STUDIO_MODEL=${STUDIO_MODEL:-qwen2.5-coder:3b}" \
  --dry-run=client \
  -o yaml |
  kubectl apply -f -
kubectl apply -f deploy/kubernetes.yaml
# Wait for both MCP backends before forwarding the Studio service.
deployments=(scenario-studio-validator scenario-studio-simulator scenario-studio)
kubectl rollout restart "${deployments[@]/#/deployment/}"
for deployment in "${deployments[@]}"; do
  kubectl rollout status "deployment/$deployment" --timeout=180s
done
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
