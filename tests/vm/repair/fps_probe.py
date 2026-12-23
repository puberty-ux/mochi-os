#!/usr/bin/env python3
"""How smooth is the screen? A 4 px dot asks for a new picture all the time and notes when
the compositor shows one. Prints JSON after SECONDS:  python3 fps_probe.py 6

Works on any Mochi PC too (Hyprland or the safe session), in a terminal, while you use the desktop.
"""
import ctypes
import json
import statistics
import sys

ctypes.CDLL("libgtk4-layer-shell.so.0")
import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402


class Dot(Gtk.Widget):
    __gtype_name__ = "MochiFpsDot"
    times = []

    def do_snapshot(self, snapshot):
        colour = Gdk.RGBA()
        colour.red = colour.green = colour.blue = .5 + .01 * (len(self.times) % 2)
        colour.alpha = 1
        snapshot.append_color(colour, Graphene.Rect().init(0, 0, self.get_width(), self.get_height()))


def report():
    gaps = sorted((b - a) / 1000 for a, b in zip(Dot.times, Dot.times[1:]))
    if len(gaps) < 5:
        print(json.dumps({"frames": len(gaps)}))
        return
    at = lambda share: round(gaps[min(len(gaps) - 1, int(len(gaps) * share))], 1)  # noqa: E731
    print(json.dumps({"fps": round(1000 / statistics.mean(gaps), 1), "median_ms": at(.5), "p95_ms": at(.95), "p99_ms": at(.99),
                      "worst_ms": round(gaps[-1], 1), "late_over_25ms": sum(g > 25 for g in gaps), "frames": len(gaps)}))


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    app = Gtk.Application(application_id="org.mochi.FpsProbe")

    def go(app):
        win = Gtk.Window(application=app)
        Layer.init_for_window(win)
        Layer.set_namespace(win, "mochi-fps-probe")
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_exclusive_zone(win, -1)
        Layer.set_anchor(win, Layer.Edge.BOTTOM, True)
        Layer.set_anchor(win, Layer.Edge.LEFT, True)
        dot = Dot()
        dot.set_size_request(4, 4)
        win.set_child(dot)

        def tick(widget, clock):
            Dot.times.append(clock.get_frame_time())
            widget.queue_draw()
            return True
        dot.add_tick_callback(tick)
        win.present()
        GLib.timeout_add(int(seconds * 1000), lambda: (report(), app.quit()) and False)
    app.connect("activate", go)
    app.run([])


if __name__ == "__main__":
    main()
