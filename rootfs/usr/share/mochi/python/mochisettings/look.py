"""Pages about how Mochi looks: Home, Appearance, Glass, Wallpaper, Icons."""

import datetime
import os

from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk

import mochi_apps
import mochi_bt
import mochi_icons
import mochi_net
import mochi_pages
import mochi_person
import mochi_power
import mochi_prefs
import mochi_sysinfo
import mochi_theme
import mochi_ui as ui
import mochi_wallpaper as walls
from mochi_tiles import tile

THUMB = (420, 236)


def css(t):
    acc = t["acc"]
    lines = [f"""
.mochi-app button.card-btn {{ all: unset; padding: 16px; border-radius: {round(16 * t.round)}px; background-color: var(--mochi-group); -gtk-icon-size: 24px; }}
.mochi-app button.card-btn:hover {{ background-color: var(--mochi-soft); }}
.mochi-app button.card-btn.on {{ box-shadow: inset 0 0 0 2px {t['fg']}; }}
.mochi-app .card-name {{ font-weight: 600; font-size: 15px; }}
.mochi-app button.look, .mochi-app button.wall {{ all: unset; font-weight: 600; font-size: 13px; }}
.mochi-app button.wall {{ font-weight: 500; font-size: 12.5px; }}
.mochi-app .pic {{ border-radius: 14px; box-shadow: 0 0 0 1px rgba(128,128,128,.35); }}
.mochi-app button.on > box > .pic, .mochi-app button.on > box > overlay > .pic {{ box-shadow: 0 0 0 3px {acc if mochi_theme.contrast(acc, t['wtint']) > 2 else t['fg']}; }}
.mochi-app button:hover > box > .pic {{ filter: brightness(1.06); }}
.mochi-app .stage {{ border-radius: {round(16 * t.round)}px; }}
.mochi-app .icon-set {{ padding: 16px; }}
.mochi-app button.symbol {{ all: unset; padding: 5px; border-radius: 14px; }}
.mochi-app button.symbol:hover {{ background-color: var(--mochi-soft); }}
.mochi-app button.symbol.on {{ box-shadow: inset 0 0 0 2px {acc}; }}
.logo-tile {{ min-width: 84px; min-height: 84px; border-radius: 23px; color: #ffffff; background-image: linear-gradient(180deg, #45474d, #101113);
  -gtk-icon-size: 60px; }}
"""]
    # The sample of glass on the Glass page: one class per part of the desktop.
    for part, p in t.parts.items():
        shadow = f"inset 0 1px 0 {white(p['hl'])}" + (f", 0 14px 30px rgba(0,0,0,{p['sh']:.2f})" if p["sh"] else "")
        lines.append(f".mochi-app .try.{part} {{ color: {p['fg']}; background-color: {mochi_theme.css(p['tint'], p['alpha'])}; "
                     f"background-image: linear-gradient(180deg, {white(p['rf'])}, {white(0)} 38%); border: 1px solid {white(p['line'])}; "
                     f"border-radius: {p['r']}px; box-shadow: {shadow}; padding: 14px 18px;"
                     + (f" backdrop-filter: blur({max(2, round(t.blur * .5))}px);" if p["blur"] else "") + " }"
                     f".mochi-app .try.{part} .more {{ color: {p['fg2']}; }}")
    return "\n".join(lines)


def white(alpha):
    return mochi_theme.css((255, 255, 255), alpha)


# ---------------------------------------------------------------- pictures
class Pictures:
    """Small versions of wallpapers, made on one background thread and kept."""

    def __init__(self):
        self.ready, self.waiting = {}, {}

    def get(self, path, done, size=THUMB):
        """done(texture) now or soon; nothing happens for an unreadable file."""
        key = (path, size)
        if key in self.ready:
            done(self.ready[key])
            return
        self.waiting.setdefault(key, []).append(done)
        if len(self.waiting[key]) > 1:
            return

        def work():
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size[0] * 2, size[1] * 2, True)
            wide = pix.get_width() > size[0] and pix.get_height() > size[1]
            if wide:
                f = max(size[0] / pix.get_width(), size[1] / pix.get_height())
                pix = pix.scale_simple(max(1, round(pix.get_width() * f)), max(1, round(pix.get_height() * f)),
                                       GdkPixbuf.InterpType.BILINEAR)
            return Gdk.Texture.new_for_pixbuf(pix)

        def finished(texture, _error):
            calls = self.waiting.pop(key, [])
            if texture is not None:
                self.ready[key] = texture
                for call in calls:
                    call(texture)
        ui.background(work, done=finished)


pictures = Pictures()


def cover(snapshot, texture, w, h):
    """Fill w x h with the texture, cutting what doesn't fit."""
    f = max(w / texture.get_width(), h / texture.get_height())
    tw, th = texture.get_width() * f, texture.get_height() * f
    snapshot.append_scaled_texture(texture, Gsk.ScalingFilter.LINEAR, rect((w - tw) / 2, (h - th) / 2, tw, th))


def rect(x, y, w, h):
    return Graphene.Rect().init(x, y, w, h)


def rgba(colour, alpha=1.0):
    r, g, b = mochi_theme.rgb(colour)
    c = Gdk.RGBA()
    c.red, c.green, c.blue, c.alpha = r / 255, g / 255, b / 255, alpha
    return c


class Picture(Gtk.Widget):
    """A wallpaper, filling its rounded frame."""

    __gtype_name__ = "MochiThumb"

    def __init__(self, high, corner=14, wide=120):
        super().__init__(overflow=Gtk.Overflow.HIDDEN)
        self.high, self.corner, self.wide = high, corner, wide
        self.texture = None
        self.add_css_class("pic")

    def do_measure(self, orientation, _for_size):
        return (self.wide, self.wide, -1, -1) if orientation == Gtk.Orientation.HORIZONTAL else (self.high, self.high, -1, -1)

    def show(self, texture):
        self.texture = texture
        self.queue_draw()

    def do_snapshot(self, s):
        w, h = self.get_width(), self.get_height()
        frame = Gsk.RoundedRect()
        frame.init_from_rect(rect(0, 0, w, h), self.corner)
        s.push_rounded_clip(frame)
        s.append_color(rgba((60, 62, 66)), rect(0, 0, w, h))
        if self.texture is not None:
            cover(s, self.texture, w, h)
        self.more(s, w, h)
        s.pop()

    def more(self, s, w, h):
        pass


