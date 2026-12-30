"""The desktop itself: wallpaper, icons, the Mochi mark, widgets, right-click menu.

The wallpaper is drawn once to the screen's exact size and cross-fades when it
changes. Icons are Home, Trash, Terminal and whatever is in the Desktop
folder. The mark in the middle fades away while windows are open.
"""

import os

from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk

import mochi_look
import mochi_wallpaper
from mochi_tiles import tile

from . import services
from .common import Edge, Layer, children, clear, column, context_menu, forget, icon, label_for, layer_window, row, text
from .ease import GLIDE, Tween

ICON = 54
CELL = 96


class Backdrop(Gtk.Widget):
    """One picture at screen size; a new one fades in over the old one. With it comes a soft copy:
    what the glass in front of it shows (Frost)."""

    __gtype_name__ = "MochiBackdrop"

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.now, self.before = None, None          # (picture, its soft copy)
        self.dim = 0.0
        self.fade = Tween(1.0)
        self.ticking = 0
        self.glass = []                             # every Frost on the screen that shows a piece of it

    def show(self, texture, soft, dim, millis):
        if self.now is not None and millis:
            self.before = self.now
            self.fade.set(0.0)
            self.fade.go(1.0, millis, GLib.get_monotonic_time(), GLIDE)
            if not self.ticking:
                self.ticking = self.add_tick_callback(self._tick)
        self.now, self.dim = (texture, soft), dim
        self._redraw()

    def _redraw(self):
        for w in (self, *self.glass):
            w.queue_draw()

    def do_size_allocate(self, *_size):
        self._redraw()          # the glass measures itself against this picture, which may get its size after it

    def _tick(self, *_):
        self._redraw()
        if self.fade.busy(GLib.get_monotonic_time()):
            return GLib.SOURCE_CONTINUE
        self.before = None
        self.ticking = 0
        return GLib.SOURCE_REMOVE

    def finish(self):
        """Its screen is gone, perhaps while it fades: what still waits for the next picture would wait forever, and hold it."""
        if self.ticking:
            self.remove_tick_callback(self.ticking)
            self.ticking = 0

    def do_snapshot(self, snapshot):
        self.paint(snapshot, Graphene.Rect().init(0, 0, self.get_width(), self.get_height()), 0)

    def paint(self, snapshot, area, which):
        """Fill `area` with the picture (which: 0) or its soft copy (1)."""
        progress = self.fade.at(GLib.get_monotonic_time())
        if self.now is None:
            snapshot.append_color(_rgba(0.06, 0.06, 0.07, 1), area)
            return
        if self.before is not None and progress < 1:
            snapshot.push_cross_fade(progress)
            snapshot.append_scaled_texture(self.before[which], Gsk.ScalingFilter.LINEAR, area)
            snapshot.pop()
            snapshot.append_scaled_texture(self.now[which], Gsk.ScalingFilter.LINEAR, area)
            snapshot.pop()
        else:
            snapshot.append_scaled_texture(self.now[which], Gsk.ScalingFilter.LINEAR, area)
        if self.dim:
            snapshot.append_color(_rgba(0, 0, 0, self.dim), area)


class Frost(Gtk.Widget):
    """What the glass of the top bar or the dock has behind it: its piece of the wallpaper, softened.

    Hyprland softens the finished screen, and takes in what is next to the glass: the light of a
    bright window under the bar stood in it as a strip. Behind these two there is only the
    wallpaper, so they show it themselves. No window can shine in, and the graphics card
    doesn't soften the same piece again with every change near it."""

    __gtype_name__ = "MochiFrost"

    def __init__(self, picture, *css):
        super().__init__(can_target=False, overflow=Gtk.Overflow.HIDDEN)
        for c in ("frost", *css):
            self.add_css_class(c)
        self.picture = None
        self.at = (0, 0)
        self.connect("map", lambda w: w._follow(True))
        self.connect("unmap", lambda w: w._follow(False))
        self.show(picture)

    def show(self, picture):
        """Whose wallpaper it shows a piece of (None: it isn't there)."""
        self._follow(False)
        self.picture = picture
        self._follow(self.get_mapped())
        self.set_visible(picture is not None)

    def _follow(self, on):
        """While it is on the screen, it is drawn anew whenever the wallpaper changes."""
        if self.picture is not None and on != (self in self.picture.glass):
            (self.picture.glass.append if on else self.picture.glass.remove)(self)

    def put(self, x, y):
        """Where on the screen this piece of glass is."""
        if (x, y) != self.at:
            self.at = (x, y)
            self.queue_draw()

    def do_snapshot(self, snapshot):
        x, y = self.at
        self.picture.paint(snapshot, Graphene.Rect().init(-x, -y, self.picture.get_width(), self.picture.get_height()), 1)


