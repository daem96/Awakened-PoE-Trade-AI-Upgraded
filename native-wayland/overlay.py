#!/usr/bin/env python3
"""Experimental Niri layer-shell host for the unmodified local APT browser UI."""
import json
import math
import os
import pathlib
import subprocess
import shutil
import sys
import urllib.parse

from ctypes import CDLL, RTLD_GLOBAL, CFUNCTYPE, c_int, c_uint, c_double, c_void_p, py_object, c_char_p, pythonapi
CDLL("libgtk4-layer-shell.so", mode=RTLD_GLOBAL)

import gi
import cairo
gi.require_foreign("cairo")
for ns, version in [('Gtk','4.0'), ('Gdk','4.0'), ('Gtk4LayerShell','1.0'), ('WebKit','6.0')]:
    gi.require_version(ns, version)
from gi.repository import Gtk, Gdk, Gio, GLib, Gtk4LayerShell as Layer, WebKit

URL = 'http://127.0.0.1:8585/'
APP_ID = 'org.agir.APTNativeOverlay'
BRIDGE = pathlib.Path(__file__).with_name('bridge.js').read_text(encoding='utf-8')
CONFIG_DIR = pathlib.Path(os.environ.get('XDG_CONFIG_HOME') or pathlib.Path.home()/'.config') / 'apt-native-overlay'
POSITION_FILE = CONFIG_DIR / 'positions.json'
MOUSE_CALLBACK = CFUNCTYPE(c_int,c_int,c_uint,c_double,c_double,c_uint)
MOUSE_NATIVE = CDLL(str(pathlib.Path(__file__).with_name('mouse_capture.so')))
MOUSE_NATIVE.agir_attach_mouse_capture.argtypes = [c_void_p,MOUSE_CALLBACK]
MOUSE_NATIVE.agir_attach_mouse_capture.restype = None
CAPSULE_POINTER = pythonapi.PyCapsule_GetPointer
CAPSULE_POINTER.argtypes = [py_object,c_char_p]
CAPSULE_POINTER.restype = c_void_p
TRANSPARENT_CSS = '\n'.join(['html, body, #app, #overlay-window { background: transparent !important; }', '#overlay-window > div:first-child { background: transparent !important; }', '#widget-1 > div[class*="_widget_"] { left: 0 !important; top: 0 !important; right: auto !important; transform: none !important; width: 100% !important; max-width: 100% !important; }', '#widget-1 .widget-default-style { width: 100% !important; }', '#widget-1 textarea { box-sizing: border-box !important; width: 100% !important; }', '#price-window { width: 100% !important; max-width: 100% !important; }', '#overlay-window, #overlay-window * { user-select: none !important; -webkit-user-select: none !important; }', '#overlay-window input, #overlay-window textarea, #overlay-window [contenteditable=true] { user-select: text !important; -webkit-user-select: text !important; }'])

def clamp_position(x, y, display_width, display_height, panel_width, panel_height):
    return (max(0, min(round(x), max(0, display_width-panel_width))),
            max(0, min(round(y), max(0, display_height-panel_height))))

def in_content_rectangles(x,y,rectangles):
    return any(rx <= x < rx+w and ry <= y < ry+h for rx,ry,w,h in rectangles)

