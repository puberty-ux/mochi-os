#!/usr/bin/python3
"""For the films: a small black sign on the screen with what a command says, again and again. So the picture shows both,
what the desktop says and what the service itself does.  truth_window.py X Y WIDTH TITLE COMMAND

It lies over the windows and takes neither clicks nor keys."""

import ctypes
import subprocess
import sys
import threading
import time

ctypes.CDLL("libgtk4-layer-shell.so.0")
import cairo  # noqa: E402
import gi  # noqa: E402

for name, version in (("Gtk", "4.0"), ("Gdk", "4.0"), ("Gtk4LayerShell", "1.0")):
    gi.require_version(name, version)
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

X, Y, WIDTH, TITLE, COMMAND = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
app = Gtk.Application(application_id="org.mochi.TestTruth")


def start(_app):
    css = Gtk.CssProvider()
    css.load_from_string("window { background: #0b0c0d; border-radius: 10px; } .t { color: #ffe278; font-size: 12px; font-weight: bold; } "
                         ".v { color: white; font-family: monospace; font-size: 15px; }")
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 900)
    win = Gtk.ApplicationWindow(application=app)
    Layer.init_for_window(win)
    Layer.set_namespace(win, "test-truth")
    Layer.set_layer(win, Layer.Layer.OVERLAY)
    for edge, far in ((Layer.Edge.LEFT, X), (Layer.Edge.TOP, Y)):
        Layer.set_anchor(win, edge, True)
        Layer.set_margin(win, edge, far)
    Layer.set_exclusive_zone(win, -1)
    title, value = Gtk.Label(label=TITLE, xalign=0), Gtk.Label(label="", xalign=0)
    title.add_css_class("t")
    value.add_css_class("v")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
    box.append(title)
    box.append(value)
    box.set_size_request(WIDTH - 24, -1)
    win.set_child(box)
    win.connect("map", lambda w: w.get_surface().set_input_region(cairo.Region()))
    win.present()

    def ask():
        while True:
            said = subprocess.run(COMMAND, shell=True, capture_output=True, text=True, check=False).stdout.strip()
            GLib.idle_add(lambda text=said: value.get_label() != text and value.set_label(text) and False)
            time.sleep(.05)
    threading.Thread(target=ask, daemon=True).start()


app.connect("activate", start)
app.run([])
