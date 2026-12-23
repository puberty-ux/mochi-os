"""Repair plan, Phase 0, bug B01: the pointer that disappears.

The usual virtual screen has no pointer chip, so this bug could never show there. This
PC gets a graphics card that has one (virtio). Then Mochi's display library is told to
use its older way of talking to the card. It does that by itself on NVIDIA cards with
the open nouveau driver, because kernel 7.3 doesn't offer them the newer way ("atomic").

The virtual card writes down every order it gets: show this pointer picture, or show
none. A screenshot can't contain a pointer drawn by the card, so the film writes the
card's log over the picture.
"""
import os
import re
import time

GRAPHICS = "virtio"
OVERLAY = False                     # the ISO as people download it
SUDO = "printf '\\n' | sudo -S -p ''"
ORDER = re.compile(r"(?:@(\d+\.\d+):|^(\S+Z) )virtio_gpu_update_cursor scanout \d+, x (-?\d+), y (-?\d+), (\w+), res (0x[0-9a-fA-F]+)", re.M)

AGENT = """#!/bin/sh
# Like the usual test helper, but it survives a new login.
export HOME=/home/liveuser XDG_RUNTIME_DIR=/run/user/$(id -u)
export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
n=%d
while :; do
    if curl -sf -o /tmp/c2.sh http://10.0.2.2:8765/c$n.sh; then
        export WAYLAND_DISPLAY=$(ls $XDG_RUNTIME_DIR | grep -E '^wayland-[0-9]+$' | tail -1)
        export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t $XDG_RUNTIME_DIR/hypr 2>/dev/null | head -1)
        timeout 90 sh /tmp/c2.sh > /tmp/o2.txt 2>&1
        echo "__END__" >> /tmp/o2.txt
        curl -s -T /tmp/o2.txt http://10.0.2.2:8765/o$n.txt > /dev/null
        n=$((n + 1))
    else
        sleep 0.2
    fi
done
"""


def say(t, what, cmd, timeout=100):
    print(f"--- {what}\n{t.guest(cmd, timeout)}", flush=True)


def seen(t, what, detail=""):
    line = f"SEEN  {what}" + (f"  [{' '.join(str(detail).split())[:400]}]" if detail != "" else "")
    t.results.append((True, line))
    print("  " + line, flush=True)


