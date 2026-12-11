#!/usr/bin/env bash
# Run the BLE HID bridge. Used by local-control-bridge.service.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
exec .venv/bin/local-control bridge "$@"
