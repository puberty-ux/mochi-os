"""Pages about the PC: network to About. They show what the service that owns
each thing says, and change it through that service. Where a good system panel
exists already (users, default apps, online accounts), the page opens it.
"""

import json
import os
import subprocess

from gi.repository import Adw, GdkPixbuf, Gio, GLib, Gtk

import mochi_ai
import mochi_apps
import mochi_bt
import mochi_drivers
import mochi_hypr
import mochi_idle
import mochi_keyboard
import mochi_net
import mochi_notify
import mochi_person
import mochi_power
import mochi_sound
import mochi_sysinfo as si
import mochi_ui as ui
from mochi_tiles import tile
from mochishell import services

from . import drawing, drivers

SCALES = [1.0, 1.25, 1.5, 1.75, 2.0]
KEEP_SECONDS = 15


def monitors_lua():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "mochi", "monitors.lua")


def start(argv, name=None):
    if argv[0] != "mochi-shell-ctl":                         # that one opens a panel, no window
        mochi_hypr.in_front()
    try:
        mochi_apps.start_scoped(argv, name)
    except OSError:
        pass


def link(title, sub, argv, label="Open"):
    return ui.row(title, ui.chip(label, lambda: start(argv)), sub=sub)


def fact(title, value):
    """One thing to read; the value can be selected and copied."""
    text = ui.label(str(value), "dim", wrap=True, xalign=1.0, selectable=True, chars=60)
    text.set_can_focus(False)
    return ui.row(title, text)


# ---------------------------------------------------------------- Network
def page_network(app, page):
    st = mochi_net.status()
    wifi = [d for d in st["devices"] if d["kind"] == "wifi"]
    rows = []
    if wifi:
        rows.append(ui.row("Wi-Fi", ui.switch(st["wifi_enabled"], lambda on: ui.background(
            mochi_net.set_wifi, on, done=lambda _r, e: (e and app.toast(e), GLib.timeout_add(900, lambda: app.refresh() and False))),
            sensitive=st.get("wifi_hardware", True)), sub=mochi_net.hint(st)))
    else:
        rows.append(ui.row("Status", sub=mochi_net.hint(st)))
    for d in st["devices"]:
        rows.append(ui.row(d["label"], ui.label(d.get("ip4") or "", "dim", "mono", selectable=True), sub=d["state_text"]))
    rows.append(link("All connections", "Wi-Fi networks, passwords, cable, phone tethering", ["mochi-connections"]))
    page.append(ui.group(*rows))

    vpns = st.get("vpns") or []
    rows = [ui.row(v["name"], ui.switch(v["on"], lambda on, v=v: ui.background(
        mochi_net.set_vpn, v["path"], on, done=lambda _r, e: (e and app.toast(e), app.refresh()))), sub=v.get("kind") or "VPN") for v in vpns]

    def add():
        dialog = Gtk.FileDialog(title="Choose the file of your VPN")
        only = Gtk.FileFilter(name="VPN files (.conf, .ovpn)")
        for kind in ("*.conf", "*.ovpn"):
            only.add_pattern(kind)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(only)
        dialog.set_filters(store)

        def picked(d, result):
            try:
                f = d.open_finish(result)
            except GLib.Error:
                return
            if f and f.get_path():
                add_vpn(app, f.get_path())
        dialog.open(app.win, None, picked)
    rows.append(ui.row("Add a VPN", ui.chip("Choose a file…", add, "plus"),
                       sub="Your VPN provider gives you this file. It ends in .conf (WireGuard) or .ovpn (OpenVPN)"))
    if st.get("available"):
        page.append(ui.group(*rows, title="VPN"))
    where = Gtk.Entry(placeholder_text="\\\\PC\\Folder", valign=Gtk.Align.CENTER, width_chars=22)

    def open_folder():
        try:
            start(["nautilus", "--new-window", mochi_net.shared_folder(where.get_text())])
        except mochi_net.NetError as err:
            app.toast(err)
    where.connect("activate", lambda *_: open_folder())
    page.append(ui.group(ui.row("Open a shared folder", where, ui.chip("Open", open_folder), sub="Of a Windows PC or a network disk. Files asks for a password if it needs one."),
                         title="Other PCs"))


