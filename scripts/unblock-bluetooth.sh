#!/usr/bin/env bash
# Clear a soft RF-kill block on hci0 before the bridge starts.
set -euo pipefail

for rfkill in /sys/class/rfkill/rfkill*; do
  [ -e "$rfkill/name" ] || continue
  if [ "$(cat "$rfkill/name")" = "hci0" ]; then
    echo 0 > "$rfkill/soft"
  fi
done
