#!/usr/bin/python3
"""A pretend Hyprland for tests: answers its control socket, keeps a few windows
and workspaces in memory, and obeys the requests Mochi sends (focus, move,
close, minimise, full screen, float, keyboard, monitor…). It draws nothing.

  fake_hyprland.py RUNTIME_DIR SIGNATURE WIDTH HEIGHT OUTPUT LOG

Every request is written to LOG, one per line, so a test can see what was asked.
"""

import json
import os
import re
import socket
import sys
import threading

RUNTIME, SIGNATURE, WIDE, HIGH, OUTPUT, LOG = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]
FOLDER = os.path.join(RUNTIME, "hypr", SIGNATURE)
HIDDEN = {"id": -98, "name": "special:mochi-minimised"}


def window(n, cls, title, ws, rect):
    return {"address": f"0x{n:x}00", "mapped": True, "class": cls, "initialClass": cls, "title": title, "pid": 4000 + n,
            "workspace": {"id": ws, "name": str(ws)}, "focusHistoryID": n, "at": rect[:2], "size": rect[2:], "floating": False,
            "fullscreen": 0, "monitor": 0, "stableId": f"{n:x}"}


half = (WIDE - 42) // 2
windows = [window(0, "org.gnome.Ptyxis", "Terminal", 1, [14, 54, half, HIGH - 170]),
           window(1, "org.gnome.Nautilus", "Documents", 1, [28 + half, 54, half, HIGH - 170]),
           window(2, "libreoffice-writer", "Holiday plans.odt", 2, [14, 54, WIDE - 28, HIGH - 170])]
now = {"workspace": 1, "zoom": 1.0, "pointer": 2}
listeners = []
lock = threading.Lock()


def tell(event):
    for s in list(listeners):
        try:
            s.sendall((event + "\n").encode())
        except OSError:
            listeners.remove(s)


def focus(w):
    for other in windows:
        if other["focusHistoryID"] < w["focusHistoryID"]:
            other["focusHistoryID"] += 1
    w["focusHistoryID"] = 0
    if w["workspace"]["id"] > 0:
        now["workspace"] = w["workspace"]["id"]


def active():
    here = [w for w in windows if w["workspace"]["id"] == now["workspace"]]
    return min(here, key=lambda w: w["focusHistoryID"]) if here else {}


def dispatch(expr):
    found = re.search(r'address:(0x[0-9a-f]+)', expr)
    w = next((x for x in windows if found and x["address"] == found.group(1)), None) or active()
    space = re.search(r'workspace = (?:"([^"]+)"|(\d+))', expr)
    if "window.close" in expr:
        windows.remove(w)
    elif "window.move" in expr and space:
        w["workspace"] = dict(HIDDEN) if space.group(1) else {"id": int(space.group(2)), "name": space.group(2)}
    elif "window.fullscreen" in expr:
        w["fullscreen"] = 0 if w["fullscreen"] else 2
    elif "window.float" in expr:
        w["floating"] = not w["floating"]
    elif "dsp.focus" in expr and space:
        step = re.fullmatch(r"e([+-]\d+)", space.group(1) or "")
        now["workspace"] = max(1, now["workspace"] + int(step.group(1))) if step else int(space.group(2))
    elif "dsp.focus" in expr and w:
        focus(w)
    tell("workspacev2>>x")
    tell("activewindowv2>>x")
    return "ok"


def ours(name, address):
    """What /usr/share/mochi/hypr/windows.lua does, as the desktop sees it."""
    w = next((x for x in windows if x["address"] == address), None)
    if w is None:
        return "gone"
    if name == "away" and "home" not in w:
        w["home"], w["workspace"] = w["workspace"], dict(HIDDEN)
    elif name == "back":
        w["workspace"] = w.pop("home", w["workspace"])
        focus(w)
    elif name == "front":
        focus(w)
    tell("activewindowv2>>x")
    return "%d %d %d %d %s" % (*w["at"], *w["size"], OUTPUT) if name == "back" else "ok"


def answer(text):
    with lock, open(LOG, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")
    if text.startswith("dispatch "):
        return dispatch(text[9:])
    lua = re.match(r'repl mochi and mochi\.away and mochi\.(\w+)\("(\w+)"', text)
    if lua:
        return ours(*lua.groups())
    if text.startswith("eval "):                 # look.lua after a change: only the pointer's line matters here
        path = re.search(r'dofile\("([^"]+)"\)', text)
        if path:
            with open(path[1], encoding="utf-8") as fh:
                line = re.search(r"no_hardware_cursors = (.+?) \}", fh.read())
            now["pointer"] = int(line[1]) if line and line[1].isdigit() else 1 if os.environ.get("MOCHI_POINTER") == "desktop" else 2
        return "ok"
    if text == "j/getoption cursor:no_hardware_cursors":
        return json.dumps({"option": "cursor:no_hardware_cursors", "int": now["pointer"], "set": True})
    if not text.startswith("j/"):
        return "ok"
    spaces = sorted({w["workspace"]["id"] for w in windows if w["workspace"]["id"] > 0} | {now["workspace"]})
    return json.dumps({
        "clients": windows, "activewindow": active(), "activeworkspace": {"id": now["workspace"], "name": str(now["workspace"])},
        "workspaces": [{"id": n, "name": str(n), "monitor": OUTPUT, "windows": sum(w["workspace"]["id"] == n for w in windows)} for n in spaces],
        "monitors": [{"id": 0, "name": OUTPUT, "description": "Test screen", "width": WIDE, "height": HIGH, "refreshRate": 60.0, "x": 0, "y": 0,
                      "scale": 1.0, "transform": 0, "focused": True, "reserved": [0, 40, 0, 92],
                      "activeWorkspace": {"id": now["workspace"], "name": str(now["workspace"])},
                      "availableModes": [f"{WIDE}x{HIGH}@60.00Hz", "1280x720@60.00Hz"]}],
        "devices": {"keyboards": [{"name": "test-keyboard", "main": True, "layout": "us,ir", "active_keymap": "English (US)"}]},
    }.get(text[2:], {}))


def serve(name, handle):
    path = os.path.join(FOLDER, name)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(path)
    s.listen(16)
    while True:
        conn, _ = s.accept()
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


def ask(conn):
    with conn:
        conn.sendall(answer(conn.recv(1 << 20).decode()).encode())


os.makedirs(FOLDER, exist_ok=True)
threading.Thread(target=serve, args=(".socket2.sock", listeners.append), daemon=True).start()
serve(".socket.sock", ask)
