"""Pages about how the desktop works: Top bar, Dock, Motion, Accessibility."""

import subprocess

from gi.repository import Adw, Gdk, GLib, GObject, Graphene, Gsk, Gtk

import mochi_apps
import mochi_hypr
import mochi_prefs
import mochi_theme
import mochi_ui as ui
import mochi_wallpaper as walls
from mochi_tiles import tile
from mochishell import flight
from mochishell.ease import LEAVE, SETTLE

from .look import Picture, pictures, rect, rgba, with_glass, glass_amount, glass_base


def css(t):
    return f"""
.mochi-app .zone {{ padding: 12px; border-radius: {round(16 * t.round)}px; background-color: var(--mochi-group); }}
.mochi-app .zone.drop {{ box-shadow: inset 0 0 0 2px {t['acc']}; }}
.mochi-app button.module {{ all: unset; min-height: 36px; padding: 0 9px; border-radius: {round(10 * t.round)}px; background-color: var(--mochi-soft);
  font-size: 13px; font-weight: 500; -gtk-icon-size: 13px; }}
.mochi-app button.module:hover {{ background-color: var(--mochi-track); }}
.mochi-app button.hidden-one {{ all: unset; min-height: 28px; padding: 0 13px; border-radius: 99px; font-size: 12.5px; font-weight: 500;
  border: 1px dashed currentColor; }}
.mochi-app button.hidden-one:hover {{ background-color: {t['acc']}; color: {t['onacc']}; }}
"""


# ---------------------------------------------------------------- Top bar
AREAS = (("bar_left", "Left", 1), ("bar_middle", "Middle", 1), ("bar_right", "Right", 2))
HOME = {m: area for area, _n, _c in AREAS for m in mochi_prefs.DEFAULTS[area]}


def move_module(prefs, module, area, index=None):
    """The changes that put `module` into `area` (None: hide it) at `index` (None: the end)."""
    new = {a: [m for m in prefs[a] if m != module] for a, _n, _c in AREAS}
    if area:
        old = prefs[area]
        if index is not None and module in old and old.index(module) < index:
            index -= 1
        new[area].insert(len(new[area]) if index is None else index, module)
    return {a: mods for a, mods in new.items() if mods != prefs[a]}


def come_back(prefs, module):
    """The changes that show a hidden module again: in its usual place, or first on the right."""
    area = HOME.get(module, "bar_right")
    usual = mochi_prefs.DEFAULTS[area]
    later = usual[usual.index(module) + 1:] if module in usual else prefs[area]
    index = next((i for i, m in enumerate(prefs[area]) if m in later), len(prefs[area]))
    return move_module(prefs, module, area, index)


def interface():
    return mochi_prefs._interface()


# What these pages show, and other programs use too: it is kept in GSettings, not in Mochi's file.
SHARED = {"topbar": ("clock-format", "clock-show-seconds"), "access": ("text-scaling-factor", "cursor-size")}


def shared_values(page):
    """{key: its value}, of those that aren't as Mochi comes."""
    s = interface()
    return {k: s.get_value(k) for k in SHARED.get(page, ()) if s.get_value(k) != s.get_default_value(k)} if s is not None else {}


def shared_restore(page, values=None):
    """As Mochi comes, or (for "Undo") as they were."""
    s = interface()
    for key in SHARED.get(page, ()) if s is not None else ():
        value = (values or {}).get(key) or s.get_default_value(key)
        if key == "cursor-size":                              # Hyprland has to be told
            mochi_prefs.set_pointer_size(value.unpack())
        elif key in (values or {}):
            s.set_value(key, value)
        else:
            s.reset(key)


def shared_watch(page, changed):
    """changed() whenever one of them does. Returns what stops that."""
    s = interface()
    ids = [s.connect("changed::" + k, lambda *_: changed()) for k in SHARED.get(page, ())] if s is not None else []
    return lambda: [s.disconnect(i) for i in ids]


