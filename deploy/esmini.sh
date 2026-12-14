#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
set -eu
if [ -x /usr/bin/qemu-x86_64 ]; then exec qemu-x86_64 /opt/esmini/esmini "$@"; fi
exec /opt/esmini/esmini "$@"
