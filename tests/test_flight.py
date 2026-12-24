#!/usr/bin/python3
"""Windows on their way into the dock and out of it: the real shell on a headless compositor, with a pretend Hyprland
(tests/fake_hyprland.py) that keeps the windows and a pretend grim that gives a picture of them.

  tests/test_flight.py [gl]      (run inside dbus-run-session)

What must be true, however busy the PC is and whatever a person does meanwhile: the window goes only when its picture
lies over it, it can't be seen before its picture has landed, it always ends up where it was wanted last, and nothing
is left over the screen. With "gl" the pictures are drawn with OpenGL, and the genie is really bent.
"""

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
A, B, C = "0x000", "0x100", "0x200"          # terminal and files on workspace 1, writer on workspace 2


# ================================================================ the shell, driven from inside
def child():
    ctypes.CDLL("libgtk4-layer-shell.so.0")
    sys.path.insert(0, PYDIR)
    import gc

    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import GdkPixbuf, GLib, Gtk

    import mochi_hypr
    import mochi_still
    from mochishell import flight, ghost
    from mochishell.app import Shell
    shell = Shell()
    asked, seen, mood = [], [], {"still": "good", "slow": 0}
    began = GLib.get_monotonic_time()

    def ms():
        return round((GLib.get_monotonic_time() - began) / 1000)

    def check(ok, what, detail=""):
        print(json.dumps({"ok": bool(ok), "what": what, "detail": str(detail)[:700]}), flush=True)

    # Everything that is asked of Hyprland, and every picture that is drawn, with its moment.
    ours, fly, genie = mochi_hypr._ours, flight.fly, flight.genie

    def noted(call, *good):
        asked.append((ms(), call.replace('"', "")))
        time.sleep(mood["slow"])
        return ours(call, *good)

    def flown(s, card, box, icon, p, there=1.0, dress=1.0):
        time.sleep(mood.pop("programs", 0))              # the graphics card's programs are loaded
        seen.append((ms(), "fly", round(p, 3), tuple(round(v) for v in box), tuple(round(v) for v in icon), round(there, 2), round(dress, 2)))
        fly(s, card, box, icon, p, there, dress)

    def bent(s, card, box, icon, p, renderer, side="bottom", there=1.0, dress=1.0):
        if mood.get("broken"):
            raise RuntimeError("not today")
        if p > 0:
            seen.append((ms(), "genie", round(p, 3), tuple(round(v) for v in box), tuple(round(v) for v in icon), round(there, 2), round(dress, 2)))
        genie(s, card, box, icon, p, renderer, side, there, dress)
    mochi_hypr._ours, flight.fly, flight.genie = noted, flown, bent
    _ok, png = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 300, 200).save_to_bufferv("png", [], [])

    def take(_window, hold=None):
        """The compositor of this test doesn't know the pretend Hyprland's windows."""
        if mood["still"] == "late":
            time.sleep(1.4)
        if mood["still"] == "growing":
            hold()
        elif mood["still"] == "none":
            raise mochi_still.NoPicture("not today")
        elif mood["still"] in ("grim", "junk"):
            raise ImportError("no pywayland here")
        return 300, 200, 1200, "B8G8R8A8_PREMULTIPLIED", bytes([200, 180, 160, 255]) * 60000
    mochi_still.take = take
    ghost.still = lambda _window, _scale: {"grim": bytes(png), "junk": b"no picture at all"}.get(mood["still"])

    def client(address):
        return shell.client(address)

    def calls():
        return [c for _t, c in asked]

    def place(address):
        c = next((c for c in mochi_hypr.clients() if c["address"] == address), None)
        return c and ("away" if c["minimised"] else c["workspace"])

    def quiet():
        """Nothing flies, and no sheet lies over a screen."""
        return not shell.ghost.flights and not any(s.flights or s.ticking or s.win.get_visible() for s in shell.ghost.skies.values())

    def clear():
        asked.clear()
        seen.clear()

    def settled(home, wait=1500):
        """Bring every window back to its workspace without a flight."""
        for address in (A, B):
            mochi_hypr.request(f'repl mochi and mochi.away and mochi.back("{address}") or \'none\'')
        shell.sources.windows()
        clear()
        return wait

    def turns(values):
        """How often a row of numbers changes its direction."""
        ways = [b > a for a, b in zip(values, values[1:]) if a != b]
        return sum(a != b for a, b in zip(ways, ways[1:]))

    def script():
        shell.has_gpu = True                             # (drawn by the processor in this test: only slower)
        yield settled(True)
        rect, dock = client(A)["rect"], shell.per_monitor[0]["dock"]
        spot = dock.landing("org.gnome.Ptyxis")
        area = dock.monitor.get_geometry()
        check(area.height - 100 < spot[1] < area.height and 40 < spot[2] < 60 and spot[3] == "bottom", "a window lands in the middle of its icon", spot)

        # ---- away
        shell.minimise(A)
        yield 60
        check(shell.ghost.flights.get(A) is not None, "minimise: its picture is on its way")
        yield 1100
        first, gone = seen[0], next((t for t, c in asked if c.startswith("away")), None)
        check(calls() == [f"away({A}, true)"], "Hyprland is asked once, for the way without fading", calls())
        check(first[2] == 0 and first[3] == rect and first[6] == 0, "first of all the picture lies exactly over the window, without a shadow on the window's own", first)
        check(gone and sum(t < gone for t, *_ in seen) >= 1, "only when it is on the screen the window goes", [gone, first[0]])
        ps, moving = [s[2] for s in seen], [s for s in seen if s[2] > 0]
        check(turns(ps) == 0 and ps[-1] > .8 and len(moving) >= 5, "then it flies into its icon without turning round", ps)
        check(all(s[6] == 1 for s in moving), "with the shadow and the line that the window had", {s[6] for s in moving})
        check(all(abs(s[4][0] - spot[0]) < 90 for s in moving), "to its icon", {s[4] for s in moving})
        check(place(A) == "away" and quiet(), "the window is minimised, and nothing lies over the screen", place(A))

        # ---- and back, from another workspace
        mochi_hypr.focus_workspace(2)
        yield 300
        clear()
        shell.show_window(client(A))
        yield 1500
        check([c.split("(")[0] for c in calls()] == ["unseen", "back", "landed"], "restore: it can't be seen, goes to its place, and is shown when its picture has landed", calls())
        ps = [s[2] for s in seen]
        landed = next((t for t, c in asked if c.startswith("landed")), None)
        check(turns(ps) == 0 and ps[0] > .5 and ps[-1] == 0, "its picture flies out of the icon to its place", ps)
        check(landed and all(s[2] == 0 for s in seen if s[0] > landed + 40), "and lies there when the window is shown", landed)
        after = [(s[5], s[6]) for s in seen if landed and s[0] > landed]
        check(after and after[-1][1] == 0 and all(there == 1 or dress == 0 for there, dress in after), "first its shadow goes, as the window's own comes; then the picture", after)
        check(seen[-1][3] == rect and place(A) == 1 and mochi_hypr.active_workspace() == 1 and quiet(), "the window is where it was, and its workspace is shown", place(A))
        yield settled(True)

        # ---- how long it takes, when the graphics card knows its programs
        took = []
        for _ in range(2):
            for go in (shell.minimise, lambda a: shell.show_window(client(a))):
                clear()
                go(A)
                yield 1400
                moving = [s[0] for s in seen if 0 < s[2] < 1]
                took.append(moving[-1] - moving[0])
        check(all(270 < ms < 480 for ms in took), "300 to 450 milliseconds each way", took)
        yield settled(True)

        # ---- changes of mind
        shell.minimise(A)
        yield 210
        shell.show_window(client(A))
        yield 1600
        ps = [s[2] for s in seen]
        check(turns(ps) == 1 and ps[-1] == 0 and place(A) == 1 and quiet(), "brought back while it still goes: the picture turns round on its way", ps)
        check([c.split("(")[0] for c in calls()] == ["away", "unseen", "back", "landed"], "and the window follows", calls())
        jump = max([abs(b - a) for a, b in zip(ps, ps[1:])] or [1])
        check(jump < .6, "without a jump", jump)
        shell.minimise(A)
        yield 900
        clear()
        shell.show_window(client(A))
        yield 230
        shell.minimise(A)
        yield 1300
        check(place(A) == "away" and quiet() and calls()[-1].startswith("away"), "minimised while it still comes back: it ends in the dock", calls())
        clear()
        shell.show_window(client(A))
        for n in range(5):
            yield 90
            (shell.minimise if n % 2 == 0 else lambda a: shell.show_window(client(a)))(A)
        yield 1700
        check(place(A) == "away" and quiet(), "five changes of mind in half a second: it ends as wanted last", calls())
        yield settled(True)
        shell.minimise(A)
        shell.show_window(client(A))
        yield 900
        check(place(A) == 1 and quiet() and not any(c.startswith("away") for c in calls()), "and when nothing had happened yet, nothing happens", calls())
        clear()
        for _ in range(3):
            shell.minimise(A)
            yield 30
        yield 900
        check(calls() == [f"away({A}, true)"] and place(A) == "away", "minimised three times: once is enough", calls())
        yield settled(True)
        name = {client(A)["rect"]: "A", client(B)["rect"]: "B"}

        def layers():
            """What is drawn now, from back to front."""
            before = len(seen)
            next(iter(shell.ghost.skies.values())).do_snapshot(Gtk.Snapshot())
            return "".join(name.get(s[3], "?") for s in seen[before:])
        shell.minimise(A)
        shell.minimise(B)
        yield 200
        both, order = len(shell.ghost.flights), layers()
        yield 1300
        check(both == 2 and place(A) == place(B) == "away" and quiet(), "two windows at once", both)
        check(order == "BA", "the second one was behind the first, and flies behind it", order)
        clear()
        shell.show_window(client(B))
        shell.show_window(client(A))
        yield 330
        order = layers()
        yield 1700
        check(place(A) == place(B) == 1 and quiet(), "and both back", calls())
        check(order == "BA", "the last one comes in front", order)

        # ---- after a double click on an icon the app is there, whatever it was before
        def click(key="org.gnome.Ptyxis"):
            dock.activate(next(i for i in dock.items if i.key == key))
        shell.minimise(A)
        yield 1000
        for pause in (90, 220, 330):
            click()
            yield pause
            click()
            yield 1500
            check(place(A) == 1 and quiet(), f"a double click on the icon of a minimised window ({pause} ms): it is there", place(A))
            clear()
            click()
            yield 1100
            check(place(A) == "away", "a single click: it goes", place(A))
            clear()
        click()
        yield 1500
        for pause in (30, 120, 220, 330):
            clear()
            click()
            yield pause
            click()
            yield 1700
            check(place(A) == 1 and quiet(), f"a double click on the icon of the window in front ({pause} ms): it is still there", calls())
        started, launch = [], shell.launch
        shell.launch = lambda app: started.append(app["id"])
        idle = next(i.key for i in dock.items if i.app and not i.group)
        for _ in range(3):
            click(idle)
            yield 150
        yield 500
        check(started == [idle], "three quick clicks on an app that isn't running start it once", started)
        click(idle)
        check(started == [idle] * 2, "a click later on starts it again", started)
        shell.launch = launch
        yield settled(True)

        # ---- no picture
        for kind, wait in (("none", 700), ("junk", 700), ("late", 2300)):
            mood["still"] = kind
            shell.minimise(A)
            yield wait
            check(place(A) == "away" and quiet() and calls() == [f"away({A}, false)"], f"no picture ({kind}): the window goes all the same, fading", calls())
            clear()
            shell.show_window(client(A))
            yield wait
            check(place(A) == 1 and quiet() and calls() == [f"back({A})"], f"no picture ({kind}): it comes back all the same, and can be seen", calls())
            clear()
        mood["still"] = "grim"
        shell.minimise(A)
        yield 1200
        check(place(A) == "away" and calls() == [f"away({A}, true)"], "the shell can't take the picture itself, grim does: it flies", calls())
        shell.show_window(client(A))
        yield 1500
        check(place(A) == 1 and quiet() and calls()[-1] == f"landed({A})", "and back", calls())
        clear()
        mood["still"] = "growing"
        shell.minimise(A)
        yield 1200
        check(place(A) == "away" and calls() == [f"hold({A})", f"away({A}, true)"] and seen[-1][2] > .8, "a window that is still growing holds still for its picture, and flies", calls())
        shell.show_window(client(A))
        yield 1500
        check(place(A) == 1 and quiet() and calls()[-1] == f"landed({A})", "and back", calls())
        clear()
        mood["still"] = "good"
        for wait in (.95, 1.6):
            mood["programs"] = wait
            shell.minimise(A)
            yield 2900
            check(place(A) == "away" and quiet() and calls() == [f"away({A}, true)"] and turns([s[2] for s in seen]) == 0 and seen[-1][2] > .8,
                  f"the first drawing takes {wait} seconds: it flies all the same", [calls(), [s[2] for s in seen]])
            clear()
            mood["programs"] = wait
            shell.show_window(client(A))
            yield 3600
            ps = [s[2] for s in seen]
            check(place(A) == 1 and quiet() and calls()[-1] == f"landed({A})" and ps[-1] == 0, "and on the way back", calls())
            if wait < 1:
                check(turns(ps) == 0 and sum(0 < p < .97 for p in ps) >= 5, "without skipping the way", ps)
            clear()
        mood["slow"] = .22
        shell.minimise(A)
        yield 1500
        check(place(A) == "away" and quiet(), "Hyprland takes its time: the picture waits for it", calls())
        clear()
        shell.show_window(client(A))
        yield 2200
        check(place(A) == 1 and quiet() and calls()[-1].startswith("landed"), "and on the way back", calls())
        mood["slow"] = 0
        clear()

        # ---- where nothing flies
        shell.has_gpu = False
        shell.minimise(A)
        yield 400
        check(calls() == [f"away({A}, false)"] and not seen, "drawn by the processor: it fades", calls())
        shell.show_window(client(A))
        yield 400
        check(place(A) == 1 and calls()[-1] == f"back({A})", "and comes back where it was", calls())
        shell.has_gpu = True
        for change, back in (({"reduced_motion": True}, {"reduced_motion": False}), ({"performance": "low"}, {"performance": "auto"}),
                             ({"motion_parts": {"windows": False}}, {"motion_parts": {}})):
            shell.set_prefs(**change)
            clear()
            shell.minimise(A)
            yield 500
            check(calls() == [f"away({A}, false)"] and not seen and place(A) == "away", f"{change}: it goes without a flight", calls())
            shell.set_prefs(**back)
            yield settled(True)
        shell.minimise(C)
        yield 500
        check(calls() == [f"away({C}, false)"] and not seen, "a window on another workspace: nothing flies where nobody sees it", calls())
        mochi_hypr.request(f'repl mochi and mochi.away and mochi.back("{C}") or \'none\'')
        mochi_hypr.focus_workspace(1)
        yield settled(True)

        # ---- the window or the screen goes meanwhile
        shell.minimise(A)
        yield 150
        shell.ghost.screen_gone(shell.per_monitor[0]["bar"].monitor)
        yield 700
        check(place(A) == "away" and quiet() and not shell.ghost.skies, "its screen is unplugged while it flies: it is minimised", calls())
        shell.show_window(client(A))
        yield 1400
        check(place(A) == 1 and quiet(), "and comes back", place(A))

        # ---- the dock at the side, and hidden
        for position in ("left", "right"):
            shell.set_prefs(dock_position=position)
            yield 900
            item = next(i for i in dock.items if i.key == "org.gnome.Ptyxis")
            ok, at = item.button.compute_bounds(dock.win)
            ox, oy = dock.origin(dock.row.get_width(), dock.row.get_height())
            x, y, size, side = dock.landing(item.key)
            check(ok and abs(at.get_x() + at.get_width() / 2 + ox - x) < 2 and abs(at.get_y() + at.get_height() / 2 + oy - y) < 2 and side == position,
                  f"the dock at the {position}: a window lands in its icon", [x, y, size, side])
        shell.set_prefs(dock_position="bottom", dock_autohide=True)
        yield 1700
        x, y, size, side = dock.landing("org.gnome.Ptyxis")
        check(dock.hidden.end == 1 and y == area.height and 300 < x < area.width - 300, "a hidden dock: at the edge, where the icon would be", [x, y])
        shell.set_prefs(dock_autohide=False)
        yield 900
        x, y, size, side = dock.landing("nothing.that.is.there")
        check(300 < x < area.width - 300 and y > area.height - 100, "a window without an icon: into the middle of the dock", [x, y])

        # ---- the genie
        shell.set_prefs(minimise_effect="genie")
        yield settled(True)
        shell.minimise(A)
        yield 1300
        kinds = [s[1] for s in seen if s[2] > 0]
        ps = [s[2] for s in seen]
        check(kinds and set(kinds) == {"genie"} and turns(ps) == 0 and place(A) == "away", "the genie: bent all the way", [len(kinds), ps])
        took = [s[0] for s in seen if s[2] > 0]
        check(300 < took[-1] - took[0] < 760, "it takes a little longer", took[-1] - took[0])
        clear()
        shell.show_window(client(A))
        yield 1600
        check({s[1] for s in seen if s[2] > 0} == {"genie"} and seen[-1][1:3] == ("fly", 0) and place(A) == 1 and quiet(), "and back; at its place it is the plain picture", seen[-1])
        clear()
        mood["broken"] = True
        shell.minimise(A)
        yield 1100
        check(seen and {s[1] for s in seen} == {"fly"} and place(A) == "away" and shell.ghost.bent is False, "the genie fails: the window flies the plain way", {s[1] for s in seen})
        mood["broken"] = False
        shell.show_window(client(A))
        yield 1500
        check({s[1] for s in seen} == {"fly"}, "and it isn't tried again")
        shell.ghost.bent = True
        shell.set_prefs(minimise_effect="fly")
        yield settled(True)

        # ---- an app that is opened again
        shell.minimise(B)
        yield 1000
        clear()
        shell.wants_front(B)
        yield 700
        check(place(B) == "away" and not calls(), "an app wants to be in front by itself: nothing jumps up", calls())
        shell.expect("org.gnome.Nautilus")
        shell.wants_front(B)
        yield 1500
        check(place(B) == 1 and calls()[0].startswith("unseen"), "but when it has just been opened again, its minimised window comes", calls())
        clear()
        shell.wants_front(A)
        shell.expect("org.gnome.Nautilus")
        shell.wants_front(A)
        yield 400
        check(not calls(), "another app than the one that was opened: it waits")

        # ---- nothing stays behind
        def alive():
            gc.collect()
            return sum(isinstance(o, (Gtk.Widget, ghost.Flight, flight.Card)) for o in gc.get_objects())
        before = 0
        for n in range(14):
            if n == 4:
                before = alive()
            shell.minimise(A)
            yield 700
            shell.show_window(client(A))
            yield 1000
        left = alive() - before
        check(left <= 0 and quiet() and len(shell.ghost.skies) == 1, "ten times there and back: nothing stays behind", left)
        native = shell.ghost.skies[next(iter(shell.ghost.skies))].win.get_native()
        print(json.dumps({"renderer": type(native.get_renderer()).__name__ if native and native.get_renderer() else "none"}), flush=True)
        yield 11000
        check(not shell.ghost.skies, "ten seconds later the sheet over the screen is gone too")
        shell.minimise(A)
        yield 1300
        check(place(A) == "away" and any(s[2] > 0 for s in seen[-12:]), "and there again for the next flight", place(A))
        print(json.dumps({"done": True}), flush=True)
        os._exit(0)
    steps = script()

    def go():
        try:
            GLib.timeout_add(next(steps), go)
        except Exception as err:  # noqa: BLE001 - told to the test, which fails then
            import traceback
            traceback.print_exc()
            print(json.dumps({"error": repr(err)}), flush=True)
            os._exit(1)
        return False
    GLib.timeout_add(5000, go)
    shell.run(["mochi-shell"])