def page_topbar(app, page):
    page.append(ui.label("Drag modules between the areas, or into Hidden. With the keyboard, Enter opens a module's menu.", "dim",
                         wrap=True))
    zones = ui.box(spacing=12)
    sheets = {}
    for area, name, columns in AREAS:
        grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        sheet = ui.box(ui.label(name, "h", margin_start=4), grid, vertical=True, spacing=8, css=("zone",), hexpand=True)
        sheet.set_size_request(-1, 216)
        sheets[area] = (sheet, grid, columns)
        zones.append(sheet)
        accept(app, sheet, area)
    page.append(zones)
    hidden_flow = Adw.WrapBox(child_spacing=6, line_spacing=6)
    hidden = ui.box(ui.label("Hidden", "h", margin_start=4), hidden_flow, vertical=True, spacing=8, css=("zone",))
    accept(app, hidden, None)
    page.append(hidden)

    s = interface()
    now = GLib.DateTime.new_now_local()
    twelve = s is not None and s.get_string("clock-format") == "12h"
    clock = ui.segments([("12h", " ".join(now.format("%l:%M %p").split())), ("24h", now.format("%H:%M"))], "12h" if twelve else "24h",
                        lambda v: s is not None and s.set_string("clock-format", v), "Clock")
    seconds = ui.switch(s is not None and s.get_boolean("clock-show-seconds"),
                        lambda on: s is not None and s.set_boolean("clock-show-seconds", on))
    date = ui.segments([("words", " ".join(now.format("%a %e %b").split())), ("numbers", now.format("%d/%m/%Y")), ("hidden", "Hidden")],
                       app.prefs["bar_date"], lambda v: app.save(bar_date=v), "Date")
    spaces = ui.segments([("numbers", "Numbers"), ("dots", "Dots"), ("names", "Names")], app.prefs["bar_workspaces"],
                         lambda v: app.save(bar_workspaces=v), "Workspaces")
    names = ui.box(spacing=8)
    for n in range(1, 5):
        entry = Gtk.Entry(text=app.prefs["workspace_names"].get(str(n), ""), placeholder_text=f"Workspace {n}", hexpand=True, width_chars=8)
        ui.name_it(entry, f"Name of workspace {n}")

        def named(e, k=str(n)):
            text = e.get_text().strip()[:24]
            old = app.prefs["workspace_names"]
            if old.get(k, "") != text:
                app.save(workspace_names={**{a: b for a, b in old.items() if a != k}, **({k: text} if text else {})})
        entry.connect("activate", named)
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda c, f=named: f(c.get_widget()))
        entry.add_controller(focus)
        names.append(entry)
    names_row = ui.box(ui.box(ui.label("Names"), ui.label("Also in the overview", "small", "dim"), vertical=True), names, spacing=14, css=("row",))
    names.set_hexpand(True)
    height = ui.slider(app.prefs["bar_height"], 32, 56, lambda v: app.save(bar_height=v), lambda v: f"{round(v)} px")
    page.append(ui.group(ui.row("Clock", clock), ui.row("Show seconds", seconds), ui.row("Date", date),
                         ui.row("Workspaces", spaces), names_row, ui.slider_row("Bar height", height),
                         opacity_row(app, "bar", "Bar opacity"),
                         ui.row("More glass settings", ui.chip("Glass", lambda: app.show_page("glass")), sub="Blur, border and the other parts")))

    def fill(prefs, _t):
        places = tuple(tuple(prefs[a]) for a, _n, _c in AREAS)
        names_row.set_visible(prefs["bar_workspaces"] == "names")
        date.show_value(prefs["bar_date"])
        spaces.show_value(prefs["bar_workspaces"])
        if places == getattr(fill, "places", None):
            return
        fill.places = places
        for area, (_sheet, grid, columns) in sheets.items():
            ui.clear(grid)
            for i, module in enumerate(prefs[area]):
                grid.attach(module_button(app, module, area, i), i % columns, i // columns, 1, 1)
        ui.clear(hidden_flow)
        away = [m for m in mochi_prefs.BAR_MODULES if not any(m in p for p in places)]
        for module in away:
            btn = ui.button(mochi_prefs.BAR_MODULES[module], lambda m=module: app.save(**come_back(app.prefs, m)),
                            f"Show {mochi_prefs.BAR_MODULES[module]}", ("hidden-one",))
            draggable(btn, module)
            hidden_flow.append(btn)
        if not away:
            hidden_flow.append(ui.label("Nothing is hidden", "dim", "small", margin_start=4))
    app.on_change(fill)


def draggable(widget, module):
    drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
    drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value(module))
    drag.connect("drag-begin", lambda d, _drag: d.set_icon(Gtk.WidgetPaintable.new(d.get_widget()), 20, 18))
    widget.add_controller(drag)