def add_vpn(app, path):
    from .care import ask_login

    def added(vpn, error):
        app.refresh()
        if error:
            app.toast(error)
        elif vpn["login"]:
            ask_login(app, vpn["name"], lambda user, password: ui.background(mochi_net.vpn_login, vpn["path"], user, password, done=lambda _r, e: ready(e)))
        else:
            ready(None)

    def ready(error):
        app.toast(error or "The VPN is ready. Switch it on here or in Quick Settings.")
    ui.background(mochi_net.add_vpn, path, done=added)


# ---------------------------------------------------------------- Bluetooth
def page_bluetooth(app, page):
    st = mochi_bt.state()
    if not (st["available"] and st["adapters"]):
        page.append(ui.group(ui.row("Bluetooth", sub=mochi_bt.hint(st))))
    else:
        page.append(ui.group(ui.row("Bluetooth", ui.switch(st["adapters"][0]["powered"], lambda on: ui.background(
            mochi_bt.set_powered, on, done=lambda _r, e: (e and app.toast(e), GLib.timeout_add(700, lambda: app.refresh() and False)))),
            sub=mochi_bt.hint(st))))
        paired = [d for d in st["devices"] if d["paired"]]
        rows = []
        for d in paired:
            def flip(on, dev=d):
                ui.background(mochi_bt.connect if on else mochi_bt.disconnect, dev["address"],
                              done=lambda _r, e: (e and app.toast(e), app.refresh()))
            battery = f", battery {d['battery']}%" if d.get("battery") is not None else ""
            rows.append(ui.row(d["name"], ui.switch(d["connected"], flip), sub=d["kind"] + battery))
        page.append(ui.group(*(rows or [ui.row("No paired devices yet")]), title="Your devices"))
    page.append(ui.group(link("Pair and manage devices", "Search, pair, forget", ["mochi-connections"])))
    from .phone import phones                # it needs what is defined here
    page.append(phones(app))


# ---------------------------------------------------------------- Sound
def page_sound(app, page):
    """The devices, and the apps that play. Drawn anew when one of them comes, goes or is changed elsewhere, but never under a hand."""
    place = ui.box(vertical=True, spacing=20)
    page.append(place)
    installed, missed = mochi_apps.installed(), []
    mouse, keys = Gtk.EventControllerMotion(), Gtk.EventControllerFocus()

    def look():
        missed[:] = [True] * (mouse.contains_pointer() or keys.contains_focus())
        if not missed:
            ui.background(mochi_sound.status, done=lambda st, _error: st and fill(st))
        return False
    for hand in (mouse, keys):
        hand.connect("leave", lambda *_: missed and GLib.idle_add(look))
        place.add_controller(hand)

    def say(_result, error):
        if error:
            app.toast(error)

    def fill(st):
        ui.clear(place)
        if not st["available"]:
            place.append(ui.group(ui.row("Sound", sub=st["error"])))
            return
        for key, title in (("outputs", "Speakers and headphones"), ("inputs", "Microphones"), ("apps", "Apps that play")):
            rows, first = [], None
            for d in st[key]:
                name = d["label"]
                if key == "apps":
                    known = mochi_apps.match_sound(installed, mochi_sound.called(d))
                    name = known["name"] if known else name
                    picture = tile(28, app=known, key=None if known else "sound", custom=app.prefs["icon_custom"], own=app.theme.icons == "theme")
                else:
                    picture = Gtk.CheckButton(active=d["default"], valign=Gtk.Align.CENTER)
                    ui.name_it(picture, f"Use {name}")
                    if first:
                        picture.set_group(first)
                    first = first or picture
                    picture.connect("toggled", lambda c, i=d["id"]: c.get_active() and ui.background(mochi_sound.set_default, i, done=say))
                volume = ui.slider(min(d["volume"], 100), 0, 100, lambda v, i=d["id"]: ui.background(mochi_sound.set_volume, i, int(v), done=say),
                                   lambda v: f"{round(v)}%", wide=170)
                volume.set_hexpand(False)
                mute = ui.switch(not d["muted"], lambda on, i=d["id"]: ui.background(mochi_sound.set_mute, i, not on, done=say))
                rows.append(ui.row(name, volume, volume.said, mute, picture=picture, sub="Virtual device" if d.get("virtual") else None))
                ui.name_it(volume, f"{name}: volume")
                ui.name_it(mute, f"{name}: sound on")
            place.append(ui.group(*(rows or [ui.row("No app plays anything right now" if key == "apps" else "Nothing found")]), title=title))
        place.append(ui.label("Quick Settings (Super + S) has the same sliders.", "dim", "small", margin_start=4))
    fill(mochi_sound.status())
    app.leave.append(mochi_sound.watch(lambda: GLib.idle_add(look), first=services.die_with_parent))