class LookPicture(Picture):
    """A look in miniature: its bar, a panel with text and accent, its dock."""

    __gtype_name__ = "MochiLook"

    def __init__(self, height=104, radius=14, width=110):
        super().__init__(height, radius, width)
        self.theme = None

    def more(self, s, w, h):
        t, k = self.theme, h / 104
        if t is None:
            return

        def part(x, y, pw, ph, r, colour, alpha, line=0.0):
            shape = Gsk.RoundedRect()
            shape.init_from_rect(rect(x, y, pw, ph), r)
            s.push_rounded_clip(shape)
            s.append_color(rgba(colour, alpha), rect(x, y, pw, ph))
            s.pop()
            if line:
                s.append_border(shape, [1, 1, 1, 1], [rgba((255, 255, 255), line)] * 4)
        part(0, 0, w, 8 * k, 0, t["btint"], .8)
        part(10 * k, 20 * k, w * .46, 52 * k, 8 * k, t["tint"], max(.72, t["pa"]), t["line"])
        part(18 * k, 30 * k, min(30 * k, w * .3), 5 * k, 2.5 * k, t["fg"], 1)
        part(18 * k, 41 * k, min(44 * k, w * .38), 5 * k, 2.5 * k, t["acc"], .85)
        part(w * .24, h - 19 * k, w * .52, 13 * k, 6 * k, t["dtint"], .7, t["line"] * .8)


