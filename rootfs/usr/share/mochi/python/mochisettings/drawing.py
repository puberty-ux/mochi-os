"""Settings, Graphics: how much the desktop asks of the card, who draws the pointer, apps and
panels, and the picture test.

What the page says is asked from Hyprland, from systemd and from this window itself; the
reasons come from mochi_graphics. A choice counts at once for the pointer. A program keeps
the way of drawing it started with, so for apps there is "Switch now": the bar and the
dock start again, other programs follow when they are opened the next time.
"""

import os

from gi.repository import Gdk, GLib, Graphene, Gtk

import mochi_graphics as graphics
import mochi_hypr
import mochi_ui as ui

POINTERS = [("auto", "Automatic"), ("desktop", "The desktop"), ("card", "The graphics card")]
DRAWINGS = [("auto", "Automatic"), ("vulkan", "Vulkan"), ("gl", "OpenGL"), ("cairo", "The processor")]
TITLES = dict(DRAWINGS)
KINDS = {"GskVulkanRenderer": "vulkan", "GskGLRenderer": "gl", "GskCairoRenderer": "cairo"}


def css(t):
    good, bad = ("#7ddc9f", "#ff8f9e") if t.dark else ("#1d6b3a", "#9b1c33")
    return f"""
.mochi-app .proofs > flowboxchild {{ padding: 0; background: none; }}
.mochi-app .proof {{ border-radius: {round(12 * t.round)}px; }}
.mochi-app .right {{ color: {good}; font-weight: 600; }}
.mochi-app .off {{ color: {bad}; font-weight: 600; }}
"""


MODES = (("auto", "Automatic", "…"), ("premium", "Premium", "Everything as designed. For a card with power to spare"),
         ("balanced", "Balanced", "Half as much blur, and only the wallpaper behind the overview. Everything still moves"),
         ("low", "Low resource", "The glass shows only the wallpaper. Short animations, no shadows. For slow or old PCs"),
         ("solid", "Solid", "Hardly see-through, so there is nothing to soften"))


def speed(app, page):
    """How much the desktop asks of the graphics card."""
    checks, rows = {}, {}
    for key, name, about in MODES:
        checks[key] = Gtk.CheckButton(active=app.prefs["performance"] == key, valign=Gtk.Align.CENTER, group=checks.get("auto"))
        checks[key].connect("toggled", lambda c, k=key: c.get_active() and app.prefs["performance"] != k and app.save(performance=k))
        ui.name_it(checks[key], name)
        rows[key] = ui.row(name, picture=checks[key], sub=about, run=lambda c=checks[key]: c.set_active(True))
    page.append(ui.group(*rows.values(), title="Speed and effects"))
    said = rows["auto"].words.get_last_child()

    def told(choice, error):
        if app.dress.safe:
            said.set_label("Safe graphics is always solid. A choice here counts on the full desktop")
        elif not app.theme.slow:
            said.set_label("Premium on this PC")
        else:
            why = "its graphics card can't run at full speed" if error or not choice["glass"][0] else choice["glass"][1]
            said.set_label(f"Balanced on this PC: {why}")
    ui.background(graphics.now, done=told)

    def follow(prefs, _theme):
        checks[prefs["performance"]].set_active(True)
    app.on_change(follow)


def by(way):
    return "by the processor" if way == "cairo" else f"with {graphics.NAMES[way]}" if way else "the usual way"


class Proof(Gtk.Widget):
    """The test picture, one of its pixels on one pixel of the screen."""
    __gtype_name__ = "MochiProof"

    def __init__(self, path):
        super().__init__(overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.START, valign=Gtk.Align.START)
        self.texture = Gdk.Texture.new_from_filename(path)
        self.set_size_request(graphics.WIDE, graphics.HIGH)
        self.add_css_class("proof")

    def do_snapshot(self, snapshot):
        snapshot.append_texture(self.texture, Graphene.Rect().init(0, 0, graphics.WIDE, graphics.HIGH))


def pointer_now():
    """Who draws the pointer at this moment; None in safe graphics."""
    if not mochi_hypr.available():
        return None
    return "desktop" if mochi_hypr.query("getoption cursor:no_hardware_cursors").get("int") == 1 else "card"


def window_now(win):
    """How this window is being drawn: "vulkan", "gl", "cairo", or "" when it can't be told."""
    renderer = win.get_renderer()
    return KINDS.get(renderer.__gtype__.name, "") if renderer else ""


started_with = os.environ.get("GSK_RENDERER", "")