# ---------------------------------------------------------------- Display
def lua_monitor(m, mode, scale):
    return (f"hl.monitor({{ output = {mochi_hypr.lua_string(m['name'])}, mode = {mochi_hypr.lua_string(mode)}, "
            f"position = \"auto\", scale = {scale} }})")


def page_display(app, page):
    night = ui.switch(False, lambda on: warm(on), sensitive=False)

    def warm(on):
        night.set_sensitive(False)
        ui.background(services.set_night_light, on, done=lambda _r, e: (
            app.toast(e) if e else app.save(night_light=on), ask()))

    def ask():
        ui.background(lambda: (services.night_light_available(), services.night_light_on()), done=told)

    def told(answer, _error):
        able, on = answer or (False, False)
        night.set_sensitive(able)
        ui.set_switch(night, on)
    ask()
    warm_row = ui.row("Night Light", night, sub="Warmer colours that are easier on the eyes in the evening")
    if not mochi_hypr.available():
        page.append(ui.group(ui.row("Displays", sub="The safe-graphics session runs at a fixed size on purpose. "
                                                    "Display settings come with the full desktop.")))
        return
    try:
        monitors = mochi_hypr.query("monitors")
    except mochi_hypr.HyprError as err:
        page.append(ui.group(ui.row("Displays", sub=str(err))))
        return
    for m in monitors:
        modes = []
        for mode in m.get("availableModes", []):
            res, _, hz = mode.partition("@")
            text = f"{res.replace('x', ' × ')} at {float(hz.rstrip('Hz') or 0):.0f} Hz"
            if (mode.replace("Hz", ""), text) not in modes:
                modes.append((mode.replace("Hz", ""), text))
        if not modes:
            modes = [(f"{m['width']}x{m['height']}@{m['refreshRate']:.2f}", f"{m['width']} × {m['height']} at {m['refreshRate']:.0f} Hz")]
        now = next((md for md, _t in modes if md.startswith(f"{m['width']}x{m['height']}") and
                    abs(float(md.split("@")[1]) - m["refreshRate"]) < 0.6), modes[0][0])
        want = {"mode": now, "scale": min(SCALES, key=lambda s: abs(s - m["scale"]))}
        apply = ui.chip("Apply", lambda m=m, want=want: try_display(app, m, want["mode"], want["scale"]))
        apply.set_visible(False)

        def chosen(key, value, want=want, apply=apply, old=dict(want)):
            want[key] = value
            apply.set_visible(want != old)
        page.append(ui.group(
            ui.row("Resolution and refresh rate", ui.drop_down(modes, now, lambda v, c=chosen: c("mode", v))),
            ui.row("Scale", ui.segments([(s, f"{int(s * 100)}%") for s in SCALES], want["scale"], lambda v, c=chosen: c("scale", v), "Scale"),
                   sub="Bigger makes everything larger"),
            ui.row(f"{m['width']} × {m['height']} at {m['refreshRate']:.0f} Hz now, scale {m['scale']:g}", apply),
            title=m.get("description") or m["name"], sub=m["name"]))
    page.append(ui.group(warm_row))