def module_button(app, module, area, index):
    name = mochi_prefs.BAR_MODULES[module]
    btn = ui.button(ui.box(ui.icon("dots-six-vertical", 13), ui.label(name, hexpand=True), spacing=8), None, name, ("module",), tip=False)
    btn.set_valign(Gtk.Align.FILL)
    btn.module = module
    draggable(btn, module)

    def menu(btn):
        pop = Gtk.Popover(has_arrow=False)
        pop.set_parent(btn)
        lst = ui.box(vertical=True, spacing=1)
        items = []
        if index > 0:
            items.append(("Earlier", lambda: app.save(**move_module(app.prefs, module, area, index - 1))))
        if index < len(app.prefs[area]) - 1:
            items.append(("Later", lambda: app.save(**move_module(app.prefs, module, area, index + 2))))
        items += [(f"To the {n.lower()}", lambda a=a: app.save(**move_module(app.prefs, module, a))) for a, n, _c in AREAS if a != area]
        items.append(("Hide", lambda: app.save(**move_module(app.prefs, module, None))))
        for text, run in items:
            b = ui.button(ui.label(text), lambda r=run: (pop.popdown(), r()), text, ("nav",), tip=False)
            b.set_valign(Gtk.Align.FILL)
            lst.append(b)
        pop.set_child(lst)
        pop.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
        pop.popup()
    btn.connect("clicked", menu)
    return btn


def accept(app, sheet, area):
    """Drop a module here: before the one under the pointer, or at the end."""
    target = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
    target.connect("enter", lambda t, *_: t.get_widget().add_css_class("drop") or Gdk.DragAction.MOVE)
    target.connect("leave", lambda t: t.get_widget().remove_css_class("drop"))

    def dropped(t, module, x, y):
        sheet = t.get_widget()
        sheet.remove_css_class("drop")
        if module not in mochi_prefs.BAR_MODULES:
            return False
        index = None
        if area:
            here = sheet.pick(x, y, Gtk.PickFlags.DEFAULT)
            while here is not None and not hasattr(here, "module"):
                here = here.get_parent()
            if here is not None and here.module in app.prefs[area]:
                index = app.prefs[area].index(here.module)
                ok, box = here.compute_bounds(sheet)
                if ok and y > box.get_y() + box.get_height() / 2:
                    index += 1
        GLib.idle_add(lambda: app.save(**move_module(app.prefs, module, area, index)) and False)
        return True
    target.connect("drop", dropped)
    sheet.add_controller(target)


def opacity_row(app, part, title):
    """The same value as on the Glass page, where people look for it."""
    raw = mochi_theme.tokens_for(app.theme.look, app.prefs)
    base = glass_base(raw, part, "opacity")
    now = round(100 * mochi_theme.shift(base, glass_amount(app.prefs["glass"], part, "opacity")))
    return ui.slider_row(title, ui.slider(now, 0, 100, lambda v: app.save(glass=with_glass(
        app.prefs["glass"], part, "opacity", mochi_theme.unshift(base, v / 100))), lambda v: f"{round(v)}%"))