def _rgba(r, g, b, a):
    c = Gdk.RGBA()
    c.red, c.green, c.blue, c.alpha = r, g, b, a
    return c


class Graph(Gtk.Widget):
    """Two lines over the last minute: processor (strong) and memory (soft)."""

    __gtype_name__ = "MochiGraph"
    POINTS = 30

    def __init__(self):
        super().__init__(hexpand=True)
        self.set_size_request(-1, 38)
        self.cpu, self.ram = [], []

    def add(self, cpu, ram):
        for line, value in ((self.cpu, cpu), (self.ram, ram)):
            line.append(value)
            del line[:-self.POINTS]
        self.queue_draw()

    def do_snapshot(self, snapshot):
        w, h = self.get_width(), self.get_height()
        ink = self.get_color()
        for values, alpha in ((self.ram, .42), (self.cpu, 1.0)):
            if len(values) < 2:
                continue
            step = w / (self.POINTS - 1)
            left = w - step * (len(values) - 1)
            spots = [(left + i * step, 1 + (h - 2) * (1 - v / 100)) for i, v in enumerate(values)]
            path = Gsk.PathBuilder()
            path.move_to(*spots[0])
            for (x0, y0), (x1, y1) in zip(spots, spots[1:]):
                mid = (x0 + x1) / 2
                path.cubic_to(mid, y0, mid, y1, x1, y1)
            stroke = Gsk.Stroke.new(2)
            stroke.set_line_cap(Gsk.LineCap.ROUND)
            colour = ink.copy()
            colour.alpha *= alpha
            snapshot.append_stroke(path.to_path(), stroke, colour)


