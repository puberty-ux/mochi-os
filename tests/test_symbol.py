#!/usr/bin/python3
"""The status icons that move (mochishell/symbol.py), drawn for real on a headless compositor and compared pixel by pixel.

  tests/test_symbol.py [cairo|gl] [-v]      (run inside dbus-run-session)

What must be true: an icon at rest is exactly GTK's own picture of it, and costs nothing. A movement begins with the old
picture and ends with the new one, whatever comes in between. Reduce motion means no movement. The clock is turned by
hand here, so every run sees the same pictures.
"""

import gc
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import weakref

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
SIZE = 20
WIFI = ["wifi-none", "wifi-low", "wifi-medium", "wifi-high", "wifi-slash", "wifi-x"]
BATTERY = ["battery-full", "battery-high", "battery-medium", "battery-low", "battery-warning", "battery-charging"]
SPEAKER = ["speaker-none", "speaker-low", "speaker-high", "speaker-x"]
BLUETOOTH = ["bluetooth", "bluetooth-connected", "bluetooth-slash"]
FAMILIES = [WIFI, BATTERY, SPEAKER, BLUETOOTH, ["bell", "bell-slash"], ["microphone", "microphone-slash"],
            ["network", "network-slash", "wifi-high"], ["gauge", "leaf", "lightning"], ["shield", "shield-check"]]


