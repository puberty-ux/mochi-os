"""Phase 4: windows go into the dock and come back, before and after.

With "overlay" in run.json the first half runs on the ISO as it is, the second with this checkout's
files, in the same virtual PC. "SEEN" lines say what happened, "PASS" lines what has to be true of the new
desktop. The flight needs a graphics card, which the virtual PC doesn't have: the processor plays one."""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, bring_back, new_window, part, put_away, say, seen, share, usage, window  # noqa: E402
from phase3_motion import watch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
M = {"old": {}, "new": {}}
TITLE = {"old": "Before", "new": "After"}
EDITOR = "env ADW_DEBUG_COLOR_SCHEME=prefer-light gnome-text-editor --new-window"
PLAIN = LOOK + ', dock_position="bottom", dock_autohide=False, reduced_motion=False, performance="auto"'


def keep(t, name):
    """The pictures of the next step are kept as they are, to be looked at one by one."""
    cut = t.cut

    def once(i, folder, *rest, **more):
        t.cut = cut
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", "12", "-i", os.path.join(folder, "f%06d.png"),
                        "-c:v", "libx264rgb", "-qp", "0", "-preset", "veryfast", os.path.join(t.out, f"frames-{name}.mkv")], check=False)
        cut(i, folder, *rest, **more)
    t.cut = once


def where(t):
    """Every window: workspace, place, size, state."""
    return {c["address"]: (c["workspace"]["name"], *c["at"], *c["size"], c["floating"], c["fullscreen"]) for c in t.clients()}


def off(a, b):
    """How many px the worst edge is off; text: another workspace or state, or a window is missing."""
    if set(a) != set(b):
        return "a window is missing"
    if any(a[k][0] != b[k][0] or a[k][5:] != b[k][5:] for k in a):
        return "another workspace or state"
    return max((abs(x - y) for k in a for x, y in zip(a[k][1:5], b[k][1:5])), default=0)


def same(t, v, what, before):
    after = where(t)
    how = off(before, after)
    M[v][what] = how
    if v == "new":
        t.check(how == 0, f"{what}: everything is back exactly where it was", f"{how}; {before} -> {after}")
    else:
        seen(t, f"{v}: {what}", "back exactly as it was" if how == 0 else f"off by {how}: {before} -> {after}")


def dock(t, key):
    """A real click on an icon of the dock. The icons step aside for the pointer: so go there, and look again."""
    def spot():
        return {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}[key]
    t.move(spot(), 745, .35)
    t.pause(.2)
    t.click(spot(), 745, 0)


def again(t):
    """The second half of a double click: where the pointer is, and nothing is asked meanwhile."""
    for down in (True, False):
        t.button(down)
        time.sleep(.05)


def story(t, address, seconds=3.0):
    """On which workspace the window is, from moment to moment: [milliseconds, workspace], whenever it changes."""
    found, began = [], time.time()
    while time.time() - began < seconds:
        space = where(t)[address][0]
        if not found or found[-1][1] != space:
            found.append([round((time.time() - began) * 1000), space])
    return found


def do(t, text):
    return t.guest("hyprctl dispatch '" + text.replace("'", "'\\''") + "'")


