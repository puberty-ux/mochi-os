"""Repair plan, Phase 1: the pointer stays, and only cards that need it get the change.

With "overlay" in run.json the virtual PC gets this checkout's files, without it the ISO is
tested as it is. A small library makes its graphics driver
answer "no" to the question whether it takes changes in one go ("atomic"), for every
program: that is what the open NVIDIA driver answers in kernel 7.3. Nothing else is
touched, Mochi has to find out by itself. After a new login everything a person does with
a mouse is tried, and the pointer must be in the picture every time.

"In the picture" is checked with the opaque pixels of the real pointer, taken from two
different backgrounds.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from phase0 import WHITE, pixels, say, seen, usage  # noqa: E402
from phase0_pointer import AGENT, SUDO, film, new_login, orders, place  # noqa: E402

GRAPHICS = "virtio"
OLD_DRIVER = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
/* A graphics driver without atomic modesetting: DRM_IOCTL_SET_CLIENT_CAP says no to DRM_CLIENT_CAP_ATOMIC. */
int ioctl(int fd, unsigned long request, ...) {
    static int (*real)(int, unsigned long, ...);
    va_list list;
    va_start(list, request);
    void *arg = va_arg(list, void *);
    va_end(list);
    if (request == 0x4010640dUL && arg != NULL && ((uint64_t *) arg)[0] == 3) {
        errno = EOPNOTSUPP;
        return -1;
    }
    if (real == NULL)
        real = (int (*)(int, unsigned long, ...)) dlsym(RTLD_NEXT, "ioctl");
    return real(fd, request, arg);
}
"""


def BEFORE(t):
    """The live system logs in by itself. This checkout's files bring the installed system's login screen: keep the other one."""
    t.guest(f"{SUDO} cp /etc/greetd/config.toml /etc/greetd/live.toml")


def keep_helper(t):
    """The usual test helper ends with the login it was started in; this one stays."""
    t.guest(f"{SUDO} cp /etc/greetd/live.toml /etc/greetd/config.toml")
    with open(os.path.join(t.serve, "a2"), "w") as fh:
        fh.write(AGENT % (t.n + 2))
    t.n += 1
    path = os.path.join(t.serve, f"c{t.n}.sh")
    with open(path + ".tmp", "w") as fh:
        fh.write("curl -s -o /tmp/a2 http://10.0.2.2:8765/a2\n"
                 f"{SUDO} systemd-run --uid=liveuser --working-directory=/tmp sh /tmp/a2\npkill -f 'sh /tmp/a$'\n")
    os.replace(path + ".tmp", path)
    time.sleep(3)
    say(t, "the new helper", "id -un")


def old_driver(t, on=True):
    if not on:
        t.guest(f"{SUDO} rm -f /etc/ld.so.preload")
        return
    source = os.path.join(t.serve, "old.c")
    with open(source, "w") as fh:
        fh.write(OLD_DRIVER)
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-o", os.path.join(t.serve, "old-driver.so"), source, "-ldl"], check=True)
    say(t, "a driver that takes changes one by one", f"curl -s -o /tmp/old.so http://10.0.2.2:8765/old-driver.so; {SUDO} sh -c 'install -m 755 /tmp/old.so "
        "/usr/lib64/mochi-test-old-driver.so; restorecon /usr/lib64/mochi-test-old-driver.so; echo /usr/lib64/mochi-test-old-driver.so > /etc/ld.so.preload'; "
        "cat /etc/ld.so.preload")


def facts(t, what):
    log = say(t, what, "cat ~/.local/state/mochi/session.log | grep -v '^ ' | head -12; mochi-graphics; systemctl --user show-environment | grep -E 'GSK|MOCHI'; "
              "hyprctl getoption cursor:no_hardware_cursors; hyprctl configerrors; "
              "grep -aiE 'atomic|legacy drm iface' $(ls -t /run/user/$(id -u)/hypr/*/hyprland.log | head -1) | head -4")
    option = re.search(r"int: (\d)", log)
    return log, int(option[1]) if option else None


