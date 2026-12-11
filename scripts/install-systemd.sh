#!/usr/bin/env bash
# Install and enable the local-control unit for this machine's role.
# Usage: scripts/install-systemd.sh server|bridge
set -euo pipefail

role="${1:-}"
case "$role" in
  server) unit="local-control-server.service" ;;
  bridge) unit="local-control-bridge.service" ;;
  *)
    echo "usage: $0 server|bridge" >&2
    exit 1
    ;;
esac

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

sudo install -m 0644 "$root/packaging/systemd/$unit" "/etc/systemd/system/$unit"
sudo systemctl daemon-reload
sudo systemctl enable --now "$unit"
sudo systemctl --no-pager status "$unit"
