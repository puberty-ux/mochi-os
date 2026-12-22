"""Which way of asking for blur works with this GTK and this Hyprland?"""
import ctypes
import sys
ctypes.CDLL("libgtk4-layer-shell.so.0")
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as L

app = Gtk.Application(application_id="org.mochi.BlurTest")
CSS = """
window.t { background: transparent; }
.p { border-radius: 24px; padding: 20px; color: #000; margin: 40px; background: rgba(216,218,222,0.45);
     box-shadow: 0 20px 40px rgba(0,0,0,0.4); min-width: 200px; min-height: 120px; }
.a { backdrop-filter: blur(12px); }
"""


def go(app):
    css = Gtk.CssProvider()
    css.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
    for i, cls in enumerate(("a", "b")):
        w = Gtk.Window(application=app)
        w.add_css_class("t")
        L.init_for_window(w)
        L.set_namespace(w, "blurtest-" + cls)
        L.set_layer(w, L.Layer.OVERLAY)
        L.set_anchor(w, L.Edge.LEFT, True)
        L.set_anchor(w, L.Edge.TOP, True)
        L.set_margin(w, L.Edge.LEFT, 200 + 420 * i)
        L.set_margin(w, L.Edge.TOP, 160)
        b = Gtk.Box()
        b.append(Gtk.Label(label=("backdrop-filter" if cls == "a" else "layer rule only") + "\n" + sys.argv[1]))
        b.add_css_class("p")
        b.add_css_class(cls)
        w.set_child(b)
        w.present()
    GLib.timeout_add_seconds(int(sys.argv[2]), app.quit)


app.connect("activate", go)
app.run([])