# ---------------------------------------------------------------- Home
def page_home(app, page):
    live = mochi_power.is_live()
    first = (mochi_person.name().split() or ["My"])[0]
    logo = ui.icon("hand-large", 60)
    logo.add_css_class("logo-tile")
    words = ui.box(ui.label("Mochi on a USB stick" if live else f"{first}'s PC", "big"),
                   ui.label(mochi_sysinfo.system_name() + (". Nothing here is kept after a restart." if live else ""), "dim", wrap=True),
                   vertical=True, hexpand=True, valign=Gtk.Align.CENTER)
    page.append(ui.box(logo, words, ui.chip("About this PC", lambda: app.show_page("about")), spacing=22, css=("grp", "icon-set")))

    cards = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=12)
    subs = {}
    for n, key in enumerate(("appearance", "wallpaper", "glass", "dock", "motion", "access")):
        _k, title, symbol, _w = next(p for p in mochi_pages.PAGES if p[0] == key)
        subs[key] = ui.label("", "dim", "small")
        inner = ui.box(ui.icon(symbol, 24), ui.box(ui.label(title, "card-name"), subs[key], vertical=True, vexpand=True,
                                                   valign=Gtk.Align.END), vertical=True)
        inner.get_first_child().set_halign(Gtk.Align.START)
        btn = ui.button(inner, lambda k=key: app.show_page(k), title, ("card-btn",), tip=False)
        btn.set_valign(Gtk.Align.FILL)
        btn.set_size_request(-1, 96)
        cards.attach(btn, n % 3, n // 3, 1, 1)
    page.append(cards)

    def tell(prefs, t):
        subs["appearance"].set_label(mochi_theme.LOOK_NAMES[t.look])
        subs["wallpaper"].set_label(walls.name_of(walls.chosen(prefs)))
        subs["glass"].set_label("Opacity, blur and tint")
        subs["dock"].set_label(f"{prefs['dock_size']} px icons")
        subs["motion"].set_label("Reduced" if prefs["reduced_motion"] else "On")
        subs["access"].set_label("Text, contrast, pointer, reader")
    app.on_change(tell)

    wifi_text, bt_text = ui.label("Asking…", "small", "dim"), ui.label("Asking…", "small", "dim")
    wifi = ui.switch(False, lambda on: ui.background(mochi_net.set_wifi, on, done=lambda _r, e: (e and app.toast(e), read())),
                     sensitive=False)
    bt = ui.switch(False, lambda on: ui.background(mochi_bt.set_powered, on, done=lambda _r, e: (e and app.toast(e), read())),
                   sensitive=False)
    rows = []
    for title, sub, control in (("Wi-Fi", wifi_text, wifi), ("Bluetooth", bt_text, bt)):
        r = ui.row(title, control)
        r.words.append(sub)
        rows.append(r)
    page.append(ui.group(*rows))

    def show(states, _error):
        net, blue = states or ({}, {})
        devices = [d for d in net.get("devices", []) if d["kind"] == "wifi"]
        wifi.set_sensitive(bool(net.get("available") and devices and net.get("wifi_hardware", True)))
        ui.set_switch(wifi, bool(devices and net.get("wifi_enabled")))
        there = next((d for d in devices if d["connected"]), None)
        other = any(d["connected"] for d in net.get("devices", []) if d["kind"] != "wifi")
        wifi_text.set_label(f"Connected to {there['ssid']}" if there else
                            "No Wi-Fi adapter. This PC is online another way." if other and not devices else
                            net.get("hint") or net.get("error") or "Not available" if not devices else
                            "On, not connected" if net.get("wifi_enabled") else "Off")
        adapters = blue.get("adapters") or []
        bt.set_sensitive(bool(adapters))
        ui.set_switch(bt, bool(adapters and adapters[0]["powered"]))
        names = [d["name"] for d in blue.get("devices", []) if d["connected"]]
        bt_text.set_label(("Connected to " + ", ".join(names) if names else "On, no devices connected")
                          if adapters and adapters[0]["powered"] else "Off" if adapters else mochi_bt.hint(blue) if blue else "Not available")

    def both():
        net, blue = mochi_net.status(), mochi_bt.state()
        net["hint"] = mochi_net.hint(net)
        return net, blue

    def read():
        ui.background(both, done=show)
    read()


# ---------------------------------------------------------------- Appearance
def page_appearance(app, page):
    looks = Gtk.Grid(column_homogeneous=True, column_spacing=12)
    cards = {}
    for n, (key, name) in enumerate(mochi_theme.LOOK_NAMES.items()):
        picture = LookPicture()
        btn = ui.button(ui.box(picture, ui.label(name, xalign=.5), vertical=True, spacing=9),
                        lambda k=key: app.save(**mochi_prefs.choose_look(app.prefs, k)), name, ("look",), tip=False)
        btn.set_valign(Gtk.Align.START)
        cards[key] = (btn, picture)
        looks.attach(btn, n, 0, 1, 1)
    page.append(looks)

    mode = ui.segments([("light", "Light"), ("dark", "Dark"), ("auto", "Automatic")], app.prefs["mode"],
                       lambda v: app.save(mode=v), "Mode")
    day = ui.segments([("pure", "Pure"), ("silver", "Silver"), ("custom", "Custom")], app.prefs["look_light"],
                      lambda v: app.save(look_light=v), "By day")
    night = ui.segments([("graphite", "Graphite"), ("colour", "Colourful"), ("custom", "Custom")], app.prefs["look_dark"],
                        lambda v: app.save(look_dark=v), "By night")
    day_row, night_row = ui.row("By day", day, sub="7 am to 7 pm"), ui.row("By night", night, sub="7 pm to 7 am")

    accents = ui.dots([(k, name, colour) for k, (name, colour, _on) in mochi_theme.ACCENTS.items()], None,
                      lambda v: app.save(**mochi_prefs.customise(app.prefs, accent=v)), "Accent colour")
    tints = ui.dots([(k, name, mochi_theme.hexa(colour)) for k, (name, colour) in mochi_theme.TINTS.items()], None,
                    lambda v: app.save(**mochi_prefs.customise(app.prefs, tint=v)), "Glass tint")
    for dots, key, title in ((accents, "accent", "Accent colour"), (tints, "tint", "Glass tint")):
        dots.append(own_colour(app, key, title))
    icons = ui.segments([("mono", "Monochrome"), ("colour", "Colour"), ("accent", "Accent")], None,
                        lambda v: app.save(icons=v), "Icons")
    keep = ui.switch(app.prefs["keep_wallpaper"], lambda on: app.save(keep_wallpaper=on))
    page.append(ui.group(ui.row("Mode", mode, sub="Automatic is dark from 7 pm to 7 am"), day_row, night_row,
                         ui.row("Accent colour", accents, sub="Buttons, switches and selected items"),
                         ui.row("Glass tint", tints, sub="The colour inside the glass itself"),
                         ui.row("Icons", icons),
                         ui.row("Keep my wallpaper when I change the look", keep,
                                sub="Off: each look brings the wallpaper it was made with")))

    flow = Adw.WrapBox(child_spacing=8, line_spacing=8)
    palettes = {}
    for key, (name, custom) in mochi_theme.PALETTES.items():
        btn = ui.chip(name, lambda c=custom: app.save(custom=dict(c), **mochi_prefs.choose_look(dict(app.prefs, custom=c), "custom")))
        palettes[key] = (btn, custom)
        flow.append(btn)
    page.append(ui.box(ui.label("Ready palettes", "h", margin_start=4), flow, vertical=True, spacing=8))

    def tell(prefs, t):
        for key, (btn, picture) in cards.items():
            (btn.add_css_class if key == t.look else btn.remove_css_class)("on")
            picture.theme = mochi_theme.resolve(prefs, look=key)
            choice = walls.chosen(prefs) if prefs["keep_wallpaper"] else picture.theme["wallpaper"]
            pictures.get(walls.file_for(choice), picture.show)
        mode.show_value(prefs["mode"])
        day.show_value(prefs["look_light"])
        night.show_value(prefs["look_dark"])
        for r in (day_row, night_row):
            r.set_visible(prefs["mode"] == "auto")
        raw = mochi_theme.tokens_for(t.look, prefs)
        accents.show_value(next((k for k, (_n, c, _o) in mochi_theme.ACCENTS.items() if c == raw["acc"]), None))
        tints.show_value(next((k for k, (_n, c) in mochi_theme.TINTS.items() if c == tuple(raw["tint"])), None))
        icons.show_value(t.icons)
        keep.quiet = True
        keep.set_active(prefs["keep_wallpaper"])
        keep.quiet = False
        for btn, custom in palettes.values():
            (btn.add_css_class if t.look == "custom" and prefs["custom"] == custom else btn.remove_css_class)("on")
    app.on_change(tell)


def own_colour(app, key, title):
    """The last dot: any colour, from GTK's own colour window."""
    def ask():
        dialog = Gtk.ColorDialog(title=title, with_alpha=False)

        def picked(d, result):
            try:
                c = d.choose_rgba_finish(result)
            except GLib.Error:
                return
            colour = mochi_theme.hexa((c.red * 255, c.green * 255, c.blue * 255))
            app.save(**mochi_prefs.customise(app.prefs, **{key: colour}))
        dialog.choose_rgba(app.win, rgba(mochi_theme.tokens_for(app.theme.look, app.prefs)["acc" if key == "accent" else "tint"]),
                           None, picked)
    btn = ui.button(ui.icon("eyedropper", 14), ask, f"{title}: another colour…", ("dot",))
    btn.set_halign(Gtk.Align.CENTER)
    return btn


# ---------------------------------------------------------------- Glass
GLASS_ROWS = (("opacity", "Opacity"), ("border", "Border"), ("highlight", "Highlight"), ("reflection", "Reflection"),
              ("shadow", "Shadow"))


def glass_base(raw, part, key):
    """The look's own value of one glass setting (0-1). Opacity: 0 is the thinnest glass, not none."""
    if key == "opacity":
        return mochi_theme.solidity(raw[{"bar": "ba", "dock": "da"}.get(part, "pa")])
    return raw[{"border": "line", "highlight": "hl", "reflection": "hl", "shadow": "sh"}[key]]


def glass_amount(glass, part, key):
    return glass.get(part, {}).get(key, glass.get("all", {}).get(key, 0))


def with_glass(glass, part, key, value):
    """`glass` with one value changed; values equal to the shared ones aren't kept twice."""
    new = {p: dict(own) for p, own in glass.items()}
    shared = new.get("all", {}).get(key, {"radius": None, "blur": True}.get(key, 0)) if part != "all" else \
        {"radius": None, "blur": True}.get(key, 0)
    own = new.setdefault(part, {})
    if value == shared:
        own.pop(key, None)
    else:
        own[key] = value
    return {p: own for p, own in new.items() if own}


def page_glass(app, page):
    state = {"part": "all"}
    back = Picture(150, 16)
    words = ui.label("This is your glass", "strong")
    more = ui.label("Text stays readable: Mochi keeps enough colour in it.", "small", "more", wrap=True)
    sample = ui.box(words, more, vertical=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css=("try", "quick"))
    sample.set_size_request(330, -1)
    stage = Gtk.Overlay(child=back)
    stage.add_overlay(sample)
    page.append(stage)

    chips = ui.box(spacing=6)
    part_buttons = {}
    for key, name in mochi_theme.PART_NAMES.items():
        btn = ui.chip(name, lambda k=key: pick(k))
        part_buttons[key] = btn
        chips.append(btn)
    page.append(chips)

    sheet = ui.box(vertical=True, css=("grp",))
    page.append(sheet)
    style = ui.segments([("frosted", "Frosted"), ("lens", "Lens")], app.prefs["glass_style"], lambda v: app.save(glass_style=v),
                        "Glass style")
    solid = ui.switch(app.prefs["reduce_transparency"], lambda on: app.save(reduce_transparency=on))
    flat = ui.switch(app.prefs["blur_off"], lambda on: app.save(blur_off=on))
    no_lens = ui.label("", "small", "dim", wrap=True)
    style_row = ui.row("Glass style", style, sub="Lens is lighter, like milk glass, and bends the edges of Mochi's windows. It needs a real graphics card.")
    style_row.words.append(no_lens)
    page.append(ui.group(
        style_row,
        ui.row("Reduce transparency", solid, sub="Panels become almost solid"),
        ui.row("Turn blur off", flat, sub="Saves graphics power on older PCs")))
    grids = {}

    def real_theme(prefs):
        """The theme as the desktop has it now, measured on the wallpaper in use."""
        path = walls.file_for(walls.chosen(prefs))
        if path not in grids:
            try:
                grids[path] = walls.cells(GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 180, False))
            except GLib.Error:
                grids[path] = None
        wall = walls.backdrop([grids[path]], prefs["wallpaper_dim"]) if grids[path] else None
        return mochi_theme.resolve(prefs, wall=wall, safe=app.dress.safe)

    def pick(part):
        state["part"] = part
        fill()

    def change(key, value):
        app.save(glass=with_glass(app.prefs["glass"], state["part"], key, value))

    def fill():
        """The sliders of the chosen part."""
        ui.clear(sheet)
        part, prefs = state["part"], app.prefs
        raw = mochi_theme.tokens_for(app.theme.look, prefs)
        glass = prefs["glass"]
        state["note"] = state["light"] = None

        def percent(v):
            return f"{round(v)}%"
        rows = []
        for key, title in GLASS_ROWS:
            if part == "bar" and key in ("highlight", "reflection", "shadow"):
                continue
            base = glass_base(raw, part, key)
            now = round(100 * mochi_theme.shift(base, glass_amount(glass, part, key)))
            s = ui.slider(now, 0, 100, lambda v, k=key, b=base: change(k, mochi_theme.unshift(b, v / 100)), percent)
            r = ui.slider_row(title, s)
            if key == "opacity":
                state["note"] = ui.label("", "small", "dim", wrap=True)
                state["note"].set_visible(False)
                r.words.append(state["note"])
            rows.append(r)
        if part == "all":
            s = ui.slider(app.theme.blur, 0, 60, lambda v: app.save(blur=v), lambda v: f"{round(v)} px")
            r = ui.slider_row("Blur, whole desktop", s)
            state["light"] = ui.label("", "small", "dim", wrap=True)
            r.words.append(state["light"])
            rows.insert(1, r)
        else:
            own = ui.switch(glass.get(part, {}).get("blur", True), lambda on: change("blur", on))
            rows.insert(1, ui.row("Blur what is behind it", own))
        if part != "bar":
            shared = glass.get("all", {}).get("radius")
            corner = {"all": raw["r"], "dock": 26}.get(part, raw["r"])
            now = glass.get(part, {}).get("radius", round(corner * shared / raw["r"]) if shared is not None and part != "all" else corner)
            s = ui.slider(now, 0, 40, lambda v: change("radius", v), lambda v: f"{round(v)} px")
            rows.append(ui.slider_row("Corner radius", s))
        if part != "all" and glass.get(part):
            rows.append(ui.row("Its own values", ui.chip("Same as everything", lambda: (
                app.save(glass={p: o for p, o in app.prefs["glass"].items() if p != part}), fill())),
                sub="This part no longer follows “Everything”"))
        for r in rows:
            sheet.append(r)
        show(app.prefs, app.theme)

    def show(prefs, t):
        part = state["part"]
        shown = "quick" if part == "all" else part
        for c in list(sample.get_css_classes()):
            if c in t.parts:
                sample.remove_css_class(c)
        sample.add_css_class(shown)
        words.set_label("This is your glass" if part == "all" else mochi_theme.PART_NAMES[part])
        for key, btn in part_buttons.items():
            (btn.add_css_class if key == part else btn.remove_css_class)("on")
            own = key != "all" and bool(prefs["glass"].get(key))
            btn.get_child().set_label(mochi_theme.PART_NAMES[key] + (" •" if own else ""))
        real = real_theme(prefs).parts[shown]
        if state.get("note") is not None:
            raised = real["alpha"] > real["wanted"] + .006
            state["note"].set_visible(raised)
            state["note"].set_label(f"Kept at {round(mochi_theme.solidity(real['alpha']) * 100)}% here, so small\ntext stays readable")
        # What the mode on the Graphics page decides is said here, where people look for it.
        mode = f"{mochi_theme.PERFORMANCE[t.performance]} mode (see Graphics)"
        if state.get("light") is not None:
            state["light"].set_visible(t.performance in ("low", "solid") or t.blur < t.soft)
            state["light"].set_label({"low": f"{mode}:\nthe glass shows only the wallpaper", "solid": f"{mode}: no blur"}.get(
                t.performance, f"{mode}:\nless than designed"))
        style.show_value(prefs["glass_style"])
        no_lens.set_visible(prefs["glass_style"] == "lens" and t.performance in ("low", "solid"))
        no_lens.set_label(f"{mode}: Frosted is shown instead.")
        for switch, on in ((solid, prefs["reduce_transparency"]), (flat, prefs["blur_off"])):
            ui.set_switch(switch, on or t.performance == "solid")
            switch.set_sensitive(t.performance != "solid")
        pictures.get(walls.file_for(walls.chosen(prefs)), back.show)
    fill()
    app.on_change(show)