# ---------------------------------------------------------------- finding the pointer in a picture
class Pointer:
    """The opaque pixels of the arrow, black inside and white around it: the same colours on
    two different backgrounds."""

    def __init__(self, t, on, off, wait=.7):
        """on: two places with this shape over different backgrounds; off: where to put it meanwhile."""
        looks = []
        for x, y in on:
            t.move(*off, .2)
            time.sleep(wait)
            without = pixels(t)
            t.move(x, y, .2)
            time.sleep(wait)
            looks.append((x, y, pixels(t), without))
        inside, around = [], []
        for dy in range(-14, 26):
            for dx in range(-14, 26):
                (one, bare), (two, bare2) = [(self.at(a, x + dx, y + dy), self.at(b, x + dx, y + dy)) for x, y, a, b in looks]
                if not near(one, two, 10):
                    continue
                if not near(one, bare, 10) and not near(two, bare2, 40) or not near(one, bare, 40) and not near(two, bare2, 10):
                    inside.append((dx, dy, one))
                elif not near(one, bare, 40):              # white on a white title bar: only the other place shows it
                    around.append((dx, dy, one))
        body = {(dx, dy) for dx, dy, _c in inside}
        self.dots = inside + [(dx, dy, c) for dx, dy, c in around
                              if any((dx + i, dy + j) in body for i in range(-2, 3) for j in range(-2, 3))]
        self.kinds = len(inside), len(self.dots) - len(inside)

    @staticmethod
    def at(picture, x, y):
        w, h, px = picture
        if not (0 <= x < w and 0 <= y < h):
            return None
        i = (y * w + x) * 3
        return tuple(px[i:i + 3])

    def there(self, picture, x, y):
        """How much of the pointer is at (x, y): 0 to 1."""
        hits = sum(near(self.at(picture, x + dx, y + dy), colour, 24) for dx, dy, colour in self.dots)
        return hits / max(1, len(self.dots))


def near(a, b, by):
    return a is not None and b is not None and all(abs(p - q) <= by for p, q in zip(a, b))


def visible(t, arrow, what, tries=3):
    """The arrow is at the mouse's place, in several pictures in a row."""
    x, y = t.mouse
    shares = []
    for _ in range(tries):
        shares.append(round(arrow.there(pixels(t), round(x), round(y)), 2))
        time.sleep(.15)
    t.check(min(shares) > .8, f"visible: {what}", f"{shares} of its {len(arrow.dots)} pixels at {round(x)},{round(y)}")


