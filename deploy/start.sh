#!/bin/sh
set -eu
if [ ! -e "$STUDIO_DATA/index.sqlite" ]; then
    cp /seed/index.sqlite "$STUDIO_DATA/index.tmp"
    mv "$STUDIO_DATA/index.tmp" "$STUDIO_DATA/index.sqlite"
fi
exec scenario-studio web --host 0.0.0.0
