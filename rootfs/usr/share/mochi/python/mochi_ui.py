"""Mochi's own apps: a window of the same glass as the desktop, and the rows and
controls their pages are made of (docs/DESIGN.md, "Settings").

Dress(app window) keeps an app in the current look: it reads the same settings
as the shell, follows changes at once, and draws Mochi's title bar buttons.
Everything else here is small helpers that return ordinary GTK widgets.
"""

import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

import mochi_hover  # noqa: E402
import mochi_hypr  # noqa: E402
import mochi_icons  # noqa: E402
import mochi_look  # noqa: E402
import mochi_prefs  # noqa: E402
import mochi_theme  # noqa: E402

ICONS = mochi_icons.FOLDER


def css(t):
    """The controls, in the numbers of Theme `t` (colours come from app_css's variables)."""
    acc, onacc = t["acc"], t["onacc"]

    def r(px):
        return round(px * t.round)

    def move(what, base):
        d = mochi_theme.ms(t, base)
        return ", ".join(f"{w} {d}ms cubic-bezier(.22,1,.36,1)" for w in what.split()) if d else "none"
    hard = t.high_contrast
    edge = "border: 1px solid var(--mochi-dim);" if hard else ""
    return f"""
.mochi-app button.wb, .mochi-app button.chip, .mochi-app button.nav, .mochi-app button.plain, .mochi-app button.dot,
.mochi-app button.seg {{ all: unset; transition: {move('background-color color', 140)}; }}
.mochi-app button:focus-visible, .mochi-app .focusable:focus-visible {{ outline: 2px solid {acc}; outline-offset: 2px; }}
.mochi-app button.wb {{ min-width: 28px; min-height: 28px; border-radius: 99px; background-color: var(--mochi-card); -gtk-icon-size: 12px; {edge} }}
.mochi-app button.wb:hover {{ background-color: {acc}; color: {onacc}; }}
.mochi-app headerbar {{ min-height: 46px; padding: 0 6px; background: none; box-shadow: none; }}
.mochi-app headerbar .title {{ font-weight: 600; }}

.mochi-app .h {{ font-size: 13px; font-weight: 600; }}
.mochi-app .page-title {{ font-size: 25px; font-weight: 600; letter-spacing: -.3px; }}
.mochi-app .big {{ font-size: 20px; font-weight: 600; }}
.mochi-app .strong {{ font-weight: 600; }}
.mochi-app .dim {{ color: var(--mochi-dim); }}
.mochi-app .small {{ font-size: 12.5px; }}
.mochi-app .mono {{ font-family: "Adwaita Mono", monospace; font-size: 12.5px; }}
.mochi-app .grp {{ background-color: var(--mochi-group); border-radius: {r(16)}px; {edge} }}
.mochi-app .grp > .row {{ min-height: 34px; padding: 8px 16px; }}
.mochi-app .grp > .row + .row {{ border-top: 1px solid var(--mochi-hair); }}
.mochi-app .grp > .row:first-child {{ border-top-left-radius: {r(16)}px; border-top-right-radius: {r(16)}px; }}
.mochi-app .grp > .row:last-child {{ border-bottom-left-radius: {r(16)}px; border-bottom-right-radius: {r(16)}px; }}
.mochi-app .grp > .row.press:hover {{ background-color: var(--mochi-soft); }}
.mochi-app .note {{ padding: 10px 14px; border-radius: {r(12)}px; background-color: var(--mochi-soft); }}
.mochi-app dialog sheet.background {{ background-color: var(--dialog-bg-color); }}

.mochi-app button.chip {{ min-height: 30px; padding: 0 13px; border-radius: 99px; font-size: 12.5px; font-weight: 500;
  background-color: var(--mochi-group); -gtk-icon-size: 14px; {edge} }}
.mochi-app .grp button.chip {{ background-color: var(--mochi-soft); }}
.mochi-app button.chip:hover, .mochi-app button.chip.on {{ background-color: {acc}; color: {onacc}; }}
.mochi-app button.chip.danger:hover {{ background-color: #d8323c; color: #ffffff; }}
.mochi-app button.chip:disabled, .mochi-app button.wb:disabled {{ opacity: .5; }}
.mochi-app button.plain {{ min-width: 30px; min-height: 30px; border-radius: 99px; -gtk-icon-size: 15px; }}
.mochi-app button.plain:hover {{ background-color: var(--mochi-soft); }}

.mochi-app .segs {{ padding: 3px; border-radius: {r(12)}px; background-color: var(--mochi-soft); }}
.mochi-app button.seg {{ min-height: 30px; padding: 0 14px; border-radius: {r(9)}px; font-size: 13px; font-weight: 500;
  transition: {move('background-color', 220)}; }}
.mochi-app button.seg:hover:not(.on) {{ background-color: var(--mochi-soft); }}
.mochi-app button.seg.on {{ background-color: {acc}; color: {onacc}; }}
.mochi-app button.dot {{ min-width: 28px; min-height: 28px; border-radius: 99px; box-shadow: inset 0 0 0 1px rgba(128,128,128,.5); }}
.mochi-app button.dot.on {{ outline: 2px solid var(--window-fg-color); outline-offset: 2px; }}

.mochi-app switch {{ min-width: 46px; min-height: 27px; border-radius: 99px; border: none; padding: 0; background-color: var(--mochi-track);
  transition: {move('background-color', 220)}; }}
.mochi-app switch > slider {{ min-width: 21px; min-height: 21px; margin: 3px; border-radius: 99px; background-color: #ffffff;
  border: none; box-shadow: 0 1px 4px rgba(0,0,0,.35); }}
.mochi-app switch:checked {{ background-color: {acc}; }}
.mochi-app switch:checked > slider {{ background-color: {onacc}; }}
.mochi-app switch image {{ opacity: 0; min-width: 0; }}
.mochi-app scale {{ min-height: 24px; padding: 0; margin: 0; }}
.mochi-app scale > trough {{ min-height: 6px; padding: 0 11px; border-radius: 9px; border: none; outline: none; background-color: var(--mochi-track); }}
.mochi-app scale > trough > highlight {{ min-width: 22px; min-height: 6px; margin: 0 -11px; border-radius: 9px; border: none; background: {acc}; }}
.mochi-app scale > trough > slider {{ min-width: 20px; min-height: 20px; margin: -7px -11px; border-radius: 99px; background: #ffffff;
  border: 1px solid rgba(0,0,0,.18); box-shadow: 0 2px 6px rgba(0,0,0,.30); }}
.mochi-app scale:focus-visible > trough > slider {{ outline: 2px solid {acc}; outline-offset: 2px; }}
.mochi-app levelbar > trough {{ min-height: 6px; padding: 0; border: none; border-radius: 9px; background-color: var(--mochi-track); }}
.mochi-app levelbar > trough > block {{ min-height: 6px; border: none; border-radius: 9px; background-color: transparent; }}
.mochi-app levelbar > trough > block.filled {{ background-color: {acc}; }}
.mochi-app levelbar.tight > trough > block.filled {{ background-color: {'#ff8a80' if t.dark else '#c62f3a'}; }}

/* GTK's and libadwaita's own widgets, where an app uses them */
.mochi-app button.text-button:not(.chip):not(.seg):not(.nav), .mochi-app button.mochi-primary, .mochi-app button.mochi-quiet {{
  min-height: 32px; padding: 0 16px; border-radius: 99px; font-weight: 500; font-size: 13px; box-shadow: none; {edge} }}
.mochi-app button.mochi-quiet {{ background-color: var(--mochi-soft); background-image: none; }}
.mochi-app button.mochi-quiet:hover {{ background-color: var(--mochi-track); }}
.mochi-app button.mochi-primary, .mochi-app button.suggested-action {{ background-color: {acc}; background-image: none; color: {onacc}; }}
.mochi-app .boxed-list, .mochi-app preferencesgroup > box > box {{ border-radius: {r(16)}px; box-shadow: none; {edge} }}
.mochi-app .boxed-list > row:first-child {{ border-top-left-radius: {r(16)}px; border-top-right-radius: {r(16)}px; }}
.mochi-app .boxed-list > row:last-child {{ border-bottom-left-radius: {r(16)}px; border-bottom-right-radius: {r(16)}px; }}
.mochi-app .boxed-list > row:selected {{ background-color: var(--mochi-soft); color: inherit; }}
.mochi-app preferencesgroup .heading {{ font-size: 13px; font-weight: 600; }}
.mochi-app entry {{ min-height: 34px; padding: 0 12px; border-radius: {r(12)}px; }}

.mochi-app .side {{ padding: 6px 10px 12px; }}
.mochi-app button.nav {{ min-height: 34px; padding: 0 12px; border-radius: {r(11)}px; font-size: 13.5px; font-weight: 500; -gtk-icon-size: 18px; }}
.mochi-app button.nav:hover {{ background-color: var(--mochi-card); }}
.mochi-app button.nav.on {{ background-color: {acc}; color: {onacc}; }}
.mochi-app button.nav.on .dim {{ color: inherit; }}
.mochi-app .find {{ min-height: 38px; padding: 0 12px; border-radius: {r(15)}px; background-color: var(--mochi-card);
  {edge or 'border: none;'} box-shadow: none; outline: none; }}
.mochi-app .find:focus-within {{ box-shadow: inset 0 0 0 2px {acc}; }}
.mochi-app dropdown > button, .mochi-app menubutton > button {{ min-height: 30px; padding: 0 12px; border-radius: 99px; font-size: 12.5px;
  font-weight: 500; background-color: var(--mochi-soft); background-image: none; box-shadow: none; -gtk-icon-size: 13px; {edge} }}
.mochi-app dropdown > button:hover, .mochi-app menubutton > button:hover {{ background-color: var(--mochi-track); }}
.mochi-app dropdown > button label, .mochi-app menubutton > button label {{ font-weight: 500; }}
.mochi-app .sheet {{ background-color: var(--mochi-sheet); }}
.mochi-app .page {{ padding: 24px 30px 30px; }}
"""