# ---------------------------------------------------------------- what a person does with a mouse
def everyday(t):
    t.close_all()
    t.guest("printf 'some text\\n' > /tmp/note.txt")
    t.guest(f"{WHITE} /tmp/note.txt > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(2)
    a = t.clients()[0]["address"]
    for what in ('float({ window = "address:%s", action = "enable" })', 'resize({ window = "address:%s", x = 520, y = 420, relative = false })',
                 'move({ window = "address:%s", x = 640, y = 120, relative = false })'):
        t.guest(f"hyprctl dispatch 'hl.dsp.window.{what % a}'")
    time.sleep(1.5)
    w = t.clients()[0]
    x, y = w["at"]
    title = (x + 60, y + 24)                       # the title bar: white, and an arrow
    for wait in (.7, 2, 4):                        # a busy app is slow to turn its text mark into an arrow
        arrow = Pointer(t, [(300, 600), title], (60, 700), wait)
        if min(arrow.kinds) > 20:
            break
    t.check(min(arrow.kinds) > 20, "the arrow can be told from any background", f"{arrow.kinds[0]} dark and {arrow.kinds[1]} light pixels, {wait} s")
    began = time.time()

    t.move(300, 600, .4)
    time.sleep(1)
    visible(t, arrow, "at rest on the desktop")
    t.button(True)
    time.sleep(.3)
    visible(t, arrow, "while a button is held down")
    t.button(False)
    time.sleep(.6)
    visible(t, arrow, "after a click")
    t.key("meta_l-spc", 2)
    visible(t, arrow, "the launcher opened, the mouse didn't move")
    t.key("esc", 1.5)
    visible(t, arrow, "the launcher closed again")
    for down in (True, False):
        t.button(down, "right")
        time.sleep(.08)
    time.sleep(1.5)
    t.shot("menu-open")
    visible(t, arrow, "a menu opened under it")
    t.key("esc", 1.5)
    visible(t, arrow, "the menu closed")
    t.move(1150, 20, .4)
    time.sleep(1.6)
    visible(t, arrow, "resting on the clock, its hint appeared")
    t.click(1150, 20, 1.5)
    t.shot("calendar-open")
    visible(t, arrow, "a click opened the calendar")
    t.key("esc", 1.2)
    dock = t.state()["dock_bounds"][0]
    t.move(round(dock[0] + dock[2] / 2), 750, .6)
    time.sleep(1.2)
    t.shot("on-the-dock")
    visible(t, arrow, "resting on the dock, its icons grew")
    t.move(300, 600, .4)
    for key, what in (("meta_l-2", "to workspace 2"), ("meta_l-1", "back to workspace 1")):
        t.key(key, 1.8)
        visible(t, arrow, f"{what}, the mouse didn't move")

    # another shape, and back
    t.move(x + 200, y + 220, .4)
    time.sleep(1)
    picture = pixels(t)
    mx, my = map(round, t.mouse)
    column = sum(1 for row in range(my - 8, my + 9) if any(sum(arrow.at(picture, mx + dx, row)) < 250 for dx in (-1, 0, 1)))
    t.shot("over-text")
    t.check(arrow.there(picture, mx, my) < .6 and column >= 12, "over text it becomes a text mark, and is visible",
            f"dark in {column} of 17 rows")
    t.move(*title, .3)
    time.sleep(.8)
    visible(t, arrow, "and an arrow again")
    t.guest("hyprctl setcursor Adwaita 48")
    time.sleep(1)
    big = pixels(t)
    t.guest("hyprctl setcursor Adwaita 24")
    time.sleep(1)
    changed = sum(1 for dy in range(24, 44) for dx in range(0, 34) if not near(arrow.at(big, round(t.mouse[0]) + dx, round(t.mouse[1]) + dy),
                                                                                    arrow.at(pixels_now(t), round(t.mouse[0]) + dx, round(t.mouse[1]) + dy), 40))
    t.check(changed > 60, "another size is visible at once", f"{changed} pixels")
    visible(t, arrow, "and the normal size again")

    own_screenshot(t, arrow)
    second_screen(t, arrow)

    asked = [on for _w, on in orders(t, began)]
    t.check(not any(asked), "the card's own pointer was never used", f"{len(asked)} orders to the pointer chip, {sum(asked)} of them to show something")
    t.close_all()


def own_screenshot(t, arrow):
    """Mochi's screenshots never had the pointer in them. That has to stay so where Hyprland draws it."""
    t.move(300, 600, .3)
    time.sleep(1.2)
    t.guest("rm -rf ~/Pictures/Screenshots; (a=$(date +%s%N); mochi-screenshot full > /tmp/shot.txt 2>/dev/null; "
            "echo $((($(date +%s%N) - a) / 1000000)) > /tmp/shot-took.txt) > /dev/null 2>&1 &")
    began, seen_at = time.time(), []
    while time.time() - began < 6:         # looking slows this PC down: not more than needed
        seen_at.append((round(time.time() - began, 2), arrow.there(pixels(t), 300, 600) > .8))
        time.sleep(.3)
    away = [when for when, there in seen_at if not there]
    t.guest("curl -s -T \"$(head -1 /tmp/shot.txt)\" http://10.0.2.2:8765/up/own.png")
    path = os.path.join(t.guest_dir, "own.png")
    if not os.path.exists(path):
        t.check(False, "mochi-screenshot saved a picture", t.guest("cat /tmp/shot.txt"))
        return
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-pix_fmt", "rgb24", path + ".ppm"], check=True)
    shutil.copy(path, os.path.join(t.out, "steps", "own-screenshot.png"))
    share = arrow.there(t.vm.stats.__func__.__globals__["read_ppm"](path + ".ppm"), 300, 600)
    t.check(share < .5, "Mochi's own screenshot doesn't have the pointer in it", round(share, 2))
    seen(t, "for the screenshot the pointer was out of sight", f"about {away[-1] - away[0]:.1f} s; the tool took {t.guest('cat /tmp/shot-took.txt')} ms"
         if away else "never seen missing")
    t.check(seen_at[-1][1], "and it is back afterwards, by itself")


def pixels_now(t, kept={}):  # noqa: B006 - one picture for a whole comparison
    if time.time() - kept.get("when", 0) > 1.5:
        kept.update(when=time.time(), picture=pixels(t))
    return kept["picture"]


def screenshot(t, output, name):
    """One screen as Hyprland gives it to a screenshot program."""
    t.guest(f"grim -t ppm -o {output} /tmp/{name}.ppm; curl -s -T /tmp/{name}.ppm http://10.0.2.2:8765/up/{name}.ppm; rm -f /tmp/{name}.ppm")
    path = os.path.join(t.guest_dir, name + ".ppm")
    if not os.path.exists(path):
        return None
    picture = t.vm.stats.__func__.__globals__["read_ppm"](path)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, os.path.join(t.out, "steps", name + ".png")], check=False)
    os.remove(path)
    return picture


