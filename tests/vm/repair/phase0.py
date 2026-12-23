"""Repair plan, Phase 0: the reported bugs on the 0.4 ISO exactly as people download it.

Nothing is fixed here. Every part shows a bug (or that it isn't there), measures it, and
films it. "SEEN" lines are findings, "PASS" lines are things that work.
"""
import json
import os
import shutil
import time

OVERLAY = False                 # the ISO as it is, none of this checkout's files
HERE = os.path.dirname(os.path.abspath(__file__))
LOOK = 'mode="dark", look_dark="custom", wallpaper="eclipse"'        # as on the photos: green and graphite
WHITE = "ADW_DEBUG_COLOR_SCHEME=prefer-light systemd-run --user --scope gnome-text-editor"


def say(t, what, cmd, timeout=100):
    text = t.guest(cmd, timeout)
    print(f"--- {what}\n{text}", flush=True)
    return text


def seen(t, what, detail=""):
    line = f"SEEN  {what}" + (f"  [{' '.join(str(detail).split())[:400]}]" if detail != "" else "")
    t.results.append((True, line))
    print("  " + line, flush=True)


def part(t, name, fn):
    """One broken part must not end the run."""
    print(f"\n=== {name}", flush=True)
    try:
        fn(t)
    except Exception as err:  # noqa: BLE001
        t.check(False, f"{name}: the test itself stopped", repr(err))
    try:
        t.key("esc", .3)
        t.close_all()
    except Exception as err:  # noqa: BLE001
        print("tidy:", err)


def pixels(t):
    path = os.path.join(t.vm.dir, "pixels.ppm")
    t.vm.q.shot(path, fmt="ppm")
    return t.vm.stats.__func__.__globals__["read_ppm"](path)


def rows(picture, x0, x1, y0, y1):
    """Mean brightness of each pixel row between two columns."""
    w, _h, px = picture
    out = []
    for y in range(y0, y1):
        line = px[(y * w + x0) * 3:(y * w + x1) * 3]
        out.append(round(sum(line) / len(line), 1))
    return out


def share(t, name):
    shutil.copy(os.path.join(HERE, name), t.serve)
    t.guest(f"curl -s -o /tmp/{name} http://10.0.2.2:{t.share_port}/{name}")


# ---------------------------------------------------------------- what this build is
def facts(t):
    say(t, "versions", "cat /etc/fedora-release; uname -r; rpm -q hyprland aquamarine gtk4 gtk4-layer-shell libadwaita mesa-dri-drivers "
        "mesa-vulkan-drivers labwc python3 python3-gobject librsvg2; hyprctl version | head -4")
    say(t, "graphics", "ls -l /dev/dri; for d in /sys/class/drm/card?/device/driver; do echo $d $(basename $(readlink -f $d)); done; "
        "hyprctl monitors; cat ~/.local/state/mochi/session.log; tr '\\0' '\\n' < /proc/$(pidof -s mochi-shell || systemctl --user show -p MainPID --value mochi-shell)/environ "
        "| grep -E 'GSK|GDK|WAYLAND|HYPR|LIBVA|GLX|GBM|AQ_'")
    say(t, "settings Hyprland uses", "for o in cursor:no_hardware_cursors cursor:use_cpu_buffer decoration:blur:enabled decoration:blur:size "
        "decoration:blur:passes decoration:blur:new_optimizations decoration:blur:xray decoration:blur:popups decoration:blur:popups_ignorealpha "
        "decoration:blur:ignore_opacity misc:vfr misc:vrr animations:enabled render:direct_scanout opengl:nvidia_anti_flicker debug:damage_tracking; "
        "do echo \"$o: $(hyprctl getoption $o | tr '\\n' ' ')\"; done; hyprctl configerrors")
    say(t, "what Hyprland says about the display", "grep -aiE 'DRM driver|atomic|legacy|cursor|software|llvmpipe|renderer' "
        "/run/user/$(id -u)/hypr/*/hyprland.log | head -40")
    layers(t, "at rest")


def layers(t, when):
    """Every surface the desktop shows, and how big it is."""
    found = json.loads(t.guest("hyprctl layers -j"))
    for screen, data in found.items():
        for level, items in data["levels"].items():
            for s in items:
                print(f"  layer {when}: {screen} level {level} {s['namespace']:18s} {s['w']}x{s['h']} at {s['x']},{s['y']}")


