"""Phase 2: every panel and the menus of the right mouse button at 0% opacity, before and after.

These menus are popups, another kind of surface than the bar, the dock and the panels, and Hyprland
has rules of its own for them. So the glass of the panels says nothing about theirs.

What shines through is found without the words on the glass getting in the way: the same panel at
the same place, once over a page of text (or the desktop's icons) and once over nothing. Whatever
is different inside it came through the glass."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, WHITE, part, pixels, say, seen  # noqa: E402
from phase2_glass import LOOKS, PLAIN, TITLE, text_page  # noqa: E402

ICON = "libreoffice-writer"             # isn't running, so its menu is the same every time
PANELS = {"launcher": "mochi-launcher", "quick-settings": "mochi-quick", "notifications": "mochi-notes", "calendar": "mochi-calendar",
          "assistant": "mochi-assistant", "session": "mochi-session", "shortcuts": "mochi-shortcuts"}
SHADOW = (30, 48, 70, 48)                   # room for the shadow around every panel: top, right, bottom, left (mochishell/common.py)
ALIVE = {"launcher": 60, "calendar": 75}    # what moves by itself at the top: a blinking text mark, the clock
M = {"old": {}, "new": {}}


def grey(picture):
    w, h, px = picture
    return w, h, [(px[i] + px[i + 1] + px[i + 2]) / 3 for i in range(0, w * h * 3, 3)]


def difference(a, b):
    w, h, one = grey(a)
    _w, _h, two = grey(b)
    return w, h, [p - q for p, q in zip(one, two)]


def step(d, x0, x1, y0, y1):
    """The biggest step between two neighbours, to the right or downwards: sharp things have big ones."""
    w, _h, v = d
    return round(max(max(abs(v[y * w + x] - v[y * w + x + 1]), abs(v[y * w + x] - v[(y + 1) * w + x]))
                     for y in range(y0, y1 - 1) for x in range(x0, x1 - 1)), 1)


def edges(d, x0, x1, y0, y1, least=5):
    """How many places inside have such a step: a page of text has thousands, a blinking text mark 40."""
    w, _h, v = d
    return sum(abs(v[y * w + x] - v[y * w + x + 1]) > least or abs(v[y * w + x] - v[(y + 1) * w + x]) > least
               for y in range(y0, y1 - 1) for x in range(x0, x1 - 1))


def box(before, after, x0, x1, y0, y1, least=130):
    """Where a menu lies: what turned from white to dark there. Its shadow is less dark."""
    w, _h, v = difference(after, before)
    hits = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if abs(v[y * w + x]) > least]
    return min(x for x, _y in hits), max(x for x, _y in hits), min(y for _x, y in hits), max(y for _x, y in hits)


NAMES = {"mochi-launcher": "launcher", "mochi-quick": "quick", "mochi-notes": "notifications", "mochi-calendar": "calendar", "mochi-assistant": "assistant",
         "mochi-session": "session", "mochi-shortcuts": "shortcuts"}


def glass_of(t, namespace):
    """Where the glass of an open panel is: x from, x to, y from, y to. Since Phase 3 a surface can have room to spare,
    and the desktop says where the panel is in it."""
    at = t.state().get("at", {}).get(NAMES.get(namespace))
    if at:
        return at[0], at[0] + at[2], at[1], at[1] + at[3]
    levels = json.loads(t.guest("hyprctl layers -j")).popitem()[1]["levels"]
    s = next(s for level in levels.values() for s in level if s["namespace"] == namespace)
    return s["x"] + SHADOW[3], s["x"] + s["w"] - SHADOW[1], s["y"] + SHADOW[0], s["y"] + s["h"] - SHADOW[2]


def dock_menu(t, v, kind):
    """A dock icon's menu over a white window, empty and full of text."""
    at = []

    def look(name):
        t.move(1150, 300, .3)                           # far from the menu: the pointer is in the picture too
        time.sleep(1.2)
        bare = pixels(t)
        at.append(next(k["at"] for k in t.state()["dock_spots"][0] if k["key"] == ICON))     # the dock is wider while a window is open
        t.click(at[-1], 745, 1.8, "right")
        got = pixels(t)
        t.shot(f"{v}-dockmenu-{kind}-{name}")
        t.key("esc", 1)
        return bare, got
    before = {c["address"] for c in t.clients()}
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(before, 40)
    time.sleep(3)
    empty, over_empty = look("empty")
    t.close_all()
    text_page(t)
    text, over_text = look("text")
    t.close_all()
    x0, x1, y0, y1 = box(empty, over_empty, at[0] - 220, at[0] + 220, 100, 690)         # below that is the wallpaper, not the page
    inside = (x0 + 7, x1 - 7, y0 + 7, y1 - 3)           # clear of its round corners: beside them is the page itself
    M[v]["dock", kind] = {"menu": [x0, y0, x1 - x0, y1 - y0], "step": step(difference(over_text, over_empty), *inside),
                          "without the menu": step(difference(text, empty), *inside)}