# ---------------------------------------------------------------- Dock
def page_dock(app, page):
    p = app.prefs
    where = ui.segments([("left", "Left"), ("bottom", "Bottom"), ("right", "Right")], p["dock_position"],
                        lambda v: app.save(dock_position=v), "Position")

    def line(title, key, low, high, say):
        return ui.slider_row(title, ui.slider(app.prefs[key], low, high, lambda v: app.save(**{key: v}), say))
    page.append(ui.group(ui.row("Position", where, sub="Magnification works at the bottom"),
                         line("Icon size", "dock_size", 36, 72, lambda v: f"{round(v)} px"),
                         line("Space between icons", "dock_gap", 2, 24, lambda v: f"{round(v)} px"),
                         line("Magnification", "dock_magnify", 0, 100, lambda v: f"{round(v)}%" if v else "Off"),
                         opacity_row(app, "dock", "Dock opacity")))
    rows = []
    switches = {}
    for key, title, sub in (("dock_autohide", "Hide the dock", "It slides back when the pointer touches its edge of the screen"),
                            ("dock_dots", "Show which apps are running", None), ("dock_every_screen", "Show on every screen", None)):
        switches[key] = ui.switch(p[key], lambda on, k=key: app.save(**{k: on}))
        rows.append(ui.row(title, switches[key], sub=sub))
    page.append(ui.group(*rows))

    pinned = ui.box(vertical=True, css=("grp",))
    reset = ui.chip("Mochi's apps", lambda: app.save(pinned=list(mochi_prefs.DEFAULT_PINNED)), "arrow-clockwise")
    head = ui.box(ui.box(ui.label("Apps in the dock", "h"), ui.label("Right-click an app in the launcher to add it. Drag icons in the dock "
                                                                     "to put them in order.", "small", "dim", wrap=True),
                         vertical=True, hexpand=True), reset, spacing=12, margin_start=4)
    page.append(ui.box(head, pinned, vertical=True, spacing=8))

    def fill(prefs, t):
        where.show_value(prefs["dock_position"])
        for key, s in switches.items():
            ui.set_switch(s, prefs[key])
        key = (tuple(prefs["pinned"]), repr(prefs["icon_custom"]), t.icons)
        if key == getattr(fill, "key", None):
            return
        fill.key = key
        ui.clear(pinned)
        for aid in prefs["pinned"]:
            a = mochi_apps.lookup(aid)
            picture = tile(28, app=a or {"id": aid, "icon": None}, custom=prefs["icon_custom"], own=t.icons == "theme")
            gone = ui.button(ui.icon("push-pin-slash", 15), lambda x=aid: app.save(pinned=[i for i in app.prefs["pinned"] if i != x]),
                             f"Remove {a['name'] if a else aid} from the dock", ("plain",))
            pinned.append(ui.row(a["name"] if a else aid, gone, picture=picture,
                                 sub=None if a else "Not installed, so the dock doesn't show it"))
        if not prefs["pinned"]:
            pinned.append(ui.row("No apps are pinned", sub="Running apps still show up"))
        reset.set_visible(prefs["pinned"] != mochi_prefs.DEFAULT_PINNED)
    app.on_change(fill)


# ---------------------------------------------------------------- Motion
PARTS = (("windows", "Windows", "Open, close, minimise, tile"), ("workspaces", "Workspaces", "Slide from one to the next"),
         ("launcher", "Launcher", "Grows from its corner while the screen dims"), ("dock", "Dock", "Magnifying, hiding, apps starting"),
         ("panels", "Menus and panels", "Open from the place you clicked"), ("notifications", "Notifications", "Slide in and out"),
         ("icons", "Icons", "The bell swings, the Wi-Fi fills up, the moon rises"))


MINIMISE = (("fly", "Fly"), ("genie", "Genie"))


class MotionStage(Picture):
    """A small desktop where a window opens, shrinks into the dock and comes back,
    with the speed and strength chosen here."""

    __gtype_name__ = "MochiMotionStage"
    def __init__(self):
        super().__init__(150, 16, 300)
        self.theme = None
        self.bent = False
        self.began = 0
        self.ticking = 0
        self.connect("unmap", lambda w: w._stop())

    def _stop(self):
        """Off the screen: nothing moves there, and what still waits for the next picture would wait forever."""
        if self.ticking:
            self.remove_tick_callback(self.ticking)
            self.ticking = 0

    def play(self):
        self.began = GLib.get_monotonic_time()
        if not self.ticking and self.theme is not None and self.get_mapped():
            self.ticking = self.add_tick_callback(self._tick)

    def _spans(self):
        still = not self.theme.motion["on"] or not self.theme.motion["parts"]["windows"]
        turns = (("open", 320), ("rest", 500), ("away", flight.way(False, self.bent)[0]), ("rest", 350),
                 ("back", flight.way(True, self.bent)[0]), ("rest", 500), ("close", 180))
        return [(name, base if name == "rest" else 1 if still else mochi_theme.ms(self.theme, base)) for name, base in turns]

    def _tick(self, *_):
        self.queue_draw()
        if (GLib.get_monotonic_time() - self.began) / 1000 < sum(d for _n, d in self._spans()):
            return GLib.SOURCE_CONTINUE
        self.ticking = 0
        return GLib.SOURCE_REMOVE

    def more(self, s, w, h):
        t = self.theme
        if t is None:
            return

        def shape(x, y, pw, ph, r, colour, alpha):
            if alpha <= 0:
                return
            box = Gsk.RoundedRect()
            box.init_from_rect(rect(x, y, pw, ph), r)
            s.push_rounded_clip(box)
            s.append_color(rgba(colour, alpha), rect(x, y, pw, ph))
            s.pop()
            s.append_border(box, [1, 1, 1, 1], [rgba((255, 255, 255), t["line"] * alpha)] * 4)
        dock_w, spot = 150, (w / 2 + 34, h - 17)
        shape((w - dock_w) / 2, h - 27, dock_w, 20, 7, t["dtint"], .72)
        for i in range(6):
            shape((w - dock_w) / 2 + 9 + i * 23, h - 23, 12, 12, 3.4, t["acc"] if i == 4 else t["fg"], .9 if i == 4 else .5)
        shown, away, now = 0.0, 0.0, (GLib.get_monotonic_time() - self.began) / 1000 if self.began else 1e9
        where = "close"
        for name, length in self._spans():
            p = min(1.0, max(0.0, now / length))
            if name != "rest":
                where = name
                away = {"away": flight.way(False, self.bent)[1](p), "back": 1 - flight.way(True, self.bent)[1](p)}.get(name, 0.0)
                shown = {"open": SETTLE(p), "close": 1 - LEAVE(p)}.get(name, flight.opacity(away))
            if now < length:
                break
            now -= length
        if not self.began:
            shown, away, where = 1.0, 0.0, "open"
        win = (w / 2 - 95, 20, 190, 88)

        def window(shown):
            shape(0, 0, 190, 88, 9, t["wtint"], .94 * shown)
            shape(14, 16, 60, 6, 3, t["fg"], .85 * shown)
            shape(14, 30, 120, 6, 3, t["fg"], .35 * shown)
            shape(14, 44, 96, 6, 3, t["acc"], .8 * shown)
        if self.bent and away > 0:
            if shown > 0:
                outer, s = s, Gtk.Snapshot()              # the same window, drawn aside and bent
                window(1.0)
                flight.pour(outer, flight.strips(s.to_node(), 190, 88), 190, 88, win, (*spot, 12), away, alpha=shown)
            return
        small = 1 - (1 - shown) * .06 * t.motion["strength"] if where in ("open", "close") else 1
        x, y, ww, wh = win
        cx, cy = x + ww / 2, y + wh / 2
        size = small * (1 - away) + 12 / 190 * away
        cx, cy = cx + (spot[0] - cx) * away, cy + (spot[1] - cy) * away
        s.save()
        s.translate(Graphene.Point().init(cx, cy))
        s.scale(size, size)
        s.translate(Graphene.Point().init(-ww / 2, -wh / 2))
        window(shown)
        s.restore()