def try_display(app, m, mode, scale):
    """Change it, and go back by itself unless the person says it looks right."""
    old = lua_monitor(m, f"{m['width']}x{m['height']}@{m['refreshRate']:.2f}", m["scale"])
    new = lua_monitor(m, mode, scale)
    try:
        mochi_hypr.evaluate(new)
    except mochi_hypr.HyprError as err:
        app.toast(f"The display refused it: {err}")
        return
    dialog = Adw.AlertDialog(heading="Keep these display settings?", body=f"Going back in {KEEP_SECONDS} seconds unless you keep them.")
    dialog.add_response("revert", "Go back")
    dialog.add_response("keep", "Keep")
    dialog.set_response_appearance("keep", Adw.ResponseAppearance.SUGGESTED)
    left = [KEEP_SECONDS]

    def tick():
        left[0] -= 1
        if left[0] <= 0:
            dialog.close()
            return False
        dialog.set_body(f"Going back in {left[0]} seconds unless you keep them.")
        return True
    timer = GLib.timeout_add_seconds(1, tick)

    def answered(_d, response):
        if left[0] > 0:
            GLib.source_remove(timer)
        if response == "keep":
            save_monitor(m["name"], new)
            app.toast("Saved. Mochi uses these settings from now on.")
        else:
            try:
                mochi_hypr.evaluate(old)
            except mochi_hypr.HyprError:
                pass
        app.refresh()
    dialog.connect("response", answered)
    dialog.present(app.win)


def save_monitor(name, line):
    path, lines = monitors_lua(), []
    try:
        with open(path, encoding="utf-8") as f:
            lines = [ln.rstrip("\n") for ln in f if ln.strip() and f'output = {mochi_hypr.lua_string(name)}' not in ln
                     and not ln.startswith("--")]
    except OSError:
        pass
    lines.append(line)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:              # whole, or not at all: Hyprland reads it when it starts
        f.write("-- Display settings saved by Mochi Settings (read by hyprland.lua).\n")
        f.write("\n".join(lines) + "\n")
    os.replace(path + ".tmp", path)


# ---------------------------------------------------------------- Notifications
def page_notifications(app, page):
    rows = []
    if mochi_notify.available():
        rows.append(ui.row("Do Not Disturb", ui.switch(mochi_notify.dnd(), lambda on: ui.background(
            mochi_notify.set_dnd, on, done=lambda _r, e: e and app.toast(e))),
            sub="No cards slide in. Critical ones, like a nearly empty battery, still show."))
    else:
        rows.append(ui.row("Notifications", sub="The notification service isn't running"))
    rows.append(link("Earlier notifications", "Cards leave after 5 seconds and wait in this list (Super + N)",
                     ["mochi-shell-ctl", "notifications"], "Show"))
    page.append(ui.group(*rows))

    try:
        seen = {n["app"] for n in mochi_notify.everything() if n["app"]}
    except mochi_notify.NotifyError:
        seen = set()
    box = ui.box(vertical=True)
    page.append(box)

    def fill(prefs, _t):
        quiet = prefs["quiet_apps"]
        names = sorted(seen | set(quiet), key=str.casefold)
        if names == getattr(fill, "names", None):
            return
        fill.names = names
        ui.clear(box)
        rows = [ui.row(name, ui.switch(name not in quiet, lambda on, n=name: app.save(
            quiet_apps=[a for a in app.prefs["quiet_apps"] if a != n] + ([] if on else [n])))) for name in names]
        box.append(ui.group(*(rows or [ui.row("Apps show up here after their first notification")]), title="Which apps show cards",
                            sub="An app you switch off still puts its notifications in the list."))
    app.on_change(fill)


# ---------------------------------------------------------------- Power
def page_power(app, page):
    b = mochi_power.battery()
    page.append(ui.group(ui.row("Battery", sub=mochi_power.battery_text(b) if b.get("present") else "This PC has no battery, or doesn't report one.")))
    p = mochi_power.profiles()
    about = {"power-saver": "Quieter and cooler, slower", "balanced": "Best for most days", "performance": "Fastest, uses more power"}
    rows, first = [], None
    for pid, name in p.get("choices", []) if p.get("available") else []:
        check = Gtk.CheckButton(active=pid == p["active"], valign=Gtk.Align.CENTER)
        ui.name_it(check, name)
        if first:
            check.set_group(first)
        first = first or check
        check.connect("toggled", lambda c, x=pid: c.get_active() and ui.background(mochi_power.set_profile, x, done=lambda _r, e: e and app.toast(e)))
        rows.append(ui.row(name, picture=check, sub=about.get(pid), run=lambda c=check: c.set_active(True)))
    page.append(ui.group(*(rows or [ui.row("Not available", sub="This PC has no power modes to choose.")]), title="Power mode"))
    nobody_there(app, page)
    br = mochi_power.brightness()
    if br["available"]:
        page.append(ui.group(ui.slider_row("Screen brightness", ui.slider(br["percent"], 1, 100, lambda v: ui.background(
            mochi_power.set_brightness, int(v), done=lambda _r, e: e and app.toast(e)), lambda v: f"{round(v)}%"))))
    else:
        page.append(ui.group(ui.row("Screen brightness", sub="Desktop monitors change it with their own buttons.")))