# ---------------------------------------------------------------- one window, in detail
def flight(t, v):
    t.prefs(PLAIN)
    a = new_window(t, EDITOR)
    t.click(640, 300, .5)
    before = where(t)

    def go():
        t.key("meta_l-m", .95)
        dock(t, "org.gnome.TextEditor")
        t.move(640, 420, .3)
        t.pause(1)
    keep(t, v + "-flight")
    t.step(f"{TITLE[v]}: into the dock and back", "The window stays there as a second picture and fades late" if v == "old" else "Its picture takes over, flies into the icon and back",
           go, slow=True)
    time.sleep(1)
    same(t, v, "one window, by Super + M and a click on its icon", before)
    # Real speed: how long, and what an app notices.
    took = {"minimise": [], "restore": []}
    for _ in range(3):
        for action, found in took.items():
            stories, _n = watch(t, 2.4, f"mochi-shell-ctl {action} {a}")
            ghost = next((s["mochi-ghost"] for s in stories.values() if "mochi-ghost" in s), None)
            if ghost and len(ghost[-1]) == 1:
                found.append((ghost[0][0] - 250, ghost[-1][0] - 250))
    M[v]["ms"] = times = {action: sorted(found)[len(found) // 2] if found else None for action, found in took.items()}
    seen(t, f"{v}: when its picture lies over the screen, ms after the command (from, to)", times)


def glass(t, v):
    """Settings is a window of glass: does anybody see that its picture takes over?"""
    t.prefs(PLAIN)
    before = {c["address"] for c in t.clients()}
    t.guest("setsid mochi-settings --page motion > /dev/null 2>&1 &")
    a = t.wait_window(before, 40)["address"]
    time.sleep(3)
    t.click(700, 80, .8)

    def go():
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(.75)
        t.guest(f"mochi-shell-ctl restore {a}")
        t.pause(1.1)
    keep(t, v + "-glass")
    t.step(f"{TITLE[v]}: a window of glass", "Mochi Settings, slowed down", go, slow=True)
    if v == "old":
        return
    for name, mode in (("balanced", 'performance="balanced", blur=8'), ("solid", 'performance="solid"')):
        t.prefs(mode)
        time.sleep(3)
        keep(t, "new-glass-" + name)
        t.step(f"After: a window of glass, {name}", "Balanced with 8 px is what the owner's PC gets" if name == "balanced" else "Hardly see-through", go, slow=True)
    t.prefs(PLAIN + ", blur=None")


# ---------------------------------------------------------------- tiles
def tiles(t, v):
    t.prefs(PLAIN)
    trio = []
    for n, command in enumerate((EDITOR, "ptyxis --new-window", "nautilus --new-window")):
        t.move((640, 1000, 1000)[n], (300, 300, 600)[n], .3)
        trio.append(new_window(t, command))
    before = where(t)
    middle = trio[1]

    def go():
        t.guest(f"mochi-shell-ctl minimise {middle}")
        t.pause(1)
        t.guest(f"mochi-shell-ctl restore {middle}")
        t.pause(1.1)
    keep(t, v + "-tiles")
    t.step(f"{TITLE[v]}: one of three tiled windows", "It comes back in another place" if v == "old" else "The others make room, and it lands where it was", go, slow=True)
    same(t, v, "one of three tiled windows", before)
    for n, a in enumerate(trio):
        before = where(t)
        t.move((200, 1000, 640)[n], (600, 200, 500)[n], .3)
        put_away(t, a)
        gone = where(t)[a]
        bring_back(t, a)
        same(t, v, f"tiled window {n + 1} of 3 (minimised as {gone[3]} x {gone[4]})", before)
    before = where(t)

    def several():
        for a in trio:
            t.guest(f"mochi-shell-ctl minimise {a}")
            t.pause(.55)
        for a in (trio[1], trio[2], trio[0]):
            t.guest(f"mochi-shell-ctl restore {a}")
            t.pause(.7)
    t.step(f"{TITLE[v]}: three windows, one after the other", "And back in another order", several, slow=True)
    time.sleep(1)
    same(t, v, "three tiled windows, all minimised, back in another order", before)


def quickly(t, v):
    """Super + M three times in half a second, as people clear a desk; and all back."""
    t.prefs(PLAIN)
    trio = [new_window(t, command) for command in (EDITOR, "ptyxis --new-window", "nautilus --new-window")]
    before = where(t)

    def go():
        for _ in range(3):
            t.key("meta_l-m", .16)
        t.pause(1)
        for a in trio:
            t.guest(f"mochi-shell-ctl restore {a}")
            t.pause(.1)
        t.pause(1.1)
    keep(t, v + "-quickly")
    t.step(f"{TITLE[v]}: Super + M three times, quickly", "And all three back at once", go, slow=True)
    time.sleep(1)
    same(t, v, "three windows minimised in half a second, and all back at once", before)
    t.guest("sleep 1; " + "; ".join(f"mochi-shell-ctl minimise {a}; sleep .08" for a in trio) + "; sleep 1.5; " + "; ".join(f"mochi-shell-ctl restore {a}; sleep .08" for a in trio) + "; sleep 2")
    same(t, v, "the same at real speed", before)


# Runs in the virtual PC: how long does a picture of a window take, and how often is it refused while the window still grows?
GROWING = """
import json, subprocess, sys, time
sys.path.insert(0, "/usr/share/mochi/python")
import mochi_hypr, mochi_still
one, other = sys.argv[1:3]
window = next(c["id"] for c in mochi_hypr.clients() if c["address"] == one)
sit, refused, found = mochi_still.Camera._sit, [], {"asked again": [], "and told to hold still": []}
def noted(self, handle, said):
    got = sit(self, handle, said)
    refused[:] = said
    return got
mochi_still.Camera._sit = noted
rest = {"the shell itself": [], "grim": []}
for n in range(24):
    began = time.monotonic()
    if n % 2:
        subprocess.run(["grim", "-T", window, "-s", "1.000", "-l", "0", "-"], capture_output=True)
    else:
        mochi_still.take(window)
    rest[list(rest)[n % 2]].append(round((time.monotonic() - began) * 1000, 1))
    time.sleep(.15)
for n in range(12):
    mochi_hypr.float_window(other)
    time.sleep(.04)
    began, hold = time.monotonic(), (lambda: mochi_hypr.hold(one)) if n % 2 else None
    del refused[:]
    try:
        size = mochi_still.take(window, 2, hold)[:2]
    except Exception as err:
        size = repr(err)
    found[list(found)[n % 2]].append([round((time.monotonic() - began) * 1000), len(refused), size, refused[:1]])
    time.sleep(1.8)                         # mochi.hold lasts 1.5 seconds
print(json.dumps({"rest": rest, "found": found}))
"""


def growing(t, v):
    """A window is minimised while it still grows into the place of one that has just gone."""
    if v == "old":
        return
    t.prefs(PLAIN)
    a, b = new_window(t, EDITOR), new_window(t)
    with open(os.path.join(t.serve, "growing.py"), "w", encoding="utf-8") as fh:
        fh.write(GROWING)
    t.guest(f"curl -s -o /tmp/growing.py http://10.0.2.2:{t.share_port}/growing.py")
    told = json.loads(t.guest(f"python3 /tmp/growing.py {a} {b}", 90) or "{}")
    rest, found = told.get("rest", {}), told.get("found", {})
    seen(t, "a picture of a window at rest, milliseconds (half of them took less)", {who: sorted(took)[len(took) // 2] for who, took in rest.items()})
    for how, tries in found.items():
        seen(t, f"a picture of a window that is still growing, {how}: milliseconds, refusals, size", tries)
    M[v]["growing"], M[v]["picture ms"] = found, rest
    if any(c["floating"] for c in t.clients()):
        do(t, f'hl.dsp.window.float({{ window = "address:{b}", action = "disable" }})')
        time.sleep(1)
    before = where(t)

    def go():
        t.guest(f"mochi-shell-ctl minimise {b}")
        t.pause(.2)
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(1)
        for address in (a, b):
            t.guest(f"mochi-shell-ctl restore {address}")
            t.pause(.2)
        t.pause(1)
    keep(t, "new-growing")
    t.step("After: minimised while it still grows", "It holds still for its picture", go, slow=True)
    time.sleep(1)
    same(t, v, "minimised while it still grows", before)


def kinds(t, v):
    t.prefs(PLAIN)
    a = new_window(t)
    do(t, f'hl.dsp.window.float({{ window = "address:{a}", action = "enable" }})')
    do(t, f'hl.dsp.window.resize({{ window = "address:{a}", x = 620, y = 380, relative = false }})')
    do(t, f'hl.dsp.window.move({{ window = "address:{a}", x = 90, y = 120, relative = false }})')
    time.sleep(1.2)
    before = where(t)

    def go():
        put_away(t, a, .9)
        bring_back(t, a, 1.2)
    t.step(f"{TITLE[v]}: a floating window", "Away and back at real speed", go)
    same(t, v, "a floating window", before)
    for mode in ("maximized", "fullscreen"):
        do(t, f'hl.dsp.window.fullscreen({{ window = "address:{a}", mode = "{mode}", action = "set" }})')
        time.sleep(1.2)
        before = where(t)
        put_away(t, a)
        bring_back(t, a)
        same(t, v, f"a {mode} window", before)
        do(t, f'hl.dsp.window.fullscreen({{ window = "address:{a}", mode = "{mode}", action = "unset" }})')
        time.sleep(1)
    do(t, f'hl.dsp.window.pin({{ window = "address:{a}", action = "enable" }})')
    time.sleep(.6)
    before = where(t)
    put_away(t, a)
    gone = where(t)[a][0]
    bring_back(t, a)
    same(t, v, f"a pinned window (minimised: it was on {gone})", before)
    # An older app, one for X11 (as Windows programs will be).
    t.guest("(env GDK_BACKEND=x11 gnome-calculator > /tmp/x11.txt 2>&1 &); sleep 6")
    x11 = next((c for c in t.clients() if c.get("xwayland")), None)
    if x11 is None:
        seen(t, f"{v}: no X11 window here", t.guest("tail -3 /tmp/x11.txt"))
        return
    # A hint of an X11 app counts as a window, and it goes when the app goes: so the pointer rests beside the app.
    hint = [(c["title"], c["size"]) for c in t.clients() if c.get("xwayland") and c["address"] != x11["address"]]
    seen(t, f"{v}: little windows of the X11 app while the pointer rests on it", hint)
    t.move(4, 400, .4)
    time.sleep(1.5)
    before = where(t)
    put_away(t, x11["address"])
    gone = where(t)[x11["address"]][0]
    bring_back(t, x11["address"])
    same(t, v, f"an X11 window (minimised: it was on {gone})", before)


def pointer(t):
    at = json.loads(t.guest("hyprctl cursorpos -j"))
    return round(at["x"]), round(at["y"])


def hand(t, v):
    """The pointer belongs to the hand: does it stay on the dock when a click there brings a window?"""
    t.prefs(PLAIN)
    a, b = new_window(t, EDITOR), new_window(t)
    for what, away in (("minimised", lambda: put_away(t, a)), ("behind", lambda: do(t, f'hl.dsp.focus({{ window = "address:{b}" }})')),
                       ("on workspace 1, seen from 2", lambda: t.key("meta_l-2", 1))):
        away()
        t.move(300, 400, .3)                        # somewhere else first: the virtual mouse only reports what changes
        dock(t, "org.gnome.TextEditor")
        clicked = t.mouse
        time.sleep(1.6)
        now, front = pointer(t), json.loads(t.guest("hyprctl activewindow -j") or "{}").get("address")
        off = max(abs(x - y) for x, y in zip(now, clicked))
        seen(t, f"{v}: a click on the dock brings a window that was {what}: the pointer jumped by (px)", [off, clicked, now, front == a])
        if v == "new":
            t.check(off <= 2 and front == a, f"a click on the dock brings a window that was {what}: it has the keyboard, and the pointer stays", [off, front == a])
        t.key("meta_l-1", .8)
    put_away(t, a)
    t.move(700, 640, .3)

    def go():
        dock(t, "org.gnome.TextEditor")
        t.pause(1.5)
    t.step(f"{TITLE[v]}: a click on the dock, and the pointer", "It jumps into the window" if v == "old" else "It stays where the hand left it", go, slow=True)
    # And the next click there arrives, without moving the mouse.
    put_away(t, a)
    t.move(300, 400, .3)
    dock(t, "org.gnome.TextEditor")
    time.sleep(1.8)
    here = where(t)[a][0]
    again(t)
    time.sleep(1.6)
    gone = where(t)[a][0]
    if v == "new":
        t.check(here == "1" and "minimised" in gone, "clicked again two seconds later without moving the mouse: it goes", [here, gone])
    else:
        seen(t, f"{v}: clicked again two seconds later without moving the mouse: it is on", gone)
    if "minimised" in gone:
        bring_back(t, a)
    # Over another window it has to go along, or that window would take the keyboard back.
    put_away(t, a)
    t.move(900, 300, .4)                            # (it comes back at the left)
    bring_back(t, a)
    box = where(t)[a]
    now, front = pointer(t), json.loads(t.guest("hyprctl activewindow -j") or "{}").get("address")
    on_it = box[1] <= now[0] < box[1] + box[3] and box[2] <= now[1] < box[2] + box[4]
    (t.check(on_it and front == a, "a window comes back while the pointer is over another one: it has the keyboard, and the pointer", [now, box, front == a]) if v == "new"
     else seen(t, f"{v}: a window comes back while the pointer is over another one: pointer, its place, has it the keyboard?", [now, box, front == a]))


def ways(t, v):
    """The other ways to minimise: a click on the icon of the window in front, and an app that asks for it itself."""
    t.prefs(PLAIN)
    a = new_window(t, EDITOR)
    before = where(t)
    t.move(300, 400, .3)
    dock(t, "org.gnome.TextEditor")
    went = story(t, a)
    gone = where(t)[a][0]
    seen(t, f"{v}: a click on the icon of the window in front, milliseconds and workspace", went)
    t.move(300, 400, .3)
    dock(t, "org.gnome.TextEditor")
    came = story(t, a)
    seen(t, f"{v}: and one more", came)
    t.move(640, 300, .4)
    if v == "new":
        t.check("minimised" in gone, "a click on the icon of the window in front minimises it", gone)
    else:
        seen(t, f"{v}: a click on the icon of the window in front", gone)
    same(t, v, "minimised and brought back by clicks on its icon", before)
    t.move(300, 400, .3)
    dock(t, "org.gnome.TextEditor")
    again(t)
    time.sleep(2)
    now = where(t)[a][0]
    seen(t, f"{v}: a double click on the icon of the window in front: it is on", now)
    if v == "new":
        t.check(now == "1", "a double click on the icon of the window in front: it is still there", now)
    for pause in (.0, .08, .16):
        if "minimised" not in where(t)[a][0]:
            put_away(t, a)
        t.move(300, 400, .3)
        dock(t, "org.gnome.TextEditor")
        time.sleep(pause)
        again(t)
        time.sleep(2)
        now = where(t)[a][0]
        pause = round(pause + .16, 2)                   # from one press to the next
        if v == "new":
            t.check(now == "1", f"a double click on the icon of a minimised app ({pause} s between the clicks): it is there", now)
        else:
            seen(t, f"{v}: a double click on the icon of a minimised app ({pause} s between the clicks): it is on", now)
    if "minimised" in where(t)[a][0]:
        bring_back(t, a)
    for key, name in (("org.gnome.Nautilus", "Files"), ("org.gnome.Ptyxis", "the terminal")):
        t.move(300, 400, .3)
        dock(t, key)
        again(t)
        time.sleep(8)
        windows = sum(c["class"] == key for c in t.clients())
        if v == "new":
            t.check(windows == 1, f"a double click on an app that isn't running, {name}: it opens once", windows)
        else:
            seen(t, f"{v}: a double click on an app that isn't running, {name}: windows", windows)
    t.guest("printf '%s\\n' 'import gi; gi.require_version(\"Gtk\", \"4.0\")' 'from gi.repository import GLib, Gtk' "
            "'app = Gtk.Application(application_id=\"org.example.Asks\")' 'def on(app):' ' w = Gtk.ApplicationWindow(application=app, title=\"Asks\"); w.present()' "
            "' GLib.timeout_add(2500, w.minimize)' 'app.connect(\"activate\", on); app.run()' > /tmp/asks.py")
    b = new_window(t, "python3 /tmp/asks.py")
    time.sleep(4)
    seen(t, f"{v}: an app asks Hyprland by itself to be minimised (Hyprland 0.57 drops this): it is on", where(t)[b][0])


# ---------------------------------------------------------------- workspaces and screens
def spaces(t, v):
    t.prefs(PLAIN)
    a = new_window(t, EDITOR)
    before = where(t)

    def go():
        t.key("meta_l-m", 1.1)
        t.key("meta_l-2", 1.1)
        dock(t, "org.gnome.TextEditor")
        t.move(640, 420, .4)
        time.sleep(1.3)
    t.step(f"{TITLE[v]}: minimised on workspace 1, brought back from workspace 2", "It lands on workspace 2" if v == "old" else "The screen follows it to where it belongs", go)
    same(t, v, "minimised on workspace 1, brought back from workspace 2", before)
    here = json.loads(t.guest("hyprctl activeworkspace -j"))["id"]
    if v == "new":
        t.check(here == 1, "and the screen shows its workspace", here)
    t.key("meta_l-1", 1)
    t.close_all()
    pair = []
    for n in (1, 3):
        t.key(f"meta_l-{n}", 1)
        pair += [new_window(t), new_window(t)]
    before = where(t)
    for a in pair:
        put_away(t, a, 1)
    t.key("meta_l-4", 1)
    for a in (pair[2], pair[0], pair[3], pair[1]):
        bring_back(t, a, 1.4)
    same(t, v, "two on workspace 1 and two on 3, all minimised, brought back from 4", before)


def screens(t, v):
    t.prefs(PLAIN)
    t.guest("hyprctl output create headless SECOND")
    time.sleep(6)
    do(t, 'hl.dsp.focus({ monitor = "SECOND" })')
    time.sleep(1)
    a = new_window(t)
    b = new_window(t)
    before = where(t)
    screen = window(t, a)["screen"]
    put_away(t, a)
    do(t, "hl.dsp.focus({ workspace = 1 })")
    time.sleep(1)
    bring_back(t, a)
    same(t, v, "minimised on the second screen, brought back from the first", before)
    if v == "new":
        t.check(window(t, a)["screen"] == screen, "and on its screen", window(t, a))
    put_away(t, b)
    t.guest("hyprctl output remove SECOND")
    time.sleep(4)
    bring_back(t, b)
    now = window(t, b)
    out = now and (now["at"][0] >= 0 and now["at"][1] >= 0 and now["at"][0] + now["size"][0] <= 1280 and now["at"][1] + now["size"][1] <= 800)
    seen(t, f"{v}: its screen is unplugged while it is minimised", now)
    if v == "new":
        t.check(out and isinstance(now["space"], int), "its screen is unplugged while it is minimised: it comes back in sight on the other one", now)


# ---------------------------------------------------------------- everything around it
def front(t):
    """The window in front, and whether the hidden workspace lies open over everything."""
    active = json.loads(t.guest("hyprctl activewindow -j") or "{}")
    opened = [m["specialWorkspace"].get("name") for m in json.loads(t.guest("hyprctl monitors -j"))]
    return active, any(opened)


def others(t, v):
    t.prefs(PLAIN)
    a = new_window(t)
    b = new_window(t, "gnome-calculator")
    # Alt + Tab when the only other window has just been minimised.
    put_away(t, b)
    t.key("alt-tab", 1.8)
    active, opened = front(t)
    t.shot(v + "-alt-tab")
    seen(t, f"{v}: Alt + Tab after minimising the Calculator", f"in front: {active.get('class')}, hidden workspace open: {opened}, the Calculator: {window(t, b)}")
    if v == "new":
        t.check(not opened and window(t, b)["space"] == 1 and active.get("address") == b, "Alt + Tab, and the only other window is minimised: it comes back, the hidden workspace stays closed")
    elif opened:
        do(t, 'hl.dsp.workspace.toggle_special("mochi-minimised")')
        time.sleep(1)
    c = new_window(t, EDITOR)
    if window(t, b)["space"] == 1:
        put_away(t, b)
    for address in (a, c):
        do(t, f'hl.dsp.focus({{ window = "address:{address}" }})')
        time.sleep(.4)
    t.key("alt-tab", 1)
    active, opened = front(t)
    seen(t, f"{v}: Alt + Tab with two windows and a minimised one", f"in front: {active.get('class')}, hidden workspace open: {opened}, the Calculator is on {window(t, b)['space']}")
    if v == "new":
        t.check(active.get("address") == a and not opened and "minimised" in str(window(t, b)["space"]), "Alt + Tab with another window there: a minimised one stays where it is")
    # An app that has one window only is opened again from the launcher.
    before = {w["address"] for w in t.clients()}
    t.hook("launch:org.mochi.Settings")
    s = t.wait_window(before)["address"]
    time.sleep(3)
    put_away(t, s)
    t.hook("launch:org.mochi.Settings")
    time.sleep(3.5)
    here = window(t, s)
    seen(t, f"{v}: Settings is minimised and opened again", f"{here}, windows: {len(t.clients())}")
    if v == "new":
        t.check(here["space"] == 1 and front(t)[0].get("address") == s, "a minimised app that is opened again comes back, and has the keyboard", here)
    else:
        bring_back(t, s)
    t.key("meta_l-3", 1)
    t.hook("launch:org.mochi.Settings")
    time.sleep(3)
    space = json.loads(t.guest("hyprctl activeworkspace -j"))["id"]
    seen(t, f"{v}: Settings is open on workspace 1 and opened again on 3: the screen shows workspace", space)
    if v == "new":
        t.check(space == 1, "an app that is open on another workspace and opened again: the screen goes there", space)
    t.key("meta_l-1", 1)
    # Closed while it is minimised.
    do(t, f'hl.dsp.window.close({{ window = "address:{b}" }})')
    time.sleep(1.5)
    t.check(window(t, b) is None and not any("Calculator" in d for d in t.state()["docks"][0]), f"{v}: a minimised app that closes leaves the dock", t.state()["docks"][0])
    # The desktop starts anew meanwhile.
    before = where(t)
    put_away(t, a)
    t.guest("systemctl --user restart mochi-shell; sleep 7")
    t.key("meta_l-2", 1)
    bring_back(t, a)
    same(t, v, "minimised, the desktop restarts, brought back from workspace 2", before)
    t.key("meta_l-1", 1)
    if v == "new":
        # Without the desktop (its bar and dock leave more room for windows).
        t.guest("systemctl --user stop mochi-shell; sleep 1.5")
        do(t, f'hl.dsp.focus({{ window = "address:{a}" }})')
        time.sleep(.5)
        before = where(t)
        t.key("meta_l-m", 1.5)
        gone = where(t)[a][0]
        t.guest(f"mochi-shell-ctl restore {a}; sleep 1.5")
        t.check("minimised" in gone and off(before, where(t)) == 0, "the desktop doesn't run: Super + M and coming back work all the same", [gone, off(before, where(t))])
        t.guest("systemctl --user start mochi-shell; sleep 7")
        # Hyprland reads its setup again while a window is minimised.
        before = where(t)
        put_away(t, a)
        t.guest("hyprctl reload; sleep 1.5")
        bring_back(t, a)
        same(t, v, "minimised, Hyprland reads its setup again, brought back", before)


def panels(t, v):
    """Brought back from the overview, which holds the keyboard until it is gone: can a person type into the window?"""
    t.prefs(PLAIN)
    a = new_window(t)
    b = new_window(t, "gnome-calculator")
    for turn in range(3):
        put_away(t, b)
        do(t, f'hl.dsp.focus({{ window = "address:{a}" }})')
        t.key("meta_l-tab", 1.6)
        t.type("calc", .8)
        t.key("ret", 1.8)
        front = json.loads(t.guest("hyprctl activewindow -j") or "{}")
        ok = front.get("address") == b and (window(t, b) or {}).get("space") == 1
        (t.check(ok, f"a minimised window chosen in the overview: it is there and has the keyboard ({turn + 1})", front.get("class")) if v == "new"
         else seen(t, f"{v}: a minimised window chosen in the overview ({turn + 1})", f"{window(t, b)}, the keyboard is in {front.get('class')}"))


def settings(t, v):
    """The genie is chosen where a person chooses it, and Settings itself pours into the dock."""
    if v == "old":
        return
    t.prefs(PLAIN + ', minimise_effect="fly"')
    shutil.copy(os.path.join(HERE, "../../drive_settings.py"), os.path.join(t.serve, "drive_settings.py"))
    t.guest(f"curl -s -o /tmp/drive_settings.py http://10.0.2.2:{t.share_port}/drive_settings.py; rm -f /tmp/settings-answer.json")
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user python3 /tmp/drive_settings.py /tmp/settings-answer.json motion")
    w = t.wait_window(before)
    time.sleep(3)
    t.settings_say("look:")

    def go():
        t.set("Minimise: Genie", 3)
        x, y = w["at"]
        t.click(x + w["size"][0] - 30 - 68, y + 23, 1.6)                 # its own minimise button
        dock(t, "org.mochi.Settings")
        t.move(640, 430, .4)
        time.sleep(1.2)
    t.step("After: Settings, Motion, Minimise", "The genie is an experiment; Fly is what everybody gets", go)
    t.check(t.state()["prefs"]["minimise_effect"] == "genie" and (window(t, w["address"]) or {}).get("space") == 1, "the genie is chosen in Settings, and Settings itself goes and comes back")
    t.shot("new-settings-motion")
    t.set("Restore defaults", 1.5)
    t.check(t.state()["prefs"]["minimise_effect"] == "fly", "Restore defaults: windows fly the plain way again")


def mind(t, v):
    """Clicked again while it still flies."""
    t.prefs(PLAIN)
    a = new_window(t, EDITOR)
    before = where(t)

    def go():
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(.3)
        t.guest(f"mochi-shell-ctl restore {a}")
        t.pause(1.2)
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(1)
        t.guest(f"mochi-shell-ctl restore {a}")
        t.pause(.16)
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(.9)
        t.guest(f"mochi-shell-ctl restore {a}")
        t.pause(1)
    t.step(f"{TITLE[v]}: a change of mind on the way", "It turns round where it is" if v == "new" else "Slowed down", go, slow=True)
    time.sleep(1)
    same(t, v, "changes of mind while it flies", before)
    if v == "new":
        t.guest(f"for i in 1 2 3 4 5 6 7 8; do mochi-shell-ctl minimise {a}; sleep .1; mochi-shell-ctl restore {a}; sleep .13; done; sleep 2.5")
        same(t, v, "sixteen changes of mind in two seconds", before)
        said = json.loads(t.guest("hyprctl clients -j"))[0].get("tags")
        t.check(not said and not t.state()["flights"], "and nothing stays on the window", said)


def corners(t, v):
    t.prefs(PLAIN)
    new_window(t)

    def go():
        for _ in range(2):
            t.key("meta_l-f", .8)
            t.key("meta_l-f", 1)
    keep(t, v + "-corners")
    t.step(f"{TITLE[v]}: full screen and back", "The wallpaper shows through at the window's corners and edge" if v == "old" else "The corners stay whole", go, slow=True)


def genie(t, v):
    if v == "old":
        return
    t.prefs(PLAIN + ', minimise_effect="genie"')
    a = new_window(t, EDITOR)
    before = where(t)

    def go():
        t.guest(f"mochi-shell-ctl minimise {a}")
        t.pause(.85)
        t.guest(f"mochi-shell-ctl restore {a}")
        t.pause(1.2)
    keep(t, "new-genie")
    t.step("After: the genie, an experiment", "Settings > Motion > Minimise > Genie. No plugin for Hyprland", go, slow=True)
    same(t, v, "the genie, there and back", before)
    for side in ("left", "right"):
        t.prefs(f'dock_position="{side}"')
        time.sleep(2)
        before = where(t)
        t.step(f"After: the genie, with the dock at the {side}", "Slowed down", go, slow=True)
        same(t, v, f"the genie with the dock at the {side}", before)
    t.prefs('dock_position="bottom", dock_autohide=True')
    time.sleep(2)
    before = where(t)
    t.step("After: the genie, with a hidden dock", "It goes to the edge where its icon would be", go, slow=True)
    same(t, v, "the genie with a hidden dock", before)
    t.prefs(PLAIN + ', minimise_effect="fly"')


def scaled(t, v):
    """Everything a quarter bigger, as on a sharp screen: does the picture still lie exactly over the window?"""
    if v == "old":
        return
    t.prefs(PLAIN)
    name = json.loads(t.guest("hyprctl monitors -j"))[0]["name"]
    t.guest(f"hyprctl eval 'hl.monitor({{ output = \"{name}\", mode = \"preferred\", position = \"auto\", scale = 1.25 }})'; sleep 5")
    seen(t, "the screen now", [(m["name"], m["width"], m["height"], m["scale"]) for m in json.loads(t.guest("hyprctl monitors -j"))])
    a = new_window(t)
    b = new_window(t, EDITOR)
    before = where(t)

    def go():
        t.guest(f"mochi-shell-ctl minimise {b}")
        t.pause(.8)
        t.guest(f"mochi-shell-ctl restore {b}")
        t.pause(1.1)
    keep(t, "new-scaled")
    t.step("After: on a screen where everything is a quarter bigger", "Slowed down", go, slow=True)
    same(t, v, "a screen with scale 1.25", before)
    t.guest(f"hyprctl eval 'hl.monitor({{ output = \"{name}\", mode = \"preferred\", position = \"auto\", scale = 1 }})'; sleep 5")
    del a


def modes(t, v):
    """Where nothing can fly, the window just goes."""
    if v == "old":
        return
    a = new_window(t)
    before = where(t)
    for what, change in (("Low resource", 'performance="low"'), ("Reduce motion", "reduced_motion=True"), ("Windows don't move", 'motion_parts={"windows": False}')):
        t.prefs(PLAIN + ", motion_parts={}")
        t.prefs(change)
        time.sleep(2)
        put_away(t, a, 1)
        gone = where(t)[a][0]
        bring_back(t, a, 1)
        t.check("minimised" in gone and off(before, where(t)) == 0, f"{what}: goes and comes back", [gone, off(before, where(t))])
    t.prefs(PLAIN + ", motion_parts={}")


WEIGHT = r"""awk '/^[0-9a-f]+-[0-9a-f]+ /{kind = $6 == "" || $6 == "[heap]" ? "own" : $6 ~ /memfd|dmabuf|dev.dri/ ? "pictures" : "programs"}
/^Private_|^Swap:/{n[kind] += $2; all += $2} END{printf "{\"all\": %d", all / 1024; for (k in n) printf ", \"%s\": %d", k, n[k] / 1024; print "}"}' \
/proc/$(pgrep -f '(^|/)mochi-shell( |$)' | head -1)/smaps"""


def weight(t):
    """MiB that only the desktop holds (with everything OpenGL keeps: this PC has no graphics memory of its own)."""
    return json.loads(t.guest(WEIGHT))


def smooth(t, v):
    """Pictures per second while windows fly, and what 25 flights leave in memory."""
    t.prefs(PLAIN)
    share(t, "fps_probe.py")
    a = new_window(t, EDITOR)
    for what, prefs in (("fly", ""), ("genie", ', minimise_effect="genie"')) if v == "new" else (("fly", ""),):
        t.prefs(PLAIN + prefs)
        got = []
        for _ in range(2):
            t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
            time.sleep(.8)
            t.guest(f"for i in 1 2 3; do mochi-shell-ctl minimise {a}; sleep .85; mochi-shell-ctl restore {a}; sleep .85; done; sleep 1.2")
            got.append(json.loads(t.guest("cat /tmp/fps.json") or "{}"))
        M[v].setdefault("fps", {})[what] = got
        seen(t, f"{v}: {what}: pictures per second while a window goes and comes three times", [(g.get("fps"), g.get("p95_ms"), g.get("worst_ms")) for g in got])
    t.prefs(PLAIN)
    # A desktop that has just started, so that both versions begin alike; what only this program holds, so that it
    # doesn't matter which other programs use the same libraries. Half a minute of rest: the sheet of a flight goes
    # after 10 seconds, what GTK keeps for the next picture after 15, and free memory goes back 4 seconds later.
    t.guest("systemctl --user restart mochi-shell; sleep 30", 60)
    held, worked = [weight(t)], []
    for _ in range(2):
        before = usage(t)
        t.guest(f"for i in $(seq 12); do mochi-shell-ctl minimise {a}; sleep .8; mochi-shell-ctl restore {a}; sleep .9; done; sleep 30", 90)
        now = usage(t)
        worked.append({name: round((now[name][0] - before[name][0]) * 10 / 24) for name in before if name in now})     # a tick is 10 ms
        held.append(weight(t))
    M[v]["mib"], M[v]["work"] = held, worked
    seen(t, f"{v}: memory only the desktop holds, just started, after 12 and after 24 times there and back, MiB", held)
    seen(t, f"{v}: work for one flight, milliseconds of a processor core", worked)
    if v == "new":
        # It goes up and down by 15 MiB: 96 times there and back on the test bench ended below where they had begun.
        t.check(held[2]["all"] - held[1]["all"] < 25, "flights leave nothing behind", held)


def long(t, v):
    """Does anything stay behind when somebody minimises all day? 192 times there and back. Ten minutes, so only when run.json asks for it."""
    t.prefs(PLAIN)
    a = new_window(t, EDITOR)
    t.guest("systemctl --user restart mochi-shell; sleep 30", 60)
    held, times = [[0, weight(t)]], 0
    for more in (12, 12, 24, 48, 48, 48):
        for _ in range(more // 12):                     # (in small steps: the PC stops every command after 90 seconds)
            t.guest(f"for i in $(seq 12); do mochi-shell-ctl minimise {a}; sleep .8; mochi-shell-ctl restore {a}; sleep .9; done")
        time.sleep(30)
        times += more
        held.append([times, weight(t)])
    seen(t, f"{v}: memory only the desktop holds, after so many times there and back, MiB", held)
    if v == "new":
        t.check(held[-1][1]["all"] - held[3][1]["all"] < 20, "144 more times there and back leave nothing behind", [(n, w["all"]) for n, w in held])


PARTS = (("hand", hand), ("flight", flight), ("glass", glass), ("tiles", tiles), ("quickly", quickly), ("growing", growing), ("kinds", kinds), ("ways", ways), ("workspaces", spaces), ("screens", screens), ("others", others), ("panels", panels),
         ("mind", mind), ("corners", corners), ("genie", genie), ("settings", settings), ("scaled", scaled), ("modes", modes), ("smooth", smooth))


def round_of(t, v):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    share(t, "layer_watch.py")
    t.guest("systemctl --user set-environment GSK_RENDERER=gl; systemctl --user restart mochi-shell; sleep 7")
    t.guest("hyprctl eval 'hl.config({ debug = { disable_logs = false } })'")
    t.close_all()
    only = (os.environ.get("PARTS") or json.load(open(os.path.join(HERE, "run.json"))).get("parts", "")).split()
    for name, fn in PARTS + (("long", long),):
        if name in only or not only and name != "long":
            t.key("meta_l-1", .6)
            part(t, f"{v}: {name}", lambda t_, fn=fn: fn(t_, v))


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        round_of(t, "old")


def scene(t):
    ours = "windows.lua" in t.guest("ls /usr/share/mochi/hypr")
    round_of(t, "new" if ours else "old")
    print("RESULT " + json.dumps(M), flush=True)
    said = say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -30; "
               "hyprctl clients -j | grep -A4 tags")
    say(t, "what Hyprland says about pictures", "grep -i 'copy\\|sharing\\|screenshare' $XDG_RUNTIME_DIR/hypr/*/hyprland.log | grep -v TRACE | sort | uniq -c | tail -30")
    crashed = t.guest("coredumpctl list --no-pager 2>/dev/null | grep -c 'grim\\|mochi\\|Hyprland'").strip()
    seen(t, "programs of the desktop that crashed", crashed)
    if ours:
        t.check("asking grim" not in said and "without its picture" not in said, "every picture was taken without grim", said[-300:])
