#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
unit=agir-apt-native-overlay.service
if systemctl --user is-active --quiet "$unit"; then
  gapplication action org.agir.APTNativeOverlay show
else
  systemd-run --user --unit="$unit" --collect --property=Type=exec -- "$here/run-session.sh"
fi