def page_motion(app, page):
    stage = MotionStage()
    over = Gtk.Overlay(child=stage)
    again = ui.chip("Play", stage.play, "play")
    again.set_halign(Gtk.Align.END)
    again.set_valign(Gtk.Align.END)
    again.set_margin_end(12)
    again.set_margin_bottom(12)
    over.add_overlay(again)
    page.append(over)
    still = ui.switch(app.prefs["reduced_motion"], lambda on: app.save(reduced_motion=on))
    speed = ui.slider(app.prefs["motion_speed"], .5, 2, lambda v: app.save(motion_speed=round(float(v), 2)),
                      lambda v: "Normal" if abs(v - 1) < .01 else f"{v:g}×", step=.25)
    strength = ui.slider(app.prefs["motion_strength"], 0, 150, lambda v: app.save(motion_strength=v), lambda v: f"{round(v)}%")
    page.append(ui.group(ui.row("Reduce motion", still, sub="Changes appear at once, in apps too"), ui.slider_row("Speed", speed),
                         ui.slider_row("Strength", strength)))
    switches, rows = {}, []
    for key, title, sub in PARTS:
        switches[key] = ui.switch(True, lambda on, k=key: app.save(motion_parts={
            **{a: b for a, b in app.prefs["motion_parts"].items() if a != k}, **({} if on else {k: False})}))
        rows.append(ui.row(title, switches[key], sub=sub))
        if key == "windows":
            effect = ui.segments(MINIMISE, app.prefs["minimise_effect"], lambda v: app.save(minimise_effect=v), "Minimise")
            rows.append(ui.row("Minimise", effect, sub="Fly: it gets smaller and flies into its icon. Genie: it bends and "
                               "pours into it, an experiment"))
    parts = ui.group(*rows)
    page.append(parts)

    def show(prefs, t):
        ui.set_switch(still, prefs["reduced_motion"])
        for key, s in switches.items():
            ui.set_switch(s, prefs["motion_parts"].get(key, True))
        parts.set_sensitive(not prefs["reduced_motion"])
        effect.show_value(prefs["minimise_effect"])
        effect.set_sensitive(bool(t.motion["parts"]["windows"]) and not t.low and mochi_hypr.available())
        stage.bent = prefs["minimise_effect"] == "genie" and not t.low
        speed.set_sensitive(not prefs["reduced_motion"])
        strength.set_sensitive(not prefs["reduced_motion"])
        pictures.get(walls.file_for(walls.chosen(prefs)), stage.show)
        key = (prefs["motion_speed"], prefs["motion_strength"], prefs["reduced_motion"], repr(prefs["motion_parts"]),
               prefs["minimise_effect"])
        stage.theme = t
        if key != getattr(show, "key", None):
            if hasattr(show, "key"):
                stage.play()
            show.key = key
    app.on_change(show)
    GLib.timeout_add(450, lambda: stage.play() and False)