# ---------------------------------------------------------------- B04: the bright strip
def bar_strip(t):
    t.prefs(LOOK)
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(3)
    base = .56

    def set_bar(percent, more=""):
        amount = round(100 * (percent / 100 - base) / (1 - base)) if percent / 100 >= base else round(100 * (percent / 100 / base - 1))
        t.prefs(f'glass={{"bar": {{"opacity": {amount}}}}}{more}')
        time.sleep(2.5)

    def look_at(name):
        r = rows(pixels(t), 300, 480, 0, 60)
        t.shot("bar-" + name)
        inside, foot = sum(r[6:24]) / 18, sum(r[32:39]) / 7
        seen(t, f"bar {name}: brightness of its middle and of its last 7 rows", f"{inside:.0f} -> {foot:.0f}; rows 0-59: {r}")

    def sweep():
        for percent in (56, 25, 12, 5, 0):
            set_bar(percent)
            look_at(f"{percent}-percent")
    t.step("B04  Bright strip at the bottom of the bar", "Bar opacity 56, 25, 12, 5 and 0 percent, with a white window under the bar", sweep)
    for px in (28, 16, 8):
        set_bar(12, f", blur={px}")
        look_at(f"12-percent-blur-{px}px")
    set_bar(12, ', blur=None, glass_style="lens"')
    look_at("12-percent-lens")
    set_bar(12, ', glass_style="frosted"')
    t.close_all()
    time.sleep(2)
    look_at("12-percent-no-window")
    t.prefs("glass={}, blur=None")


# ---------------------------------------------------------------- B05: things show through
def see_through(t):
    t.prefs(LOOK)
    t.guest("mkdir -p ~/Desktop/Holiday ~/Desktop/Work; echo hello > ~/Desktop/notes.txt")
    time.sleep(2)

    def menus():
        for amount in (0, -30, -60, -100):
            t.prefs(f'glass={{"all": {{"opacity": {amount}}}}}')
            time.sleep(2.5)
            alpha = t.state()["alpha"]
            seen(t, f"everything at {amount}: opacity in use; panels are only frosted above 0.45, the bar above 0.10", alpha)
            t.press("Mochi menu", 1.6)
            t.shot(f"menu-over-icons{amount}")
            t.key("esc", .8)
    t.step("B05  Things show through the glass", "The Mochi menu over the desktop icons, with less and less opacity", menus)

    def panels():
        t.guest("for i in $(seq 60); do echo \"Line $i of a long text that lies behind the panel, to see whether the glass is frosted.\"; done > /tmp/long.txt")
        t.guest(f"{WHITE} /tmp/long.txt > /dev/null 2>&1 &")
        t.wait_window(set(), 40)
        time.sleep(3)
        for amount in (-100, -60, 0):
            t.prefs(f'glass={{"all": {{"opacity": {amount}}}}}')
            time.sleep(2.5)
            t.guest("mochi-shell-ctl quick-settings")
            time.sleep(2)
            t.shot(f"quick-over-text{amount}")
            t.key("esc", .8)
    t.step("B05  Things show through the glass", "Quick Settings over a page of text", panels)
    t.prefs("glass={}")
    t.guest("rm -rf ~/Desktop/Holiday ~/Desktop/Work ~/Desktop/notes.txt")


