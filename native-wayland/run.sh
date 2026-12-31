#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
base=http://127.0.0.1:8585/
if [ ! -f "$here/mouse_capture.so" ]; then
  "$here/build.sh"
fi
export GDK_BACKEND=wayland
if [ "${1:-}" = "--check" ]; then
  exec "${PYTHON:-python3}" "$here/overlay.py" "$@"
fi
is_apt() { curl --noproxy '*' -fsS --max-time 1 "$base" 2>/dev/null | grep -q '<title>Awakened PoE Trade</title>'; }
if ! is_apt; then
  printf '%s\n' 'Start the official APT Linux build first, on loopback only:' '  awakened-poe-trade --no-overlay --listen=127.0.0.1:8585' >&2
  exit 1
fi
exec "${PYTHON:-python3}" "$here/overlay.py" "$@"
