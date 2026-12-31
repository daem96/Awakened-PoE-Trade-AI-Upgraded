#!/bin/sh
# Launch only this local candidate. Existing APT/EE2 installations are not
# modified, and this process owns only the backend it creates.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
config=${XDG_CONFIG_HOME:-$HOME/.config}
profile="$config/apt-native-overlay/backend-config"
umask 077
mkdir -p "$profile/awakened-poe-trade/apt-data"
old="$config/awakened-poe-trade/apt-data/config.json"
new="$profile/awakened-poe-trade/apt-data/config.json"
# Migrate settings once into a separate profile (never overwrite).
if [ ! -e "$new" ] && [ -f "$old" ]; then
  cp --no-clobber "$old" "$new"
fi
if ! command -v awakened-poe-trade >/dev/null 2>&1; then
  echo 'Install the official Awakened PoE Trade Linux build.' >&2
  exit 1
fi
# Do not reuse, replace, stop, or accidentally connect to an existing listener.
if ! "${PYTHON:-python3}" -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8585)); s.close()'; then
  echo 'TCP 8585 is already occupied. Close only the separate APT backend or run run.sh to attach to it.' >&2
  exit 1
fi
XDG_CONFIG_HOME="$profile" AWAKENED_POE_TRADE_OZONE_PLATFORM=x11 \
  awakened-poe-trade --no-overlay --listen=127.0.0.1:8585  &
backend=$!
cleanup() {
  # Electron may escape the transient unit into a desktop app scope.
  # Terminate only the backend PID launched by this script.
  if kill -0 "$backend" 2>/dev/null; then
    kill "$backend" 2>/dev/null || :
    for i in 1 2 3 4 5; do
      kill -0 "$backend" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$backend" 2>/dev/null &&
        tr '\0' ' ' < "/proc/$backend/cmdline" 2>/dev/null | grep -q 'awakened-poe-trade.*--no-overlay.*--listen=127.0.0.1:8585'; then
      kill -KILL "$backend" 2>/dev/null || :
    fi
  fi
  wait "$backend" 2>/dev/null || :
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
n=0
until curl --noproxy '*' -fsS --max-time 1 http://127.0.0.1:8585/ 2>/dev/null | grep -q '<title>Awakened PoE Trade</title>'; do
  kill -0 "$backend" 2>/dev/null || { echo 'APT backend exited unexpectedly.' >&2; exit 1; }
  n=$((n+1)); [ "$n" -lt 30 ] || { echo 'APT backend did not start.' >&2; exit 1; }
  sleep 1
done
# Official browser mode may open a normal browser tab. Close that tab after
# startup if it takes the last-active client; leave the APT backend running.
"$here/run.sh"
