"""Phase 2: the glass before and after, step by step in the same virtual PC.

With "overlay" in run.json the first half runs on the ISO as it is (a build from before the
repair); then it gets this checkout's files and does the same again. At the end the old files
come back for a moment, so that the speeds are compared fairly. Without an overlay (a finished
ISO) only the second half runs, with the same limits.

"SEEN" lines are measurements, "PASS" lines what has to be true of the new glass."""
import json
import os
import shlex
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, WHITE, new_window, part, pixels, rows, say, seen, share, usage  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LOOKS = (("custom", 'mode="dark", look_dark="custom", wallpaper="eclipse"'), ("graphite", 'mode="dark", look_dark="graphite", wallpaper="eclipse"'),
         ("pure", 'mode="light", look_light="pure", wallpaper="first-light"'), ("silver", 'mode="light", look_light="silver", wallpaper="silver-forms"'),
         ("colour", 'mode="dark", look_dark="colour", wallpaper="first-light-dusk"'))
PLAIN = 'glass={}, glass_style="frosted", blur=None'
THIN = {"old": -73, "new": -100}      # the amount that makes the bar 15% solid; for the dock two more (old: -71)
M = {"old": {}, "new": {}}            # what was measured
SUDO = "printf '\\n' | sudo -S"
TITLE = {"old": "Before", "new": "After"}


# ---------------------------------------------------------------- measuring
def lines(picture, x0, x1, y0, y1):
    """How much of the text behind a piece of glass can be seen: the mean step from one row of pixels to the next."""
    r = rows(picture, x0, x1, y0, y1)
    return round(sum(abs(a - b) for a, b in zip(r, r[1:])) / (len(r) - 1), 2)


def sharpest(picture, x0, x1, y0, y1):
    """The biggest step of brightness between two pixels next to each other."""
    w, _h, px = picture
    top = 0
    for y in range(y0, y1):
        line = [sum(px[(y * w + x) * 3:(y * w + x) * 3 + 3]) / 3 for x in range(x0, x1)]
        top = max(top, max(abs(a - b) for a, b in zip(line, line[1:])))
    return round(top, 1)


def piece(picture, x0, x1, y0, y1):
    w, _h, px = picture
    return [sum(px[(y * w + x) * 3:(y * w + x) * 3 + 3]) / 3 for y in range(y0, y1) for x in range(x0, x1)]


def colours(picture, x0, x1, y0, y1):
    """Red, green and blue of every pixel, one after the other."""
    w, _h, px = picture
    return [c for y in range(y0, y1) for c in px[(y * w + x0) * 3:(y * w + x1) * 3]]


def dock_place(t):
    """The dock's glass on the screen: x, y, w, h."""
    x, y, w, h = t.state()["dock_bounds"][0]
    surface = next(s for s in json.loads(t.guest("hyprctl layers -j")).popitem()[1]["levels"]["2"] if s["namespace"] == "mochi-dock")
    return x, surface["y"] + y, w, h