def second_screen(t, arrow):
    """Over to a second screen and back, with the mouse itself. The second screen exists only in
    Hyprland, so its picture is a screenshot; the first screen shows that such a screenshot has a
    pointer drawn by Hyprland in it."""
    t.move(300, 600, .3)
    time.sleep(1)
    first = json.loads(t.guest("hyprctl -j monitors"))[0]["name"]
    control = screenshot(t, first, "screenshot-first")
    share = arrow.there(control, 300, 600) if control else None
    seen(t, "a screenshot of the first screen has the pointer in it", share)
    # Scale 1, as on the first screen: at scale 2 the pointer is twice as big and can't be compared.
    rule = "hyprctl eval 'hl.monitor({ output = \"%s\", mode = \"%s\", position = \"%s\", scale = 1 })'; "
    t.guest(rule % (first, "1280x800", "0x0") + "hyprctl output create headless second; " + rule % ("second", "1920x1080@60", "1280x0") + "sleep 3")
    names = {m["name"]: m for m in json.loads(t.guest("hyprctl -j monitors"))}
    if "second" not in names or names["second"]["scale"] != 1:
        seen(t, "no second screen here, or not at scale 1", {n: m["scale"] for n, m in names.items()})
        return
    other = names["second"]
    seen(t, "the two screens", {n: [m[k] for k in ("x", "y", "width", "height", "scale")] for n, m in names.items()})
    # The virtual PC's mouse gives a place on all screens together.
    left, top = min(m["x"] for m in names.values()), min(m["y"] for m in names.values())
    wide = max(m["x"] + m["width"] / m["scale"] for m in names.values()) - left
    high = max(m["y"] + m["height"] / m["scale"] for m in names.values()) - top

    def to(x, y, seconds=.8):
        t.move((x - left) * 1280 / wide, (y - top) * 800 / high, seconds)
        time.sleep(1)
        return tuple(round(float(v)) for v in t.guest("hyprctl cursorpos").split(","))

    results = {}
    for n, (x, y) in enumerate([(other["x"] + 30, other["y"] + 300), (other["x"] + 900, other["y"] + 500), (other["x"] + 400, other["y"] + 700)]):
        at = to(x, y)
        picture = screenshot(t, "second", f"second-{n + 1}")
        best = max((arrow.there(picture, at[0] - other["x"] + dx, at[1] - other["y"] + dy), dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) if picture else None
        results[at] = best
    old = arrow.there(pixels(t), 300, 600)
    if share is not None and share > .8:
        t.check(all(r and r[0] > .8 for r in results.values()), "visible: on a second screen, at three places", results)
    else:
        seen(t, "on a second screen, but screenshots don't show this pointer", results)
    t.check(old < .5, "and nothing is left of it on the first screen", round(old, 2))
    home = names[first]
    at = to(home["x"] + 300, home["y"] + 600)
    x, y = at[0] - home["x"], at[1] - home["y"]
    best = max(arrow.there(pixels(t), x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    t.check(best > .8, "visible: back from the second screen", f"{round(best, 2)} at {x},{y}")
    t.guest("hyprctl output remove second; sleep 2")
    t.mouse = (x, y)
    t.move(300, 600, .4)
    time.sleep(1)
    visible(t, arrow, "and after the second screen was unplugged")


# ---------------------------------------------------------------- slow movement, filmed
def flicker(t, name, note, chip=False):
    """The test that showed "gone 94% of the time" in Phase 0. chip: write the state of the card's
    pointer chip on the film (only where it is used)."""
    shutil.copy(os.path.join(HERE, "fps_probe.py"), t.serve)
    t.guest("curl -s -o /tmp/fps_probe.py http://10.0.2.2:8765/fps_probe.py")
    result = {}

    def go():
        t.guest("cd /tmp; GSK_RENDERER=cairo setsid python3 /tmp/fps_probe.py 16 > /tmp/fps.json 2>/dev/null &")
        time.sleep(3)
        began = time.time()
        for n in range(45):
            place(t, 400 + 2 * n, 330)
            time.sleep(.2)
        took = time.time() - began
        log = orders(t, began)
        off = [w for w, on in log if not on]
        gone = sum(b[0] - a[0] for a, b in zip(log, log[1:] + [(began + took, None)]) if not a[1])
        result.update(removed=len(off), a_second=round(len(off) / took, 1), gone=f"{100 * gone / took:.0f}%", shown=sum(on for _w, on in log))
        t.mouse = (490, 330)
    period, t.rec.period = t.rec.period, .3
    film(t, name, note, go, None, chip)
    t.rec.period = period
    return result


def cost(t, what):
    """What moving the mouse costs, over the desktop and along the dock."""
    dock = t.state()["dock_bounds"][0]
    for where, y, x0, x1 in (("over the desktop", 330, 300, 900), ("along the dock", 750, dock[0] + 40, dock[0] + dock[2] - 40)):
        a, began = usage(t), time.time()
        t.guest("rm -f /tmp/fps.json; cd /tmp; GSK_RENDERER=cairo setsid python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
        time.sleep(.6)
        for n in range(4):
            t.move(x1 if n % 2 == 0 else x0, y, 1.3)
        time.sleep(max(0, 7.5 - (time.time() - began)))
        b, took = usage(t), time.time() - began
        seen(t, f"cost, {what}, moving {where}", {**{n: f"{(b[n][0] - a[n][0]) / took:.0f}% of a core" for n in a if n in b},
                                                 "frames": t.guest("cat /tmp/fps.json")})


def scene(t):
    keep_helper(t)
    new_login(t)
    log, option = facts(t, "a driver that takes changes in one go")
    t.check("changes in one go" in log and "MOCHI_POINTER=card" in log and option == 2, "an ordinary driver: nothing changes",
            f"no_hardware_cursors = {option}")

    old_driver(t)
    new_login(t)
    log, option = facts(t, "a driver that takes changes one by one")
    t.check("changes one by one" in log and "MOCHI_POINTER=desktop" in log and option == 1,
            "an old driver: found out before the start, Hyprland draws the pointer", f"no_hardware_cursors = {option}")
    t.check("falling back to legacy" in log, "and Hyprland's display library really is on its old path")
    result = flicker(t, "B01  Repaired: slow movement", "The same test as in Phase 0: something small keeps changing, the mouse moves slowly")
    t.check(result.get("removed", 1) == 0, "slow movement: the pointer is never taken away", result)
    t.step("B01  Repaired: menus and clicks", "Launcher, menu, calendar, dock, workspaces: the pointer stays", lambda: everyday(t))
    cost(t, "drawn by Hyprland")

    # The same PC with the 0.4 behaviour, through the setting a person has: what the repair costs.
    t.prefs('pointer="card"')
    time.sleep(3)
    log, option = facts(t, "a person chose the card's pointer")
    t.check(option == 0, "Settings: the choice reaches Hyprland at once", f"no_hardware_cursors = {option}")
    result = flicker(t, "B01  Before the repair", "The same PC with the card's own pointer, as in 0.4", True)
    seen(t, "before the repair, slow movement", result)
    t.check(result.get("removed", 0) > 10, "and the fault is back: the repair is what cures it")
    cost(t, "drawn by the card")
    new_login(t)
    log, option = facts(t, "after a new login")
    t.check(option == 0, "a person's choice is still there after a new login", f"no_hardware_cursors = {option}")
    t.check("MOCHI_POINTER=desktop" in log and "you chose this" in log, "and Mochi still knows what the card would need")
    t.prefs('pointer="auto"')
    time.sleep(3)
    t.check(facts(t, "automatic again")[1] == 1, "Automatic: right again at once")
    result = flicker(t, "B01  Automatic again", "Back to Automatic in Settings, without a new login")
    t.check(result.get("removed", 1) == 0, "and the pointer stays again, without a new login", result)
    old_driver(t, False)
