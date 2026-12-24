"""Phase 2: every panel and the menus of the right mouse button at 0% opacity, before and after.

These menus are popups, another kind of surface than the bar, the dock and the panels, and Hyprland
has rules of its own for them. So the glass of the panels says nothing about theirs.

What shines through is found without the words on the glass getting in the way: the same panel at
the same place, once over a page of text (or the desktop's icons) and once over nothing. Whatever
is different inside it came through the glass."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, WHITE, part, pixels, say, seen  # noqa: E402
from phase2_glass import LOOKS, PLAIN, TITLE, text_page  # noqa: E402

ICON = "libreoffice-writer"             # isn't running, so its menu is the same every time
PANELS = ("launcher", "quick-settings", "notifications", "calendar", "assistant", "session", "shortcuts")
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


def box(before, after, least):
    """Where the menu lies: what changed by a lot when it opened."""
    w, h, v = difference(after, before)
    hits = [i for i in range(w * h) if abs(v[i]) > least]
    columns, lines = {}, {}
    for i in hits:
        columns[i % w] = columns.get(i % w, 0) + 1
        lines[i // w] = lines.get(i // w, 0) + 1
    xs = sorted(x for x, n in columns.items() if n > 60)
    ys = sorted(y for y, n in lines.items() if n > 60)
    return xs[0], xs[-1], ys[0], ys[-1]


def dock_menu(t, v, kind):
    """A dock icon's menu over a white window, empty and full of text."""
    at = next(k["at"] for k in t.state()["dock_spots"][0] if k["key"] == ICON)

    def look(name):
        t.move(640, 300, .3)
        time.sleep(1.2)
        bare = pixels(t)
        t.click(at, 745, 1.8, "right")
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
    x0, x1, y0, y1 = box(empty, over_empty, 90)
    y1 = min(y1, 690)                                   # below that is the wallpaper, not the page
    inside = (x0 + 3, x1 - 3, y0 + 3, y1 - 3)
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
    # The first icons, right of the menu's edge; above the row that says "Hide icons" or "Show icons".
    place = (50, 100, 72, 190)
    M[v]["desktop", kind] = {"step": step(difference(over_icons, over_none), *place), "without the menu": step(difference(icons, none), *place)}


def panels(t, v, style):
    """Every panel and a notification's card, over a white window, empty and full of text."""
    def all_of(name):
        out = {}
        t.guest("mochi-shell-ctl notifications")             # the list has to be the same both times: empty
        time.sleep(1.5)
        t.hook("press:Clear all")
        t.key("esc", 1)
        t.move(20, 500, .3)
        time.sleep(1)
        out["bare"] = pixels(t)
        for what in PANELS:
            t.guest(f"mochi-shell-ctl {what}")
            time.sleep(2.2)
            out[what] = pixels(t)
            t.shot(f"{v}-panel-{style}-{what}-{name}")
            t.key("esc", 1.2)
        t.guest("notify-send -a Test 'A notification' 'Can the text behind this card be read?'")
        time.sleep(2)
        out["card"] = pixels(t)
        t.shot(f"{v}-panel-{style}-card-{name}")
        time.sleep(8)
        return out
    before = {c["address"] for c in t.clients()}
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(before, 40)
    time.sleep(3)
    empty = all_of("empty")
    t.close_all()
    text_page(t)
    text = all_of("text")
    t.close_all()
    for what in (*PANELS, "card"):
        x0, x1, y0, y1 = box(empty["bare"], empty[what], 90)
        place = (x0 + 12, x1 - 12, max(y0, 60) + 12, min(y1, 700) - 12)            # inside its round corners, over the page
        shine, bare = difference(text[what], empty[what]), difference(text["bare"], empty["bare"])
        M[v]["panel", f"{what}, {style}"] = {"at": [x0, y0, x1 - x0, y1 - y0], "places": edges(shine, *place), "step": step(shine, *place),
                                                "without it": edges(bare, *place)}


def round_of(t, v):
    t.guest("gsettings set org.gnome.TextEditor restore-session false")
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
        t.step(f"{TITLE[v]}: every panel at 0 percent, over a page of text", f"{style}: launcher, Quick Settings, notifications, calendar, assistant, power, shortcuts",
               lambda style=style: panels(t, v, style))
    t.prefs(f"{LOOK}, {PLAIN}")
    for key, value in M[v].items():
        seen(t, f"{v}: through the glass, {' '.join(key)}", value)


def verdict(t):
    for key, got in M["new"].items():
        was = M["old"].get(key)
        if key[0] == "panel":
            t.check(got["without it"] > 500 and got["places"] < 60, f"nothing sharp behind the glass at 0%: {key[1]}", f"{got}; before: {was}")
        else:
            t.check(got["without the menu"] > 60 and got["step"] < 6, f"nothing sharp behind a menu at 0%: {key[0]}, {key[1]}", f"{got}; before: {was}")


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        part(t, "old: menus and panels", lambda t_: round_of(t_, "old"))


def scene(t):
    part(t, "new: menus and panels", lambda t_: round_of(t_, "new"))
    part(t, "verdict", verdict)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
