#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Stop the Scenario Studio cluster and any host processes owned by the launcher.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.runtime/bin:$PATH"

if [[ -S .runtime/k3d/control.sock ]]; then
  "${PYTHON:-python3}" scripts/local-services.py k3d stop
fi

cluster=scenario-studio
running_nodes=$(k3d cluster list --no-headers |
  awk -v cluster="$cluster" '$1 == cluster {print ($2 + $3)}')
if [[ "${running_nodes:-0}" != 0 ]]; then
  k3d cluster stop "$cluster"
fi

# Stopping the cluster disconnects any manually started port forwards as well.
rm -f .runtime/port-forward-*.pid
echo "Scenario Studio k3d services are stopped. Cluster data is retained."
