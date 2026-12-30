"""Minimise and restore: a window flies into its icon in the dock, and out of it again.

Hyprland has no minimise. The window itself waits on a hidden workspace, and Hyprland keeps with it where it
belongs (hypr/windows.lua). What flies is a picture of it (flight.py), on a see-through sheet over the screen
that takes no clicks:

  away   the picture lies down exactly over the window; then the window goes, and the picture flies
  back   the window goes to its place first, so the others make room, but it can't be seen yet; the picture
         flies there; the window appears under it, and the picture goes

What is wanted can change at any moment: the picture turns round where it is. And whatever happens to the picture,
the window does what was wanted: without one (it can't be taken, no graphics card, movement off) it just fades.
"""

import sys

from gi.repository import Gdk, GLib, Graphene, Gtk

import mochi_hypr
import mochi_look
import mochi_theme

from . import flight, services
from .common import Edge, Layer, input_area, layer_window
from .ease import Tween
from .overview import still

SHOW = mochi_look.APPEAR                  # ms: so long Hyprland takes to show a window that has arrived
SPARE, GO = 34, 50                        # two pictures later its picture goes
PATIENCE = 700                            # ms: a picture that isn't there by then won't be waited for
IDLE = 10                                 # seconds that the sheet over the screen is kept for the next flight
FRAME, STRIDE = 16_000, 40_000            # microseconds: one picture, and what one may skip of the way
LOADING, SPARE_TIME = 1_000_000, 250_000  # a flight waits for late pictures: so long for the first, so long for all the others


def look(address):
    """A window as it is now, its screen, and a picture of it. (On a thread.)"""
    client = next((c for c in mochi_hypr.clients() if c["address"] == address), None)
    screen = client and next((m for m in mochi_hypr.monitors() if m["id"] == client["monitor"]), None)
    if screen is None:
        raise mochi_hypr.HyprError("That window is gone")
    return client, screen, photo(client, screen["scale"])


def photo(client, scale):
    """The picture (a Gdk.Texture), or None."""
    try:
        import mochi_still                  # not before the first window is minimised: it takes room
        try:
            wide, high, row, form, data = mochi_still.take(client["id"], hold=lambda: mochi_hypr.hold(client["address"]))
        except (mochi_still.NoPicture, mochi_hypr.HyprError) as err:       # there is none (grim would get none either, and crash)
            print(f"mochi-shell: no picture of a window: {err}", file=sys.stderr)
            return None
        return Gdk.MemoryTexture.new(wide, high, getattr(Gdk.MemoryFormat, form), GLib.Bytes.new(data), row)
    except Exception as err:  # noqa: BLE001 - whatever it is, there is another way
        print(f"mochi-shell: no picture of a window: {err!r}; asking grim", file=sys.stderr)
    data = still(client["id"], scale)
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)) if data else None


