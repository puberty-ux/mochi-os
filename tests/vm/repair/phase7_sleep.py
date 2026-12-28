"""Phase 7: the PC sleeps, and wakes up again. On a Mochi that was installed on a disk, in a virtual laptop; its firmware really switches it off, but for the memory (S3).

  The menu       "Sleep", while two windows are open, Wi-Fi is connected and Bluetooth is off. Woken up: is it locked, was the desktop to be seen before,
                 and are the windows, the network, the sound, the clock and what the bar says as they were?
  The lid        closed, and opened again
  Often          six times in a row: nothing piles up
  Safe session   the same there"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "laptop")]
from host import build_in, sudo  # noqa: E402
from phase0 import part, seen  # noqa: E402
from phase5_truth import share  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import reboot, root  # noqa: E402

INSTALLED = LAPTOP = True
LOCKER = "pidof hyprlock swaylock || echo none"
MEMORY = "awk '/^Pss:/{print int($2 / 1024)}' /proc/$(systemctl --user show -p MainPID --value mochi-shell)/smaps_rollup"


def asleep(t, seconds=45):
    """Until the virtual PC says that it is switched off but for its memory. How long did it take?"""
    began = time.time()
    while time.time() - began < seconds:
        if t.vm.q.cmd("query-status").get("status") == "suspended":
            return round(time.time() - began, 1)
        time.sleep(.2)
    return None


def pixels(t, name="now"):
    path = os.path.join(t.work, name + ".ppm")
    t.vm.q.shot(path, fmt="ppm")
    with open(path, "rb") as fh:
        return fh.read().split(b"\n", 3)[3]


def like(a, b):
    """How much of two pictures is the same, in percent."""
    if len(a) != len(b):
        return 0
    spots = range(0, len(a), 997)
    return round(100 * sum(abs(a[i] - b[i]) < 12 for i in spots) / len(spots))


def wake(t, desktop):
    """Woken up. In the first seconds the screen is looked at all the time: does it show what lay open?"""
    t.vm.q.cmd("system_wakeup")
    began, open_to_all = time.time(), 0
    while time.time() - began < 6:
        same = like(pixels(t), desktop)
        if same > open_to_all:
            open_to_all = same
            t.shot(f"just-awake-{same}")
        time.sleep(.12)
    return open_to_all


def unlock(t):
    if t.guest(LOCKER) == "none":
        return False
    t.type(t.word, .4)
    t.key("ret", 2.5)
    return t.guest(LOCKER) == "none"


def facts(t):
    """What has to be the same afterwards."""
    s = t.state()
    windows = sorted([c["class"], c["at"], c["size"], c["workspace"]["id"]] for c in t.clients()) if s["monitors"] and t.guest("pidof Hyprland || echo none") != "none" else []
    return {"windows": windows, "network": t.guest("nmcli -g NAME con show --active | grep -v '^lo$' | sort | tr '\\n' ' '"), "Bluetooth": t.guest("timeout 5 bluetoothctl show | grep Powered"),
            "volume": t.guest("wpctl get-volume @DEFAULT_AUDIO_SINK@"), "the bar": s["bars"][0]["network"]["text"], "bluetooth's sign": s["quick"]["bt"]["on"],
            "wallpaper": s["wallpapers"], "dock": s["docks"]}


def once(t, title, go, needs_lock=True):
    """From one desktop to the same desktop. go(t) sends it to sleep."""
    before, desktop = facts(t), pixels(t)
    t.shot(title.replace(" ", "-") + "-before")
    go(t)
    took = asleep(t)
    t.check(took is not None, f"{title}: the PC sleeps", f"{took} s")
    if took is None:
        t.shot(title.replace(" ", "-") + "-awake")
        return
    time.sleep(4)
    shown = wake(t, desktop)
    t.shot(title.replace(" ", "-") + "-after")
    locked = t.guest(LOCKER)
    if needs_lock:
        t.check(locked != "none", f"{title}: woken up, it asks for the password", locked)
        t.check(shown < 60, f"{title}: and nobody saw the desktop before", f"{shown}% of the picture was the desktop's")
        print(t.guest("cat $XDG_RUNTIME_DIR/mochi/hyprlock.log | cut -c1-150 | head -40"), flush=True)
        if locked != "none":
            t.check(unlock(t), f"{title}: the password opens it")
    network = until(t, "nmcli -g NAME con show --active | grep -v '^lo$' | sort | tr '\\n' ' '", lambda s: s == before["network"], 40)
    after = facts(t)
    wrong = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
    t.check(not wrong, f"{title}: windows, network, sound and the bar are as before", wrong or network)
    late = abs(int(t.guest("date +%s")) - time.time())
    t.check(late < 4, f"{title}: the clock is right", f"{late:.0f} s off")


def prepare(t):
    build_in(t)
    t.starts = 1
    t.check(reboot(t), "the PC starts again, now with Wi-Fi and Bluetooth built in")
    print(t.guest("systemctl status pretend-radio pretend-buds --no-pager -n 6; nmcli dev; timeout 5 bluetoothctl list"), flush=True)
    print(t.guest("cat /sys/power/state /sys/power/mem_sleep; cat /proc/acpi/button/lid/*/state; systemd-inhibit --list --no-pager; loginctl show-session $XDG_SESSION_ID 2>/dev/null | head -30"), flush=True)
    t.guest("for i in $(seq 15); do nmcli dev wifi list --rescan yes 2>/dev/null | grep -q HomeNet && break; sleep 2; done; nmcli dev wifi connect HomeNet password 'correct horse' 2>&1 | tail -1; "
            "timeout 5 bluetoothctl power off; wpctl set-volume @DEFAULT_AUDIO_SINK@ 35%", 120)
    for app in ("org.gnome.TextEditor", "org.gnome.Calculator"):
        before = {c["address"] for c in t.clients()}
        t.guest(f"systemd-run --user --collect --quiet gtk-launch {app}")
        t.wait_window(before, 30)
    time.sleep(8)


def menu(t):
    def go(t):
        t.key("meta_l-shift-e", 2)
        t.press("Sleep", 0)
    t.step("Sleep, from the menu", "The PC goes to sleep, somebody wakes it up again", lambda: once(t, "the menu", go))


def lid(t):
    time.sleep(35)                               # systemd looks away from the lid for half a minute after a start
    t.step("The lid is closed, and opened", "A laptop sleeps while it is closed", lambda: once(
        t, "the lid", lambda t: t.guest(f"({sudo(t)} python3 {t.bench}/laptop.py key closed) > /dev/null 2>&1 &")))         # its answer would come after waking up
    t.check(asleep(t, 50) is None, "the lid is open: the PC stays awake")                     # systemd looks at the lid again half a minute after waking up


WATCH = """(for i in $(seq 150); do echo "$(date +%T) $(timeout 3 nmcli -t g 2>&1 | head -1) | $(timeout 3 nmcli -t -f DEVICE,STATE dev 2>&1 | tr '\\n' ' ') | $(ip -br -4 a | tr -s ' ' | tr '\\n' ' ')"; sleep 1.5; done > /tmp/net.txt 2>&1 &)"""


def network_story(t):
    """The helper talks to the test through the network: when it doesn't answer, what was the network doing?"""
    try:
        until(t, "nmcli -g NAME con show --active", lambda s: "HomeNet" in s, 40)
    except RuntimeError as err:
        print("!!", err, flush=True)
        t.shot("no-answer")
        if t.vm.q.cmd("query-status").get("status") == "suspended":
            t.check(False, "the PC stays awake after waking up")
            t.vm.q.cmd("system_wakeup")
            time.sleep(4)
            unlock(t)
        for _ in range(4):
            try:
                print(t.guest("uptime", 60), flush=True)
                break
            except RuntimeError:
                print("still nothing", flush=True)
        root(t, "journalctl -b --no-pager -o short-precise -u NetworkManager -u wpa_supplicant -u systemd-logind -u systemd-suspend -k | tail -400 > /tmp/story.txt; chmod 644 /tmp/story.txt")
        print(t.guest("uniq -f1 /tmp/net.txt | tail -60"), flush=True)
        for n in range(6):
            print(t.guest(f"tail -400 /tmp/story.txt | sed -n {n * 65 + 1},{n * 65 + 65}p | cut -c1-190"), flush=True)
        raise