def groups(app, page):
    """Add the page's part about drawing."""
    if app.current != "graphics":
        return                       # the person has gone to another page meanwhile
    safe = bool(os.environ.get("MOCHI_SAFE_GRAPHICS"))
    pointer = ui.drop_down(POINTERS, app.prefs["pointer"], lambda v: choose(pointer=v))
    apps = ui.drop_down(DRAWINGS, app.prefs["drawing"], lambda v: choose(drawing=v))
    change = ui.chip("Switch now", lambda: switch())
    change.set_visible(False)
    test = ui.chip("Draw it", lambda: draw())
    rows = {"pointer": ui.row("Mouse pointer", pointer, sub="…"), "drawing": ui.row("Apps and panels", change, apps, sub="…"),
            "test": ui.row("Picture test", test, sub="Draws the same rings, shadows and corners in all three ways and compares them. "
                           "Nothing changes until you choose.")}
    page.append(ui.group(*rows.values(), title="Who draws the screen"))
    proofs = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1, max_children_per_line=3,
                         column_spacing=14, row_spacing=14, visible=False)
    proofs.add_css_class("proofs")
    page.append(proofs)
    noticed = ui.box(vertical=True)
    page.append(noticed)

    looks = {"left": 5}

    def say(name, text):
        rows[name].words.get_last_child().set_label(text)

    def choose(**changes):
        if all(app.prefs[k] == v for k, v in changes.items()):
            return
        app.save(**changes)
        GLib.timeout_add(1500, lambda: refresh() and False)      # by then the desktop has passed it on

    def read():
        return graphics.now(), pointer_now(), graphics.in_use(), graphics.remembered()["history"]

    def told(answer, error):
        if error:
            say("pointer", str(error))
            return
        choice, real, used, history = answer
        want, why = choice["pointer"]
        if real is None:
            say("pointer", "Safe graphics always draws it itself. A choice here counts on the full desktop.")
        else:
            who = "Drawn by the desktop" if real == "desktop" else "Drawn by the graphics card"
            say("pointer", f"{who}: {why}." if real == want else f"{who} right now.")
            if real != want and looks["left"]:                   # a slow desktop hasn't passed it on yet: look again, not for ever
                looks["left"] -= 1
                GLib.timeout_add(1500, lambda: refresh() and False)

        want, why = choice["drawing"]
        if not want and not graphics.has_3d():
            want, why = "cairo", "there is no 3D graphics driver here"
        here = window_now(app.win)
        if safe:
            text = "Safe graphics always draws them by the processor. A choice here counts on the full desktop."
        elif want != used:
            text = f"Drawn {by(used)} now, and {by(want)} from the next login on."
        elif started_with != used:
            text = f"Drawn {by(used)}: {why}. This window follows when you open it again."
        elif used and here not in ("", used):
            text = f"Drawn {by(here)}, because {graphics.NAMES[used]} doesn't start on this PC."
        else:
            text = f"Drawn {by(here or used)}: {why}."
        say("drawing", text)
        change.set_visible(not safe and want != used)

        ui.clear(noticed)
        if history:
            noticed.append(ui.group(*(ui.row(what, sub=when) for when, what in history[:-5:-1]), title="What Mochi noticed"))

    def refresh(*_):
        ui.background(read, done=told)
        return True

    def switch():
        change.set_sensitive(False)

        def done(_way, error):
            change.set_sensitive(True)
            app.toast("That didn't work now. It counts from the next login on." if error else "The bar and the dock start again.")
            GLib.timeout_add(1200, lambda: refresh() and False)
        ui.background(graphics.switch, done=done)

    def draw():
        test.set_sensitive(False)
        test.get_child().set_label("Drawing…")
        ui.background(graphics.test, graphics.WAYS, app.win.get_scale_factor(), done=seen)

    def seen(results, error):
        test.set_sensitive(True)
        test.get_child().set_label("Draw it again")
        if error:
            app.toast(error)
            return
        proofs.remove_all()
        for way, result in results.items():
            proofs.append(proof(app, way, result, choose))
        proofs.set_visible(True)
        refresh()

    def follow(prefs, _theme):
        looks["left"] = 5
        pointer.set_selected([v for v, _t in POINTERS].index(prefs["pointer"]))
        apps.set_selected([v for v, _t in DRAWINGS].index(prefs["drawing"]))
        refresh()
    app.on_change(follow)


def proof(app, way, result, choose):
    """One way of drawing: its picture, what the comparison says, and the button to use it."""
    words, tone = result["says"][:1].upper() + result["says"][1:], {True: "right", False: "off", None: "dim"}[result["ok"]]
    by_whom = result["by"] or ("Always correct, but the processor does all the work" if way == "cairo" else "")
    if result["soft"]:
        by_whom = "The processor would do it (llvmpipe)"
        if result["ok"]:                     # a fault is worth more than this remark
            words, tone = "Not on this card", "dim"
    picture = Proof(result["picture"]) if result["picture"] else ui.box(ui.label("No picture", "dim"), css=("note",))
    use = ui.button("Use this", lambda: choose(drawing=way), f"Draw apps {by(way)}")
    use.set_halign(Gtk.Align.START)
    use.set_sensitive(result["ok"] is not None and not result["soft"])

    def follow(prefs, _theme):
        chosen = prefs["drawing"] == way
        (use.add_css_class if chosen else use.remove_css_class)("on")
        use.get_child().set_label("Chosen" if chosen else "Use this")
    app.on_change(follow)
    card = ui.box(picture, ui.label(TITLES[way], "strong"), ui.label(words, "small", tone, wrap=True),
                  ui.label(by_whom, "small", "dim", wrap=True, chars=28) if by_whom else None, use, vertical=True, spacing=6)
    ui.name_it(card, f"{TITLES[way]}: {words}")
    return card
