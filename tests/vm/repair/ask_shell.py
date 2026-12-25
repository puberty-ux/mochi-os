#!/usr/bin/python3
"""What the desktop shows, asked from inside the virtual PC, so that nothing on the way slows the answer down.

  ask_shell.py until SECONDS EXPRESSION COMMAND   runs the command: after how many ms does the desktop's state fulfil the expression?
  ask_shell.py story SECONDS EXPRESSION [COMMAND] the expression's value from moment to moment: [[ms, value], …], whenever it changes
  ask_shell.py truth SECONDS COMMAND              the same for the first line that a command says, without asking the desktop
  ask_shell.py light SECONDS FILE|volume          the same for a file of the kernel, or for the volume, which PipeWire tells by itself:
                                                  no program is started for it, so it doesn't slow down what it watches

The expression is Python, with `s` for the state (mochishell/app.py, describe()), and q, bar, icons for the parts of it that
are asked for most: q["wifi"]["on"], bar["network"]["text"], icons["network"]["icon"] ({} on an older Mochi).
In a story also sh("…"): the first line of what a command says, for the truth beside it.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time

from gi.repository import Gio, GLib

STATE = os.path.join(GLib.get_user_cache_dir(), "mochi", "shell-state.json")
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def state():
    for _ in range(50):
        bus.call_sync("org.mochi.Shell", "/org/mochi/Shell", "org.gtk.Actions", "Activate",
                      GLib.Variant("(sava{sv})", ("test", [GLib.Variant("s", "state")], {})), None, Gio.DBusCallFlags.NONE, 10000, None)
        try:
            with open(STATE, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, ValueError):          # the test outside asks at the same moment, with the same file
            time.sleep(.02)
    raise RuntimeError("the desktop doesn't write down its state")


def sh(command):
    return (subprocess.run(command, shell=True, capture_output=True, text=True, check=False).stdout.splitlines() or [""])[0]


def value(code):
    s = state()
    return eval(code, {"sh": sh}, {"s": s, "q": s["quick"], "bar": s["bars"][0], "icons": s["bars"][0].get("icons", {})})  # noqa: S307 - the test's own words


def light(seconds, what):
    began, found = time.monotonic(), []

    def note(now):
        if not found or found[-1][1] != now:
            found.append([round((time.monotonic() - began) * 1000), now])
    if what == "volume":
        told = subprocess.Popen(["pw-dump", "--monitor", "--no-colors"], stdout=subprocess.PIPE, text=True)

        def listen():
            for line in told.stdout:
                number = re.search(r'"channelVolumes": \[ *([0-9.]+)', line)
                if number:
                    note(round(float(number[1]) ** (1 / 3), 3))
        threading.Thread(target=listen, daemon=True).start()
        time.sleep(seconds)
        told.kill()
    else:
        with open(what, encoding="ascii") as f:
            while time.monotonic() - began < seconds:
                f.seek(0)
                note(f.read().strip())
                time.sleep(.004)
    return found


def main():
    what, seconds, expression, *command = sys.argv[1:]
    if what == "light":
        print(json.dumps(light(float(seconds), expression)))
        return
    if what == "truth":
        began, found = time.monotonic(), []
        while time.monotonic() - began < float(seconds):
            now, at = sh(expression), round((time.monotonic() - began) * 1000)
            if not found or found[-1][1] != now:
                found.append([at, now])
            time.sleep(.01)
        print(json.dumps(found))
        return
    code = compile(expression, "expression", "eval")
    if what == "until":
        if value(code):
            print('"already"')
            return
    began = time.monotonic()
    work = subprocess.Popen(command[0], shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) if command else None
    found = []
    while time.monotonic() - began < float(seconds):
        now, at = value(code), round((time.monotonic() - began) * 1000)
        if what == "until" and now:
            print(at)
            return
        if what == "story" and (not found or found[-1][1] != now):
            found.append([at, now])
        time.sleep(.02)
    if what == "until":
        print(json.dumps({"never": work.communicate()[1].strip()[-200:] if work and work.poll() is not None else "", "now": value(compile("[q, bar]", "x", "eval"))}))
    else:
        print(json.dumps(found))


if __name__ == "__main__":
    main()