# ---------------------------------------------------------------- Wallpaper
KINDS = (("all", "All"), ("Monochrome", "Monochrome"), ("Colourful", "Colour"), ("Original", "Mochi originals"), ("yours", "Yours"))


def screens():
    monitors = Gdk.Display.get_default().get_monitors()
    return [monitors.get_item(i) for i in range(monitors.get_n_items())]


def today():
    """The day a daily change counts from."""
    return datetime.date.today().toordinal()


class Sample(Picture):
    """The wallpaper as the settings show it: fit, position, dimming (blur comes with the picture)."""

    __gtype_name__ = "MochiSample"

    def __init__(self):
        super().__init__(210, 16, 300)
        self.dim = 0.0

    def more(self, s, w, h):
        if self.dim:
            s.append_color(rgba((0, 0, 0), self.dim), rect(0, 0, w, h))


def page_wallpaper(app, page):
    state = {"for": "desktop", "kind": "all", "want": None}
    sample = Sample()
    full = ui.chip("Full-screen preview", lambda: FullPreview(app, current()), "corners-out")
    add = ui.chip("Add picture", lambda: choose_picture(app, added), "plus")
    left = ui.box(sample, ui.box(full, add, spacing=8), vertical=True, spacing=12)
    left.set_size_request(372, -1)
    fit = ui.segments([("fill", "Fill"), ("fit", "Fit"), ("stretch", "Stretch"), ("crop", "Crop")], app.prefs["wallpaper_fit"],
                      lambda v: app.save(wallpaper_fit=v), "Fit")

    def line(title, key, low, high, unit="%"):
        s = ui.slider(app.prefs[key], low, high, lambda v: app.save(**{key: v}), lambda v: f"{round(v)}{unit}")
        s.key = key
        return ui.slider_row(title, s, wide=92), s
    zoom, zoom_s = line("Zoom", "wallpaper_zoom", 100, 300)
    across, across_s = line("Left, right", "wallpaper_x", 0, 100)
    down, down_s = line("Up, down", "wallpaper_y", 0, 100)
    dim, dim_s = line("Dim", "wallpaper_dim", 0, 70)
    blur, blur_s = line("Blur", "wallpaper_blur", 0, 60, " px")
    change = ui.segments([("off", "Off"), ("daily", "Daily"), ("times", "Set times")], app.prefs["wallpaper_change"],
                         lambda v: app.save(wallpaper_change=v, wallpaper_since=today() if v == "daily" else
                                            app.prefs["wallpaper_since"]), "Change by itself")
    lock = ui.segments([("same", "Same"), ("own", "Its own")], "own" if app.prefs["lock_wallpaper"] else "same",
                       lambda v: lock_choice(v), "Lock screen")
    right = ui.group(ui.row("Fit", fit), zoom, across, down, dim, blur, ui.row("Change by itself", change), ui.row("Lock screen", lock))
    right.set_hexpand(True)
    right.set_valign(Gtk.Align.START)
    page.append(ui.box(left, right, spacing=20))

    times = ui.box(vertical=True, css=("grp",))
    page.append(times)

    kinds = Adw.WrapBox(child_spacing=6, line_spacing=8, hexpand=True)
    kind_buttons = {}
    for key, name in KINDS:
        kind_buttons[key] = ui.chip(name, lambda k=key: (state.update(kind=k), gallery()))
        kinds.append(kind_buttons[key])
    target_box = ui.box(spacing=8, valign=Gtk.Align.START)
    page.append(ui.box(kinds, target_box, spacing=12))
    grid = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=14)
    page.append(grid)
    desk_group(app, page)

    # ---- for whom the next click is
    def targets():
        out = [("desktop", "Desktop")]
        if app.prefs["lock_wallpaper"]:
            out.append(("lock", "Lock screen"))
        if len(screens()) > 1:
            out += [("screen:" + (m.get_connector() or ""), f"Screen {m.get_connector()}") for m in screens()]
        return out + [(f"space:{n}", f"Workspace {n}") for n in range(1, 10)]

    def chosen_for(target, prefs):
        kind, _, name = target.partition(":")
        if kind == "lock":
            return walls.for_lock(prefs)
        if kind == "screen":
            return prefs["wallpaper_screens"].get(name, "")
        if kind == "space":
            return prefs["wallpaper_spaces"].get(name, "")
        return prefs["wallpaper"]

    def use(choice):
        kind, _, name = state["for"].partition(":")
        if kind == "lock":
            app.save(lock_wallpaper=choice)
        elif kind in ("screen", "space"):
            key = "wallpaper_screens" if kind == "screen" else "wallpaper_spaces"
            own = {k: v for k, v in app.prefs[key].items() if k != name}
            app.save(**{key: dict(own, **({name: choice} if choice else {}))})
        else:
            app.save(wallpaper=choice, wallpaper_since=today())

    def lock_choice(value):
        if value == "same":
            state["for"] = "desktop"
            app.save(lock_wallpaper="")
        else:
            app.save(lock_wallpaper=app.prefs["wallpaper"])
            state["for"] = "lock"
        aim()

    def aim():
        ui.clear(target_box)
        choices = targets()
        if state["for"] not in [c[0] for c in choices]:
            state["for"] = "desktop"
        pick = ui.drop_down(choices, state["for"], lambda v: (state.update({"for": v}), GLib.idle_add(lambda: aim() and False)))
        extra = None
        if state["for"].partition(":")[0] in ("screen", "space") and chosen_for(state["for"], app.prefs):
            extra = ui.chip("Same as the desktop", lambda: (use(""), aim()))
        ui.name_it(pick, "Which screen the picture you click is for", tip=True)
        for w in (extra, ui.label("for", "dim"), pick):
            if w is not None:
                target_box.append(w)
        gallery()

    def current():
        return chosen_for(state["for"], app.prefs) or walls.chosen(app.prefs)

    # ---- the gallery
    def gallery():
        ui.clear(grid)
        prefs = app.prefs
        for key, btn in kind_buttons.items():
            (btn.add_css_class if key == state["kind"] else btn.remove_css_class)("on")
        mine = [p for p in prefs["pictures"] if os.path.isfile(p)]
        kind_buttons["yours"].set_visible(bool(mine))
        items = [(w["id"], w["name"], w["path"], False) for w in walls.gallery() if state["kind"] in ("all", w["kind"])]
        if state["kind"] in ("all", "yours"):
            items += [(p, walls.name_of(p), p, True) for p in mine]
        state["cards"] = {}
        for n, (choice, name, path, own) in enumerate(items):
            picture = Picture(108, 12)
            pictures.get(path, picture.show)
            over = Gtk.Overlay(child=picture)
            if own:
                gone = ui.button(ui.icon("x", 12), lambda p=path: remove(p), f"Remove {name} from this list", ("wb",))
                gone.set_halign(Gtk.Align.END)
                gone.set_valign(Gtk.Align.START)
                gone.set_margin_top(6)
                gone.set_margin_end(6)
                over.add_overlay(gone)
            btn = ui.button(ui.box(over, ui.label(name), vertical=True, spacing=7), lambda c=choice: use(c), name, ("wall",), tip=False)
            btn.set_valign(Gtk.Align.START)
            state["cards"][choice] = btn
            grid.attach(btn, n % 4, n // 4, 1, 1)
        for n in range(len(items), 4):
            grid.attach(Gtk.Box(), n, 0, 1, 1)
        mark(app.prefs)

    def mark(prefs):
        for choice, btn in state.get("cards", {}).items():
            (btn.add_css_class if choice == chosen_for(state["for"], prefs) else btn.remove_css_class)("on")

    def added(path):
        ui.background(walls.import_picture, path, done=lambda new, err: app.toast(err) if err else (
            app.save(pictures=[p for p in app.prefs["pictures"] if p != new] + [new]), use(new), gallery()))

    def remove(path):
        """Off the list; Mochi's own copy goes too, the original stays where it is."""
        app.save(pictures=[p for p in app.prefs["pictures"] if p != path])
        if chosen_for("desktop", app.prefs) == path:
            app.save(wallpaper=walls.DEFAULT)
        if path.startswith(os.path.join(GLib.get_user_data_dir(), "mochi", "wallpapers") + "/"):
            try:
                os.remove(path)
            except OSError:
                pass
        gallery()

    # ---- set times
    def fill_times(prefs):
        ui.clear(times)
        times.set_visible(prefs["wallpaper_change"] == "times")
        if prefs["wallpaper_change"] != "times":
            return
        names = [(w["id"], w["name"]) for w in walls.gallery()] + [(p, walls.name_of(p)) for p in prefs["pictures"]]
        for i, (when, choice) in enumerate(prefs["wallpaper_times"]):
            entry = Gtk.Entry(text=when, max_width_chars=5, width_chars=5)
            ui.name_it(entry, f"From what time, number {i + 1}")
            entry.connect("activate", lambda e, n=i: set_time(n, e.get_text().strip()))
            focus = Gtk.EventControllerFocus()
            focus.connect("leave", lambda c, n=i: set_time(n, c.get_widget().get_text().strip()))
            entry.add_controller(focus)
            pick = ui.drop_down(names, choice, lambda v, n=i: save_times(n, 1, v))
            rm = ui.button(ui.icon("x", 12), lambda n=i: drop_time(n), "Remove this time", ("plain",))
            rm.set_sensitive(len(prefs["wallpaper_times"]) > 1)
            times.append(ui.row("From", entry, pick, rm))
        times.append(ui.row("Another time", ui.chip("Add", add_time, "plus")))

    def save_times(n, part, value):
        new = [list(x) for x in app.prefs["wallpaper_times"]]
        if n < len(new) and new[n][part] != value:
            new[n][part] = value
            app.save(wallpaper_times=sorted(new))
            if part == 0:
                fill_times(app.prefs)

    def set_time(n, text):
        parts = text.replace(".", ":").split(":")
        if len(parts) == 2 and all(p.isdigit() for p in parts) and int(parts[0]) < 24 and int(parts[1]) < 60:
            save_times(n, 0, f"{int(parts[0]):02d}:{int(parts[1]):02d}")
        elif text != app.prefs["wallpaper_times"][n][0]:
            app.toast("A time looks like 18:30")
            fill_times(app.prefs)

    def add_time():
        app.save(wallpaper_times=sorted([*app.prefs["wallpaper_times"], ["12:00", "drift-mono"]]))
        fill_times(app.prefs)

    def drop_time(n):
        app.save(wallpaper_times=[x for i, x in enumerate(app.prefs["wallpaper_times"]) if i != n])
        fill_times(app.prefs)

    # ---- the big sample
    def show(prefs, _t):
        for r in (zoom, across, down):
            r.set_visible(prefs["wallpaper_fit"] == "crop")
        fit.show_value(prefs["wallpaper_fit"])
        change.show_value(prefs["wallpaper_change"])
        lock.show_value("own" if prefs["lock_wallpaper"] else "same")
        for s in (zoom_s, across_s, down_s, dim_s, blur_s):
            if round(s.get_value()) != prefs[s.key]:
                s.quiet = True
                s.set_value(prefs[s.key])
                s.quiet = False
        sample.dim = 0 if state["for"] == "lock" else prefs["wallpaper_dim"] / 100
        sample.queue_draw()
        area = screens()[0].get_geometry()
        size = (372, 210)
        want = (walls.file_for(current()), size, *(prefs["wallpaper_" + k] for k in ("fit", "x", "y", "zoom", "blur")))
        if state.get("change") != (prefs["wallpaper_change"], len(prefs["pictures"])):
            state["change"] = (prefs["wallpaper_change"], len(prefs["pictures"]))
            fill_times(prefs)
        mark(prefs)
        if want == state["want"]:
            return
        state["want"] = want

        def drawn(pix, error):
            if want == state["want"] and error is None:
                sample.show(Gdk.Texture.new_for_pixbuf(pix))
        ui.background(lambda: walls.render(want[0], size[0] * 2, size[1] * 2, *want[2:6],
                                           round(want[6] * size[0] * 2 / max(1, area.width))), done=drawn)
    aim()
    app.on_change(show)


def choose_picture(app, done):
    dialog = Gtk.FileDialog(title="Choose a picture")
    images = Gtk.FileFilter(name="Pictures")
    images.add_mime_type("image/*")
    store = Gio.ListStore.new(Gtk.FileFilter)
    store.append(images)
    dialog.set_filters(store)

    def picked(d, result):
        try:
            f = d.open_finish(result)
        except GLib.Error:
            return
        if f and f.get_path():
            done(f.get_path())
    dialog.open(app.win, None, picked)


class FullPreview:
    """The wallpaper alone, as big as the screen. Any key or click closes it."""

    def __init__(self, app, choice):
        p = app.prefs
        area = screens()[0].get_geometry()
        scale = screens()[0].get_scale()
        size = round(area.width * scale), round(area.height * scale)
        self.win = Gtk.Window(application=app, title="Wallpaper preview", decorated=False, transient_for=app.win)
        picture = Sample()
        picture.corner, picture.dim = 0, p["wallpaper_dim"] / 100
        self.win.set_child(picture)
        ui.background(lambda: walls.render(walls.file_for(choice), *size, p["wallpaper_fit"], p["wallpaper_x"], p["wallpaper_y"],
                                           p["wallpaper_zoom"], round(p["wallpaper_blur"] * scale)),
                      done=lambda pix, err: picture.show(Gdk.Texture.new_for_pixbuf(pix)) if not err else self.win.close())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda *_: self.win.close() or True)
        self.win.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.win.close())
        picture.add_controller(click)
        self.win.fullscreen()
        self.win.present()


