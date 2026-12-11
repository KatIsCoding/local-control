#!/usr/bin/env bash
# Run the desktop input server. Used by local-control-server.service.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
exec .venv/bin/local-control server \
  --bridge-host "${LOCAL_CONTROL_BRIDGE_HOST:-lab}" \
  "$@"