def nobody_there(app, page):
    """The screen goes dark, the PC sleeps; and who may come back. mochi-shell does what is chosen here."""
    live, full = mochi_power.is_live(), mochi_hypr.available()
    screen, sleep = (ui.drop_down(mochi_idle.choices(key, app.prefs[key]), app.prefs[key], lambda v, k=key: app.save(**{k: v})) for key in ("screen_off", "sleep_after"))
    screen.set_sensitive(full)
    again = ui.switch(app.prefs["ask_again"] and not live, lambda on: app.save(ask_again=on), sensitive=not live)
    page.append(ui.group(
        ui.row("Switch the screen off", screen, sub="Films and video calls keep it on" if full else "Not in safe graphics"),
        ui.row("Sleep", sleep, sub="What is open stays open. Wakes up in a few seconds"),
        ui.row("Ask for the password afterwards", again, sub="The live USB has no password" if live else "After sleeping, also when a laptop was closed, and when the screen was off"),
        title="When nobody is at the PC"))

    def show(prefs, _t):
        ui.set_switch(again, prefs["ask_again"] and not live)
    app.on_change(show)


# ---------------------------------------------------------------- Keyboard
def page_keyboard(app, page):
    codes = mochi_keyboard.saved()
    names = dict(mochi_keyboard.layouts())
    rows = []
    for i, code in enumerate(codes):
        buttons = []
        if i > 0:
            buttons.append(ui.button(ui.icon("caret-up", 14), lambda c=code: set_layouts(app, [c] + [x for x in codes if x != c]),
                                     f"Make {names.get(code, code)} the first one", ("plain",)))
        if len(codes) > 1:
            buttons.append(ui.button(ui.icon("x", 13), lambda c=code: set_layouts(app, [x for x in codes if x != c]),
                                     f"Remove {names.get(code, code)}", ("plain",)))
        rows.append(ui.row(names.get(code, code), *buttons, sub="Used at login" if i == 0 else None))
    if len(codes) < mochi_keyboard.MAX_LAYOUTS:
        add = Gtk.MenuButton(label="Add a layout…", valign=Gtk.Align.CENTER)
        add.set_popover(layout_menu(app, codes))
        rows.append(ui.row("Another language", add, sub="With more than one, Alt + Shift switches between them"))
    page.append(ui.group(*rows, title="Layouts", sub=None if mochi_hypr.available() else
                         "The safe-graphics session always uses US English."))
    entry = Gtk.Entry(placeholder_text="Type here", hexpand=True, valign=Gtk.Align.CENTER)
    page.append(ui.group(ui.row("Try it", entry)))
    page.append(ui.group(link("Keyboard shortcuts", "Super + / shows them any time", ["mochi-shell-ctl", "shortcuts"], "Show")))


