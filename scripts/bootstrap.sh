#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/assets.sh
"${PYTHON:-python3}" -m venv .venv
.venv/bin/python -m pip install -e .
for source in alks ncap; do
  .venv/bin/scenario-studio index ".runtime/$source" --source "$source"
done