# ---------------------------------------------------------------- B11: text behind Settings
def settings_glass(t):
    t.prefs(LOOK)
    t.guest("for i in $(seq 60); do echo \"Line $i of a long text that lies behind the window, to see whether the glass is frosted.\"; done > /tmp/long.txt")
    t.guest(f"{WHITE} /tmp/long.txt > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(2)
    before = {c["address"] for c in t.clients()}
    t.guest("setsid mochi-settings --page power > /dev/null 2>&1 &")
    w = t.wait_window(before, 40)
    time.sleep(4)
    t.shot("settings-over-text")
    x, y = w["at"]
    t.move(x + 700, y + 330)
    time.sleep(1)
    t.shot("settings-row-hover")
    seen(t, "Settings over a page of text: see the picture", (w["at"], w["size"]))


# ---------------------------------------------------------------- B09, B12, B13: hint labels, sound, Bluetooth and Wi-Fi pages
def bar_panels(t):
    def hints():
        for words, name in ((": calendar", "calendar"), ("Notifications", "notifications"), ("Sound:", "sound")):
            x, y = t.where(words)
            t.move(x, y)
            time.sleep(1.6)                       # the hint appears
            t.click(x, y, 1.2)
            t.shot("hint-over-" + name)
            t.key("esc", .8)
            t.move(640, 500)
            time.sleep(.6)
    t.step("B09 and B12  Panels from the bar", "The hint label stays over the title; the sound page has no volume slider", hints)
    t.hook("page:bt")
    time.sleep(1.5)
    t.shot("page-bluetooth")
    t.key("esc", .3)
    t.key("esc", .8)
    t.hook("page:wifi")
    time.sleep(1.5)
    t.shot("page-wifi")
    t.key("esc", .3)


# ---------------------------------------------------------------- B07, B08: minimise and restore
def window(t, address):
    c = next((c for c in t.clients() if c["address"] == address), None)
    if c is None:
        return None
    ws = c["workspace"]                       # the hidden workspace has a name, but no number
    return {"space": ws.get("id") or ws.get("name") or ws.get("address"), "screen": c["monitor"], "at": c["at"], "size": c["size"], "floating": c["floating"],
            "fullscreen": c["fullscreen"]}


def new_window(t, command="ptyxis --new-window"):
    before = {c["address"] for c in t.clients()}
    t.guest(f"systemd-run --user --scope {command} > /dev/null 2>&1 &")
    w = t.wait_window(before, 40)
    time.sleep(2)
    return w["address"]


def put_away(t, address, wait=1.5):
    t.guest(f"mochi-shell-ctl minimise {address}")
    time.sleep(wait)


def bring_back(t, address, wait=1.8):
    t.guest(f"mochi-shell-ctl restore {address}")
    time.sleep(wait)


def compare(t, what, before, after):
    same = before == after
    (t.check(True, what + ": back exactly as it was") if same else seen(t, what + ": comes back changed", f"before {before} after {after}"))


def restoring(t):
    # The flight needs a graphics card, which the virtual PC doesn't have: let the processor play one.
    t.guest("systemctl --user set-environment GSK_RENDERER=gl; systemctl --user restart mochi-shell")
    time.sleep(8)
    t.prefs(LOOK)
    time.sleep(2)

    def flight():
        a = new_window(t)
        t.key("meta_l-m", 2.5)
        t.hook("dock:org.gnome.Ptyxis")
        time.sleep(3)
        t.check(window(t, a) is not None, "a minimised window comes back from the dock")
    t.step("B07  Minimise as it is today", "The window shrinks and fades towards its dock icon; there is no genie shape", flight)
    t.close_all()

    def other_space():
        a = new_window(t)
        before = window(t, a)
        put_away(t, a)
        t.key("meta_l-2", 1.5)
        bring_back(t, a)
        after = window(t, a)
        compare(t, "minimised on workspace 1, brought back from workspace 2", before, after)
        t.shot("restored-on-2")
        t.key("meta_l-1", 1)
    t.step("B08  Bringing a window back", "Minimised on workspace 1, then brought back while on workspace 2", other_space)
    t.close_all()

    a = new_window(t)
    t.guest(f"hyprctl dispatch 'hl.dsp.window.float({{ window = \"address:{a}\", action = \"enable\" }})'")
    t.guest(f"hyprctl dispatch 'hl.dsp.window.resize({{ window = \"address:{a}\", x = 620, y = 380, relative = false }})'")
    t.guest(f"hyprctl dispatch 'hl.dsp.window.move({{ window = \"address:{a}\", x = 90, y = 120, relative = false }})'")
    time.sleep(1.5)
    before = window(t, a)
    put_away(t, a)
    bring_back(t, a)
    compare(t, "a floating window", before, window(t, a))
    for mode in ("maximized", "fullscreen"):
        t.guest(f"hyprctl dispatch 'hl.dsp.window.fullscreen({{ window = \"address:{a}\", mode = \"{mode}\", action = \"toggle\" }})'")
        time.sleep(1.2)
        before = window(t, a)
        put_away(t, a)
        bring_back(t, a)
        compare(t, f"a {mode} window", before, window(t, a))
        if (window(t, a) or {}).get("fullscreen"):
            t.guest(f"hyprctl dispatch 'hl.dsp.window.fullscreen({{ window = \"address:{a}\", mode = \"{mode}\", action = \"toggle\" }})'")
            time.sleep(1)
    t.close_all()

    trio = [new_window(t) for _ in range(3)]
    before = [window(t, a) for a in trio]
    for a in trio:
        put_away(t, a)
    t.check(all("minimised" in str((window(t, a) or {}).get("space")) for a in trio), "three windows minimised at once",
            [(window(t, a) or {}).get("space") for a in trio])
    seen(t, "dock says", t.state()["docks"][0])
    for a in trio:
        bring_back(t, a)
    compare(t, "three tiled windows, brought back in the same order", before, [window(t, a) for a in trio])
    t.close_all()

    a = new_window(t, "gnome-calculator")
    put_away(t, a)
    t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{a}\" }})'")
    time.sleep(1.5)
    t.check(window(t, a) is None and not any("Calculator" in d for d in t.state()["docks"][0]), "a minimised app that closes leaves the dock",
            t.state()["docks"][0])

    a = new_window(t)
    put_away(t, a)
    t.guest("systemctl --user restart mochi-shell")
    time.sleep(8)
    bring_back(t, a)
    t.check((window(t, a) or {}).get("space") == 1, "a window minimised before the desktop restarts can still be brought back", window(t, a))
    t.close_all()