def desk_group(app, page):
    """What sits on the wallpaper: icons, the Mochi mark, widgets."""
    switches = {}
    rows = []
    for key, title, sub in (("desktop_icons", "Icons", "Home, Trash, Terminal and your Desktop folder"),
                            ("desktop_mark", "Mochi mark in the middle", "Fades away while windows are open"),
                            ("monitor", "System monitor widget", "Processor and memory over the last minute"),
                            ("clock", "Clock widget", None), ("weather", "Weather widget", "For the first city in the Weather app")):
        def flip(on, k=key):
            if k.startswith("desktop"):
                app.save(**{k: on})
            else:
                app.save(widgets=dict(app.prefs["widgets"], **{k: on}))
        switches[key] = ui.switch(False, flip)
        rows.append(ui.row(title, switches[key], sub=sub))
    page.append(ui.group(*rows, title="On the desktop"))

    def show(prefs, _t):
        for key, s in switches.items():
            ui.set_switch(s, prefs[key] if key.startswith("desktop") else prefs["widgets"].get(key, False))
    app.on_change(show)


# ---------------------------------------------------------------- Icons
SETS = (("mono", "Monochrome", "Black, white and silver tiles"), ("colour", "Colour", "Each app keeps its own colour"),
        ("accent", "Accent", "Everything in your accent colour"))


