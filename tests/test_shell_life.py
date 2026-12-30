#!/usr/bin/python3
"""What the desktop leaves behind, and what may not move: the real shell on a headless compositor.

  tests/test_shell_life.py      (run inside dbus-run-session)

1. Everything people do again and again (open a panel, type, change a setting) is done a dozen times. Afterwards
   no more widgets may be alive than before: a button whose handler holds the button itself never goes away. And what
   happens most often, a letter in the launcher, may not make the program bigger: some things are kept where Python
   doesn't see them. What is free goes back to the system a while after the last panel closed, not while one is open.
2. While a panel is open, its surface keeps its size, whatever happens in it: Hyprland stretches the old picture of a
   surface that gets another size. A card that slides in needs one new size, not one per picture. And the cards that are
   there glide aside for it: they neither blink nor lose a corner.
3. However long a sentence in Quick Settings is, the panel stays as wide as it is. A knob stays under the hand, also when an
   older answer about the volume arrives. And when a network says no, two lines of the panel don't say two things.
4. A second screen that is plugged in or taken away must not touch the first one, and a screen with another
   resolution gets a wallpaper, a dock and a bar that fit.
"""

import ctypes
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
TIMES, LETTERS = 12, 90


# ================================================================ the shell, driven from inside
def child():
    ctypes.CDLL("libgtk4-layer-shell.so.0")
    sys.path.insert(0, PYDIR)
    import gc

    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gdk, GLib, Gtk

    import mochi_calendar
    import mochi_memory
    import mochi_net
    import mochi_sound
    from mochishell import services
    from mochishell.app import Shell
    from mochishell.common import children, is_inside
    shell = Shell()

    def say(**told):
        print(json.dumps(told), flush=True)

    def alive():
        gc.collect()
        found = {}
        for o in gc.get_objects():
            if isinstance(o, (Gtk.Widget, Gtk.EventController)):
                found[type(o).__name__] = found.get(type(o).__name__, 0) + 1
        return found

    def weight():
        """KiB of memory that is this program's alone, after what is free was given back."""
        gc.collect()
        ctypes.CDLL("libc.so.6").malloc_trim(0)
        with open("/proc/self/smaps_rollup") as fh:
            return next(int(line.split()[1]) for line in fh if line.startswith("Private_Dirty:"))

    def heaviest():
        """What that memory is, as the kernel names it: the five biggest, in KiB."""
        found, name = {}, ""
        with open("/proc/self/smaps") as fh:
            for f in map(str.split, fh):
                if "-" in f[0] and ":" not in f[0]:
                    name = " ".join(f[5:]) or "without a name"
                elif f[0] == "Private_Dirty:":
                    found[name] = found.get(name, 0) + int(f[1])
        return sorted(found.items(), key=lambda pair: -pair[1])[:5]

    # ---- 1. what people do all day
    def windows(n):
        clients = [{"address": f"0x{i}", "id": i, "class": ("org.gnome.Nautilus", "org.gnome.Ptyxis", "zoom")[i % 3], "title": f"Window {n}",
                    "workspace": 1 + i % 2, "rect": (50, 60, 600, 400), "minimised": False, "focus": i, "floating": True, "fullscreen": False}
                   for i in range(1 + n % 4)]
        shell.hub.set("windows", {"available": True, "clients": clients, "active": clients[0], "active_ws": 1,
                                  "workspaces": [{"id": 1, "windows": 1, "monitor": "HEADLESS-1"}],
                                  "monitors": [{"name": "HEADLESS-1", "workspace": 1, "focused": True, "x": 0, "y": 0}]})

    def note(n, summary="Something happened"):
        return {"id": n, "app": "Test", "summary": summary, "body": "Some words", "icon": "", "urgency": "normal", "actions": {"a": "Open"},
                "on_screen": True, "desktop": "", "count": 1}

    def typing(n):
        if not shell.launcher.visible:
            shell.launcher.open()
        shell.launcher.entry.set_text(("fi", "fil", "calc", "s", "se", "set")[n % 6])

    def pages(n):
        if not shell.quick.visible:
            shell.quick.open()
        shell.quick.open_page(("sound-out", "power")[n % 2]) if n % 3 else shell.quick.back()

    def networks(_n):
        """The list of Wi-Fi networks, as the network service would tell it."""
        from mochishell.common import clear
        from mochishell.quick import WifiRow
        shell.quick._ensure()
        clear(shell.quick.wifi_list["list"])
        for ssid in ("Home", "Cafe"):
            row = WifiRow(shell.quick)
            row.put({"ssid": ssid, "strength": 60, "active": False, "known": False, "secure": True, "security": "wpa", "security_text": "WPA2", "iface": "wlan0"})
            shell.quick.wifi_list["list"].append(row)

    def overview(n):
        """Not Hyprland, so it doesn't open by itself: fill it and empty it again."""
        shell.overview._ensure()
        shell.overview.monitor, shell.overview.query = shell.monitor_now(), ""
        shell.overview.fill(shell.hub.get("windows") or {"clients": [], "monitors": [], "workspaces": []})
        if n % 2:
            for box in (shell.overview.flow, shell.overview.spaces):
                box.remove_all() if hasattr(box, "remove_all") else [box.remove(w) for w in list(box)]
            shell.overview.cards, shell.overview.pictures = [], {}

    def toast(n):
        shell.toasts.show(note(70000 + n))
        GLib.timeout_add(120, lambda: shell.toasts.leave(70000 + n) and False)

    def cut_short(n):
        """A card that is gone before its movement ends: on a busy PC the clock starts late."""
        shell.toasts.show(note(60000 + n))
        card = shell.toasts.cards.pop(60000 + n)
        GLib.source_remove(card["source"])
        shell.toasts.stack.remove(card["room"])
        card["room"].let_go()
    notes = {"available": True, "dnd": False, "items": [dict(note(i), on_screen=False, time=None) for i in (1, 2, 3)]}

    def states(n):
        """Every status icon, in the bar and on the switches, sets out again before it has arrived."""
        if not shell.quick.visible:
            shell.quick.open()
        wifi = {"kind": "wifi", "iface": "wlan0", "ssid": "Home", "strength": 25 * (n % 5), "active": "/x", "state": (100, 50, 100, 30)[n % 4], "connected": n % 2 == 0}
        shell.hub.set("net", {"available": True, "hint": "x", "primary": None, "vpns": [], "wifi_enabled": n % 4 != 3, "devices": [wifi]})
        shell.hub.set("bt", {"available": True, "hint": "x", "adapters": [{"powered": n % 3 > 0}], "doing": {"x": "Connecting"} if n % 3 == 1 else {},
                             "devices": [{"name": "Buds", "address": "x", "icon": "", "battery": 80, "paired": True, "connected": n % 3 > 1}]})
        shell.hub.set("power", {"battery": {"present": True, "percent": 9 * n % 100, "minutes": 60, "state": ("discharging", "charging")[n % 2]}, "profiles": {}})
        shell.hub.set("extra", {"boost": n % 2 == 0, "night": n % 2 == 1})
        shell.hub.set("notes", dict(notes, dnd=n % 2 == 1))
    acts = (("a step of a slider in Settings", lambda n: shell.set_prefs(glass={"all": {"opacity": -(n % 20)}}), 60),
            ("another look", lambda n: shell.set_prefs(look_light=("pure", "silver")[n % 2]), 120),
            ("the launcher", lambda n: shell.launcher.toggle(), 260), ("a letter typed into it", typing, 60),
            ("Quick Settings", lambda n: shell.quick.toggle(), 260), ("a page of it", pages, 90), ("the list of networks", networks, 60),
            ("the list of notifications", lambda n: shell.notes.toggle(), 260), ("the calendar", lambda n: shell.toggle_calendar(), 260),
            ("a menu of the bar", lambda n: shell.menus.toggle_for(("mochi", "go")[n % 2], shell.per_monitor[0]["bar"]), 260),
            ("the assistant", lambda n: shell.assistant.toggle(), 260), ("the session sheet", lambda n: shell.session.toggle(), 260),
            ("new icons on the desktop", lambda n: shell.per_monitor[0]["desktop"].fill_icons(), 60), ("other windows", windows, 60),
            ("the overview", overview, 90), ("a notification card", toast, 260), ("a card that is gone before it is there", cut_short, 60), ("other modules in the bar", lambda n: shell.set_prefs(
                bar_right=(["clock", "user"], ["search", "clock", "user"])[n % 2]), 90), ("status icons that move", states, 60))

    # ---- 2. surfaces
    sizes = {}

    def look():
        """What size every surface has now, with every picture of the clock below."""
        for name, win in ((p.name, p.win) for p in shell.popups if p.visible):
            seen = sizes.setdefault(name, [])
            now = [win.get_width(), win.get_height()]
            if now[0] and (not seen or seen[-1] != now):
                seen.append(now)
        win = shell.toasts.win
        if win is not None and win.get_visible() and win.get_width():
            seen, now = sizes.setdefault("cards", []), [win.get_width(), win.get_height()]
            if not seen or seen[-1] != now:
                seen.append(now)
        return True

    def chat():
        a = shell.assistant
        label = a.say("How long is this?", "me") and a.say("Thinking…", "ai")
        words = []

        def more():
            words.append("another few words")
            label.set_label(" ".join(words))
            a._down()
            return len(words) < 40
        GLib.timeout_add(12, more)
    many = dict(notes, items=[dict(note(i, f"Number {i}"), on_screen=False, time=None, app=f"App {i}") for i in range(1, 10)])
    panels = (("quick", 1500, lambda: shell.quick.open(), lambda: shell.quick.open_page("power"), lambda: shell.quick.back(),
               lambda: shell.quick.open_page("sound-out"), lambda: shell.quick.back()),
              ("assistant", 900, lambda: shell.assistant.open(), chat, lambda: shell.assistant.new_chat()),
              ("session", 500, lambda: shell.session.open(), lambda: shell.session.choose("poweroff"), lambda: shell.session.unconfirm()),
              ("calendar", 500, lambda: shell.toggle_calendar(), lambda: shell.calendar.move(1), lambda: shell.calendar.move(-3)),
              ("notifications", 600, lambda: (shell.hub.set("notes", notes), shell.notes.open()), lambda: shell.hub.set("notes", dict(notes, items=notes["items"][:1])),
               lambda: shell.hub.set("notes", dict(notes, items=notes["items"][:2]))),
              ("cards", 800, lambda: shell.toasts.show(note(80001, "A very long title that says a lot more than anybody wants to read on a small card")),
               lambda: shell.toasts.show(note(80002)), lambda: shell.toasts.leave(80001)))

    # ---- 3. screens
    def randr(*args):
        subprocess.run(["wlr-randr", *args], check=False)
    at_once = []          # how many screens have a bar, a moment after GTK noticed that there is one more or less

    def noticed(*_):
        GLib.idle_add(lambda: at_once.append(len(shell.per_monitor)) and False, priority=GLib.PRIORITY_HIGH)

    def screens(what):
        first = next((m for m in shell.per_monitor if m["bar"].monitor.get_connector() == "HEADLESS-1"), None)
        say(screens=what, there=[m["bar"].monitor.get_connector() for m in shell.per_monitor], surfaces=[id(first[k].win) for k in ("bar", "dock", "desktop")],
            at_once=at_once[:], wallpaper=first["desktop"].shown[2] if first["desktop"].shown else None, dock_icon=first["dock"].size, menus=[k for k in ("window", "go") if k in first["bar"].parts],
            windows=len(Gtk.Window.list_toplevels()))

    def deeper(name):
        shell.menus.deeper(next(i for i in shell.menus.items("app") if getattr(i, "label", "") == name))
    # On a low screen the notifications under Quick Settings have to scroll; on a narrow one the bar's menus are behind
    # items of the app menu.
    low = ("quick, over a long list of notifications", 700, lambda: (shell.hub.set("notes", many), shell.quick.open()), lambda: shell.quick.open_page("power"),
           lambda: shell.quick.back(), lambda: shell.hub.set("notes", notes))
    menu = ("menu", 400, lambda: shell.menus.toggle_for("app", shell.per_monitor[0]["bar"]), lambda: deeper("Window"), lambda: shell.menus.back(),
            lambda: deeper("Help"), lambda: shell.menus.back())

    def watched(name, wait, *steps):
        sizes.clear()
        for step in steps:
            step()
            yield wait
        say(surface=name, sizes=sizes.get(name.split(",")[0], []))
        shell.close_popups()
        yield 500

    # ---- one after the other
    def script():
        real = dict(shell.hub.state)
        for name, act, gap in acts:
            for n in range(4):                              # what is built only once
                act(n)
                yield gap
            shell.close_popups()
            yield 500
            before = alive()
            for n in range(TIMES):
                act(n)
                yield gap
            shell.close_popups()
            yield 700
            after = alive()
            say(did=name, left={k: v - before.get(k, 0) for k, v in after.items() if v - before.get(k, 0) >= TIMES / 3})
        for key in ("net", "bt", "power", "extra", "notes"):     # this PC as it is, not as the last act pretended
            shell.hub.set(key, real[key])
        weighed = []
        for n in range(LETTERS * 2):                        # the first half fills what GTK keeps for the next time
            if n == LETTERS:
                weighed.append(weight())
            typing(n)
            yield 45
        weighed.append(weight())
        passing = None
        if weighed[1] - weighed[0] > 9 * LETTERS:           # does it stay, or was something else being worked on just then?
            passing = heaviest()
            yield 3000
            weighed.append(weight())
        say(letter=round((weighed[-1] - weighed[0]) / LETTERS, 1), passing=passing)
        shell.close_popups()
        yield 500
        for n in range(2 + 8):
            if n == 2:
                before = weight()
            shell.set_prefs(wallpaper=("eclipse", "silver-forms", "drift-mono", "first-light")[n % 4])
            yield 1100
        say(wallpapers=round((weight() - before) / 1024, 1))
        given, give = [], mochi_memory.give_back
        mochi_memory.give_back = lambda: (given.append(1), give())
        yield 4500
        given.clear()
        for wait, act in ((300, shell.launcher.open), (900, shell.launcher.close), (5500, shell.launcher.open)):
            act()
            yield wait
        counts = [len(given)]                               # the launcher is still open
        shell.launcher.close()
        for wait in (2500, 2500, 5000):
            yield wait
            counts.append(len(given))
        say(given_back=counts)
        shell.toasts.show(note(80001))
        yield 900
        first, looks = shell.toasts.cards[80001]["box"], []
        shell.toasts.show(note(80002))
        for _ in range(16):
            for card in (first, shell.toasts.cards[80002]["box"]):
                ok, at = card.compute_bounds(shell.toasts.win)
                looks.append([round(card.get_opacity(), 2), round(at.get_x()), round(at.get_y()), card.get_height()] if ok else None)
            yield 30
        say(beside=looks[::2], arriving=looks[1::2])
        shell.toasts.put_away()
        yield 700
        # Twelve cards are more than the screen has room for. Each of them came twice, with a title that is a little too long
        # for one line beside the number and the time.
        told = [dict(note(n, "Connected to HomeNet"), app=f"App {n % 12}", on_screen=False, time=datetime.datetime.now()) for n in range(1, 25)]
        read, shell.sources.notes.fn = shell.sources.notes.fn, lambda then=None: None      # there is no mako here
        shell.hub.set("notes", dict(notes, items=told))
        shell.notes.open()
        yield 900

        def labels(widget):
            return [widget] * isinstance(widget, Gtk.Label) + [w for child in children(widget) for w in labels(child)]
        say(cut=[w.get_text() for w in labels(shell.notes.panel.list) if w.get_mapped() and w.get_layout().is_ellipsized()], shown=[w.get_text() for w in labels(shell.notes.panel.list)],
            lines=max(w.get_layout().get_line_count() for w in labels(shell.notes.panel.list)))
        shell.close_popups()
        shell.hub.set("notes", real["notes"])
        shell.sources.notes.fn = read
        yield 500
        words, wide = "Something isn't supported by this screen or graphics driver, and whoever wrote this sentence had time.", {}
        shell.quick.open()
        yield 600
        shell.quick.show_error(words)
        yield 300
        wide["an error"] = shell.quick.rect()[2]
        for page, kept in (("wifi", "wifi_list"), ("bt", "bt_list"), ("vpn", "vpn_list"), ("power", "power_list"), ("sound-out", "out_list")):
            shell.quick.open_page(page)
            yield 500
            getattr(shell.quick, kept)["status"].set_label(words)
            yield 300
            wide["the page " + page] = shell.quick.rect()[2]
        say(wide=wide)
        # Dark and light change places. Whatever is written goes along with what it stands on, all the way.
        def light(widget):
            c = widget.get_color()
            return round(.21 * c.red + .72 * c.green + .07 * c.blue, 2)
        quick, bar = shell.quick, shell.per_monitor[0]["bar"]
        quick.open_page("main")
        for now, then in (("dark", "light"), ("light", "dark")):
            shell.set_prefs(mode=now)
            yield 1300
            looks = {"a switch that is off": ([], quick.panel, quick.t_night.button, quick.t_night.title, quick.t_night.icon),
                     "the switch for it": ([], quick.t_dark.button, quick.t_dark.title, quick.t_dark.icon), "the top bar": ([], bar.root, bar.app_name)}
            began = GLib.get_monotonic_time()
            watch = quick.win.add_tick_callback(lambda *_: [seen.append([(GLib.get_monotonic_time() - began) // 1000] + [light(w) for w in there])
                                                            for seen, *there in looks.values()] and True)
            shell.set_prefs(mode=then)
            yield 1300
            quick.win.remove_tick_callback(watch)
            say(to=then, colours={name: seen for name, (seen, *_) in looks.items()})
        shell.set_prefs(mode="dark")
        shell.close_popups()
        yield 500
        # A flick of the volume knob. PipeWire says that something changes, and asking how things are takes a while: that
        # answer is older than the last thing the hand did.
        scale, truth, seen = shell.quick.vol_row["scale"], {"volume": 20}, []

        def sound():
            now = truth["volume"]
            time.sleep(.2)
            return {"available": True, "hint": "", "inputs": [], "outputs": [{"id": 1, "label": "Speakers", "volume": now, "muted": False, "default": True, "virtual": False}]}
        kept, services._sound_state = (services._sound_state, mochi_sound.set_volume), sound
        mochi_sound.set_volume = lambda _id, value: (time.sleep(.02), truth.update(volume=value))
        shell.sources.sound.now()
        shell.quick.open()
        yield 900
        listener = scale.connect("value-changed", lambda s: seen.append(round(s.get_value())))
        for value in range(30, 81, 10):
            if value == 80:
                shell.sources.sound.now()
            scale.set_value(value)
            yield 16
        yield 900
        ends = round(scale.get_value()), truth["volume"]
        truth["volume"] = 35                                # and then somebody else changes it: a key, another program
        shell.sources.sound()
        yield 900
        say(knob=seen[:len(seen) - 1], ends=ends, follows=round(scale.get_value()))
        scale.disconnect(listener)
        # The same with a real mouse, slowly: from the middle of the knob, over three fifths of the way.
        truth["volume"] = 20
        shell.sources.sound()
        yield 900
        import mouse
        hand, at, corner = mouse.on_screen(os.environ, 1600, 900), scale.compute_bounds(shell.quick.win)[1], shell.quick.origin_px()
        left, high = corner[0] + at.get_x() + 11, corner[1] + at.get_y() + at.get_height() / 2
        way, behind = at.get_width() - 22, []                 # the knob is 22 px wide, and stays on its line
        hand.move(left + .2 * way, high)
        yield 200
        hand.press(True)
        yield 60
        for n in range(1, 41):
            hand.move(left + (.2 + .6 * n / 40) * way, high)
            yield 40
            behind.append(round(20 + 60 * n / 40 - scale.get_value(), 1))
        yield 300
        hand.press(False)
        yield 700
        say(behind=behind, ends=(round(scale.get_value()), truth["volume"]))
        hand.move(800, 600)
        services._sound_state, mochi_sound.set_volume = kept
        shell.sources.sound.now()
        shell.close_popups()
        yield 500
        # A saved network refuses. The line above the list comes from one answer, the reason in the list from another.
        air = {"state": 30}

        def net():
            wifi = {"kind": "wifi", "iface": "wlan0", "label": "Wi-Fi", "ssid": None, "strength": None, "connection": "Home", "active": None,
                    "state": air["state"], "state_text": mochi_net.STATES[air["state"]], "connected": False}
            st = {"available": True, "wifi_enabled": True, "wifi_hardware": True, "vpns": [], "primary": None, "devices": [wifi]}
            time.sleep(.15)
            return dict(st, hint=mochi_net.hint(st))

        def join(_ssid, _password=None):
            air["state"] = 50
            GLib.idle_add(lambda: shell.sources.net() and False)
            time.sleep(1)
            air["state"] = 30
            raise mochi_net.NetError("No.")
        kept = services._net_state, mochi_net.networks, mochi_net.scan, mochi_net.join
        services._net_state, mochi_net.scan, mochi_net.join = net, lambda: 0, join
        mochi_net.networks = lambda: [{"ssid": "Home", "strength": 80, "secure": True, "security": "psk", "security_text": "WPA2", "known": True, "active": False}]
        shell.sources.net.now()
        shell.quick.open_page("wifi")
        yield 900
        row, said = shell.quick.wifi_list["list"].get_first_child(), []
        row.clicked()
        for _ in range(220):
            now = [shell.quick.wifi_list["status"].get_label(), row.status.get_label() if row.status.get_visible() else ""]
            if not said or said[-1] != now:
                said.append(now)
            yield 8
        say(refused=said, field=row.password.get_visible())
        # Two questions about the networks nearby, and the first one is answered last.
        shell.quick.let_go_of_networks()
        answers = [(.5, "Before"), (.05, "Now")]

        def nearby():
            wait, name = answers.pop(0)
            time.sleep(wait)
            return [{"ssid": name, "strength": 80, "secure": False, "security": "open", "security_text": "Open", "known": False, "active": False}]
        mochi_net.networks = nearby
        shell.quick.render_wifi()
        yield 100
        shell.quick.render_wifi()
        yield 900
        say(nearby=[w.n["ssid"] for w in children(shell.quick.wifi_list["list"])])
        # … and an answer that comes when Wi-Fi has been switched off meanwhile doesn't count at all.
        answers.append((.5, "Before"))
        shell.quick.render_wifi()
        yield 100
        shell.hub.set("net", dict(shell.hub.get("net"), wifi_enabled=False))
        yield 900
        say(nearby_and_off=len(list(children(shell.quick.wifi_list["list"]))))
        # The list doesn't move under a hand. Somebody presses the button on the second network. Before it is up again the first one is out of
        # reach, the third is the strongest now, and there is a new one.
        def around(*found):
            return [{"ssid": name, "strength": strength, "secure": secure, "security": "psk" if secure else "open", "security_text": "WPA2" if secure else "Open",
                     "known": False, "active": False} for name, strength, secure in found]

        def rows():
            return list(children(shell.quick.wifi_list["list"]))

        def order():
            return [w.key for w in rows()]
        before, after = around(("Attic", 90, True), ("Home", 70, True), ("Cafe", 60, False)), around(("Cafe", 95, False), ("Station", 80, False), ("Home", 40, True))
        tried, mochi_net.join = [], lambda ssid, _password=None: tried.append(ssid)
        mochi_net.networks = lambda: before
        shell.sources.net.now()
        shell.close_popups()
        yield 500
        shell.quick.open_page("wifi")
        yield 900
        sorted_, home = order(), rows()[1]
        at, corner = home.line.compute_bounds(shell.quick.win)[1], shell.quick.origin_px()
        hand.move(corner[0] + at.get_x() + 60, corner[1] + at.get_y() + at.get_height() / 2)
        yield 200
        hand.press(True)
        yield 60
        mochi_net.networks = lambda: after
        shell.quick.render_wifi()
        yield 300
        pressed = order()
        hand.press(False)
        yield 300
        shell.quick.render_wifi()
        yield 300
        open_, inside = [w.key for w in rows() if w.password.get_visible()], is_inside(shell.quick.win.get_focus(), home)
        say(sorted=sorted_, pressed=pressed, clicked=open_, same=rows()[1] is home and inside, tried=tried,
            says=[(w.line.face[2], w.line.get_sensitive()) for w in rows()])
        # The keyboard: it stays on its network, too. And the next visit begins at the top, with the strongest first.
        hand.move(800, 600)
        home.let_go()
        yield 100
        focus = [is_inside(shell.quick.win.get_focus(), home.line)]
        mochi_net.networks = lambda: after[:1] + before[:2]
        shell.quick.render_wifi()
        yield 300
        focus.append(is_inside(shell.quick.win.get_focus(), home.line))
        kept_, says = order(), home.line.face[2]
        shell.quick.back()
        yield 500
        shell.quick.open_page("wifi")
        yield 900
        say(focus=focus, order=kept_, home=says, next_time=order(), top=shell.quick.win.get_focus() is shell.quick.wifi_list["back"])
        # Nobody points at it: the strongest first, always.
        mochi_net.networks = lambda: before
        shell.quick.render_wifi()
        yield 300
        say(nobody=order())
        services._net_state, mochi_net.networks, mochi_net.scan, mochi_net.join = kept
        shell.sources.net.now()
        shell.close_popups()
        yield 500
        # Headphones: their line says something else while the button is down on it.
        kept, asked = shell.sources.reach, []
        shell.sources.reach = lambda dev, _told: asked.append(dev["address"])

        def devices(connected, battery):
            return dict(shell.hub.get("bt") or {}, available=True, hint="x", adapters=[{"powered": True}], doing={}, devices=[
                {"name": name, "address": name, "icon": "audio-headset", "battery": battery, "paired": True, "connected": connected and name == "Buds"} for name in ("Keys", "Buds")])
        shell.hub.set("bt", devices(False, None))
        shell.quick.open_page("bt")
        yield 900
        shell.hub.set("bt", devices(False, None))
        lines = list(children(shell.quick.bt_list["list"]))
        at = lines[1].compute_bounds(shell.quick.win)[1]
        hand.move(corner[0] + at.get_x() + 60, corner[1] + at.get_y() + at.get_height() / 2)
        yield 200
        hand.press(True)
        yield 60
        shell.hub.set("bt", devices(True, 80))
        yield 300
        hand.press(False)
        yield 300
        say(line=lines[1].face[2], asked=asked, lines=len(list(children(shell.quick.bt_list["list"]))))
        hand.move(800, 600)
        shell.sources.reach = kept
        shell.sources.bt.now()
        shell.close_popups()
        yield 500
        # The same in the calendar: the next month is asked for while the plans of this one are still being looked up.
        kept, waits = mochi_calendar.between, [.5, .05]
        mochi_calendar.between = lambda first, _last: (time.sleep(waits.pop(0)), {first: []})[1]
        shell.toggle_calendar()
        yield 100
        shell.calendar.move(1)
        yield 900
        say(plans=[str(day) for day in shell.calendar.events], month=str(shell.calendar.days()[0][0]))
        mochi_calendar.between = kept
        shell.close_popups()
        yield 500
        GLib.timeout_add(8, look)
        for panel in panels:
            yield from watched(*panel)
        shell.set_prefs(bar_right=["search", "clock", "user"])
        yield 1200
        Gdk.Display.get_default().get_monitors().connect("items-changed", noticed)
        for what, args in (("at the start", ()), ("a second screen", ("--output", "HEADLESS-2", "--on")), ("without it", ("--output", "HEADLESS-2", "--off")),
                           ("1366 x 768", ("--output", "HEADLESS-1", "--custom-mode", "1366x768")), ("1024 x 700", ("--output", "HEADLESS-1", "--custom-mode", "1024x700")),
                           ("1600 x 900 again", ("--output", "HEADLESS-1", "--custom-mode", "1600x900"))):
            if args:
                randr(*args)
            yield 2600
            screens(what)
            if what in ("1366 x 768", "1024 x 700"):
                yield from watched(*(low if what.startswith("1366") else menu))
        before = alive()
        for _ in range(4):
            randr("--output", "HEADLESS-2", "--on")
            yield 1300
            randr("--output", "HEADLESS-2", "--off")
            yield 900
        after = alive()
        say(did="a second screen, plugged in and taken away", times=4, left={k: v - before.get(k, 0) for k, v in after.items() if v - before.get(k, 0) >= 3})
        before, fading = alive(), 0
        for n in range(4):
            randr("--output", "HEADLESS-2", "--on")
            yield 1300
            shell.set_prefs(wallpaper=("eclipse", "drift-mono")[n % 2])
            for _ in range(60):
                if any(m["desktop"].picture.ticking for m in shell.per_monitor[1:]):
                    fading += 1
                    break
                yield 25
            randr("--output", "HEADLESS-2", "--off")
            yield 900
        after = alive()
        say(did="a second screen that goes while its wallpaper changes", times=fading, left={k: v - before.get(k, 0) for k, v in after.items() if v - before.get(k, 0) >= 3})
        say(done=True)
        os._exit(0)
    steps = script()

    def go():
        try:
            GLib.timeout_add(next(steps), go)
        except Exception as err:  # noqa: BLE001 - told to the test, which fails then
            say(error=repr(err))
            os._exit(1)
        return False
    GLib.timeout_add(5000, go)
    shell.run(["mochi-shell"])


# ================================================================ the test around it
def main():
    out = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="mochi-life-")
    os.makedirs(out, exist_ok=True)
    runtime, home, data = (tempfile.mkdtemp(prefix="mochi-") for _ in range(3))
    os.chmod(runtime, 0o700)
    for folder in ("Desktop", "Documents", ".config/mochi"):
        os.makedirs(os.path.join(home, folder))
    for i in range(4):
        with open(f"{home}/Desktop/File {i}.txt", "w") as fh:
            fh.write("x")
    with open(home + "/.config/user-dirs.dirs", "w") as fh:
        fh.write('XDG_DESKTOP_DIR="$HOME/Desktop"\n')
    os.makedirs(data + "/applications")
    for aid, name in (("org.mozilla.firefox", "Firefox"), ("org.gnome.Nautilus", "Files"), ("org.gnome.Ptyxis", "Terminal"), ("org.gnome.Calculator", "Calculator"),
                      ("org.mochi.AI", "Mochi AI"), ("org.mochi.Settings", "Settings")):
        with open(f"{data}/applications/{aid}.desktop", "w") as fh:
            fh.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec=/bin/true\nCategories=Utility;\n")
    env = dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME=home, XDG_CONFIG_HOME=home + "/.config", XDG_CACHE_HOME=home + "/.cache",
               XDG_DATA_HOME=home + "/.local/share", XDG_DATA_DIRS=data + ":/usr/share", XDG_CURRENT_DESKTOP="Hyprland", MOCHI_PYDIR=PYDIR,
               MOCHI_ICONS=ROOT + "/rootfs/usr/share/mochi/icons", MOCHI_WALLPAPERS=ROOT + "/rootfs/usr/share/mochi/wallpapers",
               PATH=ROOT + "/rootfs/usr/bin:" + os.environ["PATH"], LANG="C.UTF-8", WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1",
               WLR_HEADLESS_OUTPUTS="2", GSK_RENDERER="cairo", GDK_BACKEND="wayland", MOCHI_OLLAMA_URL="http://127.0.0.1:9")
    for name in ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "DBUS_SYSTEM_BUS_ADDRESS", "LC_ALL"):
        env.pop(name, None)
    failures = []

    def check(ok, what, detail=""):
        print(("  ok    " if ok else "  FAIL  ") + what + (f" ({detail})" if detail else ""), flush=True)
        if not ok:
            failures.append(what)
    helpers = [subprocess.Popen(["labwc", "-C", out], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    try:
        for _ in range(100):
            found = [f for f in os.listdir(runtime) if f.startswith("wayland-") and not f.endswith(".lock")]
            if found:
                break
            time.sleep(.2)
        env["WAYLAND_DISPLAY"] = found[0]
        time.sleep(.5)
        subprocess.run(["wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "1600x900"], env=env, check=True)
        subprocess.run(["wlr-randr", "--output", "HEADLESS-2", "--off"], env=env, check=True)
        helpers.append(subprocess.Popen(["mako", "-c", ROOT + "/rootfs/etc/skel/.config/mako/config"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        with open(os.path.join(out, "life.log"), "w") as log:
            done = subprocess.run([sys.executable, os.path.abspath(__file__), "child"], env=env, stdout=subprocess.PIPE, stderr=log, text=True, timeout=400)
        told = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    finally:
        for p in helpers:
            p.terminate()
    check(any(t.get("done") for t in told), "the desktop did everything it was asked to", next((t["error"] for t in told if "error" in t), ""))
    for t in told:
        if "did" in t:
            check(not t["left"], f"{t['did']}, {t.get('times', TIMES)} times: nothing stays behind", t["left"] or "")
        elif "letter" in t:
            check(t["letter"] < 9, "a letter typed into the launcher hardly makes the program bigger",
                  f"{t['letter']} KiB each" + (f"; for a moment there was more: {t['passing']}" if t["passing"] else ""))
        elif "wallpapers" in t:
            check(t["wallpapers"] < 8, "eight other wallpapers: the pictures that are gone don't take room any more", f"{t['wallpapers']} MiB")
        elif "given_back" in t:
            check(t["given_back"] == [0, 0, 1, 1], "free memory goes back to the system once, 4 seconds after the last panel closed, and not while one is open", t["given_back"])
        elif "beside" in t:
            there, coming = t["beside"], [c for c in t["arriving"] if c and c[3]]         # (before its first picture it has no size)
            check(all(there) and {(a, x) for a, x, _y, _h in there} == {(1.0, there[0][1])}, "a card that is there keeps still when another one comes: it doesn't blink", there)
            check(all(a <= b for a, b in zip([y for _a, _x, y, _h in there], [y for _a, _x, y, _h in there][1:])) and there[-1][2] - there[0][2] > 50,
                  "it only glides down", [y for _a, _x, y, _h in there])
            check(len(coming) > 10 and {h for *_, h in coming} == {there[0][3]} and coming[0][0] < 1 == coming[-1][0] and coming[-1][1:3] == there[0][1:3],
                  "the one that comes is whole all the way", coming)
        elif "cut" in t:
            check(not t["cut"] and t["shown"].count("now") == 12 and t["shown"].count("2") == 12 and t["lines"] == 2,
                  "a list of messages that scrolls: title, number and time are there in full", (t["cut"], t["lines"], len(t["shown"])))
        elif "colours" in t:
            for name, steps in t["colours"].items():
                (_, first, *_), (_, last, *_) = steps[0], steps[-1]
                late = [at for at, *there in steps if max(there) - min(there) > .04 or max(there) > max(first, last) + .04 or min(there) < min(first, last) - .04]
                check(not late, f"it gets {t['to']}, {name}: what is written on it goes along", f"not between {late[0]} and {late[-1]} ms: {steps[::3]}" if late else f"{first} to {last}")
        elif "wide" in t:
            check(set(t["wide"].values()) == {336}, "Quick Settings: a long sentence gets more lines, the panel doesn't get wider", t["wide"])
        elif "knob" in t:
            check((t["knob"], t["ends"]) == ([30, 40, 50, 60, 70, 80], [80, 80]), "a flick of the volume knob: an older answer doesn't pull it back", t)
            check(t["follows"] == 35, "and it still follows when somebody else changes the volume", t["follows"])
        elif "behind" in t:
            check(t["ends"] == [80, 80] and max(map(abs, t["behind"])) < 4, "dragged slowly from 20 to 80: the knob stays under the pointer", t)
        elif "refused" in t:
            check(t["refused"][-1] == ["Not connected. Pick a Wi-Fi network.", "No."] and ["Connecting to Home…", "No."] not in t["refused"] and t["field"],
                  "a network says no: the list and the line above it say so together, and there is a field for another password", t["refused"])
        elif "nearby" in t:
            check("Now" in t["nearby"] and "Before" not in t["nearby"], "the list of networks shows the newest answer, not the one that came last", t["nearby"])
        elif "nearby_and_off" in t:
            check(t["nearby_and_off"] == 0, "and none when Wi-Fi was switched off meanwhile", t["nearby_and_off"])
        elif "pressed" in t:
            check(t["sorted"] == ["Attic", "Home", "Cafe"], "networks nearby: the strongest first", t["sorted"])
            check(t["pressed"] == ["Attic", "Home", "Cafe", "Station"], "but none moves while the mouse is there: new ones come below", t["pressed"])
            check(t["clicked"] == ["Home"] and t["same"] and not t["tried"], "a click that began before the change goes to the network it was meant for", t)
            check(t["says"] == [["Out of reach", False], ["WPA2", True], ["Open", True], ["Open", True]], "one that is out of reach says so, and can't be clicked", t["says"])
        elif "next_time" in t:
            check(t["focus"] == [True, True] and t["order"] == ["Attic", "Home", "Cafe", "Station"], "the keyboard stays on its network", t)
            check(t["next_time"] == ["Cafe", "Attic", "Home"] and t["top"], "the next visit begins at the top, the strongest first", t)
        elif "nobody" in t:
            check(t["nobody"] == ["Attic", "Home", "Cafe"], "nobody points at it: always the strongest first", t["nobody"])
        elif "asked" in t:
            check(t["asked"] == ["Buds"] and t["line"] == "Connected, battery 80%" and t["lines"] == 2, "headphones: a click counts although their line says something else meanwhile", t)
        elif "plans" in t:
            check(t["plans"] == [t["month"]], "and the calendar shows the plans of the month that is open", t)
        elif "surface" in t:
            s = t["sizes"]
            if t["surface"] == "cards":
                check(len(s) == 3 and {w for w, _h in s} == {432}, "cards: one size for each that comes or goes, and never wider than a card", s)
            else:
                check(len(s) == 1, f"{t['surface']}: its surface keeps its size while things change in it", s)
    at = {t["screens"]: t for t in told if "screens" in t}
    if len(at) == 6:
        start, second, without, laptop, small, big = at.values()
        check(second["there"] == ["HEADLESS-1", "HEADLESS-2"] and without["there"] == ["HEADLESS-1"], "a second screen gets its own bar, dock and desktop, and takes them away again")
        check(second["surfaces"] == without["surfaces"] == start["surfaces"], "the first screen keeps its own all the time")
        check(without["at_once"][-1:] == [1], "what was on the second one goes at once, not to the first screen for a moment", without["at_once"])
        check(without["windows"] == start["windows"], "nothing of the second one is left", f"{start['windows']} surfaces, {without['windows']}")
        check((laptop["wallpaper"], small["wallpaper"], big["wallpaper"]) == ([1366, 768], [1024, 700], [1600, 900]), "another resolution gets a wallpaper of that size")
        check((start["dock_icon"], laptop["dock_icon"], big["dock_icon"]) == (52, 44, 52), "and dock icons that fit", [start["dock_icon"], laptop["dock_icon"], big["dock_icon"]])
        check((start["menus"], small["menus"], big["menus"]) == (["window", "go"], [], ["window", "go"]), "and a bar that fits", [t["menus"] for t in at.values()])
    else:
        check(False, "screens come and go", list(at))
    with open(os.path.join(out, "life.log"), encoding="utf-8", errors="replace") as fh:
        complaints = [ln.strip() for ln in fh if "Traceback" in ln or "CRITICAL" in ln or "Gtk-WARNING" in ln or "style:" in ln]
    check(not complaints, "and nobody complains", complaints[:3] or "")
    print(f"{len(failures)} failed" if failures else "all fine")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(child() if sys.argv[1:] == ["child"] else main())
