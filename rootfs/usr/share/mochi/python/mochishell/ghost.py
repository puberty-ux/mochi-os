"""Minimise and restore: a still of the window shrinks and fades into its dock
icon, and grows back out of it.

Hyprland has no minimise. The window itself moves to a hidden workspace; what
flies is a picture of it on a see-through layer that takes no clicks. Without
a graphics card, or with movement off, the window just fades (Hyprland does
that by itself).
"""

from gi.repository import Gdk, GLib, Graphene, Gsk, Gtk

from .common import Edge, Layer, LayerShell, input_area, layer_window
from .ease import SETTLE


class Flyer(Gtk.Widget):
    __gtype_name__ = "MochiFlyer"

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.texture = None
        self.box = (0, 0, 1, 1)
        self.alpha = 0.0
        self.corner = 18

    def do_snapshot(self, snapshot):
        if self.texture is None or self.alpha <= 0:
            return
        area = Graphene.Rect().init(*self.box)
        snapshot.push_opacity(self.alpha)
        clip = Gsk.RoundedRect()
        clip.init_from_rect(area, max(2, self.corner * self.box[2] / max(1, self.wide)))
        snapshot.push_rounded_clip(clip)
        snapshot.append_scaled_texture(self.texture, Gsk.ScalingFilter.LINEAR, area)
        snapshot.pop()
        snapshot.pop()


class Ghost:
    def __init__(self, shell):
        self.shell = shell
        self.win = None
        self.flyer = None
        self.stills = {}               # address -> (texture, rect): to grow back from
        self.done = None
        shell.hub.on("windows", self.forget)

    @property
    def possible(self):
        """Smooth only with a graphics card; without one a plain fade is better."""
        return self.shell.moves("windows") and not self.shell.theme.low and self.shell.has_gpu

    def _ensure(self):
        if self.win is not None:
            return
        self.win = layer_window(self.shell.app, "mochi-ghost", Layer.OVERLAY,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], exclusive=-1)
        self.flyer = Flyer()
        self.win.set_child(self.flyer)
        self.win.connect("map", lambda *_: input_area(self.win, [(0, 0, 1, 1)]))

    def fly(self, texture, start, end, monitor, away, done=None):
        """Move `texture` from rect `start` to rect `end` (screen px) in 340 ms."""
        self._ensure()
        LayerShell.set_monitor(self.win, monitor)
        self.flyer.texture = texture
        self.flyer.wide = max(start[2], end[2])
        self.flyer.box, self.flyer.alpha = start, 1.0 if away else 0.0
        self.win.present()
        length = self.shell.time(340, "windows") * 1000
        began = [0]

        def tick(_w, _clock):
            now = GLib.get_monotonic_time()
            if not began[0]:
                began[0] = now
            t = min(1.0, (now - began[0]) / max(1, length))
            p = SETTLE(t)
            self.flyer.box = tuple(a + (b - a) * p for a, b in zip(start, end))
            self.flyer.alpha = 1 - p ** 1.6 if away else min(1.0, .25 + p)
            self.flyer.queue_draw()
            if t < 1:
                return GLib.SOURCE_CONTINUE
            if done:
                done()
            GLib.timeout_add(0 if away else 70, self.hide)
            return GLib.SOURCE_REMOVE
        self.flyer.add_tick_callback(tick)

    def hide(self):
        if self.win is not None:
            self.win.set_visible(False)
            self.flyer.texture = None
            self.shell.tidy()
        return False

    def forget(self, st):
        """Pictures of windows that were closed meanwhile."""
        there = {c["address"] for c in st.get("clients", [])}
        for address in [a for a in self.stills if a not in there]:
            del self.stills[address]

    @staticmethod
    def icon_box(spot, rect):
        """The window's shape at icon size, around the middle of its dock icon."""
        x, y = spot
        wide = 40
        high = wide * rect[3] / max(1, rect[2])
        return x - wide / 2, y - high / 2, wide, high

    def keep(self, address, data, rect):
        try:
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
        except GLib.Error:
            return None
        self.stills[address] = (texture, rect)
        while len(self.stills) > 12:
            self.stills.pop(next(iter(self.stills)))
        return texture
