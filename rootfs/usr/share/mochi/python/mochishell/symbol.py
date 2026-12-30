"""Status icons that move when what they show changes: the Wi-Fi fills up, the bell swings, the moon rises.

At rest an icon is GTK's own picture of it, exactly as everywhere else, and nothing is counted or drawn. While it
changes, it is put together from those same pictures: seen through windows that move (the arcs of the Wi-Fi, a slash
that is drawn), or as a whole turned, shifted and grown. So every icon has one drawing, and what stands still is that.

GTK can also play animated SVG files (Gtk.Svg). Tried for this, see docs/repair/PHASE5-REPORT.md: it costs the same, but
such a file has its speed and its states written into it. This follows the Motion settings, and a slider.

All places are in the units of the drawings: a square of 256.
"""

import math

from gi.repository import Graphene, Gsk, Gtk

import mochi_icons

from .common import icon, set_icon
from .ease import DRAW, GLIDE, LEAVE, SETTLE, SWAP, Tween

UNITS = 256
FULL = 212                              # a circle around the Wi-Fi's foot that holds all of it
LONG = 126                              # one around the sun that holds its rays
ROUND, PULSE = 1_250_000, 620_000       # microseconds: once around while something is under way; one call for Bluetooth devices


def rect(x, y, w, h):
    return Graphene.Rect().init(x, y, w, h)


def spot(x, y):
    return Graphene.Point().init(x, y)


def part(t, start, end):
    """How far the stretch from start to end is done, when the whole is at t (all 0 to 1)."""
    return min(1.0, max(0.0, (t - start) / (end - start)))


# ---------------------------------------------------------------- icons that turn into each other
class Kind:
    """Icons that share their parts. `aims` says where every part belongs for one of them, `draw` puts them together
    wherever they are now. Going from one to the other, each part glides, from wherever it is."""

    lasts = {}                          # part -> milliseconds
    waits = {}                          # part -> how long the others get before it appears

    @staticmethod
    def aims(_name):
        return {}

    @staticmethod
    def under_way(_since):
        """Where the parts are while something is under way, microseconds after it began."""
        return {}

    @staticmethod
    def draw(pen, _at):
        pen.show(pen.name)


class Slashed(Kind):
    """X and X-slash: the slash is drawn, or taken away again."""
    lasts = {"slash": 320}

    @staticmethod
    def aims(name):
        return {"slash": UNITS if name.endswith("-slash") else 0}

    @staticmethod
    def draw(pen, at):
        plain = pen.name.removesuffix("-slash")
        pen.show(plain + "-slash", right=at["slash"])
        pen.show(plain, left=at["slash"])


class Wifi(Kind):
    """The fan fills from its foot, as far as the signal reaches. A slash (off) comes from the left, a cross (not
    connected) from the right."""
    lasts = {"fill": 420, "slash": 320, "cross": 300}

    @staticmethod
    def aims(name):
        return {"fill": {"none": 0, "low": 76, "medium": 124}.get(name[5:], FULL), "slash": UNITS if name == "wifi-slash" else 0,
                "cross": 116 if name == "wifi-x" else 0}

    @staticmethod
    def once(since):
        """Once around: it fills up, and what has filled up fades."""
        t = since % ROUND / ROUND
        return FULL * SWAP(part(t, 0, .72)), 1 - part(t, .74, 1)

    @staticmethod
    def under_way(since):
        fill, faint = Wifi.once(since)
        return {"fill": fill, "faint": faint}

    @staticmethod
    def draw(pen, at):
        left = at["slash"]
        right = max(left, UNITS - at["cross"])
        pen.show("wifi-slash", right=left)
        pen.show("wifi-x", left=right)
        pen.show("wifi-none", left, right)
        # A little smaller: its soft edge would come on top of the frame's, and the icon would look bolder while it moves.
        pen.show("wifi-high", left, right, inside=(128, 128 + 92 / .94, at["fill"] / .94), size=.94, about=(128, 128), alpha=at.get("faint", 1))


class Speaker(Kind):
    """Louder: the waves spread. Muted: they are gone, and the cross appears in their place."""
    lasts = {"waves": 260, "cross": 220}
    waits = {"cross": 90}

    @staticmethod
    def aims(name):
        return {"waves": {"low": 70, "high": 132}.get(name[8:], 0), "cross": 1 if name == "speaker-x" else 0}

    @staticmethod
    def draw(pen, at):
        pen.show("speaker-none")
        pen.show("speaker-high", left=170, inside=(150, 128, at["waves"]))
        pen.show("speaker-x", inside=(216, 128, 47), size=.4 + .6 * at["cross"], about=(216, 128), alpha=at["cross"])