def cards_css(t):
    """Mochi Connections and Mochi AI: pages made of cards."""
    def r(px):
        return round(px * t.round)
    good, warn, bad = ("#7ddc9f", "#ffc266", "#ff8f9e") if t.dark else ("#1d6b3a", "#7a5300", "#9b1c33")
    return f"""
.mochi-app .mochi-title {{ font-size: 25px; font-weight: 600; letter-spacing: -.3px; }}
.mochi-app .mochi-sub {{ color: var(--mochi-dim); }}
.mochi-app .mochi-small {{ font-size: 12.5px; color: var(--mochi-dim); }}
.mochi-app .mochi-big {{ font-size: 20px; font-weight: 600; }}
.mochi-app .mochi-strong {{ font-weight: 600; }}
.mochi-app .mochi-card {{ padding: 16px; border-radius: {r(16)}px; background-color: var(--mochi-group);
  {'border: 1px solid var(--mochi-dim);' if t.high_contrast else ''} }}
.mochi-app .mochi-card-title {{ font-size: 15px; font-weight: 600; }}
.mochi-app .mochi-row {{ padding: 6px 4px; }}
.mochi-app .mochi-code, .mochi-app .mochi-secret {{ font-family: "Adwaita Mono", monospace; font-size: 26px; font-weight: 600; letter-spacing: 5px; }}
.mochi-app .status-good {{ color: {good}; font-weight: 600; }}
.mochi-app .status-warn {{ color: {warn}; font-weight: 600; }}
.mochi-app .status-bad {{ color: {bad}; font-weight: 600; }}
.mochi-app levelbar.mochi-bar > trough, .mochi-app levelbar.mochi-bar > trough > block {{ min-height: 9px; }}
.mochi-app .mochi-chip {{ padding: 3px 11px; border-radius: 99px; font-size: 12px; font-weight: 600; background-color: var(--mochi-soft); }}
.mochi-app .chip-gpu {{ color: {good}; }}
.mochi-app .chip-tight, .mochi-app .chip-ram {{ color: {warn}; }}
.mochi-app .chip-no {{ color: {bad}; }}
.mochi-app .bubble-me, .mochi-app .bubble-ai {{ padding: 10px 14px; border-radius: 18px; background-color: var(--mochi-soft); }}
.mochi-app .bubble-ai {{ border-bottom-left-radius: 5px; }}
.mochi-app .bubble-me {{ border-bottom-right-radius: 5px; background-color: {t['acc']}; color: {t['onacc']}; }}
.mochi-app textview.mochi-log, .mochi-app textview.mochi-log text {{ background: transparent; font-family: "Adwaita Mono", monospace; font-size: 12px; }}
"""