# ---------------------------------------------------------------- Accessibility
TEXT = ((1.0, "100%"), (1.25, "125%"), (1.5, "150%"), (2.0, "200%"))
POINTERS = ((24, "Normal"), (36, "Large"), (48, "Extra large"))


def reader_off():
    if reader_state() == "on":
        ui.background(lambda: subprocess.run(["mochi-screen-reader", "off"], capture_output=True, timeout=30))


def reader_state():
    try:
        return subprocess.run(["mochi-screen-reader", "status"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "missing"


def page_access(app, page):
    s, p = interface(), app.prefs
    full = mochi_hypr.available()
    now = s.get_double("text-scaling-factor") if s is not None else 1.0
    text = ui.segments(TEXT, min((v for v, _t in TEXT), key=lambda v: abs(v - now)),
                       lambda v: s is not None and s.set_double("text-scaling-factor", v), "Text size")
    pointer = ui.segments(POINTERS, min((v for v, _t in POINTERS), key=lambda v: abs(v - mochi_prefs.pointer_size())),
                          lambda v: ui.background(mochi_prefs.set_pointer_size, v, done=lambda _r, e: e and app.toast(e)), "Bigger pointer")
    switches = {key: ui.switch(p[key], lambda on, k=key: app.save(**{k: on}))
                for key in ("high_contrast", "magnifier", "reduced_motion", "blur_off")}
    low = ui.switch(p["performance"] == "low", lambda on: app.save(performance="low" if on else "auto"))
    switches["magnifier"].set_sensitive(full)
    reader = ui.switch(False, lambda on: turn(on), sensitive=False)
    reader_sub = "Reads out what you move to. Orca's own keyboard commands need GNOME and don't work here."
    seeing = ui.group(ui.row("Text size", text, sub="The desktop follows at once; some apps after a restart"),
                      ui.row("High contrast", switches["high_contrast"], sub="Solid panels, strong borders"),
                      ui.row("Bigger pointer", pointer, sub=None if full else "In safe graphics: inside apps only"),
                      ui.row("Magnifier", switches["magnifier"], sub="Makes everything twice as big around the pointer. Super + plus and "
                             "minus work any time." if full else "In safe graphics: Super + plus and minus"),
                      ui.row("Screen reader", reader, sub=reader_sub), title="Seeing")
    page.append(seeing)
    page.append(ui.group(ui.row("Reduce motion", switches["reduced_motion"], sub="Changes appear at once"),
                         ui.row("Turn blur off", switches["blur_off"]),
                         ui.row("Low-resource mode", low, sub="Simple glass, short animations, no shadows. For slow or old PCs. "
                                "Graphics has more steps in between."),
                         title="Comfort and speed"))
    page.append(ui.group(ui.row("Everything works from the keyboard", ui.chip("Show the shortcuts", lambda: subprocess.Popen(
        ["mochi-shell-ctl", "shortcuts"])), sub="Super opens things, Tab and arrows move, Enter chooses, Escape closes. Super + D moves into the dock."),
        title="Keyboard"))

    def turn(on):
        reader.set_sensitive(False)

        def done(result, error):
            if error or result.returncode:
                app.toast(error or (result.stderr.strip().splitlines() or ["The screen reader didn't start"])[-1])
            ask()
        ui.background(lambda: subprocess.run(["mochi-screen-reader", "on" if on else "off"], capture_output=True, text=True, timeout=60),
                      done=done)

    def ask():
        def done(state, _error):
            reader.set_sensitive(state in ("on", "off"))
            ui.set_switch(reader, state == "on")
        ui.background(reader_state, done=done)
    ask()

    def show(prefs, _t):
        for key, sw in switches.items():
            ui.set_switch(sw, prefs[key])
        ui.set_switch(low, prefs["performance"] == "low")
    app.on_change(show)