def text_page(t):
    """A white window full of text."""
    t.guest("for i in $(seq 60); do echo \"Line $i of a long text that lies behind the glass, to see how much of it can be read. "
            "Line $i goes on to the right.\"; done > /tmp/long.txt")
    t.guest(f"{WHITE} /tmp/long.txt > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(3)


# ---------------------------------------------------------------- B04: the strip, and what shines in from windows
def strip(t, v):
    t.prefs(LOOK)
    kinds = [(style, thin) for thin in (True, False) for style in ("frosted", "lens")]

    def look(style, thin):
        glass = f'glass={{"bar": {{"opacity": {THIN[v]}}}, "dock": {{"opacity": {THIN[v] + (2 if v == "old" else 0)}}}}}' if thin else "glass={}"
        t.prefs(f'{glass}, glass_style="{style}"')
        time.sleep(2.2)
        p = pixels(t)
        x, y, w, h = dock_place(t)
        ends = [round((a + b) / 2, 1) for a, b in zip(rows(p, x + 6, x + 16, y + 2, y + h - 2), rows(p, x + w - 16, x + w - 6, y + 2, y + h - 2))]
        return {"bar": rows(p, 300, 480, 0, 39), "dock": ends}

    def every(name):
        out = {}
        for style, thin in kinds:
            out[style, thin] = look(style, thin)
            t.shot(f"{v}-strip-{name}-{style}-{'thin' if thin else 'default'}")
        return out
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(3)

    def sweep():
        for amount in (0, -40, THIN[v]):
            t.prefs(f'glass={{"bar": {{"opacity": {amount}}}, "dock": {{"opacity": {amount}}}}}, glass_style="lens"')
            time.sleep(2)
    t.step(f"{TITLE[v]}: bar and dock, a white window between them", "Lens style, their opacity goes down to 15 percent", sweep)
    window = every("window")
    t.close_all()
    time.sleep(2)
    alone = every("alone")
    M[v]["strip"] = {}
    for kind in kinds:
        glow = {part_: round(max(a - b for a, b in zip(window[kind][part_], alone[kind][part_])), 1) for part_ in ("bar", "dock")}
        foot = alone[kind]["bar"]
        glow["rim"] = round(sum(foot[32:39]) / 7 - sum(foot[6:24]) / 18, 1)          # no window anywhere, and still brighter at its foot?
        M[v]["strip"][kind] = glow
        seen(t, f"{v}: light that gets into the glass, {kind[0]}, {'15%' if kind[1] else 'as designed'}",
             f"from a white window: bar +{glow['bar']}, dock +{glow['dock']}; the bar's foot without any window: +{glow['rim']} of 255")
        print("  bar with window:", window[kind]["bar"], "\n  bar alone:", foot, flush=True)
    t.prefs(PLAIN)


# ---------------------------------------------------------------- the design stays
def design(t, v):
    M[v]["design"] = {}
    for name, prefs in LOOKS:
        t.prefs(f"{prefs}, {PLAIN}")
        time.sleep(4)
        t.move(640, 600, .2)
        time.sleep(1)
        p = pixels(t)
        t.shot(f"{v}-design-{name}")
        x, y, w, h = dock_place(t)
        M[v]["design"][name] = {"bar": colours(p, 300, 500, 3, 36), "dock": colours(p, x + 30, x + w - 30, y + 3, y + 7) + colours(p, x + 4, x + 14, y + 20, y + h - 20)}
    # Lens: the middle of the bar and the upper half of the dock; at their edges it used to glow.
    M[v]["lens"] = {}
    for name, prefs in (LOOKS[0], LOOKS[2]):
        for style in ("frosted", "lens"):
            t.prefs(f'{prefs}, {PLAIN}, glass_style="{style}"'.replace('glass_style="frosted", ', "", 1))
            time.sleep(4)
            p = pixels(t)
            t.shot(f"{v}-style-{name}-{style}")
            x, y, w, h = dock_place(t)
            M[v]["lens"][name, style] = [round(sum(c) / len(c), 1) for c in (colours(p, 300, 500, 17, 23), colours(p, x + 4, x + 14, y + 14, y + 34))]
    seen(t, f"{v}: Frosted and Lens, how light the bar and the dock are", M[v]["lens"])
    t.prefs(f"{LOOK}, {PLAIN}")


def same_design(t):
    for name, new in M["new"]["design"].items():
        old = M["old"].get("design", {}).get(name)
        for place in ("bar", "dock") if old else ():
            diffs = [b - a for a, b in zip(old[place], new[place])]
            means = [sum(diffs[c::3]) / len(diffs[c::3]) for c in range(3)]
            worst = max(map(abs, diffs))
            t.check(len(old[place]) == len(new[place]) and max(map(abs, means)) < 2 and worst < 12, f"the look {name}: the {place} looks as it was designed",
                    f"red, green, blue on average {', '.join(f'{m:+.1f}' for m in means)} of 255, at most {worst}")


def same_lens(t):
    new, old = M["new"]["lens"], M["old"].get("lens")
    for name in ("custom", "pure"):
        lighter = [round(b - a, 1) for a, b in zip(new[name, "frosted"], new[name, "lens"])]
        was = [round(b - a, 1) for a, b in zip(old[name, "frosted"], old[name, "lens"])] if old else None
        t.check(all(v > (6 if name == "custom" else .5) for v in lighter), f"Lens isn't just another word for Frosted: {name}", f"lighter by {lighter} of 255; before: {was}")
        if old:
            t.check(all(abs(a - b) < 5 for a, b in zip(new[name, "lens"], old[name, "lens"])), f"Lens looks as it did: {name}, bar and dock",
                    f"{new[name, 'lens']}, before {old[name, 'lens']}")


# ---------------------------------------------------------------- B05: seeing through
def see_through(t, v):
    out = M[v]["through"] = {}
    for name, prefs in (("dark", LOOK), ("light", LOOKS[2][1])):
        t.prefs(f"{prefs}, {PLAIN}")
        time.sleep(3)

        def down():
            for amount in (0, -50, -100):
                t.prefs(f'glass={{"all": {{"opacity": {amount}}}}}')
                time.sleep(2.2)
                t.press("Mochi menu", 1.8)
                p = pixels(t)
                t.shot(f"{v}-menu-{name}{amount}")
                # Between the words "About this PC" and "Settings", in front of the first icon of the desktop.
                out[name, amount] = {"menu": sharpest(p, 20, 150, 84, 94), "bar": sharpest(p, 300, 480, 4, 34)}
                if v == "new":
                    s = t.state()
                    out[name, amount].update(on=s["on"].get("menu"), alpha=s["alpha"])
                t.key("esc", .8)
        t.step(f"{TITLE[v]}: the Mochi menu over the desktop's icons", "Opacity of everything: as designed, half of it, 0 percent", down)
    t.prefs(LOOK)
    text_page(t)
    for amount in (-100, 0):
        t.prefs(f'glass={{"all": {{"opacity": {amount}}}}}')
        time.sleep(2)
        t.guest("mochi-shell-ctl quick-settings")
        time.sleep(2)
        t.shot(f"{v}-quick-over-text{amount}")
        t.key("esc", .8)
    t.close_all()
    t.prefs(PLAIN)
    for key, value in out.items():
        seen(t, f"{v}: seeing through, {key[0]}, opacity {key[1]}", value)


# ---------------------------------------------------------------- B10, B11, B17: Settings
def settings(t, v):
    t.prefs(f'{LOOK}, glass={{}}, glass_style="lens"')
    text_page(t)
    shutil.copy(os.path.join(HERE, "../../drive_settings.py"), os.path.join(t.serve, "drive_settings.py"))
    t.guest(f"curl -s -o /tmp/drive_settings.py http://10.0.2.2:{t.share_port}/drive_settings.py; rm -f /tmp/settings-answer.json")
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user python3 /tmp/drive_settings.py /tmp/settings-answer.json power")
    w = t.wait_window(before, 40)
    time.sleep(5)
    x, y = w["at"]
    out = M[v]["settings"] = {}

    def show():
        t.move(640, 650, .3)
        for style in ("frosted", "lens"):
            t.prefs(f'glass_style="{style}"')
            time.sleep(2.5)
            p = pixels(t)
            t.shot(f"{v}-settings-{style}")
            out[style] = lines(p, x + 165, x + 205, y + 100, y + 560)
        t.move(x + 570, y + 405, .6)                                # the last row of a card, below the tabs of its group
        time.sleep(1.5)
        p = pixels(t)
        t.shot(f"{v}-settings-row")
        corner, beside = (piece(p, x + dx, x + dx + 2, y + dy, y + dy + 2) for dx, dy in ((255, 429), (255, 436)))
        row = piece(p, x + 400, x + 420, y + 423, y + 427)
        out["corner"] = {"corner": round(sum(corner) / 4), "beside the card": round(sum(beside) / 4), "row": round(sum(row) / len(row))}
    t.step(f"{TITLE[v]}: Settings over a page of text", "Frosted, then Lens; then the mouse on the last row of a card", show)
    out["list"] = t.settings_say("chosen:")["value"]
    for key, value in out.items():
        seen(t, f"{v}: Settings, {key}", value)
    t.close_all()
    t.prefs(PLAIN)


# ---------------------------------------------------------------- B09, B18: panels opened from the bar
def panels(t, v):
    t.prefs(f"{LOOK}, {PLAIN}")
    out = M[v]["panels"] = {}

    def title():
        return piece(pixels(t), 920, 1260, 46, 90)

    def hint():
        t.move(640, 500, .3)
        t.guest("mochi-shell-ctl notifications")
        time.sleep(2)
        plain = title()
        t.key("esc", 1)
        x, y = t.where("Notifications")
        t.move(x, y)
        time.sleep(2)
        t.shot(f"{v}-hint")
        t.click(x, y, 2)
        t.shot(f"{v}-hint-over-panel")
        out["hint"] = sum(abs(a - b) > 8 for a, b in zip(plain, title()))
        t.key("esc", 1)
        t.move(640, 500, .3)
    t.step(f"{TITLE[v]}: a hint of the bar, then its panel opens", "The mouse rests on the bell, then clicks", hint)

    def page():
        for name, words in (("sound", "Sound:"), ("network", t.state()["bars"][0]["network"]["text"])):
            t.click(*t.where(words), 1.6)
            if v == "new":
                out[name] = t.state()["page"]
            t.key("esc", .4)                  # back to the main page
            t.key("esc", 1)                   # and closed: the next one opens anew
    t.move(640, 500, .3)
    t.step(f"{TITLE[v]}: a page of Quick Settings opened from the bar", "Sound, then the network, slowed down", page, slow=True)
    for key, value in out.items():
        seen(t, f"{v}: panels, {key}", value)


# ---------------------------------------------------------------- 2.1 and 2.4: shadows and surfaces
def surfaces(t, v):
    """Next to a panel the picture has to stay as sharp as before: only the glass is frosted, neither its
    shadow nor what catches a click elsewhere."""
    t.prefs(f"{LOOK}, {PLAIN}")
    text_page(t)
    out = M[v]["surfaces"] = {}
    before = pixels(t)
    t.guest("mochi-shell-ctl quick-settings")
    time.sleep(2)
    after = pixels(t)
    t.shot(f"{v}-shadow")
    found = {s["namespace"]: [s["w"], s["h"]] for level in json.loads(t.guest("hyprctl layers -j")).popitem()[1]["levels"].values() for s in level}
    edge = 1280 - found["mochi-quick"][0] + 48                               # its surface reaches 48 px further for the shadow
    for name, x0, x1 in (("in the shadow", edge - 26, edge - 4), ("far away", 300, 322)):
        a, b = lines(before, x0, x1, 150, 600), lines(after, x0, x1, 150, 600)
        out[name] = round(b / a, 2)
    out["sizes"] = found
    seen(t, f"{v}: how sharp the text beside Quick Settings stays (1 is untouched; a shadow darkens it a little)", out)
    t.key("esc", 1)

    def opening():
        t.guest("mochi-shell-ctl quick-settings")
        time.sleep(3.2)
        t.key("esc", .3)
        time.sleep(1)
    t.step(f"{TITLE[v]}: Quick Settings opens over a page of text", "Slowed down: no halo, no frosted shadow", opening, slow=True)
    t.close_all()


# ---------------------------------------------------------------- what it costs
def speed(t, name, blur=""):
    t.prefs(f"{LOOK}, {PLAIN}{blur}")
    share(t, "fps_probe.py")
    new_window(t)

    def launcher():
        for _ in range(3):
            t.guest("mochi-shell-ctl launcher")
            time.sleep(1.1)
            t.guest("mochi-shell-ctl launcher")
            time.sleep(.9)

    def dock():
        spots = {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}
        for _ in range(2):
            t.move(spots["launcher"], 745, .4)
            t.move(spots["trash"], 745, 1.6)
        t.move(640, 300, .4)
    out = M.setdefault("speed", {}).setdefault(name, {})
    for scene_, fn in (("nothing", lambda: time.sleep(6)), ("launcher", launcher), ("dock", dock)):
        got = []
        for _ in range(2):
            a, began = usage(t), time.time()
            t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
            time.sleep(.6)
            fn()
            time.sleep(max(0, 7.5 - (time.time() - began)))
            b, took = usage(t), time.time() - began
            f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
            got.append(((b["Hyprland"][0] - a["Hyprland"][0]) / took, (b["mochi-shell"][0] - a["mochi-shell"][0]) / took, f.get("fps") or 0, f.get("p95_ms") or 0))
        hypr, shell, fps, slow = (sum(g[i] for g in got) / len(got) for i in range(4))
        out[scene_] = round(fps, 1)
        seen(t, f"speed {name}, {scene_}", f"{fps:.1f} pictures/s, slowest 5% {slow:.0f} ms, Hyprland {hypr:.0f}% of a core, shell {shell:.0f}%")
    out["memory"] = {n: round(value[1] / 1024) for n, value in usage(t).items()}
    seen(t, f"speed {name}, memory in MiB", out["memory"])
    t.close_all()


# ---------------------------------------------------------------- only in the new glass
def hiding(t):
    """A dock that hides comes out over windows: there Hyprland has to soften again."""
    t.prefs(f'{LOOK}, glass={{"dock": {{"opacity": -100}}}}, glass_style="frosted"')
    text_page(t)
    t.prefs("dock_autohide=True")
    time.sleep(2.5)

    def out():
        t.move(640, 799, .6)
        time.sleep(2.5)
    t.step("After: a dock that hides, over a page of text", "It comes out over the window; Hyprland softens the text behind it", out)
    s, p = t.state(), pixels(t)
    t.shot("new-dock-over-text")
    x, y, w, h = dock_place(t)
    sharp, plain = lines(p, x + 5, x + 17, y + 8, y + h - 8), lines(p, x - 40, x - 20, y - 60, y - 5)
    t.check(s["frost"] == [[True, False]] and sharp < plain / 5, "a dock that comes out over a window is frosted by Hyprland", f"text {plain}, behind the dock {sharp}")
    t.move(640, 300, .4)
    t.prefs("dock_autohide=False")
    time.sleep(2.5)
    a = rows(pixels(t), x + 6, x + 16, y + 2, y + h - 2)
    t.close_all()
    time.sleep(2)
    b = rows(pixels(t), x + 6, x + 16, y + 2, y + h - 2)
    glow = max(p_ - q for p_, q in zip(a, b))
    t.check(t.state()["frost"] == [[True, True]] and glow < 2, "and when it stays out again, no window shines into it", f"+{glow:.1f} of 255")
    t.prefs(PLAIN)


def light(t):
    """As on the owner's PC: mochi-graphics says that the card can't run at full speed."""
    t.guest("systemctl --user set-environment MOCHI_GLASS=light; systemctl --user restart mochi-shell")
    time.sleep(8)
    t.prefs(f"{LOOK}, {PLAIN}")
    time.sleep(2)
    asked = t.guest("for o in size passes; do hyprctl getoption decoration:blur:$o | head -1; done")
    t.check("int: 5" in asked and "int: 2" in asked, "light glass: Hyprland softens with size 5 in two passes", asked)
    t.shot("new-light-desktop")
    t.press("Mochi menu", 1.8)
    s = t.state()
    t.check(s["on"]["menu"] == ["icons"], "light glass: the menu knows about the icons behind it", s["on"])
    t.shot("new-light-menu")
    t.key("esc", .8)
    before = {c["address"] for c in t.clients()}
    t.guest("MOCHI_GLASS=light setsid mochi-settings --page glass > /dev/null 2>&1 &")
    t.wait_window(before, 40)
    time.sleep(4)
    t.shot("new-light-settings")
    t.close_all()
    speed(t, "new, light glass")
    t.prefs("blur=30")
    time.sleep(2)
    asked = t.guest("for o in size passes; do hyprctl getoption decoration:blur:$o | head -1; done")
    t.check("int: 9" in asked and "int: 3" in asked, "light glass: a person's own choice in Settings wins", asked)
    t.prefs('glass_style="lens"')
    time.sleep(2)
    asked = t.guest("for o in variant acrylic:clarity acrylic:tint; do hyprctl getoption decoration:blur:$o | head -1; done; hyprctl configerrors")
    t.check(asked.split() == ["int:", "8", "float:", "0.000000", "int:", str(0x14EEF5FF)], "Lens: Hyprland takes its values, and has nothing to complain about", asked)
    t.guest("systemctl --user unset-environment MOCHI_GLASS; systemctl --user restart mochi-shell")
    time.sleep(8)
    t.prefs(PLAIN)


def second_screen(t):
    t.prefs(f'{LOOK}, glass={{"all": {{"opacity": -100}}}}, glass_style="frosted"')
    t.guest("hyprctl output create headless SECOND")
    time.sleep(7)
    s = t.state()
    said = t.guest("grim -o SECOND /tmp/second.png && python3 -c '"
                   "import gi; gi.require_version(\"GdkPixbuf\", \"2.0\"); from gi.repository import GdkPixbuf; "
                   "p = GdkPixbuf.Pixbuf.new_from_file(\"/tmp/second.png\"); d, n, r = p.get_pixels(), p.get_n_channels(), p.get_rowstride(); "
                   "v = lambda x, y: sum(d[y * r + x * n:y * r + x * n + 3]) / 3; w, h = p.get_width(), p.get_height(); "
                   "print(w, h, max(abs(v(x, y) - v(x + 1, y)) for y in range(5, 34) for x in range(330, w // 2 - 160)), "
                   "max(abs(v(x, y) - v(x + 1, y)) for y in range(60, h - 200, 3) for x in range(330, w // 2)))'")
    print("second screen:", said, flush=True)
    wide, high, bar, bare = said.split()[-4:]
    t.check(s["frost"] == [[True, True], [True, True]] and float(bar) < 5 < 25 < float(bare), "a second screen has its own frosted bar and dock",
            f"{wide}x{high}, sharpest step behind the bar {float(bar):.1f}, on the wallpaper {float(bare):.1f}")
    t.guest("hyprctl output remove SECOND")
    time.sleep(4)
    t.check(t.state()["monitors"] == 1, "and it goes away with the screen")
    t.prefs(PLAIN)


def wallpapers(t):
    """The glass follows the wallpaper: another picture, dimmed, one per workspace, during the change."""
    t.prefs(f'{LOOK}, glass={{"all": {{"opacity": -100}}}}, glass_style="frosted"')

    def bar_now():
        r = piece(pixels(t), 300, 480, 4, 34)
        return sum(r) / len(r)
    time.sleep(3)
    dark = bar_now()

    def change():
        t.prefs('wallpaper="silver-forms"')
        time.sleep(3)
    t.step("After: the wallpaper changes", "The glass of the bar and the dock fades over with it", change)
    bright = bar_now()
    t.shot("new-glass-follows")
    t.prefs("wallpaper_dim=60")
    time.sleep(2)
    dimmed = bar_now()
    t.prefs('wallpaper_dim=0, wallpaper="eclipse", wallpaper_spaces={"2": "silver-forms"}')
    time.sleep(3)
    t.key("meta_l-2", 3)
    other = bar_now()
    t.key("meta_l-1", 3)
    back = bar_now()
    t.check(bright > dark + 25 and dimmed < bright - 25 and abs(other - bright) < 6 and abs(back - dark) < 6, "the glass follows the wallpaper",
            f"bar over eclipse {dark:.0f}, silver forms {bright:.0f}, dimmed {dimmed:.0f}, on workspace 2 {other:.0f}, back {back:.0f}")
    t.prefs(f"wallpaper_spaces={{}}, {PLAIN}")


# ---------------------------------------------------------------- verdict
def verdict(t):
    new, old = M["new"], M["old"]
    for (style, thin), glow in new["strip"].items():
        t.check(glow["bar"] <= 2 and glow["dock"] <= 2 and abs(glow["rim"]) <= 6,
                f"no bright strip: {style}, {'15%' if thin else 'as designed'}", f"{glow}; before: {old.get('strip', {}).get((style, thin))}")
    same_design(t)
    same_lens(t)
    for (name, amount), got in new["through"].items():
        t.check(got["menu"] < 14 and got["bar"] < 4 and got["on"] == ["icons"], f"nothing sharp behind the glass: {name}, opacity {amount}",
                f"menu {got['menu']}, bar {got['bar']}; before: {old.get('through', {}).get((name, amount))}")
    t.check(all(abs(got["alpha"]["dock"] - .15) < .002 and got["alpha"]["bar"] >= .15 for (_n, amount), got in new["through"].items() if amount == -100),
            "0% is the thinnest glass, not none")
    s, b = new["settings"], old.get("settings", {})
    t.check(s["lens"] <= s["frosted"] + .06, "Lens: no sharp text behind Settings", f"{s['lens']}, frosted {s['frosted']}; before: {b.get('lens')}, {b.get('frosted')}")
    c = s["corner"]
    t.check(abs(c["corner"] - c["beside the card"]) < 6 < abs(c["row"] - c["beside the card"]), "a highlighted row keeps to the round corners", f"{c}; before: {b.get('corner')}")
    t.check(s["list"][0] >= 0 and s["list"][1] <= s["list"][2], "the open page's name in Settings isn't cut off", f"{s['list']}; before: {b.get('list')}")
    p = new["panels"]
    t.check(p["hint"] < 40, "no hint lies on a panel's title", f"{p['hint']} pixels; before: {old.get('panels', {}).get('hint')}")
    t.check(p["sound"] == ["sound-out", False] and p["network"] == ["wifi", False], "a page opened from the bar is there at once", f"{p['sound']} {p['network']}")
    f = new["surfaces"]
    t.check(f["far away"] > .97 and f["in the shadow"] > .5, "only the glass is frosted: not its shadow, not the rest of the screen", f)
    sizes = f["sizes"]
    t.check(sizes["mochi-bar"] == [1280, 40] and sizes["mochi-dock"][1] < 200 and sizes["mochi-quick"][0] < 500, "surfaces are as big as they need to be", sizes)


def round_of(t, v):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    t.guest("gsettings set org.gnome.TextEditor restore-session false")       # an empty window stays an empty window
    t.close_all()
    only = os.environ.get("PARTS", "").split()
    for name, fn in (("strip", strip), ("design", design), ("through", see_through), ("settings", settings), ("panels", panels), ("surfaces", surfaces)):
        if not only or name in only:
            part(t, f"{v}: {name}", lambda t_, fn=fn: fn(t_, v))
    if not only or "speed" in only:
        part(t, f"{v}: speed", lambda t_: speed(t_, v))


def BEFORE(t):
    if os.environ.get("OVERLAY") == "false":
        return
    t.guest(f"{SUDO} tar czf /tmp/old.tgz /usr/share/mochi /usr/bin/mochi-shell /usr/bin/mochi-settings /usr/libexec/mochi 2>/dev/null")
    round_of(t, "old")


def scene(t):
    round_of(t, "new")
    part(t, "verdict", verdict)
    for name, fn in (("hiding dock", hiding), ("second screen", second_screen), ("wallpapers", wallpapers), ("light glass", light)):
        part(t, name, fn)
    if os.environ.get("OVERLAY") != "false":
        t.guest(f"{SUDO} tar xzf /tmp/old.tgz -C /; systemctl --user restart mochi-shell", 60)
        time.sleep(8)
        part(t, "old files again: speed", lambda t_: speed(t_, "old, again"))
    speeds = M.get("speed", {})
    if speeds.get("old") and speeds.get("old, again"):
        for what in ("nothing", "launcher", "dock"):
            was = (speeds["old"][what] + speeds["old, again"][what]) / 2
            t.check(speeds["new"][what] >= was * .97, f"not slower than before: {what}", {k: s.get(what) for k, s in speeds.items()})
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
    t.guest("true " + shlex.quote("end"))