# ---------------------------------------------------------------- the window
class Dress:
    """Keeps `win` (any GTK window of a Mochi app) in the current look."""

    def __init__(self, win, extra=None, changed=None):
        """extra(theme) -> more CSS; changed(prefs, theme): called after every change."""
        self.win, self.extra, self.changed = win, extra, changed
        Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)      # Mochi's words are English, also where the system speaks Persian
        mochi_hover.tooltips_ignore_pointer()
        mochi_hover.rest(win)
        display = Gdk.Display.get_default()
        import os
        Gtk.IconTheme.get_for_display(display).add_search_path(os.environ.get("MOCHI_ICONS", ICONS))
        self.provider = Gtk.CssProvider()
        self.provider.connect("parsing-error", lambda _p, section, err: print(
            f"style: {section.to_string()}: {err.message}"))
        Gtk.StyleContext.add_provider_for_display(display, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)
        win.add_css_class("mochi-app")
        self.prefs = mochi_prefs.load()
        self.safe = bool(os.environ.get("MOCHI_SAFE_GRAPHICS"))
        self.apply()
        self.watcher = mochi_prefs.watch(self.follow)

    def follow(self, prefs):
        if prefs != self.prefs:
            self.prefs = prefs
            self.apply()

    def apply(self):
        self.theme = t = mochi_theme.resolve(self.prefs, safe=self.safe)
        try:
            gi.require_version("Adw", "1")
            from gi.repository import Adw
            Adw.StyleManager.get_default().set_color_scheme(
                Adw.ColorScheme.FORCE_DARK if t.dark else Adw.ColorScheme.FORCE_LIGHT)
        except (ImportError, ValueError):
            pass
        text = points(mochi_look.app_css(t) + css(t) + (self.extra(t) if self.extra else ""))
        self.provider.load_from_string(text)
        if self.changed:
            self.changed(self.prefs, t)