class Battery(Kind):
    """The charge glides. Plugged in, the light comes in from the left, and the bolt with it."""
    lasts = {"charge": 520, "plug": 480, "alarm": 260}

    @staticmethod
    def aims(name):
        return {"charge": {"full": 200, "high": 152, "medium": 112, "low": 72, "charging": 200}.get(name[8:], 36),
                "plug": UNITS if name == "battery-charging" else 0, "alarm": 1 if name == "battery-warning" else 0}

    @staticmethod
    def draw(pen, at):
        plug, quiet = at["plug"], 1 - at["alarm"]
        pen.show("battery-charging", right=plug)
        pen.show("battery-empty", plug, alpha=quiet)
        pen.show("battery-full", plug, inside=(36, 80, at["charge"] - 36, 96), alpha=quiet)      # only what is in the frame
        pen.show("battery-warning", plug, alpha=at["alarm"])


class Bluetooth(Kind):
    """On, off (a slash), connected (a dot on each side)."""
    lasts = {"slash": 320, "dots": 260}
    waits = {"dots": 120}
    DOTS = 56, 208                       # how far across they are; both are 16 big and in the middle of the height

    @staticmethod
    def aims(name):
        return {"slash": UNITS if name == "bluetooth-slash" else 0, "dots": 1 if name == "bluetooth-connected" else 0}

    @staticmethod
    def under_way(since):
        return {"pulse": min(1.0, since % 1_000_000 / PULSE)}

    @classmethod
    def draw(cls, pen, at):
        pen.show("bluetooth-slash", right=at["slash"])
        pen.show("bluetooth", left=at["slash"])
        out = at.get("pulse", 0)             # dots that leave the sign, outwards
        for x in cls.DOTS:
            only = {"inside": (x, 128, 20), "about": (x, 128)}
            pen.show("bluetooth-connected", size=at["dots"], alpha=min(1, at["dots"] * 2), **only)
            if out:
                away = (1 if x > 128 else -1) * (30 * GLIDE(out) - 10)
                pen.show("bluetooth-connected", size=.5 + .5 * GLIDE(out), alpha=1 - out, move=(away, 0), **only)


class Shield(Kind):
    """A VPN that is on: its check mark is drawn."""
    lasts = {"check": 360}

    @staticmethod
    def aims(name):
        return {"check": 184 if name == "shield-check" else 72}

    @staticmethod
    def under_way(since):
        return {"check": 72 + 112 * DRAW(part(since % ROUND / ROUND, 0, .5))}

    @staticmethod
    def draw(pen, at):
        pen.show("shield-check", right=at["check"])
        pen.show("shield", left=at["check"])


class Sun(Kind):
    """The rays are as long as the screen is bright."""
    lasts = {"rays": 160}

    @staticmethod
    def aims(_name):
        return {"rays": LONG}

    @staticmethod
    def draw(pen, at):
        pen.show("sun", inside=(128, 128, at["rays"]))


def kind_of(name):
    for start, kind in (("wifi-", Wifi), ("speaker-", Speaker), ("battery-", Battery), ("bluetooth", Bluetooth), ("shield", Shield)):
        if name.startswith(start):
            return kind
    if name.removesuffix("-slash") in ("bell", "microphone", "network"):
        return Slashed
    return Sun if name == "sun" else Kind


def related(old, new):
    """Can the one turn into the other?"""
    kind = kind_of(new)
    return kind is not Kind and kind is kind_of(old) and (
        kind is not Slashed or old.removesuffix("-slash") == new.removesuffix("-slash"))


# ---------------------------------------------------------------- what an icon does as a whole
class Pose:
    """One copy of the icon: shifted, turned and grown around a point, fainter."""

    def __init__(self, move=(0, 0), turn=0.0, about=(128, 128), size=1.0, alpha=1.0, name=None):
        self.move, self.turn, self.about, self.size, self.alpha, self.name = move, turn, about, size, alpha, name


def ring(t, k):
    """The bell swings, less and less."""
    return [Pose(turn=17 * k * math.sin(t * 5 * math.pi) * (1 - t) ** 1.6, about=(128, 26))]