class Flight:
    """One window between its place (0) and its icon (1)."""

    def __init__(self, ghost, client, home):
        self.ghost, self.shell = ghost, ghost.shell
        self.address, self.key = client["address"], self.shell.icon_key(client)
        self.home = home                    # is it to be at its place in the end, or in the dock?
        self.told = not home                # where Hyprland has it now
        self.asking = False                 # … or is about to: an answer is on its way
        self.way = Tween(1.0 if home else 0.0)
        self.starts = False                 # it starts to move, or turns round, with the next picture
        self.box = None                     # its place on the screen
        self.before = None                  # when that changes on the way: the old one, and how far it was then
        self.client = self.texture = self.card = None
        self.failed = False                 # there won't be a picture
        self.overtime = False               # it is here, but being drawn for the first time takes long
        self.drawn = 0                      # how many pictures of it have been on the screen
        self.last, self.spare = 0, LOADING  # when the one before was drawn; how much longer it may take
        self.bare = not home                # the window itself can be seen under its picture
        self.landing, self.down = False, 0  # it is at its place; since then the window appears
        self.sky = None
        self.guard = GLib.timeout_add(PATIENCE, self._impatient)

    # ---- what is wanted
    def turn(self, home):
        if home == self.home:
            return
        self.home = home
        self.bare = self.bare or bool(self.down)
        self.landing, self.down = False, 0
        if self.card is None and not self.asking and home == self.told:
            self.finish()                   # nothing has happened yet

    def finish(self):
        """It isn't needed any more."""
        if self.guard:
            GLib.source_remove(self.guard)
            self.guard = 0
        if self.ghost.flights.get(self.address) is self:
            del self.ghost.flights[self.address]
        if self.sky is not None:
            self.sky.drop(self)
            self.sky = None
        self.landing = False
        self.texture = self.card = None

    def _impatient(self):
        """Its picture has to be here by now. Until it is on the screen it may take as long again: the first flight of
        a session has to load the graphics card's programs."""
        self.guard = 0
        if self.card is not None and self.drawn < 2 and not self.overtime:
            self.overtime = True
            self.guard = GLib.timeout_add(PATIENCE, self._impatient)
        elif self.card is None or self.drawn < 2:
            self.give_up()
        return False

    def give_up(self):
        """No picture: the window does without."""
        self.failed = True
        if self.asking:
            return                          # as soon as Hyprland has answered
        self.finish()
        if self.home:
            self.shell.safely(mochi_hypr.restore, self.address)
        elif self.told:
            self.shell.safely(mochi_hypr.minimise, self.address)

    # ---- its picture and its place
    def pictured(self, found, error):
        if self.sky is None:
            return                          # it is over
        self.client, screen, self.texture = found or (None, None, None)
        if self.texture is None:
            print(f"mochi-shell: a window goes without its picture{f': {error}' if error else ''}", file=sys.stderr)
            self.give_up()
        elif self.home:
            self.ask()                      # to its place: then we know where that is
        else:
            x, y, w, h = self.client["rect"]
            self.box = x - screen["x"], y - screen["y"], w, h
            self.ready()

    def ready(self):
        """Its picture and its place: both are here."""
        self.card = self.ghost.card(self)
        self.texture = None
        self.starts = self.told and self.home
        self.sky.wake()

    # ---- Hyprland
    def ask(self):
        self.asking, home = True, self.home
        # The picture has this long to arrive; then Hyprland shows the window all the same.
        patience = PATIENCE + 800 + round(2 * self.shell.time(flight.POUR[0], "windows"))
        services.run_bg(mochi_hypr.restore if home else mochi_hypr.minimise, self.address, patience if home else True,
                        done=lambda place, error: self.answered(home, place, error))

    def answered(self, home, place, error):
        self.asking = False
        if error:                           # usually: the window was closed meanwhile
            print(f"mochi-shell: {'restore' if home else 'minimise'}: {error}", file=sys.stderr)
            self.finish()
            return
        self.told, self.bare = home, False
        if self.sky is None and not self.failed:
            return                          # it is over
        if self.failed or home and place is None:
            self.give_up()                  # (None: Hyprland did it the simple way, there is nothing to wait for)
            return
        if home:
            *box, screen = place
            if self.box is not None and tuple(box) != self.box:
                self.before = self.box, max(.001, self.way.at(self.sky.now()))
            self.box = tuple(box)
            self.ghost.over(self, screen)
        if self.card is None:
            self.ready()
        else:
            self.starts = home == self.home

    def appears(self, _answer, _error):
        """Hyprland shows the window now, under its picture."""
        self.asking = False
        if self.landing:
            self.down = self.sky.now()
        else:
            self.bare = True                # turned round just now

    # ---- picture by picture
    def step(self, now):
        """Called before every picture. False: it has arrived."""
        if self.card is None:
            return True
        self.drawn += 1
        late = min(now - self.last - STRIDE, self.spare)
        if self.way.busy(self.last) and late > 0:      # the card was busy (the first flight of the day): go on from there
            self.way.began += late
            self.spare = min(self.spare - late, SPARE_TIME)
        self.last = now
        if self.starts:
            self.starts, goal = False, 0.0 if self.home else 1.0
            length, ease = flight.way(self.home, self.ghost.bends)
            share = max(.45, abs(goal - self.way.at(now)))          # turned round half-way: a shorter way
            self.way.go(goal, self.shell.time(length, "windows") * share, now, ease)
            self.way.began -= FRAME                    # the first picture moves already
        if self.asking or self.drawn < 2:              # first of all its picture lies over the window
            return True
        if self.told != self.home:
            self.ask()
            return True
        if self.way.busy(now):
            return True
        if not self.home:
            return False
        if not self.landing:
            self.landing = self.asking = True
            services.run_bg(mochi_hypr.landed, self.address, done=self.appears)
            return True
        return not self.down or now < self.down + (self.shell.time(SHOW, "windows") + SPARE + GO) * 1000

    def draw(self, s, now, dock):
        if self.card is None:
            return
        p, box = self.way.at(now), self.box
        if self.before is not None:
            old, turned = self.before
            much = min(1.0, p / turned)
            box = tuple(b + (a - b) * much for a, b in zip(old, box))
        there, dress = 1.0, 0.0 if self.bare else 1.0
        if self.down:                                  # the window appears, its picture stays; and then goes
            since, show = (now - self.down) / 1000, max(1, self.shell.time(SHOW, "windows"))
            dress = 0.0 if self.bare else max(0.0, 1 - since / show)
            there = max(0.0, min(1.0, 1 - (since - show - SPARE) / GO))
        *icon, side = dock
        if self.ghost.bends:
            try:
                flight.genie(s, self.card, box, icon, p, self.sky.get_native().get_renderer(), side, there, dress)
                return
            except Exception as err:  # noqa: BLE001 - an experiment: the plain way always works
                print(f"mochi-shell: genie: {err!r}; windows fly the plain way", file=sys.stderr)
                self.ghost.bent = False
        flight.fly(s, self.card, box, icon, p, there, dress)