def child():
    sys.path.insert(0, PYDIR)
    import ctypes
    ctypes.CDLL("libgtk4-layer-shell.so.0")
    import gi
    for name, version in (("Gtk", "4.0"), ("Gdk", "4.0"), ("Graphene", "1.0"), ("Gtk4LayerShell", "1.0")):
        gi.require_version(name, version)
    from gi.repository import Gdk, GLib, Graphene, Gtk

    import mochi_icons
    from mochishell import symbol
    from mochishell.symbol import Symbol

    def check(ok, what, detail=""):
        print(json.dumps({"ok": bool(ok), "what": what, "detail": str(detail)[:600]}), flush=True)

    class Shell:
        speed, on = 1.0, True
        theme = type("Theme", (), {"motion": {"strength": 1.0}})

        def time(self, base, _part=None):
            return round(base / self.speed) if self.on else 0

        def moves(self, _part=None):
            return self.on

    class Clock:
        """Pictures come when the test says so."""
        now = 5_000_000

        def get_frame_time(self):
            return self.now
    shell, clock = Shell(), Clock()

    class Driven(Symbol):
        __gtype_name__ = "MochiDrivenSymbol"
        running = False

        def add_tick_callback(self, fn):
            self.running = fn
            return 1

        def remove_tick_callback(self, _number):
            self.running = False

        def picture_at(self, ms):
            """The next picture, `ms` later. False: it is at rest."""
            clock.now += round(ms * 1000)
            if self.running and not self.running(self, clock):
                self.running = False
            return bool(self.running)

        def finish(self):
            for n in range(400):
                if not self.picture_at(20):
                    return n * 20
            return None

    app = Gtk.Application(application_id="org.mochi.TestSymbol")

    def start(_app):
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(os.environ["MOCHI_ICONS"])
        css = Gtk.CssProvider()
        css.load_from_string("window { color: white; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 900)
        win = Gtk.ApplicationWindow(application=app, decorated=False, default_width=300, default_height=60)
        room = Gtk.Box()
        win.set_child(room)
        win.present()

        def look(widget):
            """What it looks like: one number for the light of every pixel (white on nothing)."""
            snapshot, wide, high = Gtk.Snapshot(), widget.get_width(), widget.get_height()
            _, box = widget.compute_bounds(room)
            snapshot.translate(Graphene.Point().init(-box.get_x(), -box.get_y()))
            room.snapshot_child(widget, snapshot)            # drawn now, not with the window's next picture
            node = snapshot.to_node()
            if node is None:
                return bytes(wide * high)
            texture = win.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, wide, high))
            load = Gdk.TextureDownloader.new(texture)
            load.set_format(Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED)
            data, row = load.download_bytes()
            data = data.get_data()
            return bytes(data[y * row + x * 4 + 3] for y in range(high) for x in range(wide))

        def plain(name, line):
            image = Gtk.Image.new_from_icon_name(mochi_icons.symbol(name, line))
            image.set_pixel_size(SIZE)
            image.set_halign(Gtk.Align.CENTER)
            image.set_valign(Gtk.Align.CENTER)
            room.append(image)
            return image

        def apart(a, b):
            """The worst pixel, and how far all of them are apart together, in whole pixels."""
            return max(abs(p - q) for p, q in zip(a, b)), sum(abs(p - q) for p, q in zip(a, b)) / 255

        def script():
            yield 300
            names = sorted({(n, "bluetooth" in n) for f in FAMILIES for n in f}
                           | {(n, False) for n in ("sun", "moon", "airplane-tilt", "circle-half", "rocket-launch")})
            images = {n: plain(*n) for n in names}
            icons = {n: Driven(shell, n[0], SIZE, n[1]) for n in names}
            for i in icons.values():
                room.append(i)
            yield 300
            real = {n[0]: look(i) for n, i in images.items()}
            for i in images.values():
                room.remove(i)
            check(all(sum(v) > 2000 for v in real.values()) and len(set(real.values())) == len(real), "every icon has a picture of its own", len(real))
            wrong = [n for n, i in icons.items() if look(i) != real[n[0]]]
            check(not wrong, "at rest every icon is GTK's picture of it, to the last pixel", wrong or f"{len(icons)} icons")
            check(not any(i.running for i in icons.values()), "and no clock runs")

            # From each to each: the first picture is the old one, the last the new one, and what is left is GTK's own.
            jumps, slow, still, count = [], [], [], 0
            for family in FAMILIES:
                for a in family:
                    for b in family:
                        if a == b:
                            continue
                        i = Driven(shell, a, SIZE, "bluetooth" in a)
                        room.append(i)
                        yield 1
                        while not i.get_width():
                            yield 10
                        i.show(b)
                        count += 1
                        before = look(i)
                        i.picture_at(16)
                        first = look(i)
                        took = i.finish()
                        if took is None or took > 1200:
                            slow.append((a, b, took))
                        if look(i) != real[b] or i.running:
                            still.append((a, b))
                        for name, seen in ((a, before), (a, first)):
                            worst, much = apart(seen, real[name])
                            if much > 3 or worst > 90:
                                jumps.append((a, b, worst, round(much, 1)))
                        room.remove(i)
            check(not jumps, "a movement begins with the picture that was there", jumps or f"{count} ways from one icon to another")
            check(not still, "and ends with GTK's picture of the new one", still)
            check(not slow, "within a second and a bit", slow)

            # Just before the end it is as good as there: nothing jumps into place.
            late = []
            for name, line in names:
                i = icons[name, line]
                i._wake()                                    # as if something moved: it is put together from its parts
                i.picture_at(16)
                i.ticking = 1
                worst, much = apart(look(i), real[name])
                if much > 3 or worst > 90:
                    late.append((name, worst, round(much, 1)))
                i.ticking = 0
            check(not late, "put together from its parts, an icon looks as it does at rest", late or "less than three pixels' light apart")

            # The slash is drawn from left to right: every pixel shows the old or the new picture, there is no third.
            i = icons["bell", False]
            i.show("bell-slash")
            i.picture_at(16)
            odd, fronts = 0, []
            while i.picture_at(16):
                now = look(i)
                odd = max(odd, sum(min(abs(p - a), abs(p - b)) > 40 for p, a, b in zip(now, real["bell"], real["bell-slash"])))
                fronts.append(max([x for y in range(SIZE) for x in range(SIZE) if abs(now[y * SIZE + x] - real["bell"][y * SIZE + x]) > 60], default=0))
            check(odd <= 3 and fronts == sorted(fronts) and fronts[-1] > SIZE / 2 and len(set(fronts)) > 5, "a slash is drawn from left to right, without a seam", (odd, fronts))

            # Whatever comes in between.
            chance, wrong = random.Random(5), []
            for family in FAMILIES:
                i = Driven(shell, family[0], SIZE, "bluetooth" in family[0])
                room.append(i)
                yield 30
                for _ in range(120):
                    name = chance.choice(family)
                    i.show(name, busy=chance.random() < .2 and name in ("wifi-none", "bluetooth", "shield"))
                    if chance.random() < .3:
                        i.do(chance.choice(sorted(symbol.ACTS)))
                    if chance.random() < .7:
                        i.picture_at(chance.choice((4, 16, 33, 200, 900)))
                i.show(name)
                took = i.finish()
                if look(i) != real[name] or took is None:
                    wrong.append((family[0], name, took))
                room.remove(i)
            check(not wrong, "120 changes at any moment: in the end it shows the last one", wrong)

            # While something is under way it goes on, and only then.
            i = icons["wifi-none", False]
            i.show("wifi-none", busy=True)
            seen = {look(i) for _ in range(90) if i.picture_at(33)}
            check(i.running and len(seen) > 12, "joining a network: the arcs go round for as long as it takes", len(seen))
            i.show("wifi-medium")
            took = i.finish()
            check(took is not None and look(i) == real["wifi-medium"], "joined: they stop at how strong it is", took)
            i.show("wifi-none", busy=True)
            i.picture_at(16)
            shell.on = False
            check(not i.picture_at(16) and look(i) != b"", "Reduce motion, switched on meanwhile: they stop at once")
            i.show("wifi-high")
            icons["moon", False].switched(True)
            check(not i.running and look(i) == real["wifi-high"] and not icons["moon", False].running, "Reduce motion: an icon changes at once")
            shell.on = True

            # What an icon does as a whole: it leaves its place and is back in the end; how far is a setting, how fast, too.
            lengths = {}
            for name, (on, off) in symbol.SWITCHED.items():
                i = icons[name, False]
                for way, what in ((True, on), (False, off)):
                    i.switched(way)
                    i.picture_at(16)
                    most = max(apart(look(i), real[name])[1] for _ in range(100) if i.picture_at(20) or i.running or True)
                    i.finish()
                    lengths[what] = most
                    if most < 8 or look(i) != real[name]:
                        lengths[what] = f"only {most:.0f} pixels, or not back"
            check(all(isinstance(v, float) for v in lengths.values()), "switched on, switched off: airplane, rocket, moon and disc move, and are back", {k: round(v) if isinstance(v, float) else v for k, v in lengths.items()})
            bell, i = [], icons["bell", False]
            i.show("bell")
            i.finish()
            for strength, speed in ((1.0, 1.0), (.4, 1.0), (0, 1.0), (1.0, 2.0)):
                shell.theme.motion["strength"], shell.speed = strength, speed
                i.do("ring")
                i.picture_at(16)
                most, steps = 0, 0
                while i.picture_at(10):
                    steps += 1
                    if steps % 6 == 0:
                        most = max(most, apart(look(i), real["bell"])[1])
                bell.append((round(most), steps * 10))
            shell.theme.motion["strength"], shell.speed = 1.0, 1.0
            check(bell[0][0] > bell[1][0] > bell[2][0] and bell[2][0] <= 3 and 900 <= bell[0][1] <= 1050 and 450 <= bell[3][1] <= 520,
                  "the bell swings as far as Strength says and as fast as Speed says", bell)

            # The sun has rays as long as the screen is bright, also at rest.
            i, light = icons["sun", False], []
            for value in (0, .25, .5, .75, 1):
                i.follow(value)
                i.finish()
                light.append(sum(look(i)))
                if i.running:
                    light = []
            check(light == sorted(light) and light[0] < light[-1] * .93 and look(i) == real["sun"], "the sun's rays follow the brightness; at full light it is the icon as ever", light)

            # Out of sight nothing goes on, and a widget that is gone is gone.
            i = Driven(shell, "wifi-none", SIZE)
            room.append(i)
            yield 50
            i.show("wifi-none", busy=True)
            i.picture_at(16)
            i.set_visible(False)
            check(not i.running and not i.busy, "hidden while it moves: the clock stops")
            i.show("wifi-high")
            i.set_visible(True)
            yield 50
            check(look(i) == real["wifi-high"] and not i.running, "shown again: as it is by then")
            i.do("ring")
            room.remove(i)
            gone = weakref.ref(i)
            del i
            yield 50
            gc.collect()
            check(gone() is None, "removed while it moves: nothing holds it")

            # With GTK's own clock: how much is drawn after a movement? (Nothing.)
            i = Symbol(shell, "bell", SIZE)
            room.append(i)
            yield 300
            drawn, draw = [], Symbol.do_snapshot

            class Counted(Symbol):
                __gtype_name__ = "MochiCountedSymbol"

                def do_snapshot(self, s):
                    drawn.append(GLib.get_monotonic_time())
                    draw(self, s)
            i = Counted(shell, "bell", SIZE)
            room.append(i)
            yield 400
            i.do("ring")
            yield 1500
            moving = len(drawn)
            yield 1200
            check(moving > 15 and len(drawn) == moving, "a real second of ringing, then not one more picture", (moving, len(drawn) - moving))
            print(json.dumps({"renderer": type(win.get_renderer()).__name__, "done": True}), flush=True)
            app.quit()

        run = script()

        def step():
            try:
                GLib.timeout_add(next(run), step)
            except StopIteration:
                pass
            except Exception as err:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(json.dumps({"error": repr(err)}), flush=True)
                app.quit()
            return False
        GLib.idle_add(step)
    app.connect("activate", start)
    app.run([])


