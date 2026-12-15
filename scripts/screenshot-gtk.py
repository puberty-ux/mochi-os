#!/usr/bin/python3
"""Screenshot a Mochi GTK app headlessly: scripts/screenshot-gtk.py APP OUT.png [SECONDS] [WIDTHxHEIGHT]

Loads the app's script, opens its window, waits, then renders the window
with GTK's own cairo renderer into a PNG (no screen grabbing). Needs any
Wayland display, e.g. a headless Weston. Set MOCHI_SHOT_DARK=1 for dark mode.
MOCHI_SHOT_DO="python code" runs 2 s after the window opens, with `win` set
(e.g. to type into the chat box), before the screenshot is taken.
"""

import importlib.machinery
import importlib.util
import os
import sys

app_path, out = sys.argv[1], sys.argv[2]
delay = float(sys.argv[3]) if len(sys.argv) > 3 else 8
size = sys.argv[4] if len(sys.argv) > 4 else ""

loader = importlib.machinery.SourceFileLoader("mochi_app", app_path)
spec = importlib.util.spec_from_loader("mochi_app", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)

from gi.repository import Adw, GLib, Gsk, Gtk  # noqa: E402  (loaded by the app)


def shoot(app):
    win = app.get_active_window()
    w, h = win.get_width(), win.get_height()
    paintable = Gtk.WidgetPaintable.new(win)
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    renderer = Gsk.CairoRenderer()
    renderer.realize_for_display(win.get_display())
    renderer.render_texture(node, None).save_to_png(out)
    renderer.unrealize()
    print(f"saved {out} ({w}x{h})")
    app.quit()
    return False


app = mod.App()
if os.environ.get("MOCHI_SHOT_DARK"):
    app.connect("startup", lambda *_: Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK))


def on_activate(a):
    win = a.get_active_window()
    if win and size:
        w, h = (int(x) for x in size.split("x"))
        win.set_default_size(w, h)
    if os.environ.get("MOCHI_SHOT_DO"):
        def act():
            exec(os.environ["MOCHI_SHOT_DO"], {"win": a.get_active_window(), "GLib": GLib})
            return False
        GLib.timeout_add(2000, act)
    GLib.timeout_add(int(delay * 1000), shoot, a)


app.connect_after("activate", on_activate)
sys.exit(app.run(sys.argv[:1]))
