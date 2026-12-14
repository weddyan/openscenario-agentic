#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Prepare pinned simulator and corpus assets under .runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime
checkout() {
  local name=$1 repo=$2 commit=$3
  local dest=".runtime/$name"
  if [[ ! -d "$dest/.git" ]]; then
    git init -q "$dest"
    git -C "$dest" remote add origin "https://github.com/$repo.git"
  fi
  if [[ "$(git -C "$dest" rev-parse --verify HEAD 2>/dev/null || true)" != "$commit" ]]; then
    # Fetch only the pinned revision to keep local clones small.
    git -C "$dest" fetch --depth 1 origin "$commit"
    git -C "$dest" checkout --detach FETCH_HEAD
  fi
}
checkout esmini-src esmini/esmini \
  fe1e40c850e74af28ba33f01fbe374ab083c09ca
if [[ "${2:-}" != --simulator-only ]]; then
  checkout alks openMSL/sl-3-1-osc-alks-scenarios \
    b49dc1dd1750692502c3fc98436f19c6a16ee9f1
  checkout ncap vectorgrp/OSC-NCAP-scenarios \
    15365d18bd7d1d6aff46c75938eddaf4325ac8f3
fi
platform=${1:-$(uname -s)}
case "$platform" in
  Darwin)
    label=macOS
    dest=mac
    digest=4c660e201ba3a4e39114715c061c3f8d6b874b0a0b4c0ccd34ca6948fab6b991
    ;;
  Linux)
    label=Linux
    dest=linux
    digest=22d57bc883c54485e0b7a7f9df0612941d08b1487cd553071e46efe256039ca2
    ;;
  *) exit 2 ;;
esac
if [[ ! -x ".runtime/$dest/esmini-demo/bin/esmini" ]]; then
  zip=".runtime/$dest.zip"
  if [[ ! -f "$zip" ]]; then
    # Publish the cached archive only after the download succeeds.
    curl -fL --retry 2 \
      "https://github.com/esmini/esmini/releases/download/v3.12.2/esmini-demo_${label}.zip" \
      -o "$zip.partial"
    mv "$zip.partial" "$zip"
  fi
  # Verify cached downloads too before extracting the simulator.
  printf '%s  %s\n' "$digest" "$zip" | shasum -a 256 -c -
  unzip -qo "$zip" -d ".runtime/$dest"
fi