def desktop_menu(t, v, kind):
    """The desktop's own menu over its icons, and at the same place without any icons."""
    def look(shown):
        t.prefs(f"desktop_icons={shown}")
        time.sleep(1.5)
        t.move(640, 420, .3)
        time.sleep(.8)
        bare = pixels(t)
        t.click(140, 62, 1.8, "right")
        got = pixels(t)
        t.shot(f"{v}-desktopmenu-{kind}-{'icons' if shown else 'none'}")
        t.key("esc", 1)
        return bare, got
    none, over_none = look(False)
    icons, over_icons = look(True)
    # The first two icons as far as the menu covers them; above the row that says "Hide icons" or "Show icons".
    place = (60, 91, 72, 190)
    M[v]["desktop", kind] = {"step": step(difference(over_icons, over_none), *place), "without the menu": step(difference(icons, none), *place)}


def panels(t, v, style):
    """Every panel and a notification's card, over a white window, empty and full of text."""
    def all_of(name):
        out, where = {}, {}
        t.guest("mochi-shell-ctl notifications")             # the list has to be the same both times: empty
        time.sleep(1.5)
        t.hook("press:Clear all")
        t.key("esc", 1)
        t.move(20, 500, .3)
        time.sleep(1)
        out["bare"] = pixels(t)
        for what, namespace in PANELS.items():
            t.guest(f"mochi-shell-ctl {what}")
            time.sleep(2.2)
            out[what], where[what] = pixels(t), glass_of(t, namespace)
            t.shot(f"{v}-panel-{style}-{what}-{name}")
            t.key("esc", 1.2)
        t.guest("notify-send -a Test 'A notification' 'Can the text behind this card be read?'")
        time.sleep(2)
        out["card"], where["card"] = pixels(t), glass_of(t, "mochi-toasts")
        t.shot(f"{v}-panel-{style}-card-{name}")
        time.sleep(8)
        return out, where
    before = {c["address"] for c in t.clients()}
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(before, 40)
    time.sleep(3)
    empty, at = all_of("empty")
    t.close_all()
    text_page(t)
    text, at_text = all_of("text")
    t.close_all()
    for what in (*PANELS, "card"):
        x0, x1, y0, y1 = at[what]
        place = (x0 + 12, x1 - 12, max(y0, 60) + ALIVE.get(what, 12), min(y1, 700) - 12)       # inside its round corners, over the page
        shine, bare = difference(text[what], empty[what]), difference(text["bare"], empty["bare"])
        M[v]["panel", f"{what}, {style}"] = {
            "at": [x0, y0, x1 - x0, y1 - y0], "same place": at[what] == at_text[what],
            "places": edges(shine, *place), "step": step(shine, *place), "without it": edges(bare, *place)}


def round_of(t, v):
    t.guest("gsettings set org.gnome.TextEditor restore-session false")
    t.close_all()                                       # the Welcome window
    for look, prefs in (("custom", LOOK), ("pure", LOOKS[2][1])):
        for style in ("frosted", "lens"):
            t.prefs(f'{prefs}, {PLAIN}'.replace('glass_style="frosted"', f'glass_style="{style}"').replace("glass={}", 'glass={"all": {"opacity": -100}}'))
            time.sleep(3)
            kind = f"{look}-{style}"
            t.step(f"{TITLE[v]}: menus of the right mouse button, everything at 0 percent", f"{look}, {style}: over a page of text, over icons",
                   lambda kind=kind: (desktop_menu(t, v, kind), dock_menu(t, v, kind) if look == "custom" else None))
    for style in ("frosted", "lens"):
        t.prefs(f'{LOOK}, glass={{"all": {{"opacity": -100}}}}, glass_style="{style}", blur=None')
        time.sleep(3)
        t.step(f"{TITLE[v]}: every panel at 0 percent, over a page of text",
               f"{style}: launcher, Quick Settings, notifications, calendar, assistant, power, shortcuts", lambda style=style: panels(t, v, style))
    t.prefs(f"{LOOK}, {PLAIN}")
    for key, value in M[v].items():
        seen(t, f"{v}: through the glass, {' '.join(key)}", value)


def verdict(t):
    for key, got in M["new"].items():
        was = M["old"].get(key)
        if key[0] == "panel":
            t.check(got["same place"] and got["without it"] > 500 and got["places"] == 0, f"nothing sharp behind the glass at 0%: {key[1]}", f"{got}; before: {was}")
        else:
            # The menu's own words lie over the soft light of an icon: that alone makes a step of 8.
            t.check(got["without the menu"] > 60 and got["step"] < 12, f"nothing sharp behind a menu at 0%: {key[0]}, {key[1]}", f"{got}; before: {was}")


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        part(t, "old: menus and panels", lambda t_: round_of(t_, "old"))


def scene(t):
    part(t, "new: menus and panels", lambda t_: round_of(t_, "new"))
    part(t, "verdict", verdict)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