# ---------------------------------------------------------------- the card's log
def orders(t, since=0.0):
    """(time, shown) for every pointer picture the system asked the card to show or remove."""
    with open(os.path.join(t.vm.dir, "qemu.log"), errors="replace") as fh:
        text = fh.read()
    out = []
    for m in ORDER.finditer(text):
        if m[5] == "move":
            continue
        when = float(m[1]) if m[1] else time.mktime(time.strptime(m[2][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone + float("0" + m[2][19:-1])
        if when >= since:
            out.append((when, int(m[6], 16) != 0))
    return out


def shown(t, at=None):
    now = [on for when, on in orders(t) if at is None or when <= at]
    return now[-1] if now else None


def word(state):
    return {True: "VISIBLE", False: "ERASED", None: "not used"}[state]


# ---------------------------------------------------------------- film with the log on top
def film(t, title, note, fn, mark=None, chip=True):
    i = len(t.clips)
    folder = os.path.join(t.work, f"p{i:03d}")
    t.rec.start_segment(folder)
    try:
        fn()
    except Exception as err:  # noqa: BLE001
        t.check(False, f"{title}: step stopped", repr(err))
    time.sleep(.4)
    t.rec.stop_segment()
    time.sleep(.2)
    extra = ""
    if chip:
        with open(os.path.join(folder, "frames.txt")) as fh:
            stamps = [float(line.split()[1]) for line in fh]
        extra = overlay(t, stamps[0], stamps[-1], mark)
    t.cut(i, folder, title, note, 1, extra=extra)


def overlay(t, first, last, mark):
    """The state of the pointer chip as text, for every thirtieth of a second of the film."""
    globs = t.vm.stats.__func__.__globals__
    log, spans, state = orders(t), [], shown(t, first)
    steps = int((last - first) * 30) + 3
    at = 0
    while at < len(log) and log[at][0] < first:
        at += 1
    for n in range(steps):
        end = first + (n + 1) / 30
        erased = state is False
        while at < len(log) and log[at][0] < end:
            state = log[at][1]
            erased = erased or not state
            at += 1
        on = not erased
        if spans and spans[-1][2] == on:
            spans[-1][1] = (n + 1) / 30
        else:
            spans.append([n / 30, (n + 1) / 30, on])
    out = ""
    for on, text, colour in ((True, "pointer chip\\: VISIBLE", "0x7fe3c0"), (False, "pointer chip\\: ERASED", "0xff8f86")):
        when = "+".join(f"between(t,{a:.3f},{b - .001:.3f})" for a, b, state in spans if state == on)
        if when:
            out += (f",drawtext=fontfile={globs['FONT_BOLD']}:text='{text}':fontcolor={colour}:fontsize=30:box=1:boxcolor=black@0.7:"
                    f"boxborderw=12:x=(w-tw)/2:y=640:enable='{when}'")
            if on and mark:
                out += (f",drawtext=fontfile={globs['FONT_BOLD']}:text='\u2196':fontcolor=white:borderw=2:fontsize=34:x={mark[0] - 4}:y={mark[1] - 6}:"
                        f"enable='{when}'")
    return out


# ---------------------------------------------------------------- the experiment
def rightclick(t):
    for down in (True, False):
        t.button(down, "right")
        time.sleep(.08)


def experiment(t, name, chip=True):
    print(f"\n=== {name}", flush=True)
    t.close_all()
    where = (500, 380)

    def menu():
        t.move(*where)
        time.sleep(2)
        rest = shown(t)
        rightclick(t)                              # the menu opens; the mouse doesn't move
        time.sleep(2)
        opened = shown(t)
        t.move(where[0] + 4, where[1] + 4, .1)
        moved = shown(t)
        time.sleep(1.5)
        t.key("esc", 1.5)
        closed = shown(t)
        t.move(*where, .2)
        time.sleep(.6)
        seen(t, f"{name}: pointer chip", f"mouse at rest {word(rest)}; menu opened without moving {word(opened)}; moved 4 px {word(moved)}; "
             f"menu closed without moving {word(closed)}")
        if name.startswith("old") and chip:
            t.check(opened is False and closed is False, "B01 reproduced: the pointer is erased when something opens or closes and the mouse doesn't move")
    film(t, "B01  The pointer disappears" if name.startswith("old") else "Pointer, " + name,
         "Right-click without moving the mouse. The label comes from the graphics card's own log", menu, where, chip)

    def flicker():
        began = time.time()
        spots = {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}
        t.move(spots["launcher"], 745, .4)
        t.move(spots["trash"], 745, 4)
        t.move(spots["launcher"], 745, 4)
        took = time.time() - began
        log = orders(t, began)
        erased = sum(1 for _w, on in log if not on)
        seen(t, f"{name}: moving over the dock for {took:.0f} s", f"pointer removed {erased} times ({erased / took:.1f} a second), "
             f"shown {len(log) - erased} times")
        t.move(640, 300, .4)
    film(t, "B01  The pointer flickers" if name.startswith("old") else "Pointer over the dock, " + name,
         "Moving over the dock while its icons grow", flicker, None, chip)


def drawn(t, x, y, away):
    """Is the pointer part of the picture at (x, y)? Compare with a picture where it is elsewhere."""
    read = t.vm.stats.__func__.__globals__["read_ppm"]
    pictures = []
    for spot in ((x, y), away):
        if spot != (x, y):
            t.move(*spot, .2)
            time.sleep(.8)
        path = os.path.join(t.vm.dir, "drawn.ppm")
        t.vm.q.shot(path, fmt="ppm")
        pictures.append(read(path))
    (w, _h, a), (_w, _h2, b) = pictures
    changed = sum(1 for row in range(y, y + 18) for col in range(x, x + 12)
                  if any(abs(a[(row * w + col) * 3 + c] - b[(row * w + col) * 3 + c]) > 24 for c in range(3)))
    return changed


def old_way(t):
    """Log in again with the display library on its older path. (Test only: one word added to the live system.)"""
    with open(os.path.join(t.serve, "a2"), "w") as fh:
        fh.write(AGENT % (t.n + 2))
    t.n += 1                                        # started by hand: the old helper can't answer its own end
    path = os.path.join(t.serve, f"c{t.n}.sh")
    with open(path + ".tmp", "w") as fh:
        fh.write("curl -s -o /tmp/a2 http://10.0.2.2:8765/a2\n"
                 f"{SUDO} systemd-run --uid=liveuser --working-directory=/tmp sh /tmp/a2\npkill -f 'sh /tmp/a$'\n")
    os.replace(path + ".tmp", path)
    time.sleep(3)
    say(t, "the new helper", "id -un")
    say(t, "older display path on", f"{SUDO} sed -i 's/XDG_CURRENT_DESKTOP=Hyprland start-hyprland/XDG_CURRENT_DESKTOP=Hyprland AQ_NO_ATOMIC=1 start-hyprland/' "
        "/usr/bin/mochi-session; grep -n 'start-hyprland' /usr/bin/mochi-session")
    t.guest(f"{SUDO} sh -c 'rm -f /run/greetd*.run; (sleep 1; systemctl restart greetd) &'")
    time.sleep(25)
    for _ in range(20):
        if "Hyprland" in t.guest("hyprctl version"):
            break
        time.sleep(3)
    time.sleep(10)
    t.close_all()


def display_log(t):
    say(t, "display library", "grep -aiE 'atomic|legacy|cursor|DRM driver' $(ls -t /run/user/$(id -u)/hypr/*/hyprland.log | head -1) | head -20")
    say(t, "pointer plane", f"{SUDO} sh -c 'cat /sys/kernel/debug/dri/*/state' | grep -A6 -i 'plane' | head -40; ls /dev/dri")


def scene(t):
    say(t, "graphics", "ls -l /dev/dri; for d in /sys/class/drm/card?/device/driver; do echo $d $(basename $(readlink -f $d)); done; hyprctl monitors")
    display_log(t)
    experiment(t, "newer display path")
    old_way(t)
    display_log(t)
    t.shot("old-path")
    experiment(t, "old display path (what nouveau gets)")
    display_log(t)

    # The setting the research report proposes, tried on the running desktop.
    say(t, "software pointer", "hyprctl eval 'hl.config({ cursor = { no_hardware_cursors = 1 } })'; hyprctl getoption cursor:no_hardware_cursors")
    time.sleep(1)
    began = time.time()
    t.move(300, 600)
    time.sleep(1.5)
    rest = drawn(t, 300, 600, (900, 120))
    t.move(300, 600)
    time.sleep(1)
    t.key("meta_l-spc", 2.5)                        # the launcher opens; the mouse doesn't move
    t.shot("software-pointer-launcher-open")
    opened = drawn(t, 300, 600, (1150, 640))
    t.key("esc", 1.5)
    t.move(300, 600)
    time.sleep(1)
    t.key("meta_l-spc", 2)
    t.key("esc", 2)
    closed = drawn(t, 300, 600, (900, 120))
    t.check(min(rest, opened, closed) > 20, "with no_hardware_cursors = 1 the pointer stays, also when things open and close without moving it",
            f"changed pixels at the pointer: at rest {rest}, launcher opened {opened}, closed {closed}")
    seen(t, "orders to the pointer chip meanwhile", [on for _w, on in orders(t, began)][-6:])
    experiment(t, "old display path, software pointer", chip=False)