def load_positions():
    try:
        data = json.loads(POSITION_FILE.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return {k: v for k,v in data.items() if isinstance(k,str) and isinstance(v,list)
                    and len(v)==2 and all(type(n) is int for n in v)}
    except (OSError,ValueError):
        pass
    return {}


def local_page(uri):
    try:
        u = urllib.parse.urlsplit(uri)
        return u.scheme == 'http' and u.hostname == '127.0.0.1' and u.port == 8585 and u.username is None and u.password is None
    except (TypeError, ValueError):
        return False

def official_trade_url(uri):
    try:
        u = urllib.parse.urlsplit(uri)
        return (len(uri) <= 65536 and u.scheme == 'https' and
                u.hostname in ('www.pathofexile.com', 'ru.pathofexile.com',
                               'pathofexile.tw', 'poe.kakaogames.com') and
                u.username is None and u.password is None and u.port in (None,443) and
                (u.path.startswith('/trade/') or u.path == '/api/leagues'))
    except (TypeError, ValueError):
        return False

def niri_json(kind):
    try:
        niri = shutil.which('niri')
        if not niri: return []
        out = subprocess.run([niri,'msg','--json',kind], capture_output=True, text=True, timeout=1, check=True)
        return json.loads(out.stdout)
    except (OSError,ValueError,subprocess.SubprocessError):
        return []

def is_poe1_window(window):
    """Recognize PoE1 only, never the active PoE2 game."""
    app_id = (window.get('app_id') or '').lower()
    title = (window.get('title') or '').strip().lower()
    if app_id == 'steam_app_2694490' or title.startswith('path of exile 2'):
        return False
    return app_id == 'steam_app_238960' or title == 'path of exile'


def target_output():
    workspaces = niri_json('workspaces')
    windows = niri_json('windows')
    game = next((w for w in windows if w.get('is_focused') and is_poe1_window(w)), None)
    game = game or next((w for w in windows if is_poe1_window(w)), None)
    if game:
        ws = next((w for w in workspaces if w.get('id') == game.get('workspace_id')), None)
        if ws and ws.get('output'):
            return ws['output']
    return next((w.get('output') for w in workspaces if w.get('is_focused')), None)

class Overlay(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.win = None
        self.web = None
        self.ready = False
        self.connector = None
        self.holding = False
        self.positions = load_positions()
        self.position = (0,0)
        self.monitor_size = (2560,1440)
        self.panel_size = (480,960)
        self.settings_mode = False
        self.drag_pending = None
        self.drag_source = 0
        self.dragging = False
        self.drag_candidate = False
        self.drag_origin = (0,0)
        self.drag_pointer = (0,0)
        self.input_rectangle = None
        self.outside_pressed = False
        self.widget_regions = []
        self.widget_viewport = (1,1)
        self.panel = None
        self.fixed = None
        for name, callback in [('show',self.show),('hide',self.hide),('quit',self.shutdown_overlay)]:
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda a,p,cb=callback: cb())
            self.add_action(action)

    def do_activate(self):
        if self.win:
            self.show()
            return
        if not Layer.is_supported():
            print('Wayland layer-shell unavailable; use existing browser mode.',file=sys.stderr,flush=True)
            self.quit()
            return
        self.hold(); self.holding = True
        self.win = Gtk.ApplicationWindow(application=self, title='Awakened PoE Trade Native Overlay (prototype)')
        self.win.set_decorated(False)
        self.win.set_resizable(False)
        Layer.init_for_window(self.win)
        Layer.set_namespace(self.win,'agir-apt-native-overlay')
        Layer.set_layer(self.win,Layer.Layer.OVERLAY)
        for edge in (Layer.Edge.LEFT,Layer.Edge.RIGHT,Layer.Edge.TOP,Layer.Edge.BOTTOM):
            Layer.set_anchor(self.win,edge,True)
            Layer.set_margin(self.win,edge,0)
        self.win.add_css_class('agir-apt-shell')
        css = Gtk.CssProvider()
        css.load_from_string('window.agir-apt-shell {background-color: transparent; background-image: none; box-shadow: none;} box.agir-apt-panel {background-color: transparent; background-image: none;} box.agir-apt-header {background-color: #18191e; border-radius: 4px; padding: 3px 8px;}')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.win.connect('realize',self.surface_ready)
        self.win.connect('map',self.surface_ready)
        Layer.set_exclusive_zone(self.win,-1)
        Layer.set_keyboard_mode(self.win,Layer.KeyboardMode.ON_DEMAND)
        self.win.connect('close-request', self.close_request)
        keys = Gtk.EventControllerKey.new()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed',self.key_pressed)
        self.win.add_controller(keys)
        self.fixed = Gtk.Fixed()
        self.fixed.set_hexpand(True); self.fixed.set_vexpand(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=0)
        box.add_css_class('agir-apt-panel')
        box.set_halign(Gtk.Align.START); box.set_valign(Gtk.Align.START)
        self.panel = box
        self.native_mouse_callback = MOUSE_CALLBACK(self.capture_drag_event)
        MOUSE_NATIVE.agir_attach_mouse_capture(CAPSULE_POINTER(self.win.__gpointer__,None),self.native_mouse_callback)
        dismiss = Gtk.GestureClick.new()
        dismiss.set_button(1)
        dismiss.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        dismiss.connect('pressed', self.outside_click_pressed)
        dismiss.connect('released', self.outside_click_released)
        dismiss.connect('cancel', self.outside_click_cancelled)
        self.fixed.add_controller(dismiss)
        manager = WebKit.UserContentManager.new()
        manager.connect('script-message-received::aptnative',self.on_message)
        if not manager.register_script_message_handler('aptnative',None):
            raise RuntimeError('Cannot register native bridge')
        manager.add_script(WebKit.UserScript.new(BRIDGE, WebKit.UserContentInjectedFrames.TOP_FRAME,
             WebKit.UserScriptInjectionTime.START,None,None))
        manager.add_style_sheet(WebKit.UserStyleSheet.new(TRANSPARENT_CSS,WebKit.UserContentInjectedFrames.TOP_FRAME,WebKit.UserStyleLevel.USER,None,None))
        self.web = WebKit.WebView(user_content_manager=manager)
        rgba = Gdk.RGBA(); rgba.parse('rgba(0,0,0,0)')
        self.web.set_background_color(rgba)
        self.web.set_hexpand(True); self.web.set_vexpand(True)
        self.web.connect('load-changed',self.load_changed)
        self.web.connect('load-failed',self.load_failed)
        self.web.connect('decide-policy',self.decide_policy)
        self.web.connect('create',self.create_popup)
        box.append(self.web)
        self.fixed.put(box,0,0)
        self.win.set_child(self.fixed)
        self.web.load_uri(URL)
        self.show()

    def choose_monitor(self):
        connector = target_output()
        monitors = Gdk.Display.get_default().get_monitors()
        if monitors.get_n_items() == 0:
            return
        monitor = next((monitors.get_item(i) for i in range(monitors.get_n_items()) if monitors.get_item(i).get_connector() == connector),None)
        if monitor is None:
            monitor = monitors.get_item(0)
        if self.connector != monitor.get_connector():
            Layer.set_monitor(self.win, monitor)
            self.connector = monitor.get_connector()
        geom = monitor.get_geometry()
        self.monitor_size = (geom.width,geom.height)
        self.panel_size = self.desired_panel_size()
        self.win.set_default_size(*self.monitor_size)
        self.panel.set_size_request(*self.panel_size)
        default = (max(0,geom.width-self.panel_size[0]-24),56)
        self.set_position(*self.positions.get(self.connector,default), use_actual=False)

    def desired_panel_size(self):
        mw, mh = self.monitor_size
        preferred_width = 820 if self.settings_mode else 480
        return (max(240,min(preferred_width,mw-48)),
                max(200,min(960,mh-112)))

    def set_panel_mode(self, settings_mode):
        if self.settings_mode == settings_mode or not self.panel:
            return
        self.settings_mode = settings_mode
        self.panel_size = self.desired_panel_size()
        self.panel.set_size_request(*self.panel_size)
        self.set_position(*self.positions.get(self.connector,self.position),use_actual=False)

    def set_position(self, x, y, use_actual=True):
        width,height = self.panel_size
        if use_actual and self.win.get_visible():
            width=max(width,self.panel.get_width()); height=max(height,self.panel.get_height())
        x,y = clamp_position(x,y,*self.monitor_size,width,height)
        self.position = (x,y)
        self.fixed.move(self.panel,x,y)
        self.update_input_region()

    def surface_ready(self, _):
        self.input_rectangle = None
        self.update_input_region()
        GLib.idle_add(self.update_input_region)

    def update_input_region(self):
        if not self.win or not self.panel: return GLib.SOURCE_REMOVE
        surface = self.win.get_surface()
        if surface is None: return GLib.SOURCE_REMOVE
        # Track the real widget hit boxes, but receive clicks across the active
        # layer so an outside left click can dismiss it. The dismissing click is
        # consumed by this surface, never synthesized into the game.
        ox,oy=self.position
        rects=[]
        if self.web and self.widget_regions:
            ok,bounds=self.web.compute_bounds(self.panel)
            if ok and bounds.get_width()>0 and bounds.get_height()>0:
                wx,wy,ww,wh=bounds.get_x(),bounds.get_y(),bounds.get_width(),bounds.get_height()
                vw,vh=self.widget_viewport
                sx,sy=ww/vw,wh/vh
                for x,y,w,h in self.widget_regions:
                    left=max(0,min(ww,x*sx)); top=max(0,min(wh,y*sy))
                    right=max(left,min(ww,(x+w)*sx)); bottom=max(top,min(wh,(y+h)*sy))
                    if right>left and bottom>top:
                        rects.append((ox+math.floor(wx+left),oy+math.floor(wy+top),math.ceil(right-left)+1,math.ceil(bottom-top)+1))
        key=tuple(rects)
        if key != self.input_rectangle:
            width,height=self.monitor_size
            surface.set_input_region(cairo.Region(cairo.RectangleInt(0,0,width,height)))
            self.input_rectangle=key
        return GLib.SOURCE_REMOVE

    def receive_regions(self, payload):
        try:
            data=json.loads(payload)
            vw,vh=data['viewport']
            if not all(type(v) in (int,float) and math.isfinite(v) and 1<=v<=16384 for v in (vw,vh)): return
            regions=data['rects']
            if not isinstance(regions,list) or len(regions)>128: return
            clean=[]
            for r in regions:
                if not isinstance(r,list) or len(r)!=4 or not all(type(v) in (int,float) and math.isfinite(v) and abs(v)<=65536 for v in r): continue
                if r[2]>0 and r[3]>0: clean.append(r)
            self.widget_viewport=(vw,vh)
            self.widget_regions=clean
            self.update_input_region()
        except (ValueError,TypeError,KeyError):
            return

    def inside_panel(self,x,y):
        px,py=self.position
        width,height=self.panel_size
        if self.panel and self.win and self.win.get_visible():
            width=max(width,self.panel.get_width()); height=max(height,self.panel.get_height())
        return px<=x<px+width and py<=y<py+height

    def outside_click_pressed(self,gesture,_n,x,y):
        self.outside_pressed=False
        # All clicks inside the 480px WebView go to APT. JS distinguishes
        # the transparent canvas from real widgets, including settings popovers.
        if self.inside_panel(x,y):
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        self.outside_pressed=True
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def outside_click_released(self,_gesture,_n,_x,_y):
        if self.outside_pressed:
            self.outside_pressed=False
            self.hide()

    def outside_click_cancelled(self,_gesture,_sequence):
        self.outside_pressed=False

    def capture_drag_event(self, kind, button, x, y, state):
        if kind == int(Gdk.EventType.BUTTON_PRESS) and button==1:
            self.drag_candidate=self.inside_panel(x,y)
            if self.drag_candidate:
                self.drag_pointer=(x,y)
                self.drag_origin=self.position
                self.drag_pending=None
            return False
        if kind == int(Gdk.EventType.MOTION_NOTIFY) and self.drag_candidate:
            if not (state & int(Gdk.ModifierType.BUTTON1_MASK)):
                self.finish_drag(); return False
            dx,dy=x-self.drag_pointer[0],y-self.drag_pointer[1]
            if not self.dragging:
                if math.hypot(dx,dy)<8: return False
                self.dragging=True
                self.fixed.set_cursor_from_name('grabbing')
                self.web.evaluate_javascript('window.__agirDragging=true; window.getSelection()?.removeAllRanges();',-1,None,None,None,None,None)
                print('native drag started',flush=True)
            self.drag_pending=(dx,dy)
            if not self.drag_source:
                self.drag_source=GLib.timeout_add(16,self.apply_drag)
            return True
        if kind == int(Gdk.EventType.BUTTON_RELEASE) and button==1:
            if self.dragging:
                self.drag_pending=(x-self.drag_pointer[0],y-self.drag_pointer[1])
                if not self.drag_source: self.apply_drag()
                self.web.evaluate_javascript('setTimeout(()=>{window.__agirDragging=false},120)',-1,None,None,None,None,None)
            self.finish_drag()
            # Forward the release so WebKit does not keep a pressed pointer.
            # The JS bridge suppresses a generated click only during this drag.
            return False
        return False

    def apply_drag(self):
        self.drag_source = 0
        if self.dragging and self.drag_pending:
            dx,dy = self.drag_pending
            self.drag_pending = None
            self.set_position(self.drag_origin[0]+dx,self.drag_origin[1]+dy)
        return GLib.SOURCE_REMOVE

    def finish_drag(self):
        self.drag_candidate = False
        if not self.dragging: return
        if self.drag_source:
            GLib.source_remove(self.drag_source)
            self.apply_drag()
        self.dragging = False
        self.drag_pending = None
        self.fixed.set_cursor_from_name(None)
        if self.connector:
            self.positions[self.connector] = list(self.position)
            try:
                CONFIG_DIR.mkdir(parents=True,exist_ok=True,mode=0o700)
                tmp=POSITION_FILE.with_suffix('.tmp')
                tmp.write_text(json.dumps(self.positions,ensure_ascii=False)+'\n',encoding='utf-8')
                tmp.replace(POSITION_FILE)
            except OSError as exc:
                print(f'Could not save panel position: {exc}',file=sys.stderr,flush=True)
        print(f'panel positioned on {self.connector}: {self.position}',flush=True)

    def show(self):
        if not self.win: return
        if not self.win.get_visible():
            self.choose_monitor()
            Layer.set_keyboard_mode(self.win, Layer.KeyboardMode.ON_DEMAND)
            self.win.present()
            print(f'visible on {self.connector}',flush=True)

    def hide(self):
        if not self.win or not self.win.get_visible(): return
        self.finish_drag()
        self.outside_pressed=False
        Layer.set_keyboard_mode(self.win,Layer.KeyboardMode.NONE)
        self.win.set_visible(False)
        print('hidden (unmapped)',flush=True)

    def close_request(self, _):
        self.hide(); return True

    def key_pressed(self, _controller, keyval, _keycode, _state):
        if keyval == Gdk.KEY_Escape:
            self.hide(); return True
        return False

    def load_changed(self, web, event):
        if event == WebKit.LoadEvent.FINISHED:
            print('local APT page loaded',flush=True)
            self.web.evaluate_javascript("JSON.stringify({origin:location.origin, appChildren:document.getElementById('app')?.childElementCount, bridge:!!window.__agirBridge, readyState:document.readyState})",-1,None,None,None,self.inspect_js,None)

    def check_ui_ready(self):
        if self.web:
            self.web.evaluate_javascript("JSON.stringify({mounted:!!document.getElementById('app')?.childElementCount, bridge:!!window.__agirBridge, background:getComputedStyle(document.querySelector('#overlay-window > div:first-child')||document.body).backgroundColor, body:getComputedStyle(document.body).backgroundColor, widgets:window.__agirRegionCount||0})",-1,None,None,None,self.inspect_js,None)
        return GLib.SOURCE_REMOVE

    def inspect_js(self, web, result, _):
        try: print('UI status:',web.evaluate_javascript_finish(result).to_string(),flush=True)
        except Exception as e: print('UI status check:',e,flush=True)

    def load_failed(self, web, event, uri, error):
        print(f'APT unavailable: {error.message}',file=sys.stderr,flush=True)
        return False

    def on_message(self, _manager, value):
        if self.web is None or not local_page(self.web.get_uri()): return
        kind = value.to_string()
        if kind == 'booted':
            print('bridge injected',flush=True)
        elif kind == 'connected':
            self.ready = True; print('APT WebSocket connected',flush=True)
            GLib.timeout_add(1200,self.check_ui_ready)
        elif kind == 'show':
            print('APT item event received',flush=True); self.show()
        elif kind == 'hide': self.hide()
        elif kind.startswith('open-trade:'):
            uri = kind[len('open-trade:'):]
            if official_trade_url(uri):
                Gio.AppInfo.launch_default_for_uri_async(uri,None,None,self.trade_browser_opened,None)

        elif kind == 'mode:settings': self.set_panel_mode(True)
        elif kind == 'mode:compact': self.set_panel_mode(False)
        elif kind.startswith('regions:'): self.receive_regions(kind[8:])

    def trade_browser_opened(self, _source, result, _data):
        try:
            if Gio.AppInfo.launch_default_for_uri_finish(result):
                print('APT trade browser opened',flush=True)
                self.hide()
        except GLib.Error as e:
            print('APT trade browser launch failed:',e.message,flush=True)

    def decide_policy(self, _view, decision, kind):
        if kind not in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        action = decision.get_navigation_action()
        uri = action.get_request().get_uri()
        if local_page(uri) and kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        decision.ignore()
        if action.is_user_gesture() and urllib.parse.urlsplit(uri).scheme in ('http','https') and not local_page(uri):
            Gio.AppInfo.launch_default_for_uri_async(uri,None,None,None)
        return True

    def create_popup(self, _view, action):
        uri = action.get_request().get_uri()
        if action.is_user_gesture() and urllib.parse.urlsplit(uri).scheme in ('http','https'):
            Gio.AppInfo.launch_default_for_uri_async(uri,None,None,None)
        return None

    def shutdown_overlay(self):
        if self.win:
            self.win.destroy(); self.win = None
        if self.holding:
            self.release(); self.holding = False
        self.quit()

if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        assert local_page(URL)
        assert official_trade_url('https://www.pathofexile.com/trade/search/Standard?q=%7B%7D')
        assert official_trade_url('https://ru.pathofexile.com/api/leagues?type=main')
        assert not official_trade_url('https://www.pathofexile.com.evil.example/trade/search')
        assert not official_trade_url('http://www.pathofexile.com/trade/search')
        assert not official_trade_url('https://user@www.pathofexile.com/trade/search')
        assert not official_trade_url('https://www.pathofexile.com/account')

        assert not local_page('http://127.0.0.1:8584/')
        assert is_poe1_window({'title':'Path of Exile'})
        assert is_poe1_window({'app_id':'steam_app_238960'})
        assert not is_poe1_window({'title':'Path of Exile 2'})
        assert not is_poe1_window({'app_id':'steam_app_2694490','title':'Path of Exile'})
        assert clamp_position(-5,3000,1920,1080,480,960) == (0,120)
        if not Layer.is_supported():
            sys.exit('GTK layer-shell not available on this display.')
        print('APT native overlay: GTK4, WebKitGTK, layer shell, bridge loaded; PoE1 selection and geometry checks PASS.')
    else:
        sys.exit(Overlay().run(sys.argv))