def icon_themes():
    """Installed icon themes with app icons, by name."""
    found = {}
    folders = [os.path.join(d, "icons") for d in (GLib.get_user_data_dir(), *GLib.get_system_data_dirs())] + [
        os.path.expanduser("~/.icons")]
    for folder in folders:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name, "index.theme")
            if name in ("hicolor", "default") or name in found or not os.path.isfile(path):
                continue
            keys = GLib.KeyFile()
            try:
                keys.load_from_file(path, GLib.KeyFileFlags.NONE)
                has = set(keys.get_keys("Icon Theme")[0])
                hidden = "Hidden" in has and keys.get_boolean("Icon Theme", "Hidden")
                if not hidden and "Directories" in has and keys.get_string("Icon Theme", "Directories"):
                    found[name] = keys.get_string("Icon Theme", "Name")
            except GLib.Error:
                continue
    return sorted(found.items(), key=lambda kv: kv[1].casefold())


def page_icons(app, page):
    grid = Gtk.Grid(column_homogeneous=True, column_spacing=12)
    cards = {}
    for n, (key, name, about) in enumerate(SETS):
        line = ui.box(spacing=10, halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=14, css=("try-" + key,))
        for aid in ("org.mozilla.firefox", "org.mochi.AI", "org.gnome.Nautilus", "org.gnome.Rhythmbox3"):
            line.append(tile(44, app={"id": aid, "icon": None}))
        btn = ui.button(ui.box(line, ui.label(name, "strong", xalign=.5), ui.label(about, "dim", "small", xalign=.5), vertical=True),
                        lambda k=key: app.save(icons=k), name, ("card-btn",), tip=False)
        btn.set_valign(Gtk.Align.FILL)
        cards[key] = btn
        grid.attach(btn, n, 0, 1, 1)
    page.append(grid)

    interface = mochi_prefs._interface()
    themes = icon_themes()

    def theme_chosen(value):
        if value == "":
            app.save(icons="auto")
            return
        if interface is not None:
            interface.set_string("icon-theme", value)
        app.save(icons="theme")
    now = interface.get_string("icon-theme") if interface is not None else ""
    pick = ui.drop_down([("", "Mochi's tiles"), *themes], now if app.prefs["icons"] == "theme" else "", theme_chosen)
    size = ui.slider(app.prefs["dock_size"], 36, 72, lambda v: app.save(dock_size=v), lambda v: f"{round(v)} px")
    gap = ui.slider(app.prefs["dock_gap"], 2, 24, lambda v: app.save(dock_gap=v), lambda v: f"{round(v)} px")
    page.append(ui.group(ui.row("Other icon themes", pick, sub="Any Linux icon theme you install appears here"),
                         ui.slider_row("Icon size in the dock", size), ui.slider_row("Space between them", gap)))

    apps = mochi_apps.installed()
    by_id = {a["id"]: a for a in apps}
    chosen = {"app": by_id.get(app.for_app or "")}
    app.for_app = None
    choose = Gtk.MenuButton(label="Choose app…", valign=Gtk.Align.CENTER)
    editor = ui.box(vertical=True)
    page.append(ui.box(ui.group(ui.row("Change one app's icon", choose,
                                       sub="Pick an app, then a picture or symbol. File links keep working.")), editor,
                       vertical=True, spacing=12))
    choose.set_popover(app_menu(apps, lambda a: (chosen.update(app=a), edit())))

    def set_icon(value):
        custom = {k: v for k, v in app.prefs["icon_custom"].items() if k != chosen["app"]["id"]}
        if value:
            custom[chosen["app"]["id"]] = value
        app.save(icon_custom=custom)
        edit()

    def edit():
        ui.clear(editor)
        a = chosen["app"]
        if a is None:
            return
        value = app.prefs["icon_custom"].get(a["id"], "")
        big = tile(52, app=a, custom=app.prefs["icon_custom"], own=app.theme.icons == "theme")
        known = a["id"] in mochi_icons.APPS
        buttons = [ui.chip("Choose a picture…", lambda: choose_picture(app, lambda p: ui.background(
            keep_picture, p, a["id"], done=lambda new, err: app.toast(err) if err else set_icon(new)))),
            ui.chip("The app's own icon", lambda: set_icon("own" if known else ""))]
        if known:
            buttons.append(ui.chip("Mochi's symbol", lambda: set_icon("")))
        head = ui.row(a["name"], *buttons, sub="Changed" if value else "As it comes", picture=big)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=14, min_children_per_line=6, homogeneous=True,
                           margin_start=12, margin_end=12, margin_top=10, margin_bottom=12, row_spacing=2, column_spacing=2)
        for name in mochi_icons.CHOICES:
            picture = tile(44, app=a, custom={a["id"]: "symbol:" + name})
            btn = ui.button(picture, lambda n=name: set_icon("symbol:" + n), name.replace("-", " "), ("symbol",))
            if value == "symbol:" + name:
                btn.add_css_class("on")
            flow.append(btn)
        sheet = ui.group(head)
        sheet.append(flow)
        editor.append(sheet)
    edit()

    def show(_prefs, t):
        for key, btn in cards.items():
            (btn.add_css_class if t.icons == key else btn.remove_css_class)("on")
    app.on_change(show)


