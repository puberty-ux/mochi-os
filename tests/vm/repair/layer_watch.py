#!/usr/bin/env python3
"""Every change of the desktop's surfaces (bar, dock, panels…) for a while, as Hyprland sees them.

    python3 layer_watch.py SECONDS [COMMAND]     COMMAND is run after a quarter of a second

Hyprland stretches the old picture whenever a surface changes its size while it is shown, and a
screen without wallpaper, bar or dock is black there. Both can be read here without looking at
pictures. Prints JSON: {"samples", "began" (when COMMAND ran), "seen": {screen: {surface: [[ms, address, x, y, w, h]
or [ms] for "gone", …]}}}
"""
import json
import os
import socket
import subprocess
import sys
import time


def layers():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "hypr",
                                  os.environ["HYPRLAND_INSTANCE_SIGNATURE"], ".socket.sock"))
        sock.sendall(b"j/layers")
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    return json.loads(data)


def main():
    seconds, command = float(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""
    began, ran, samples, seen = time.monotonic(), None, 0, {}
    while (now := (time.monotonic() - began) * 1000) < seconds * 1000:
        if command and ran is None and now > 250:
            subprocess.Popen(command, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ran = round(now)
        there = set()
        for screen, data in layers().items():
            for items in data["levels"].values():
                for s in items:
                    key = (screen, s["namespace"])
                    there.add(key)
                    story = seen.setdefault(screen, {}).setdefault(s["namespace"], [])
                    place = [s["address"], s["x"], s["y"], s["w"], s["h"]]
                    if not story or story[-1][1:] != place:
                        story.append([round(now), *place])
        for screen, stories in seen.items():
            for name, story in stories.items():
                if (screen, name) not in there and len(story[-1]) > 1:
                    story.append([round(now)])
        samples += 1
        time.sleep(.004)
    print(json.dumps({"samples": samples, "began": ran, "seen": seen}))


if __name__ == "__main__":
    main()