def often(t):
    first = int(t.guest(MEMORY))
    t.guest(WATCH)
    slept = 0
    for i in range(6):
        t.guest("(sleep .5; systemctl suspend) > /dev/null 2>&1 &")
        if asleep(t, 60) is None:
            t.shot(f"often-{i}")
            break
        slept += 1
        time.sleep(1.5)
        t.vm.q.cmd("system_wakeup")
        time.sleep(3)
        unlock(t)
        time.sleep(1.5)
    t.check(slept == 6, "six times in a row", slept)
    network_story(t)
    t.pause(3)
    more = int(t.guest(MEMORY)) - first
    t.check(more < 6, "nothing piles up in the desktop's memory", f"{more} MiB more than {first}")
    crowd = t.guest("ps -eo comm= | grep -E 'hyprlock|swaylock|hypridle|mochi-shell' | sort | uniq -c | tr '\\n' ' '")
    t.check("hyprlock" not in crowd, "and no lock screen is left behind", crowd)
    t.check(t.guest("systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain") == "", "no service has failed")
    t.check(t.guest("journalctl --user -b --no-pager -u mochi-shell | grep -c Traceback") == "0", "nothing in the desktop's log")
    seen(t, "errors since the first sleep", t.guest(f"echo {t.word} | sudo -S -p '' journalctl -b -p err --no-pager -o cat | sort | uniq -c | sort -rn | head -8"))


def safe(t):
    root(t, "sed -i 's/mochi.session=hyprland/mochi.session=safe/' /boot/loader/entries/*.conf; sync")
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(15)
    t.starts += 1
    t.log_in()
    t.helper()
    time.sleep(4)
    until(t, "nmcli -g NAME con show --active", lambda s: "HomeNet" in s, 40)
    once(t, "safe session", lambda t: t.guest("(sleep .5; systemctl suspend) > /dev/null 2>&1 &"))


def scene(t):
    part(t, "Before", prepare)
    share(t, "everything.py")
    part(t, "The menu", menu)
    part(t, "The lid", lid)
    part(t, "Often", often)
    part(t, "Safe session", safe)
    print(json.dumps(t.state()["quick"])[:400], flush=True)