class Sky(Gtk.Widget):
    """A see-through sheet over one screen, only there while something flies."""

    __gtype_name__ = "MochiSky"

    def __init__(self, ghost, monitor):
        super().__init__(hexpand=True, vexpand=True, can_target=False)
        self.ghost, self.monitor = ghost, monitor
        self.flights = []
        self.ticking = self.folding = 0
        self.win = layer_window(ghost.shell.app, "mochi-ghost", Layer.OVERLAY,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], monitor=monitor, exclusive=-1)
        self.win.set_child(self)
        self.win.connect("map", lambda w: input_area(w, [(0, 0, 1, 1)]))

    def now(self):
        clock = self.get_frame_clock()
        return clock.get_frame_time() if clock else GLib.get_monotonic_time()

    def add(self, one):
        self.flights.append(one)
        one.sky = self
        self._keep()
        if not self.win.get_visible():
            self.win.present()
        self.wake()

    def drop(self, one):
        if one in self.flights:
            self.flights.remove(one)
            self.wake()                     # one more picture, without it

    def wake(self):
        if not self.ticking:
            self.ticking = self.add_tick_callback(self._tick)
        self.queue_draw()

    def _tick(self, _widget, clock):
        now = clock.get_frame_time()
        for one in self.flights[:]:
            if not one.step(now):
                one.finish()
        self.queue_draw()
        if self.flights:
            return GLib.SOURCE_CONTINUE
        self.ticking = 0
        GLib.timeout_add(40, self._rest)
        return GLib.SOURCE_REMOVE

    def _rest(self):
        if not self.flights and self.win is not None:
            self.win.set_visible(False)
            self._keep()
            self.folding = GLib.timeout_add_seconds(IDLE, self._fold)
        return False

    def _keep(self):
        if self.folding:
            GLib.source_remove(self.folding)
            self.folding = 0

    def _fold(self):
        """Nothing has flown for a while. A sheet as big as the screen holds a lot of the graphics card's memory, even
        when nobody sees it."""
        self.folding = 0
        shell = self.ghost.shell
        self.ghost.screen_gone(self.monitor)
        shell.tidy()
        return False

    def do_snapshot(self, s):
        now = self.now()
        # What goes after another one was behind it; what comes back lands in front.
        going, coming = [one for one in reversed(self.flights) if not one.home], [one for one in self.flights if one.home]
        for one in going + coming:
            one.draw(s, now, self.ghost.icon(self.monitor, one.key))

    def finish(self):
        """It isn't needed any more, or its screen is gone."""
        self._keep()
        if self.ticking:
            self.remove_tick_callback(self.ticking)
            self.ticking = 0
        for one in self.flights[:]:
            one.sky = None
            one.give_up()
        self.flights = []
        self.win.destroy()
        self.win = self.ghost = None


