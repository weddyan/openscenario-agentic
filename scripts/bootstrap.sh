#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Install the CLI and build the local index from the pinned upstream corpora.
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
  "" | --fixture-only) ;;
  *)
    echo "Usage: $0 [--fixture-only]" >&2
    exit 2
    ;;
esac

python=${PYTHON:-python3}
if ! command -v "$python" >/dev/null 2>&1; then
  printf "ERROR: Python interpreter '%s' was not found. Install Python 3.11 or newer and set PYTHON to its executable.\n" "$python" >&2
  exit 1
fi

if ! "$python" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
  python_version=$("$python" -c 'import platform; print(platform.python_version())')
  printf "ERROR: Python 3.11 or newer is required; found Python %s. Set PYTHON to an installed Python 3.11+ executable.\n" "$python_version" >&2
  exit 1
fi

# Reuse the virtual environment only if its Python major/minor matches.
python_version=$("$python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
if [[ -x .venv/bin/python ]]; then
  venv_version=$(.venv/bin/python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
  if ! .venv/bin/python -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' ||
    [[ "$venv_version" != "$python_version" ]]; then
    printf "ERROR: .venv uses Python %s, but bootstrap selected Python %s. Remove .venv and rerun bootstrap.\n" "$venv_version" "$python_version" >&2
    exit 1
  fi
else
  "$python" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip setuptools
.venv/bin/python -m pip install -e .

if [[ "${1:-}" == --fixture-only ]]; then
  exec bash scripts/assets.sh "$(uname -s)" --simulator-only
fi

bash scripts/assets.sh
for source in alks ncap; do
  .venv/bin/scenario-studio index ".runtime/$source" --source "$source"
done