def take_off(t, k):
    """Out at the top right, and in again from the bottom left. (Airplane, rocket.)"""
    out, back = LEAVE(part(t, 0, .42)), 1 - GLIDE(part(t, .40, 1))
    return [Pose((236 * out, -236 * out))] if t < .41 else [Pose((-236 * back, 236 * back))]


def land(t, k):
    """From the top left, nose up, onto its place."""
    way = 1 - GLIDE(part(t, .16, 1))
    if t < .16:
        return [Pose(alpha=1 - t / .16)]
    return [Pose((-120 * way, -76 * way), 26 * k * way, alpha=min(1, 1.35 * (1 - way)))]


def launch(t, k):
    """It crouches and trembles, then it is off."""
    ready = part(t, 0, .3)
    if ready < 1:
        low = 16 * k * SETTLE(ready)
        shake = 5 * k * math.sin(ready * 7 * math.pi) * ready
        return [Pose((-low + shake, low + shake))]
    low = 16 * k * (1 - part(t, .3, .4))
    return [Pose((p.move[0] - low, p.move[1] + low)) for p in take_off(part(t, .3, 1), k)]


def sink(t, k):
    """The engine is off: a small way down, and still."""
    low = 30 * k * math.sin(math.pi * GLIDE(t)) * (1 - t)
    return [Pose((-low, low))]


def rise(t, k):
    """The old moon goes down on the right, the new one comes up on the left."""
    centre = (128, 400)
    return [Pose(turn=78 * LEAVE(part(t, 0, .5)), about=centre), Pose(turn=-78 * (1 - GLIDE(part(t, .3, 1))), about=centre)]


def fall(t, k):
    return [Pose(turn=-p.turn, about=p.about) for p in rise(t, k)]


def turn_over(t, k):
    return [Pose(turn=360 * SWAP(t))]


def turn_back(t, k):
    return [Pose(turn=-360 * SWAP(t))]


def alarm(t, k):
    """A battery that is almost empty shakes its head."""
    return [Pose((22 * k * math.sin(t * 6 * math.pi) * (1 - t), 0))]


ACTS = {                                     # what -> its movement and how long that takes
    "ring": (ring, 1000), "take off": (take_off, 820), "land": (land, 560), "launch": (launch, 1050), "sink": (sink, 520),
    "rise": (rise, 820), "fall": (fall, 820), "over": (turn_over, 640), "back": (turn_back, 640), "alarm": (alarm, 520)}
LEAVES = take_off, launch, rise, fall        # out of its place and in again: seen only there, like through a window

# An icon that is always the same picture does something when its switch goes on, and something else when it goes off.
SWITCHED = {"airplane-tilt": ("take off", "land"), "rocket-launch": ("launch", "sink"), "moon": ("rise", "fall"),
            "circle-half": ("over", "back")}

# One icon makes way for another: how the new one arrives. (turned by, around, shifted by)
ARRIVES = {"gauge": (-70, (128, 176), (0, 0)), "leaf": (50, (48, 208), (0, 0)), "lightning": (0, (128, 128), (0, -110))}
CHANGE = 420


def swap(old, new):
    def way(t, k):
        turn, about, (dx, dy) = ARRIVES.get(new, (0, (128, 128), (0, 0)))
        come, rest = GLIDE(part(t, .22, 1)), 1 - GLIDE(part(t, .22, 1))
        return [Pose(size=1 - .45 * LEAVE(part(t, 0, .4)), alpha=1 - part(t, 0, .36), name=old),
                Pose((dx * rest * k, dy * rest * k), turn * rest * k, about, .7 + .3 * come, min(1, come * 1.6))]
    return way