def main():
    out, runtime = tempfile.mkdtemp(prefix="mochi-symbol-"), tempfile.mkdtemp(prefix="mochi-")
    os.chmod(runtime, 0o700)
    env = dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME=out, LANG="C.UTF-8", WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1",
               GSK_RENDERER="gl" if "gl" in sys.argv[1:] else "cairo", GDK_BACKEND="wayland", MOCHI_ICONS=ROOT + "/rootfs/usr/share/mochi/icons")
    for name in ("WAYLAND_DISPLAY", "LC_ALL"):
        env.pop(name, None)
    failures, told = [], []
    labwc = subprocess.Popen(["labwc", "-C", out], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            found = [f for f in os.listdir(runtime) if f.startswith("wayland-") and not f.endswith(".lock")]
            if found:
                break
            time.sleep(.1)
        env["WAYLAND_DISPLAY"] = found[0]
        time.sleep(.4)
        with open(out + "/symbol.log", "w") as log:
            done = subprocess.run([sys.executable, os.path.abspath(__file__), "child"], env=env, stdout=subprocess.PIPE, stderr=log, text=True, timeout=300)
        told = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    finally:
        labwc.terminate()
    with open(out + "/symbol.log", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    complaints = [ln.strip() for ln in text.splitlines() if "Traceback" in ln or "CRITICAL" in ln or "Gtk-WARNING" in ln or "still has children" in ln]
    told.append({"ok": any(t.get("done") for t in told), "what": "the test came to its end", "detail": next((t["error"] for t in told if "error" in t), "")})
    told.append({"ok": not complaints, "what": "and GTK has nothing to complain about", "detail": complaints[:3]})
    for t in told:
        if "what" in t:
            detail = f" ({t['detail']})" if t["detail"] and (not t["ok"] or "-v" in sys.argv) else ""
            print(("  ok    " if t["ok"] else "  FAIL  ") + t["what"] + detail)
            if not t["ok"]:
                failures.append(t["what"])
        elif "renderer" in t:
            print("  drawn by " + t["renderer"])
    if failures and "-v" in sys.argv:
        print(text[-3000:])
    print(f"{len(failures)} failed" if failures else "all fine")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(child() if sys.argv[1:] == ["child"] else main())