# ================================================================ a picture of a real window
def camera():
    """mochi_still.py takes a picture of the only window here, a terminal with a green field."""
    sys.path.insert(0, PYDIR)
    import mochi_still
    look = mochi_still.Camera(2)
    (window,) = look.windows
    look.close()
    wide, high, row, form, data = mochi_still.take(window)
    middle = (high // 2) * row + (wide // 2) * 4
    told = {"size": [wide, high], "form": form, "bytes": len(data), "middle": list(data[middle:middle + 3])}
    # Refused once, as if the window had grown meanwhile: it is asked again, and nothing breaks.
    shoot, tries = mochi_still.Camera._shoot, []

    def refused(self, session, wide, high, number):
        tries.append(1)
        return shoot(self, session, wide - 8 if len(tries) == 1 else wide, high, number)
    mochi_still.Camera._shoot, held = refused, []
    again = mochi_still.take(window, hold=lambda: held.append(len(tries)))
    told["again"] = [len(tries), list(again[:2]), again[4] == data, held]
    try:
        mochi_still.take("nobody")
    except mochi_still.NoPicture as err:
        told["nobody"] = str(err)
    files = len(os.listdir("/proc/self/fd"))
    for _ in range(20):
        mochi_still.take(window)
    told["files"] = len(os.listdir("/proc/self/fd")) - files
    print(json.dumps(told))


# ================================================================ the genie's geometry
def worst_corner():
    """Every strip has to reach from one line of the funnel to the next one: how far is a corner off, in px?"""
    sys.path.insert(0, PYDIR)
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gsk", "4.0")
    from gi.repository import Gsk
    # (Not through the package: that would need a screen.)
    import importlib.util
    import types
    package = sys.modules["mochishell"] = types.ModuleType("mochishell")
    package.__path__ = [os.path.join(PYDIR, "mochishell")]
    from mochishell import flight
    del importlib, sys.modules["mochishell"]
    worst = 0
    for side, icon in (("bottom", (900, 760, 52)), ("left", (40, 300, 52)), ("right", (1240, 500, 44))):
        box, flat = (120, 90, 1000, 560), side != "bottom"
        wide, high = box[2:]
        for p in (.0001, .1, .35, .6, .85, .99):
            line = flight.funnel(box, icon, p, side)
            for i in range(flight.STRIPS):
                a, b = i / flight.STRIPS, (i + 1) / flight.STRIPS
                begins, ends = (1 - b, 1 - a) if side == "left" else (a, b)            # the left dock's strips run backwards
                m = flight._bent(side, wide, high, begins, ends, line(begins), line(ends)).to_matrix()
                for u in (begins, ends):
                    at, low, up = line(u)
                    for v, across in ((0, low), (1, up)):
                        x, y = (((1 - u) if side == "left" else u) * wide, v * high) if flat else (v * wide, u * high)
                        x, y, w = (x * m.get_value(0, c) + y * m.get_value(1, c) + m.get_value(3, c) for c in (0, 1, 3))
                        x, y = x / w, y / w
                        goal = {"bottom": (across, at), "right": (at, across), "left": (-at, across)}[side]
                        worst = max(worst, abs(x - goal[0]), abs(y - goal[1]))
    assert Gsk
    return worst


# ================================================================ the test around it
def main():
    out = tempfile.mkdtemp(prefix="mochi-flight-")
    renderer = "gl" if "gl" in sys.argv[1:] else "cairo"
    runtime, home, data = (tempfile.mkdtemp(prefix="mochi-") for _ in range(3))
    os.chmod(runtime, 0o700)
    for folder in ("Desktop", ".config/mochi"):
        os.makedirs(os.path.join(home, folder))
    os.makedirs(data + "/applications")
    for aid, name in (("org.mozilla.firefox", "Firefox"), ("org.gnome.Nautilus", "Files"), ("org.gnome.Ptyxis", "Terminal"),
                      ("libreoffice-writer", "LibreOffice Writer"), ("org.mochi.Settings", "Settings")):
        with open(f"{data}/applications/{aid}.desktop", "w") as fh:
            fh.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec=/bin/true\nCategories=Utility;\n")
    env = dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME=home, XDG_CONFIG_HOME=home + "/.config", XDG_CACHE_HOME=home + "/.cache",
               XDG_DATA_HOME=home + "/.local/share", XDG_DATA_DIRS=data + ":/usr/share", XDG_CURRENT_DESKTOP="Hyprland",
               MOCHI_ICONS=ROOT + "/rootfs/usr/share/mochi/icons", MOCHI_WALLPAPERS=ROOT + "/rootfs/usr/share/mochi/wallpapers",
               PATH=ROOT + "/rootfs/usr/bin:" + os.environ["PATH"], LANG="C.UTF-8", WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1",
               GSK_RENDERER=renderer, GDK_BACKEND="wayland", MOCHI_OLLAMA_URL="http://127.0.0.1:9", HYPRLAND_INSTANCE_SIGNATURE="flight")
    for name in ("WAYLAND_DISPLAY", "DBUS_SYSTEM_BUS_ADDRESS", "LC_ALL"):
        env.pop(name, None)
    failures, told = [], []

    def check(ok, what, detail=""):
        print(("  ok    " if ok else "  FAIL  ") + what + (f" ({detail})" if detail and (not ok or "-v" in sys.argv) else ""), flush=True)
        if not ok:
            failures.append(what)
    off = worst_corner()
    check(off < .5, "the genie: every strip ends where the next one begins, at all three sides", f"{off:.3f} px")
    helpers = [subprocess.Popen(["labwc", "-C", out], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    try:
        for _ in range(100):
            found = [f for f in os.listdir(runtime) if f.startswith("wayland-") and not f.endswith(".lock")]
            if found:
                break
            time.sleep(.2)
        env["WAYLAND_DISPLAY"] = found[0]
        time.sleep(.5)
        subprocess.run(["wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "1280x800"], env=env, check=True)
        foot = subprocess.Popen(["foot", "-o", "colors-dark.background=00c040", "-o", "colors.background=00c040", "sh", "-c", "sleep 60"], env=env, stderr=subprocess.DEVNULL)
        time.sleep(2)
        shot = subprocess.run([sys.executable, os.path.abspath(__file__), "camera"], env=env, capture_output=True, text=True, timeout=60)
        foot.kill()
        got = json.loads(shot.stdout) if shot.stdout.startswith("{") else {}
        wide, high = got.get("size", (0, 0))
        check(wide > 200 and high > 100 and got["bytes"] == wide * high * 4 and got["middle"] == [0x40, 0xc0, 0], "a picture of a real window, without starting a program", got or shot.stderr[-600:])
        check(got.get("again") == [2, [wide, high], True, [1]], "refused because the window has another size now: it is told to keep still, and asked again", got.get("again"))
        check("nobody" in got.get("nobody", "") and got.get("files") == 0, "a window that isn't there: said, and nothing stays open", [got.get("nobody"), got.get("files")])
        helpers.append(subprocess.Popen([sys.executable, HERE + "/fake_hyprland.py", runtime, "flight", "1280", "800", "HEADLESS-1", out + "/hypr.log"], env=env))
        for _ in range(50):
            if os.path.exists(f"{runtime}/hypr/flight/.socket.sock"):
                break
            time.sleep(.1)
        with open(out + "/flight.log", "w") as log:
            done = subprocess.run([sys.executable, os.path.abspath(__file__), "child"], env=env, stdout=subprocess.PIPE, stderr=log, text=True, timeout=300)
        told = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    finally:
        for p in helpers:
            p.terminate()
    for t in told:
        if "what" in t:
            check(t["ok"], t["what"], t["detail"])
        elif "renderer" in t:
            print("  drawn by " + t["renderer"])
    check(any(t.get("done") for t in told), "the desktop did everything it was asked to", next((t["error"] for t in told if "error" in t), ""))
    with open(out + "/flight.log", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    complaints = [ln.strip() for ln in text.splitlines() if "Traceback" in ln or "CRITICAL" in ln or "Gtk-WARNING" in ln or "style:" in ln]
    check(not complaints, "and nobody complains", complaints[:3])
    if failures and "-v" in sys.argv:
        print(text[-3000:])
    print(f"{len(failures)} failed" if failures else "all fine")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(child() if sys.argv[1:] == ["child"] else camera() if sys.argv[1:] == ["camera"] else main())