# ---------------------------------------------------------------- the widget
class Symbol(Gtk.Widget):
    """An icon in the bar, on a switch or beside a slider, in the text colour around it."""

    __gtype_name__ = "MochiSymbol"

    def __init__(self, shell, name, size=None, line=False):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, accessible_role=Gtk.AccessibleRole.IMG)
        self.shell, self.line = shell, line
        self.image = icon(name, size, line)         # what it is at rest
        self.image.set_parent(self)
        self._become(name)
        self.act = None                             # what it does as a whole (see ACTS) …
        self.acted, self.lasts = None, 1            # … since when, and how long. None: from the next picture on
        self.sends, self.sent = False, None         # the Bluetooth sign sends something out
        self.under_way = False                      # something is, a network is being joined …
        self.busy, self.since = False, None         # … and shown to be: since when
        self.now = 0                                # microseconds, as the pictures count them
        self.ticking = 0
        self.pictures = {}
        self.connect("map", lambda w: w._work(w.under_way))
        self.connect("unmap", lambda w: w._stop())
        self.connect("destroy", lambda w: w.image.unparent())

    # ---- what the desktop asks for
    def show(self, name, busy=False):
        """What it shows now. busy: something is under way, a network is being joined: the only movement that goes on,
        and only as long as that."""
        self.under_way = busy
        self._work(busy)
        if name == self.name:
            return
        old = self.name
        set_icon(self.image, name, self.line)
        if not self.moves:
            self._stop()
            self._become(name)
        elif not related(old, name):
            self._become(name)
            self._do(swap(old, name), CHANGE)
        else:
            self.name = name
            self._head_for(self.kind.aims(name))
            if name == "battery-warning":
                self.do("alarm")
            elif (old, name) == ("bell-slash", "bell"):
                self.do("ring")
            elif (old, name) == ("bluetooth-slash", "bluetooth"):
                self.sends, self.sent = True, None

    def switched(self, on):
        """Its switch was off and is on now, or the other way round."""
        if self.name in SWITCHED:
            self.do(SWITCHED[self.name][0 if on else 1])

    def do(self, what):
        if self.moves:
            self._do(*ACTS[what])

    def follow(self, value):
        """The sun, as bright as the screen (0 to 1)."""
        self._head_for({"rays": 92 + 34 * value})
        self.queue_draw()

    # ---- moving
    @property
    def moves(self):
        return self.get_mapped() and self.shell.moves("icons")

    def _time(self, base):
        return max(1, self.shell.time(base, "icons"))

    def _become(self, name):
        self.name, self.kind = name, kind_of(name)
        self.aims = self.kind.aims(name)            # where every part belongs
        self.parts = {key: Tween(value) for key, value in self.aims.items()}
        self.starting = {}                          # parts that set out with the next picture

    def _head_for(self, aims):
        for key, value in aims.items():
            if self.aims[key] == value:
                continue
            self.aims[key] = value
            if self.moves:
                self.starting[key] = self._time(self.kind.lasts[key]), self.kind.waits.get(key, 0) if value else 0
                self._wake()
            else:
                self.parts[key].set(value)

    def _do(self, way, length):
        self.act, self.acted, self.lasts = way, None, self._time(length) * 1000
        self._wake()

    def _work(self, on):
        on = on and self.moves
        if on == self.busy:
            return
        if on:
            self._wake()
        elif self.kind is Wifi and self.since:
            fill, faint = Wifi.once(self.now - self.since)      # from where it is now
            self.parts["fill"].set(fill if faint > .5 else 0)
            self.starting["fill"] = self._time(260), 0
        self.busy, self.since = on, None

    def _wake(self):
        if not self.ticking:
            self.ticking = self.add_tick_callback(self._tick)

    def _tick(self, _widget, clock):
        """Movements begin with a picture, not between two: a busy PC would skip their first part."""
        if not self.shell.moves("icons"):
            self.ticking = 0                        # movement was switched off meanwhile
            self._stop()
            self.queue_draw()
            return False
        self.now = now = clock.get_frame_time()
        for key, (length, wait) in self.starting.items():
            self.parts[key].go(self.aims[key], length, now + self.shell.time(wait, "icons") * 1000, DRAW)
        self.starting = {}
        self.acted = self.acted or now
        self.sent = self.sent or now
        self.since = self.since or now
        if self.act and now >= self.acted + self.lasts:
            self.act = None
        if self.sends and now >= self.sent + PULSE:
            self.sends = False
        self.queue_draw()
        if self.act or self.sends or self.busy or any(p.busy(now) for p in self.parts.values()):
            return True
        self.ticking, self.pictures = 0, {}
        return False

    def _stop(self):
        """Out of sight, or not to move any more: everything is where it belongs. (What still waited for the next
        picture would wait forever.)"""
        if self.ticking:
            self.remove_tick_callback(self.ticking)
            self.ticking = 0
        for key, value in self.aims.items():
            self.parts[key].set(value)
        self.act, self.sends, self.busy, self.starting, self.pictures = None, False, False, {}, {}

    # ---- drawing
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_measure(self, orientation, for_size):
        return self.image.measure(orientation, for_size)

    def do_size_allocate(self, width, height, _baseline):
        self.image.allocate(width, height, -1, None)

    def do_snapshot(self, s):
        if not self.ticking and self.aims.get("rays", LONG) >= LONG:
            self.snapshot_child(self.image, s)
            return
        now = self.now
        at = {key: tween.at(now) for key, tween in self.parts.items()}
        if self.busy:
            at.update(self.kind.under_way(now - (self.since or now)))
        elif self.sends:
            at["pulse"] = (now - (self.sent or now)) / PULSE
        poses = self.act(min(1.0, (now - (self.acted or now)) / self.lasts), self.shell.theme.motion["strength"]) if self.act else [Pose()]
        size = min(self.get_width(), self.get_height())
        s.save()
        s.scale(size / UNITS, size / UNITS)
        if self.act in LEAVES:
            s.push_clip(rect(0, 0, UNITS, UNITS))
        for p in poses:
            if p.alpha <= 0:
                continue
            s.save()
            s.translate(spot(p.about[0] + p.move[0], p.about[1] + p.move[1]))
            s.rotate(p.turn)
            s.scale(p.size, p.size)
            s.translate(spot(-p.about[0], -p.about[1]))
            if p.alpha < 1:
                s.push_opacity(p.alpha)
            pen = Pen(self, s, p.name or self.name, fine=bool(p.turn) or p.size != 1)
            kind = kind_of(pen.name)
            kind.draw(pen, kind.aims(pen.name) if p.name else at)
            if p.alpha < 1:
                s.pop()
            s.restore()
        if self.act in LEAVES:
            s.pop()
        s.restore()

    def picture(self, name, fine):
        """GTK's picture of an icon; twice as fine for one that is turned or gets another size."""
        size = min(self.get_width(), self.get_height()) * (2 if fine else 1)
        if (name, size) not in self.pictures:
            theme = Gtk.IconTheme.get_for_display(self.get_display())
            self.pictures[name, size] = theme.lookup_icon(mochi_icons.symbol(name, self.line), None, size, self.get_scale_factor(),
                                                          Gtk.TextDirection.LTR, Gtk.IconLookupFlags.FORCE_SYMBOLIC)
        return self.pictures[name, size]