def points(sheet):
    """font-size in px -> pt: only points follow the text-size setting."""
    import re
    return re.sub(r"font-size:\s*([\d.]+)px", lambda m: f"font-size: {float(m.group(1)) * .75:g}pt", sheet)


def window_buttons(win):
    """Minimise, maximise, close. Hyprland has no minimise of its own and tells
    apps so, which is why these ask the desktop instead."""
    box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER, margin_end=4)

    def minimise():
        subprocess.Popen(["mochi-shell-ctl", "minimise"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def maximise():
        if mochi_hypr.available():
            background(lambda: mochi_hypr.dispatch('hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })'))
        elif win.is_maximized():
            win.unmaximize()
        else:
            win.maximize()
    for name, tip, run in (("minus", "Minimise", minimise), ("corners-out", "Maximise", maximise), ("x", "Close", win.close)):
        box.append(button(icon(name, 12), run, tip, ("wb",)))
    return box


def title_bar(win, symbol, title, *extra):
    """46 px: a small symbol, the app's name, anything of its own, the window buttons."""
    bar = box(icon(symbol, 16), label(title, "strong"), Gtk.Box(hexpand=True), *extra, window_buttons(win), spacing=9,
              margin_start=18, margin_end=6)
    bar.set_size_request(-1, 46)
    return Gtk.WindowHandle(child=bar)


def background(fn, *args, done=None):
    """Run fn(*args) on a thread; done(result, error) runs on the main loop."""
    def work():
        try:
            result, error = fn(*args), None
        except Exception as err:  # noqa: BLE001 - shown to the person
            result, error = None, err
        if done:
            GLib.idle_add(lambda: done(result, error) and False)
    threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- small widgets
def icon(name, size=None, line=False):
    img = Gtk.Image.new_from_icon_name(mochi_icons.symbol(name, line))
    if size:
        img.set_pixel_size(size)
    return img


def name_it(widget, text, tip=False):
    """What a screen reader calls it."""
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    widget.called = text                     # GTK can't be asked for it again
    if tip:
        widget.set_tooltip_text(text)


def label(text, *css_classes, wrap=False, xalign=0.0, chars=None, **kw):
    w = Gtk.Label(label=text, xalign=xalign, **kw)
    if wrap:
        w.set_wrap(True)
        w.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    else:
        w.set_ellipsize(Pango.EllipsizeMode.END)
    if chars:
        w.set_max_width_chars(chars)
    for c in css_classes:
        w.add_css_class(c)
    return w


def box(*children, vertical=False, spacing=0, css=(), **kw):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing, **kw)
    for c in children:
        if c is not None:
            b.append(c)
    for c in css:
        b.add_css_class(c)
    return b


def button(child, run, name, css_classes=("chip",), tip=True):
    """run() must not hold the button itself: GTK would never let go of the two. Connect to it instead (run=None);
    a handler gets the button it belongs to."""
    btn = Gtk.Button(child=Gtk.Label(label=child) if isinstance(child, str) else child, valign=Gtk.Align.CENTER)
    for c in css_classes:
        btn.add_css_class(c)
    name_it(btn, name, tip and not isinstance(child, str))
    if run:
        btn.connect("clicked", lambda *_: run())
    return btn


def chip(text, run, symbol=None, line=False):
    child = box(icon(symbol, 14, line), Gtk.Label(label=text), spacing=6) if symbol else Gtk.Label(label=text)
    return button(child, run, text, tip=False)


def ask(win, heading, body, yes=None, run=None, danger=False):
    """A question with two answers. run() after `yes`; anything else changes nothing. Without `yes`: only something to know."""
    from gi.repository import Adw            # not every program with these widgets has it
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("no", "Cancel" if yes else "Close")
    if yes:
        dialog.add_response("yes", yes)
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE if danger else Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("yes")
    dialog.set_close_response("no")
    dialog.connect("response", lambda _dialog, what: what == "yes" and run())
    dialog.present(win)


def group(*rows, title=None, sub=None):
    """Rows on one rounded sheet, with an optional heading above it."""
    sheet = box(*rows, vertical=True, css=("grp",))
    if not title:
        return sheet
    head = box(label(title, "h"), label(sub, "small", "dim", wrap=True) if sub else None, vertical=True, spacing=2,
               margin_start=4)
    return box(head, sheet, vertical=True, spacing=8)


def row(title, *controls, sub=None, picture=None, run=None):
    """One line of a group: what it is, a small explanation, and its control."""
    words = box(label(title, wrap=True), label(sub, "small", "dim", wrap=True) if sub else None, vertical=True,
                hexpand=True, valign=Gtk.Align.CENTER)
    r = box(picture, words, *controls, spacing=14, css=("row",))
    r.words = words
    for c in controls:
        if c is not None:
            c.set_valign(Gtk.Align.CENTER)
            if isinstance(c, (Gtk.Switch, Gtk.Scale, Gtk.DropDown, Gtk.Entry)):
                name_it(c, title)
    if run:
        r.add_css_class("press")
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: run())
        r.add_controller(click)
    return r


