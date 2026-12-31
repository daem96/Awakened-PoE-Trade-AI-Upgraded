# Native Wayland overlay for Awakened PoE Trade (Path of Exile 1)

**Experimental independent AI-assisted sidecar**, adapted from the local Exiled Exchange 2 native Wayland prototype. The independent repository is based on [upstream APT v3.30.103](https://github.com/SnosMe/awakened-poe-trade), retaining the original source history, copyright notices and MIT license. It loads the real official APT browser UI, not a PoE2 trade backend or a reimplemented price service.

The compact transparent 480-logical-pixel overlay uses GTK4 Layer Shell above fullscreen XWayland PoE1 on Niri. A left click operates UI controls; click and drag repositions the panel after the drag threshold. Positions are stored per monitor. Left-clicking outside the panel or pressing Esc hides and unmaps the layer; the dismissing click is consumed, not replayed. A wider pane is used when the standard settings widget opens. The sidecar listens for the existing APT item check/price check messages and uses the existing APT hotkeys; it does not install its own global input hook, read game memory, inject inputs, modify the game, change Niri settings, or open a remote listener.

## Requirements

Python 3, PyGObject, pycairo, GTK4 with development headers, GTK4 Layer Shell 1.x with GI typelib, WebKitGTK 6.0 with GI typelib, a C compiler, pkg-config, curl and an official installed Awakened PoE Trade Linux build. Arch/CachyOS equivalents: `python`, `python-gobject`, `python-cairo`, `gtk4`, `gtk4-layer-shell`, `webkitgtk-6.0`, `gcc`, `pkgconf`, `curl`. This was adapted for the user's existing `awakened-poe-trade-bin 3.30.103-1` installation; only the sidecar is built, and nothing replaces that package.

## Local launch

```sh
cd native-wayland
./build.sh
./run.sh --check
node test-bridge.cjs
./start-native.sh
```

The optional systemd user launch starts a dedicated APT browser-mode backend on **127.0.0.1:8585**, never EE2's port 8584. It makes a one-time separate local copy of the user's existing APT configuration file when present. Its data is under `${XDG_CONFIG_HOME:-$HOME/.config}/apt-native-overlay/backend-config`, and the saved overlay positions are under `${XDG_CONFIG_HOME:-$HOME/.config}/apt-native-overlay/positions.json`. The user must close any ordinary APT instance first to avoid duplicate shortcut registrations. Official APT may open a normal browser tab when started: close that tab (not the APT tray/backend) so the overlay is the only browser client. The sidecar sends the ordinary browser-client focus message to stay selected instead of asking the backend to focus an X11 overlay.

Launch Path of Exile 1 as usual and press the configured price-check shortcut (default Ctrl+D). After startup you can show, hide, or quit the layer independently:

```sh
gapplication action org.agir.APTNativeOverlay show
gapplication action org.agir.APTNativeOverlay hide
gapplication action org.agir.APTNativeOverlay quit
journalctl --user-unit=agir-apt-native-overlay.service -n 40 --no-pager
```

The default application launcher uses this service. It is not enabled at login. When the sidecar exits, its session script stops only the backend it launched. If launching an existing official browser-mode backend yourself, use `awakened-poe-trade --no-overlay --listen=127.0.0.1:8585` and `./run.sh` (this manual method does not isolate the backend profile). On XWayland, official APT normally detects the exact game title; native PoE or conflicting shortcuts may need separate support. The sidecar itself explicitly excludes PoE2 when resolving Niri outputs. The ordinary APT and EE2 launchers remain unchanged.

## Validation and limitations

Compiled native GTK capture library with strict warnings, checked Python/JavaScript/shell syntax, verified GTK4/WebKitGTK/Layer Shell on CachyOS/Niri, and tested the bridge against the exact upstream APT WebSocket protocol. On CachyOS/Niri, the user confirmed live PoE1 price checking, panel movement and outside-click dismissal. The Browser button now opens the original trade request in the default browser instead of an Electron-only embedded webview; live logs confirmed two successful launches. The separate settings resize still requires further verification. The compact GUI is intended for price/item checks; browser-only limitations may affect other original APT widgets. No claims of compatibility with future APT releases or endorsement by GGG.

License: upstream MIT; see [LICENSE](../LICENSE). The sidecar is based on the AI-assisted native overlay developed locally with the user's feedback. No upstream pull request is proposed or submitted. The published branch is independent of the upstream project.

This independent repository does not run upstream GitHub Actions. Build the sidecar locally using the instructions above.