def layout_menu(app, codes):
    pop = Gtk.Popover()
    search = Gtk.SearchEntry(placeholder_text="Search: Persian, Pashto, German…")
    lst = ui.box(vertical=True)
    scroller = Gtk.ScrolledWindow(min_content_height=280, min_content_width=300, hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.set_child(lst)
    pop.set_child(ui.box(search, scroller, vertical=True, spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6))
    everything, common = mochi_keyboard.layouts(), set(mochi_keyboard.COMMON)

    def fill(search):
        ui.clear(lst)
        q = search.get_text().casefold()
        hits = [(c, d) for c, d in everything if c not in codes and (q in d.casefold() or q == c)]
        for code, text in sorted(hits, key=lambda h: (h[0] not in common, h[1]))[:60]:
            btn = ui.button(ui.label(text), None, text, ("nav",), tip=False)
            btn.connect("clicked", lambda b, c=code: (b.get_ancestor(Gtk.Popover).popdown(), set_layouts(app, codes + [c])))
            btn.set_valign(Gtk.Align.FILL)
            lst.append(btn)
    search.connect("search-changed", fill)
    fill(search)
    return pop


def set_layouts(app, codes):
    try:
        mochi_keyboard.apply(codes)
    except (OSError, mochi_hypr.HyprError) as err:
        app.toast(f"Couldn't switch layouts: {err}")
    app.refresh()


# ---------------------------------------------------------------- Storage, apps, users, date
def page_storage(app, page):
    rows, seen = [], set()
    for path, name in (("/", "System"), (os.path.expanduser("~"), "Your files")):
        try:
            st = os.statvfs(path)
        except OSError:
            continue
        if st.f_fsid in seen:
            continue
        seen.add(st.f_fsid)
        total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
        bar = Gtk.LevelBar(min_value=0, max_value=1, value=(total - free) / total if total else 0)
        bar.set_size_request(200, -1)
        if total and free / total < .1:
            bar.add_css_class("tight")
        rows.append(ui.row(name, bar, sub=f"{si.human(total - free)} used of {si.human(total)}, {si.human(free)} free"))
    page.append(ui.group(*rows, title="Space used", sub="Live USB: these are the stick's in-memory areas; nothing here is saved."
                         if mochi_power.is_live() else None))
    page.append(ui.group(link("Disk Usage Analyzer", "Find what takes up space", ["baobab"]),
                         link("Disks", "Drives, partitions, USB sticks", ["gnome-disks"]), title="Tools"))


def page_apps(app, page):
    page.append(ui.group(link("Default apps and permissions", "Which app opens links, documents, music…", ["mochi-gnome-settings", "applications"]),
                         link("Software", "Install, update and remove apps", ["gnome-software"]),
                         link("Startup apps", "Apps that start when you log in", ["mochi-taskmanager", "--startup"]),
                         link("Command tips", "Install and update from the terminal", ["mochi-commands"])))


def page_users(app, page):
    face = mochi_person.picture()
    picture = None
    if face:
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(face, 96, 96, True)
            picture = Gtk.Image.new_from_pixbuf(pix)
            picture.set_pixel_size(48)
        except GLib.Error:
            picture = None
    page.append(ui.group(ui.row(mochi_person.name(), picture=picture or ui.icon("user-circle", 34),
                                sub="Live USB: this account has no password and nothing is kept." if mochi_power.is_live() else "This account")))
    page.append(ui.group(link("Users", "Your picture and password; other people on this PC", ["mochi-gnome-settings", "users"]),
                         link("Online accounts", "Google, Microsoft and others for Calendar and Contacts", ["mochi-gnome-settings", "online-accounts"])))


def page_datetime(app, page):
    now = GLib.DateTime.new_now_local()
    zone = now.get_timezone_abbreviation()
    page.append(ui.group(ui.row(" ".join(now.format("%A %e %B %Y").split()), sub=f"Time zone {GLib.TimeZone.new_local().get_identifier()} ({zone})"),
                         link("Time zone and automatic time", "Set by hand or over the network", ["mochi-gnome-settings", "datetime"]),
                         ui.row("Clock in the top bar", ui.chip("Top bar", lambda: app.show_page("topbar")), sub="12 or 24 hours, seconds, date")))


# ---------------------------------------------------------------- Mochi AI and AI Boost
def page_ai(app, page):
    state = ui.label("Asking…", "small", "dim")
    r = ui.row("Engine (Ollama)")
    r.words.append(state)
    models = ui.box(vertical=True)
    page.append(ui.group(r, link("Mochi AI", "Chat, choose and download models, memory use", ["mochi-ai-panel"]),
                         link("Ask something quickly", "Super + A, without opening a window", ["mochi-shell-ctl", "assistant"], "Show")))
    page.append(models)
    page.append(ui.label("Everything runs on this PC. Nothing is downloaded until you choose a model.", "dim", "small", margin_start=4))

    def read():
        running = mochi_ai.engine_running()
        return running, mochi_ai.installed() if running else []

    def told(answer, error):
        running, found = answer or (False, [])
        state.set_label(str(error) if error else "Running" if running else "Off. It starts when Mochi AI needs it.")
        if found:
            models.append(ui.group(*(ui.row(m["name"], ui.label(si.human(m["size"]), "dim")) for m in found), title="Models on this PC"))
    ui.background(read, done=told)


def page_aiboost(app, page):
    try:
        info = json.loads(subprocess.run(["mochi-lowram", "status", "--json"], capture_output=True, text=True, timeout=10, check=True).stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        page.append(ui.group(ui.row("Couldn't read AI Boost", sub=str(err))))
        return

    def flip(on):
        boost.set_sensitive(False)

        def done(result, error):
            app.toast(error or ((result.stdout or result.stderr).strip().splitlines() or ["Done."])[-1])
            app.refresh()
        ui.background(lambda: subprocess.run(["mochi-lowram", "on" if on else "off"], capture_output=True, text=True, timeout=120), done=done)
    boost = ui.switch(info["lowram_mode"] == "on", flip)
    ram = info["ram"]
    page.append(ui.group(ui.row("AI Boost", boost, sub="Pauses background services to free memory for big tasks (Super + Shift + R). "
                                "It also switches on by itself when memory gets tight."),
                         ui.row("Memory", sub=f"{si.human_bin(ram['used'])} used of {si.human_bin(ram['total'])}")))


# ---------------------------------------------------------------- Graphics
def page_graphics(app, page):
    drawing.speed(app, page)
    wait = ui.group(ui.row("Looking at the graphics card…"))
    page.append(wait)

    def read():
        return {**{what: mochi_drivers.ask(what) for what in ("detect", "plan", "explain")}, "names": si.gpu_names()}

    def told(answer, error):
        page.remove(wait)
        if error:
            page.append(ui.group(ui.row("Couldn't check the graphics card", sub=str(error))))
            drawing.groups(app, page)
            return
        info, names = answer["detect"], answer["names"]
        rows = []
        for i, gpu in enumerate(info["gpus"]):
            title = names[i] if i < len(names) else f"{gpu['vendor']} [{gpu['device_id']}]"
            rows.append(ui.row(title, sub=f"Driver: {gpu['driver_in_use'] or 'none'}. {gpu['advice']}"))
        page.append(ui.group(*(rows or [ui.row("No graphics card found")]), title="Graphics cards"))
        part = drivers.DriverPart(app, answer, lambda: ui.background(read, done=lambda new, trouble: app.toast(trouble) if trouble else part.told(new)))
        page.append(part.box)
        drawing.groups(app, page)
    ui.background(read, done=told)


# ---------------------------------------------------------------- About
def page_about(app, page):
    s = si.specs()
    logo = ui.icon("hand-large", 60)
    logo.add_css_class("logo-tile")
    page.append(ui.box(logo, ui.box(ui.label("Mochi OS", "big"), ui.label("Dream · Create · Explore", "dim"), vertical=True,
                                    valign=Gtk.Align.CENTER), spacing=22, css=("grp", "icon-set")))
    page.append(ui.group(fact("System", si.system_name()),
                         fact("Running from", "Live USB" if s["live"] else "Installed"),
                         fact("Desktop", "Hyprland" if mochi_hypr.available() else "Safe graphics (labwc)"), fact("Kernel", s["kernel"])))
    page.append(ui.group(fact("Processor", s["cpu"]), fact("Memory", si.human_bin(s["ram"])), fact("Graphics", ", ".join(s["gpus"]) or "Unknown"),
                         fact("Storage", ", ".join(f"{si.human(d['size'])} {d['kind']}" for d in s["disks"]) or "Unknown"),
                         fact("Model", s["maker"] or "Unknown"), link("Full details", "Task Manager, Specs", ["mochi-taskmanager", "--specs"]),
                         link("Logs", "What the system and its programs wrote down, for finding faults", ["gnome-logs"]), title="This PC"))