def switch(on, changed, sensitive=True):
    """changed(new state). The switch only moves; what it does is up to `changed`."""
    s = Gtk.Switch(active=on, sensitive=sensitive, valign=Gtk.Align.CENTER)
    s.quiet = False
    s.connect("notify::active", lambda w, _p: None if w.quiet else changed(w.get_active()))
    return s


def set_switch(s, on):
    """Show a state without reporting it as the person's wish."""
    s.quiet = True
    s.set_active(on)
    s.quiet = False


def segments(choices, current, changed, name=""):
    """A few choices side by side. choices: [(value, label)]."""
    b = box(spacing=2, css=("segs",), valign=Gtk.Align.CENTER)
    name_it(b, name)
    buttons = {}

    def show(value):
        for v, btn in buttons.items():
            (btn.add_css_class if v == value else btn.remove_css_class)("on")
            btn.update_state([Gtk.AccessibleState.PRESSED], [int(v == value)])     # GTK reads this one as a number
    for value, text in choices:
        btn = button(text, None, f"{name}: {text}" if name else text, ("seg",))
        btn.connect("clicked", lambda w, v=value: (w.get_parent().show_value(v), changed(v)))
        buttons[value] = btn
        b.append(btn)
    show(current)
    b.show_value = show
    b.buttons = buttons
    return b


