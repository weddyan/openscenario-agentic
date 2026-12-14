#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
set -eu
if [ ! -e "$STUDIO_DATA/index.sqlite" ]; then
  cp /seed/index.sqlite "$STUDIO_DATA/index.tmp"
  mv "$STUDIO_DATA/index.tmp" "$STUDIO_DATA/index.sqlite"
else
  python -c "from studio.retrieval import upgrade_seed; upgrade_seed('/seed/index.sqlite')"
fi
exec scenario-studio web --host 0.0.0.0