class Ghost:
    def __init__(self, shell):
        self.shell = shell
        self.skies = {}                     # the screen (Gdk) -> its sheet
        self.flights = {}                   # a window's address -> its flight
        self.bent = True                    # the genie works here, as far as we know
        shell.hub.on("windows", self.forget)

    @property
    def possible(self):
        """Smooth only with a graphics card; without one a plain fade is better."""
        return self.shell.full and self.shell.moves("windows") and not self.shell.theme.low and self.shell.has_gpu

    @property
    def bends(self):
        return self.bent and self.shell.prefs["minimise_effect"] == "genie"

    # ---- what the desktop asks for
    def away(self, client):
        """This window into the dock."""
        one = self.flights.get(client["address"])
        if one is not None:
            one.turn(home=False)
            return
        monitor = self.where(client) if self.possible else None
        if monitor is None:
            self.shell.window("minimise", client["address"])
            return
        self._start(client, monitor, home=False)

    def back(self, client):
        """And out of it again, to its place."""
        one = self.flights.get(client["address"])
        if one is not None:
            one.turn(home=True)
            return
        monitor = (self.screen(client["monitor"]) or self.shell.monitor_now()) if self.possible else None
        if monitor is None:
            self.shell.window("restore", client["address"])
            return
        self._start(client, monitor, home=True)

    def _start(self, client, monitor, home):
        one = self.flights[client["address"]] = Flight(self, client, home)
        self.sky(monitor).add(one)
        services.run_bg(look, one.address, done=one.pictured)

    # ---- screens
    def screen(self, number):
        """The screen with this number in Hyprland."""
        name = next((m["name"] for m in (self.shell.hub.get("windows") or {}).get("monitors") or [] if m["id"] == number), None)
        return self.named(name)

    @staticmethod
    def named(name):
        screens = Gdk.Display.get_default().get_monitors()
        return next((m for m in (screens.get_item(i) for i in range(screens.get_n_items())) if m.get_connector() == name), None)

    def where(self, client):
        """The screen on which this window can be seen now, or None."""
        st = self.shell.hub.get("windows") or {}
        screen = next((m for m in st.get("monitors") or [] if m["id"] == client["monitor"]), None)
        if screen is None or client["minimised"] or not (client["pinned"] or client["workspace"] == screen["workspace"]):
            return None
        covered = any(c["fullscreen"] and c["workspace"] == client["workspace"] and c is not client for c in st.get("clients", []))
        return None if covered and not client["pinned"] else self.named(screen["name"])

    def sky(self, monitor):
        if monitor not in self.skies:
            self.skies[monitor] = Sky(self, monitor)
        return self.skies[monitor]

    def over(self, one, name):
        """Its place is on this screen: over to the sheet there."""
        monitor = self.named(name)
        if monitor is not None and one.sky is not None and one.sky.monitor is not monitor:
            one.sky.drop(one)
            self.sky(monitor).add(one)

    def screen_gone(self, monitor):
        sky = self.skies.pop(monitor, None)
        if sky is not None:
            sky.finish()

    def forget(self, st):
        """A window that is closed doesn't come back."""
        there = {c["address"] for c in st.get("clients", [])}
        for one in [f for a, f in self.flights.items() if a not in there and f.home]:
            one.finish()

    # ---- what the picture needs to know
    def icon(self, monitor, key):
        """Where the window lands: (middle x, middle y, size, the dock's side)."""
        dock = self.shell.dock_on(monitor)
        if dock is not None:
            return dock.landing(key)
        area = monitor.get_geometry()                  # the dock is on another screen
        return area.width / 2, area.height, 44, "bottom"

    def card(self, one):
        """Its picture, dressed like the window."""
        theme, client = self.shell.theme, one.client
        wallpaper, area = self.shell.desk_on(one.sky.monitor).picture, one.sky.monitor.get_geometry()
        x, y, w, h = one.box

        def behind(s):                                 # what glass has behind it: the wallpaper, softened
            s.save()
            s.translate(Graphene.Point().init(-x, -y))
            wallpaper.paint(s, flight.rect(0, 0, area.width, area.height), 1 if theme.blur_on else 0)
            s.restore()
        if client["full"] == 2:                        # a full screen has neither corners nor a line
            return flight.Card(one.texture, w, h, behind=behind)
        active = ((self.shell.hub.get("windows") or {}).get("active") or {}).get("address")
        look = mochi_look.frame(theme, client["class"], one.home or active == one.address)
        return flight.Card(one.texture, w, h, look["corner"], (look["wide"], rgba(*look["line"])),
                           rgba(mochi_theme.BLACK, look["shadow"]) if look["shadow"] else None, behind)


def rgba(colour, alpha):
    c = Gdk.RGBA()
    r, g, b = mochi_theme.rgb(colour)
    c.red, c.green, c.blue, c.alpha = r / 255, g / 255, b / 255, alpha
    return c