def keep_picture(path, aid):
    """A square 256 px copy, so the icon stays when the original goes away."""
    pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 256, 256, True)
    folder = os.path.join(GLib.get_user_data_dir(), "mochi", "icons")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, aid.replace("/", "_") + f"-{int(GLib.get_real_time() // 1000000)}.png")
    pix.savev(target, "png", [], [])
    return target


def app_menu(apps, picked):
    """A searchable list of apps in a popover."""
    pop = Gtk.Popover()
    search = Gtk.SearchEntry(placeholder_text="Search apps")
    lst = ui.box(vertical=True)
    scroller = Gtk.ScrolledWindow(min_content_height=300, min_content_width=280, hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.set_child(lst)
    pop.set_child(ui.box(search, scroller, vertical=True, spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6))

    def fill(search):
        ui.clear(lst)
        for a in mochi_apps.search(apps, search.get_text()):
            btn = ui.button(ui.box(tile(28, app=a), ui.label(a["name"]), spacing=10), None, a["name"], ("nav",), tip=False)
            btn.connect("clicked", lambda b, a=a: (b.get_ancestor(Gtk.Popover).popdown(), picked(a)))
            btn.set_valign(Gtk.Align.FILL)
            lst.append(btn)
    search.connect("search-changed", fill)
    search.connect("map", lambda s: (s.set_text(""), fill(s)))
    return pop
