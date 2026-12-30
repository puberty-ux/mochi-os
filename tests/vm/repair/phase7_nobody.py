"""Phase 7: nobody is at the PC (Settings > System > Power). On a Mochi that was installed on a disk. The test doesn't touch anything meanwhile either.

  Dark       "Switch the screen off: 1 minute": is it really dark after a minute, is it locked, and does the mouse bring it back?
  A film     in Video Player, and in a page of Firefox: nobody touches anything, and the screen stays on
  Open       without "Ask for the password afterwards": dark, but not locked
  Sleep      the PC sleeps by itself, and asks for the password when it wakes up
  Never      chosen again: nothing waits any more"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase7_sleep import LOCKER, asleep, pixels, unlock  # noqa: E402

INSTALLED = True
LIGHT = "hyprctl -j monitors | python3 -c 'import json, sys; print(all(m[\"dpmsStatus\"] for m in json.load(sys.stdin)))'"
PAGE = "<!doctype html><title>A film</title><body style='margin:0;background:#222'><video src=long.mp4 loop style='width:100vw;height:100vh' onclick='this.play()'></video>"


def bright(t):
    data = pixels(t)
    return round(sum(data[::97]) / len(data[::97]))


def until_dark(t, seconds):
    """After how many seconds is the screen off? None: it stays on."""
    began = time.time()
    while time.time() - began < seconds:
        if t.guest(LIGHT) == "False":
            return round(time.time() - began)
        time.sleep(2)
    return None


def dark(t):
    tour(t, "open_settings")(t, "power")
    done = t.settings_say("pick:Switch the screen off=1 minute")
    t.check(done["ok"], "Settings > Power: Switch the screen off, 1 minute", done.get("error"))
    time.sleep(1)
    t.shot("nobody-settings")
    t.settings_say("done:")
    t.close_all()
    time.sleep(2)
    print(t.guest("cat ~/.config/mochi/hypridle.conf; systemctl --user is-active mochi-idle; pgrep -a hypridle"), flush=True)
    t.move(640, 420)
    took = until_dark(t, 100)
    t.check(took is not None and 52 <= took <= 75, "a minute after the last touch the screen is off", f"{took} s")
    time.sleep(1.5)
    t.shot("nobody-dark")
    t.check(t.guest(LOCKER) != "none", "and the PC is locked")
    seen(t, "how bright the picture is, of 255", bright(t))
    t.move(600, 400)
    time.sleep(2.5)
    t.shot("nobody-back")
    t.check(t.guest(LIGHT) == "True" and bright(t) > 8, "the mouse brings the picture back", bright(t))
    t.check(unlock(t), "and the password the desktop")


def film(t):
    path = os.path.join(t.serve, "long.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=15", "-f", "lavfi", "-i", "sine=frequency=330", "-t", "150",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", path], check=True)
    with open(os.path.join(t.serve, "long.html"), "w", encoding="utf-8") as fh:
        fh.write(PAGE)
    for name, command, app in (("Video Player", f"curl -s -o ~/Videos/long.mp4 {t.share}/long.mp4; (setsid gio open ~/Videos/long.mp4 > /dev/null 2>&1 &)", "howtime"),
                               ("a page in Firefox", f"(setsid firefox --new-window {t.share}/long.html > /dev/null 2>&1 &)", "irefox")):
        t.close_all()
        t.guest(command)
        w = t.wait_window(set(), 60)
        time.sleep(6)
        t.click(640, 420, 1)                                 # the last touch; it starts the one in the page
        if "howtime" in app:
            time.sleep(1)
            if "Paused" in t.guest("busctl --user get-property org.mpris.MediaPlayer2.Showtime /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player PlaybackStatus 2>&1"):
                t.key("spc", 1)                              # the click had stopped it
        a = pixels(t)
        time.sleep(1.2)
        moves = pixels(t) != a
        took = until_dark(t, 85)
        t.shot("nobody-film-" + app)
        t.check(w and app in w["class"] and moves, f"a film plays in {name}", w and w["class"])
        t.check(took is None and t.guest(LOCKER) == "none", f"and the screen stays on for it, though nobody touches anything ({name})", f"off after {took} s" if took else "on after 85 s")
        if took:
            t.move(600, 400)
            time.sleep(2)
            unlock(t)
    t.close_all()


def open_to_all(t):
    t.prefs("ask_again=False")
    time.sleep(3)
    t.move(640, 420)
    took = until_dark(t, 100)
    t.check(took is not None, "without the password: dark after a minute, too", f"{took} s")
    t.move(600, 400)
    time.sleep(2)
    t.check(t.guest(LOCKER) == "none" and t.guest(LIGHT) == "True", "and the mouse is enough to be back")


def sleep(t):
    t.prefs("ask_again=True, screen_off=0, sleep_after=1")
    time.sleep(3)
    t.move(640, 420)
    took = asleep(t, 110)
    t.check(took is not None and took > 50, "the PC sleeps by itself", f"after {took} s")
    if took is None:
        return
    time.sleep(3)
    t.vm.q.cmd("system_wakeup")
    time.sleep(6)
    t.move(600, 400)
    t.check(t.guest(LOCKER) != "none", "woken up, it asks for the password")
    t.check(unlock(t), "which opens it")
    t.check(asleep(t, 20) is None, "and it doesn't fall asleep again at once")


def never(t):
    t.prefs("screen_off=0, sleep_after=0")
    time.sleep(3)
    left = t.guest("pgrep -a hypridle; ls ~/.config/mochi/hypridle.conf 2>/dev/null; systemctl --user is-active mochi-idle")
    t.check(left == "inactive", "Never, chosen again: nothing waits any more", left)
    t.move(640, 420)
    t.check(until_dark(t, 75) is None, "and the screen stays on")


def scene(t):
    t.starts = 1
    for title, sub, fn, fast in (("Dark", "Nobody is there for a minute: the screen goes off, and the PC is locked", dark, 12), ("A film", "It keeps the screen on, in Video Player and in a page", film, 14),
                                 ("Open", "Without the password", open_to_all, 14), ("Sleep", "The PC sleeps by itself", sleep, 12), ("Never", "As Mochi comes", never, 14)):
        t.step(title, sub, lambda what=title, do=fn: part(t, what, do), fast=fast)