class Pen:
    """Draws one copy of the icon, piece by piece."""

    def __init__(self, symbol, snapshot, name, fine):
        self.symbol, self.s, self.name, self.fine = symbol, snapshot, name, fine
        self.colour = symbol.image.get_color()
        surface = symbol.get_native().get_surface()
        self.pixel = UNITS / min(symbol.get_width(), symbol.get_height()) / (surface.get_scale() if surface else 1)

    def border(self, x, over):
        """Where a picture ends and the next one goes on. If both were soft there it would show as a line. So it lies
        between two pixels, and where the icon is turned the pictures overlap."""
        if not 0 < x < UNITS:
            return min(UNITS, max(0, x))
        return x + over * self.pixel if self.fine else round(x / self.pixel) * self.pixel

    def show(self, name, left=0, right=UNITS, inside=None, size=1.0, about=None, alpha=1.0, move=(0, 0)):
        """A picture, as far as it can be seen: between left and right, and inside a circle (x, y, radius) or a box (x, y,
        width, height) that grows with it."""
        left, right = self.border(left, -.6), self.border(right, .6)
        if right <= left or alpha <= 0 or size <= 0 or inside and min(inside) <= 0:
            return
        s, pops = self.s, 0
        s.save()
        if move != (0, 0):
            s.translate(spot(*move))
        if left > 0 or right < UNITS:
            s.push_clip(rect(left, 0, right - left, UNITS))
            pops += 1
        if size != 1:
            s.translate(spot(about[0] * (1 - size), about[1] * (1 - size)))
            s.scale(size, size)
        if inside:
            if len(inside) == 4:
                s.push_clip(rect(*inside))
            else:
                x, y, r = inside
                around = Gsk.RoundedRect()
                around.init_from_rect(rect(x - r, y - r, 2 * r, 2 * r), r)
                s.push_rounded_clip(around)
            pops += 1
        if alpha < 1:
            s.push_opacity(alpha)
            pops += 1
        self.symbol.picture(name, self.fine or size != 1).snapshot_symbolic(s, UNITS, UNITS, [self.colour])
        for _ in range(pops):
            s.pop()
        s.restore()