def two_screens(t):
    t.guest("hyprctl output create headless SECOND")
    time.sleep(6)
    say(t, "screens", "hyprctl monitors | grep -E 'Monitor|at |workspace'")
    seen(t, "bars and docks with a second screen", {k: t.state()[k] for k in ("monitors", "dock_bounds")})
    t.guest("hyprctl dispatch 'hl.dsp.focus({ monitor = \"SECOND\" })'")
    time.sleep(1)
    a = new_window(t)
    before = window(t, a)
    put_away(t, a)
    t.guest("hyprctl dispatch 'hl.dsp.focus({ monitor = \"0\" })' || true; hyprctl dispatch 'hl.dsp.focus({ workspace = 1 })'")
    time.sleep(1)
    bring_back(t, a)
    compare(t, "minimised on the second screen, brought back from the first", before, window(t, a))
    t.close_all()
    t.guest("hyprctl output remove SECOND")
    time.sleep(4)


# ---------------------------------------------------------------- B15: apps that stay light
def light_apps(t):
    t.prefs(LOOK)
    time.sleep(2)
    a = new_window(t, "rhythmbox")
    time.sleep(6)
    t.shot("rhythmbox-in-dark-mode")
    r = rows(pixels(t), 300, 1000, 300, 600)
    seen(t, "Rhythmbox in dark mode: mean brightness of its list (0 black, 255 white)", round(sum(r) / len(r)))
    say(t, "what older apps are told", "gsettings get org.gnome.desktop.interface color-scheme; gsettings get org.gnome.desktop.interface gtk-theme; "
        "cat ~/.config/gtk-3.0/settings.ini 2>/dev/null; rpm -q adw-gtk3-theme gnome-themes-extra; ls /usr/share/themes")
    del a


# ---------------------------------------------------------------- how much work the desktop is (for Phase 3)
TICKS = ("for n in mochi-shell Hyprland; do p=$(pgrep -f \"(^|/)$n( |$)\" | head -1); echo $n $(awk '{print $14 + $15}' /proc/$p/stat) "
         "$(awk '/^Pss:/{print $2}' /proc/$p/smaps_rollup); done")


def usage(t):
    return {f[0]: (int(f[1]), int(f[2])) for f in (line.split() for line in t.guest(TICKS).splitlines()) if len(f) == 3}


def work(t):
    share(t, "fps_probe.py")
    looks = (("as delivered", "blur=None"), ("blur 8 px", "blur=8"), ("low resource", "low_resource=True"),
             ("solid", "reduce_transparency=True, blur_off=True"))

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

    def spaces():
        for key in ("2", "1", "2", "1"):
            t.key("meta_l-" + key, 1.2)

    def nothing():
        time.sleep(6)
    for name, prefs in looks:
        t.prefs(f"blur=None, low_resource=False, reduce_transparency=False, blur_off=False")
        t.prefs(prefs)
        time.sleep(3)
        if not t.clients():
            new_window(t)
        for scene, fn in (("nothing", nothing), ("launcher", launcher), ("dock", dock), ("workspaces", spaces)):
            a, began = usage(t), time.time()
            t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
            time.sleep(.6)
            fn()
            time.sleep(max(0, 7.5 - (time.time() - began)))
            b, took = usage(t), time.time() - began
            frames = t.guest("cat /tmp/fps.json")
            seen(t, f"work, {name}, {scene}", {**{n: f"{(b[n][0] - a[n][0]) / took:.0f}% of a core" for n in a if n in b}, "frames": frames})
    t.prefs("blur=None, low_resource=False, reduce_transparency=False, blur_off=False")
    time.sleep(3)
    seen(t, "memory, MiB", {n: round(v[1] / 1024) for n, v in usage(t).items()})
    say(t, "memory", "free -m; ps -eo rss,comm --sort=-rss | head -14")


def scene(t):
    t.share_port = 8765
    part(t, "facts", facts)
    part(t, "B04 bright strip", bar_strip)
    part(t, "B05 see-through", see_through)
    part(t, "B11 text behind Settings", settings_glass)
    part(t, "B09 B12 B13 panels of the bar", bar_panels)
    part(t, "B07 B08 minimise and restore", restoring)
    part(t, "B08 two screens", two_screens)
    part(t, "B15 light apps", light_apps)
    t.guest("systemctl --user set-environment GSK_RENDERER=cairo; systemctl --user restart mochi-shell")
    time.sleep(8)
    part(t, "work", work)
    layers(t, "at the end")
