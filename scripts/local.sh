#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Start the local model if needed, then serve the native or k3d workspace.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:-native}
action=${2:-start}
case "$mode:$action:$#" in
  native:start:0 | native:start:1 | native:start:2 | native:stop:2 | k3d:start:1 | k3d:start:2 | k3d:stop:2) ;;
  *)
    echo "Usage: $0 [native|k3d] [start|stop]" >&2
    exit 2
    ;;
esac
if [[ "$mode" == k3d && "$action" == stop ]]; then
  exec bash deploy/k3d_down.sh
fi
if [[ "$mode" == native && ("$action" == stop || "${STUDIO_MANAGED_NATIVE:-}" != 1) ]] ||
  [[ "$mode" == k3d && "${STUDIO_MANAGED_K3D:-}" != 1 ]]; then
  exec "${PYTHON:-python3}" scripts/local-services.py "$mode" "$action"
fi
export PATH="$PWD/.runtime/bin:$PATH"
mkdir -p .runtime
# A configured endpoint bypasses local Ollama startup and model pulls.
if [[ -z "${STUDIO_MODEL_URL:-}" ]]; then
  cli=$(command -v ollama || true)
  if [[ -z "$cli" && -x .runtime/ollama/ollama ]]; then
    cli="$PWD/.runtime/ollama/ollama"
    export OLLAMA_MODELS="$PWD/.runtime/models"
  fi
  if [[ -z "$cli" ]]; then
    echo "Install Ollama or set STUDIO_MODEL_URL and STUDIO_MODEL." >&2
    exit 1
  fi
  # Reuse a running Ollama server or wait for the one started here.
  if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    "$cli" serve >.runtime/ollama-local.log 2>&1 &
    for _ in {1..30}; do
      if curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then break; fi
      sleep 1
    done
  fi
  model=${STUDIO_MODEL:-qwen2.5-coder:3b}
  if ! "$cli" show "$model" >/dev/null 2>&1; then
    "$cli" pull "$model"
  fi
fi
if [[ "$mode" == k3d ]]; then
  exec bash deploy/k3d.sh
fi
if [[ ! -x .venv/bin/scenario-studio || ! -f .studio/index.sqlite ]]; then
  bash scripts/bootstrap.sh
fi
# Let the native web server open esmini on this desktop.
export STUDIO_NATIVE_REPLAY=1
exec .venv/bin/scenario-studio web --port "${PORT:-8000}"