class Desktop:
    win = None                       # none any more when its screen is gone: what was still on its way asks

    def __init__(self, shell, monitor, picture):
        self.shell, self.monitor = shell, monitor
        self.win = layer_window(shell.app, "mochi-desktop", Layer.BACKGROUND,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], monitor=monitor, exclusive=-1)
        self.picture = picture
        self.picture.update_property([Gtk.AccessibleProperty.LABEL], ["Desktop wallpaper"])
        self.icons = Gtk.FlowBox(orientation=Gtk.Orientation.VERTICAL, selection_mode=Gtk.SelectionMode.NONE,
                                 homogeneous=True, column_spacing=4, row_spacing=7, halign=Gtk.Align.START,
                                 valign=Gtk.Align.START)
        self.mark = self._mark()
        self.widgets = column(spacing=12, halign=Gtk.Align.END, valign=Gtk.Align.END, margin_bottom=16)
        layers = Gtk.Overlay(child=self.picture)
        layers.add_overlay(self.mark)
        layers.add_overlay(self.icons)
        layers.add_overlay(self.widgets)
        self.win.set_child(layers)
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda _g, _n, x, y: self.menu(x, y))
        layers.add_controller(click)
        away = Gtk.GestureClick()
        away.connect("pressed", lambda *_: shell.close_popups())
        layers.add_controller(away)
        self.layers = layers
        self.shown = None            # (file, settings, size) on screen now
        self.wanted = None
        self.grid = None             # its light and dark, for readable panels
        self.small = None            # a small copy, for the glass
        self.softness = None         # how much that is softened now
        self.workspace = self.busy = None      # which one is shown here, and whether it has windows
        self.fading = 0
        self.folder_monitor = None
        self.refill = services.Debounce(150, self.fill_icons)
        self.icons_for = self.widgets_for = None         # the settings they were built for
        self.folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
        if self.folder == GLib.get_home_dir():
            self.folder = None
        self._watch_folder()
        self.subs = [("windows", self.on_windows), ("usage", self.on_usage), ("weather", self.on_weather)]
        self.graph = None
        self.apply_prefs()
        for key, cb in self.subs:
            shell.hub.on(key, cb)
        self.win.present()

    # ---- wallpaper
    def show_wallpaper(self):
        prefs, area = self.shell.prefs, self.monitor.get_geometry()
        scale = self.monitor.get_scale()
        size = (max(1, round(area.width * scale)), max(1, round(area.height * scale)))
        choice = mochi_wallpaper.for_screen(prefs, self.monitor.get_connector() or "", self.workspace)
        look = tuple(prefs["wallpaper_" + k] for k in ("fit", "x", "y", "zoom", "blur"))
        want = (mochi_wallpaper.file_for(choice), look, size)
        dim = prefs["wallpaper_dim"] / 100
        if want == self.wanted:
            if self.picture.now is not None and (dim != self.picture.dim or self.softness != mochi_look.frost(self.shell.theme)):
                self.picture.show(self.picture.now[0], self._soft(), dim, 0)
            return
        self.wanted = want

        def work():
            fit, x, y, zoom, blur = look
            pix = mochi_wallpaper.render(want[0], *size, fit, x, y, zoom, round(blur * scale))
            return pix, mochi_wallpaper.cells(pix), mochi_wallpaper.small(pix)

        def done(result, error):
            if self.win is None or want != self.wanted:
                return                # another choice came in meanwhile
            if error or result is None:
                print(f"mochi-shell: wallpaper {want[0]}: {error}")
                return
            pix, self.grid, self.small = result
            first = self.picture.now is None
            self.picture.show(Gdk.Texture.new_for_pixbuf(pix), self._soft(), self.shell.prefs["wallpaper_dim"] / 100,
                              0 if first else self.shell.time(600))
            self.shown = want
            self.shell.wallpaper_changed()
        services.run_bg(work, done=done)

    def _soft(self):
        """The soft copy of the picture on screen, for the blur and the colours the look asks for."""
        self.softness = mochi_look.frost(self.shell.theme)
        soft = mochi_wallpaper.soft(self.small, *self.softness)
        # Without transparency (the X): then GTK tells Hyprland that nothing under the bar, the dock or the overview can
        # be seen, and Hyprland needn't draw it.
        return Gdk.MemoryTexture.new(soft.get_width(), soft.get_height(), Gdk.MemoryFormat.R8G8B8X8, soft.read_pixel_bytes(), soft.get_rowstride())

    # ---- the rest
    def apply_prefs(self):
        self.show_wallpaper()
        prefs, high = self.shell.prefs, self.monitor.get_geometry().height
        dock_side = prefs["dock_position"] if self.shell.dock_on(self.monitor) is not None else ""
        self.icons.set_margin_start(20 + (92 if dock_side == "left" else 0))
        self.icons.set_margin_top(prefs["bar_height"] + 20)
        self.icons.set_margin_bottom(110)
        self.icons.set_visible(prefs["desktop_icons"])
        self.mark.set_visible(prefs["desktop_mark"])
        self.mark.set_margin_top(round(high * .245))
        self.widgets.set_margin_end(14 + (92 if dock_side == "right" else 0))
        # Colours come from the stylesheet. New icons and widgets only where a setting asks for others: this runs
        # with every step of a slider, too.
        icons = prefs["desktop_icons"], prefs["icon_custom"], self.shell.theme.icons == "theme", prefs["bar_height"], high
        if icons != self.icons_for:
            self.icons_for = icons
            self.fill_icons()
        if prefs["widgets"] != self.widgets_for:
            self.widgets_for = prefs["widgets"]
            self.fill_widgets()

    def _mark(self):
        word = Gtk.Label(label="Mochi OS")
        word.add_css_class("word")
        line = Gtk.Label(label="Dream · Create · Explore")
        line.add_css_class("line-two")
        box = column(icon("hand-large", 84), word, line, spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.START,
                     css=("desk-mark",), can_target=False)
        return box

    def on_windows(self, st):
        name = self.monitor.get_connector() or ""
        screen = next((m for m in st.get("monitors") or [] if m["name"] == name), None)
        workspace = screen["workspace"] if screen else st.get("active_ws", 1)
        busy = any(c["workspace"] == workspace and not c["minimised"] for c in st.get("clients", []))
        if busy != self.busy:
            # The mark waits until the windows are where they go. With every picture in which the wallpaper changes,
            # Hyprland softens all of it again for the glass over it: too much to do while windows move.
            wait = 0 if self.busy is None else self.shell.time(300, "workspaces")
            self.busy = busy
            if self.fading:
                GLib.source_remove(self.fading)
            self.fading = GLib.timeout_add(wait, self._show_mark)
        if workspace != self.workspace:
            self.workspace = workspace
            if self.shell.prefs["wallpaper_spaces"]:
                self.show_wallpaper()

    def _show_mark(self):
        self.fading = 0
        (self.mark.add_css_class if self.busy else self.mark.remove_css_class)("away")
        return False

    # ---- icons
    def holds(self, rect):
        """Is there an icon, a widget or a piece of Mochi's mark in this place on the screen?"""
        x, y, w, h = rect
        for box in (self.icons, self.widgets, self.mark):
            for item in children(box) if box.get_visible() and not box.has_css_class("away") else ():
                ok, at = item.compute_bounds(self.win)
                if ok and at.get_x() < x + w and x < at.get_x() + at.get_width() and \
                        at.get_y() < y + h and y < at.get_y() + at.get_height():
                    return True
        return False

    def _watch_folder(self):
        if self.folder and os.path.isdir(self.folder):
            try:
                self.folder_monitor = Gio.File.new_for_path(self.folder).monitor_directory(
                    Gio.FileMonitorFlags.WATCH_MOVES, None)
                self.folder_monitor.connect("changed", self.refill)
            except GLib.Error:
                self.folder_monitor = None

    def fill_icons(self):
        if self.win is None:
            return False
        clear(self.icons)
        if not self.shell.prefs["desktop_icons"]:
            return False
        shell = self.shell
        high = self.monitor.get_geometry().height - self.shell.prefs["bar_height"] - 132
        self.icons.set_max_children_per_line(max(2, high // CELL))
        self.icons.set_min_children_per_line(max(2, high // CELL))
        self._icon("home", None, "Home", lambda: shell.open_folder(GLib.get_home_dir()), [])
        self._icon("trash-desktop", None, "Trash", lambda: shell.open_uri("trash:///"), [])
        terminal = shell.app_by_id("org.gnome.Ptyxis") or shell.app_by_id("foot")
        if terminal:
            self._icon(None, terminal, "Terminal", lambda: shell.launch(terminal), [])
        for path in self._files():
            name = os.path.basename(path)
            if name.endswith(".desktop"):
                app = shell.app_from_file(path)
                if app:
                    self._icon(None, app, app["name"], lambda a=app: shell.launch(a), self._file_menu(path))
                    continue
            self._icon("folder" if os.path.isdir(path) else "file", None, name,
                       lambda p=path: shell.open_folder(p), self._file_menu(path), path)
        return False

    def _files(self):
        if not self.folder or not os.path.isdir(self.folder):
            return []
        try:
            names = sorted((n for n in os.listdir(self.folder) if not n.startswith(".")), key=str.casefold)
        except OSError:
            return []
        paths = [os.path.join(self.folder, n) for n in names]
        return sorted(paths, key=lambda p: not os.path.isdir(p))[:60]

    def _icon(self, key, app, name, run, menu, path=None):
        shell = self.shell
        if path and key == "file" and mochi_wallpaper.is_picture(path):
            img = Gtk.Image.new_from_file(path)       # a small preview of a picture
            img.set_pixel_size(ICON)
        else:
            img = tile(ICON, app=app, key=key, custom=shell.prefs["icon_custom"], own=shell.theme.icons == "theme")
        name_label = text(name, xalign=.5, lines=2, chars=11)
        name_label.set_justify(Gtk.Justification.CENTER)
        box = column(img, name_label, spacing=6, css=("desk-icon",))
        box.set_size_request(88, -1)
        box.update_property([Gtk.AccessibleProperty.LABEL], [name])
        click = Gtk.GestureClick()
        click.connect("pressed", lambda _g, n, _x, _y: n == 2 and run())
        box.add_controller(click)
        right = Gtk.GestureClick(button=3)

        def pressed(gesture, _n, x, y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            context_menu(gesture.get_widget(), [[("Open", run)], *([menu] if menu else [])], x, y, Gtk.PositionType.BOTTOM)
        right.connect("pressed", pressed)
        box.add_controller(right)
        self.icons.append(box)

    def _file_menu(self, path):
        def trash():
            try:
                Gio.File.new_for_path(path).trash(None)
            except GLib.Error as err:
                self.shell.say("Couldn't move it to the Trash", err.message)
        return [("Show in Files", lambda: self.shell.show_in_files(path)), ("Move to Trash", trash)]

    def new_folder(self):
        folder = self.folder or GLib.get_home_dir()
        os.makedirs(folder, exist_ok=True)
        if self.folder_monitor is None:
            self._watch_folder()
        name, n = "New folder", 1
        while os.path.exists(os.path.join(folder, name)):
            n += 1
            name = f"New folder {n}"
        os.mkdir(os.path.join(folder, name))
        self.fill_icons()

    # ---- widgets
    def fill_widgets(self):
        clear(self.widgets)
        self.graph = None
        on = {"monitor": False, "clock": False, "weather": False, **self.shell.prefs["widgets"]}
        if on["clock"]:
            self.widgets.append(self._clock_widget())
        if on["weather"]:
            self.widgets.append(self._weather_widget())
        if on["monitor"]:
            self.widgets.append(self._monitor_widget())
        for key in ("usage", "weather"):
            if key in self.shell.hub.state:
                getattr(self, "on_" + key)(self.shell.hub.state[key])

    def _widget(self, *parts, run=None, name=""):
        box = column(*parts, spacing=10, css=("glass", "widget"))
        box.set_size_request(252, -1)
        label_for(box, name, tip=False)
        if run:
            click = Gtk.GestureClick()
            click.connect("released", lambda *_: run())
            box.add_controller(click)
        return box

    def _monitor_widget(self):
        self.graph = Graph()
        self.cpu_label, self.ram_label = Gtk.Label(use_markup=True), Gtk.Label(use_markup=True)
        return self._widget(text("System monitor", ("strong",)), self.graph,
                            row(self.cpu_label, self.ram_label, spacing=22, css=("small",)),
                            run=lambda: self.shell.spawn(["mochi-taskmanager"]), name="System monitor")

    def on_usage(self, st):
        if self.graph is not None and st:
            self.graph.add(st["cpu"], st["ram"])
            self.cpu_label.set_label(f"CPU <b>{st['cpu']:.0f}%</b>")
            self.ram_label.set_label(f"RAM <b>{st['ram']:.0f}%</b>")

    def _clock_widget(self):
        big = Gtk.Label(xalign=0)
        big.add_css_class("huge")
        day = text("", ("dim",))
        box = self._widget(big, day, name="Clock")
        box.set_spacing(0)

        def tick():
            if self.win is None or box.get_parent() is None and box.get_root() is None and tick.started:
                return False
            tick.started = True
            now = GLib.DateTime.new_now_local()
            big.set_label(self.shell.clock_text(now))
            day.set_label(" ".join(now.format("%A %e %B").split()))
            return True
        tick.started = False
        GLib.idle_add(lambda: tick() and False)
        GLib.timeout_add_seconds(5, tick)
        return box

    def _weather_widget(self):
        self.sky = icon("cloud-sun", 34)
        self.sky_now, self.sky_text = Gtk.Label(label="…", xalign=0), text("Looking up the weather", ("small", "dim"),
                                                                          lines=2, chars=24)
        self.sky_now.add_css_class("page-title")
        return self._widget(row(self.sky, column(self.sky_now, self.sky_text, hexpand=True), spacing=14),
                            run=self.shell.open_weather, name="Weather")

    def on_weather(self, st):
        if getattr(self, "sky", None) is not None and st:
            self.sky.set_from_icon_name(f"mochi-{st.get('icon') or 'cloud'}-symbolic")
            self.sky_now.set_label(st.get("temperature") or "—")
            self.sky_text.set_label(st.get("text") or "")

    # ---- right-click on the desktop
    def menu(self, x, y):
        shell = self.shell
        widgets = {"monitor": False, "clock": False, "weather": False, **shell.prefs["widgets"]}

        def flip(key):
            return lambda: shell.set_prefs(widgets=dict(widgets, **{key: not widgets[key]}))
        context_menu(self.layers, [
            [("Change wallpaper…", lambda: shell.open_settings("wallpaper")),
             ("Change the look…", lambda: shell.open_settings("appearance"))],
            ("Widgets", [(("Hide " if widgets[k] else "Show ") + n, flip(k))
                         for k, n in (("monitor", "system monitor"), ("clock", "clock"), ("weather", "weather"))]
             + [("Hide icons" if shell.prefs["desktop_icons"] else "Show icons",
                 lambda: shell.set_prefs(desktop_icons=not shell.prefs["desktop_icons"]))]),
            [("New folder", self.new_folder),
             ("Open Terminal here", lambda: shell.open_terminal(self.folder or GLib.get_home_dir()))],
            [("Display settings…", lambda: shell.open_settings("display"))],
        ], x, y, Gtk.PositionType.BOTTOM)

    def destroy(self):
        for key, cb in self.subs:
            self.shell.hub.off(key, cb)
        if self.folder_monitor:
            self.folder_monitor.cancel()
        if self.fading:
            GLib.source_remove(self.fading)
        self.picture.finish()
        self.win.destroy()
        forget(self)
