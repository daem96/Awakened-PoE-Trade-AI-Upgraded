#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
cc=${CC:-cc}
# GTK4 development package supplies the supported event API.
"$cc" -O2 -Wall -Wextra -Werror -fPIC -shared $(pkg-config --cflags gtk4) mouse_capture.c -o mouse_capture.so $(pkg-config --libs gtk4)