def dots(choices, current, changed, name=""):
    """Round colour buttons. choices: [(value, label, '#colour')]."""
    b = box(spacing=9, valign=Gtk.Align.CENTER)
    buttons = {}

    def show(value):
        for v, btn in buttons.items():
            (btn.add_css_class if v == value else btn.remove_css_class)("on")
    for value, text, colour in choices:
        btn = button(Gtk.Box(), None, f"{name}: {text}", ("dot",))
        btn.connect("clicked", lambda w, v=value: (w.get_parent().show_value(v), changed(v)))
        btn.set_tooltip_text(text)
        paint(btn, colour)
        buttons[value] = btn
        b.append(btn)
    show(current)
    b.show_value = show
    return b


def paint(widget, colour):
    """A widget with its own background colour (one tiny stylesheet per colour)."""
    key = "c" + mochi_theme.hexa(colour)[1:]
    if key not in paint.known:
        provider = Gtk.CssProvider()
        provider.load_from_string(f".mochi-app button.dot.{key}, .{key} {{ background-color: #{key[1:]}; }}")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 11)
        paint.known.add(key)
    for c in list(widget.get_css_classes()):
        if len(c) == 7 and c[0] == "c" and c in paint.known:
            widget.remove_css_class(c)
    widget.add_css_class(key)


paint.known = set()


def slider(value, low, high, changed, say=lambda v: str(v), step=1, wide=None):
    """A line to drag, with its value in words beside it. changed(v) runs at most
    every 60 ms while dragging, so the desktop follows without falling behind."""
    scale = mochi_hover.follow(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step))
    scale.set_value(value)
    scale.set_hexpand(True)
    scale.set_draw_value(False)
    if wide:
        scale.set_size_request(wide, -1)
    text = label(say(value), "dim", xalign=1.0)
    text.set_width_chars(7)
    state = {"source": 0}

    def send():
        state["source"] = 0
        changed(state["value"])
        return False

    def moved(s):
        v = s.get_value()
        v = round(v / step) * step if step < 1 else round(v)
        text.set_label(say(v))
        state["value"] = v
        if not state["source"] and not getattr(s, "quiet", False):
            state["source"] = GLib.timeout_add(60, send)
    scale.connect("value-changed", moved)
    scale.said = text
    return scale


def slider_row(title, scale, sub=None, wide=190):
    r = row(title, scale, scale.said, sub=sub)
    r.words.set_hexpand(False)
    r.words.set_size_request(wide, -1)
    return r


def drop_down(choices, current, changed):
    """choices: [(value, label)]."""
    model = Gtk.StringList.new([text for _v, text in choices])
    d = Gtk.DropDown(model=model, valign=Gtk.Align.CENTER)
    values = [v for v, _t in choices]
    if current in values:
        d.set_selected(values.index(current))
    d.connect("notify::selected", lambda w, _p: 0 <= w.get_selected() < len(values) and changed(values[w.get_selected()]))
    return d


def let_go(page):
    """A page that was thrown away: take its controls out of their rows. Their handlers and the rows they write to hold
    each other; Python sees that nobody else needs them, and frees them, only when no row holds the controls any more.
    What a handler that is still on its way may write to (rows and their words) stays together."""
    holds = isinstance(page, (Gtk.Box, Gtk.Grid, Gtk.FlowBox)) or hasattr(page, "set_line_spacing")      # (Adw.WrapBox)
    if not holds and not isinstance(page, (Gtk.Overlay, Gtk.FlowBoxChild, Gtk.ScrolledWindow, Gtk.Viewport, Gtk.Button)):
        return                                # a control: what it is made of is its own business
    child = page.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        let_go(child)
        if not isinstance(child, (Gtk.Box, Gtk.Label, Gtk.Image)):
            if holds:
                page.remove(child)
            elif isinstance(page, Gtk.Overlay) and child is not page.get_child():
                page.remove_overlay(child)
        child = following


def clear(parent):
    child = parent.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        parent.remove(child)
        child = following
