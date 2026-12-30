"""Talk to Hyprland (0.57+, Lua config) over its IPC sockets.

Two Unix sockets live in $XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE:
  .socket.sock   one request per connection ("j/clients", "dispatch …", "eval …")
  .socket2.sock  a stream of events, one per line: "name>>data"

With the Lua config, "dispatch X" runs `hl.dispatch(X)`, so dispatchers are
written as Lua: hl.dsp.focus({ workspace = 2 }). Everything here returns
plain Python data and raises HyprError when Hyprland can't be reached, so
callers can show "not available" instead of a fake state.
"""

import json
import os
import re
import socket
import sys
import threading
import time

TIMEOUT = 2.0


class HyprError(Exception):
    pass


def socket_dir():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        return None
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    path = os.path.join(base, "hypr", sig)
    return path if os.path.exists(os.path.join(path, ".socket.sock")) else None


def available():
    return socket_dir() is not None


def request(command, timeout=TIMEOUT):
    """Send one request and return Hyprland's whole answer as text."""
    folder = socket_dir()
    if not folder:
        raise HyprError("Hyprland isn't running")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(os.path.join(folder, ".socket.sock"))
            sock.sendall(command.encode())
            chunks = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
    except OSError as err:
        raise HyprError(f"Hyprland didn't answer: {err}") from err
    return b"".join(chunks).decode(errors="replace")


def query(what):
    text = request("j/" + what)
    try:
        return json.loads(text)
    except ValueError as err:
        raise HyprError(f"Unexpected answer to {what}: {text[:80]}") from err


# Minimised windows wait on this hidden workspace (Hyprland has no minimise). Where each one belongs is kept by
# Hyprland itself, in /usr/share/mochi/hypr/windows.lua.
MINIMISED = "special:mochi-minimised"


def clients():
    """Mapped windows: address, class, title, pid, workspace, focus history, place."""
    out = []
    for c in query("clients"):
        if not c.get("mapped", True):
            continue
        ws = c.get("workspace") or {}
        x, y = (c.get("at") or [0, 0])[:2]
        w, h = (c.get("size") or [0, 0])[:2]
        out.append({"address": c.get("address", ""), "class": c.get("class") or c.get("initialClass") or "",
                    "title": c.get("title", ""), "pid": c.get("pid", 0),
                    "workspace": ws.get("id", 0), "focus": c.get("focusHistoryID", 99),
                    "rect": (x, y, w, h), "floating": bool(c.get("floating")),
                    "fullscreen": bool(c.get("fullscreen")), "full": c.get("fullscreen") or 0,      # 1: maximised, 2: all of the screen
                    "monitor": c.get("monitor", 0), "pinned": bool(c.get("pinned")),
                    "minimised": MINIMISED in (ws.get("address"), ws.get("name"), f"special:{ws.get('name')}"),
                    "id": c.get("stableId") or "", "x11": bool(c.get("xwayland"))})
    return _without_hints(out)


_real = {}                           # id of a floating X11 window -> is it one, or a hint or a menu of its app?


def _without_hints(found):
    """Hyprland lists the hints and menus of an X11 app like its windows, and doesn't say which is which. The list that it
    gives to docks leaves them out: ask that one, once for every new window that could be one."""
    new = [c["id"] for c in found if c["x11"] and c["floating"] and c["id"] and c["id"] not in _real]
    if new:
        try:
            import mochi_still               # not before there is such a window: it takes room
            known = mochi_still.windows()
        except Exception as err:  # noqa: BLE001 - then every one of them counts, as before
            print(f"mochi: X11 windows: {err!r}", file=sys.stderr)
            return found
        for wid in new:
            _real[wid] = wid in known
        for old in list(_real)[:-300]:
            del _real[old]
    return [c for c in found if _real.get(c["id"], True)]


def monitors():
    """Screens: name, place, scale, active workspace, and which one has the focus."""
    out = []
    for m in query("monitors"):
        scale = m.get("scale") or 1
        wide, high = m.get("width", 0), m.get("height", 0)
        if m.get("transform", 0) in (1, 3, 5, 7):
            wide, high = high, wide
        reserved = m.get("reserved") or [0, 0, 0, 0]
        out.append({"id": m.get("id", 0), "name": m.get("name", ""), "x": m.get("x", 0), "y": m.get("y", 0),
                    "width": round(wide / scale), "height": round(high / scale), "scale": scale,
                    "focused": bool(m.get("focused")), "reserved": reserved,
                    "workspace": (m.get("activeWorkspace") or {}).get("id", 1)})
    return out


def workspaces():
    """Normal workspaces (special/scratchpad ones left out), sorted by number."""
    return sorted(({"id": w["id"], "name": w.get("name", str(w["id"])), "windows": w.get("windows", 0),
                    "monitor": w.get("monitor", "")}
                   for w in query("workspaces") if w.get("id", 0) > 0), key=lambda w: w["id"])


def active_workspace():
    return query("activeworkspace").get("id", 1)


def active_window():
    w = query("activewindow")
    if not w or not w.get("address"):
        return None
    return {"address": w["address"], "class": w.get("class", ""), "title": w.get("title", ""),
            "pid": w.get("pid", 0), "floating": bool(w.get("floating")), "fullscreen": bool(w.get("fullscreen")),
            "workspace": (w.get("workspace") or {}).get("id", 0)}


def lua_string(text):
    """A Lua string literal; nothing in it can end the string early."""
    out = ['"']
    for ch in str(text):
        if ch in '"\\':
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ord(ch) < 32:
            out.append(f"\\{ord(ch):03d}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def dispatch(expr):
    answer = request("dispatch " + expr).strip()
    if answer != "ok":
        raise HyprError(answer or "no answer")
    return True


def _window(address):
    return lua_string("address:" + address)


def focus_window(address):
    """Go to a window. The pointer stays where it is, unless it would take the keyboard away again (windows.lua)."""
    return _ours(f"front({lua_string(address)})") or dispatch(f"hl.dsp.focus({{ window = {_window(address)} }})")


def close_window(address):
    return dispatch(f"hl.dsp.window.close({{ window = {_window(address)} }})")


def focus_workspace(number):
    return dispatch(f"hl.dsp.focus({{ workspace = {int(number)} }})")


def step_workspace(step):
    """The next or previous workspace that exists."""
    return dispatch(f'hl.dsp.focus({{ workspace = "e{step:+d}" }})')


def float_window(address, on=None):
    action = "toggle" if on is None else ("enable" if on else "disable")
    return dispatch(f"hl.dsp.window.float({{ window = {_window(address)}, action = \"{action}\" }})")


def fullscreen(address, maximised=False):
    mode = "maximized" if maximised else "fullscreen"
    return dispatch(f"hl.dsp.window.fullscreen({{ window = {_window(address)}, mode = \"{mode}\", action = \"toggle\" }})")


def send_to_workspace(address, number, follow=False):
    return dispatch(f"hl.dsp.window.move({{ window = {_window(address)}, workspace = {int(number)}, "
                    f"follow = {'true' if follow else 'false'} }})")


def _ours(call, good="ok"):
    """What a function of windows.lua answers. None: it isn't there (somebody's own setup without Mochi's), or it went
    wrong; then the simple way has to do."""
    answer = request(f"repl mochi and mochi.away and mochi.{call} or 'none'").strip()
    if answer == "gone":
        raise HyprError("That window is gone")
    if re.fullmatch(good, answer):
        return answer
    if answer != "none":
        print(f"mochi: {call}: {answer or 'no answer'}", file=sys.stderr)
    return None


def hold(address):
    """A window that is still growing has its new size at once. Before that Hyprland gives no picture of it."""
    _ours(f"hold({lua_string(address)})")


def minimise(address, flying=False):
    """Put a window away. flying: a picture of it takes over, so it goes at once instead of fading."""
    if _ours(f"away({lua_string(address)}, {'true' if flying else 'false'})") is None:
        dispatch(f"hl.dsp.window.move({{ window = {_window(address)}, workspace = {lua_string(MINIMISED)}, follow = false }})")


def restore(address, flying=0):
    """Bring a minimised window back to where it was, and go to it. flying: it can't be seen until landed(), or so many
    milliseconds are over. Answers (x, y, width, height, screen), measured on that screen; None when it could only be
    done the simple way: then it is on the workspace that is shown now."""
    if flying and _ours(f"unseen({lua_string(address)}, {int(flying)})") is not None:
        time.sleep(.004)                     # its opacity changes with Hyprland's next tick, 1 ms later at the soonest
    place = _ours(f"back({lua_string(address)}, true, {int(flying)})" if flying else f"back({lua_string(address)})",
                  r"-?\d+ -?\d+ \d+ \d+ \S.*")
    if place is None:
        send_to_workspace(address, active_workspace())
        focus_window(address)
        return None
    x, y, w, h, screen = place.split(" ", 4)
    return int(x), int(y), int(w), int(h), screen


def landed(address):
    """Its picture is there: from now on the window can be seen."""
    _ours(f"landed({lua_string(address)})")


def in_front():
    """The next window that opens comes in front of the floating ones. (Hyprland keeps tiled windows behind them. labwc doesn't: nothing to do.)"""
    if available():
        try:
            _ours("in_front()")
        except (HyprError, OSError):
            pass


def snap(address, side):
    """Fill the left or right half of its screen. Next to another tiled window it
    simply takes that side; alone, it floats over exactly half."""
    wins = clients()
    me = next((c for c in wins if c["address"] == address), None)
    if me is None:
        raise HyprError("That window is gone")
    others = [c for c in wins if c is not me and c["workspace"] == me["workspace"] and not c["floating"]]
    if me["fullscreen"]:
        fullscreen(address)
    if others:
        float_window(address, False)
        focus_window(address)
        return dispatch(f"hl.dsp.window.move({{ window = {_window(address)}, direction = \"{side}\" }})")
    m = next((m for m in monitors() if m["id"] == me["monitor"]), None) or monitors()[0]
    left, top, right, bottom = m["reserved"]
    gap = 14
    wide = (m["width"] - left - right - 3 * gap) // 2
    high = m["height"] - top - bottom - 2 * gap
    x = m["x"] + left + gap + (wide + gap if side == "right" else 0)
    float_window(address, True)
    dispatch(f"hl.dsp.window.resize({{ window = {_window(address)}, x = {int(wide)}, y = {int(high)}, relative = false }})")
    return dispatch(f"hl.dsp.window.move({{ window = {_window(address)}, x = {int(x)}, y = {int(m['y'] + top + gap)}, "
                    "relative = false })")


def exit_session():
    return dispatch("hl.dsp.exit()")


def evaluate(code):
    """Run Lua in Hyprland's config state (used for live settings changes)."""
    answer = request("eval " + code).strip()
    if answer != "ok":
        raise HyprError(answer or "no answer")
    return True


def run_file(path):
    """Run a Lua file in the running session (look.lua after a change)."""
    return evaluate(f"dofile({lua_string(path)})")


def set_animations(enabled):
    return evaluate(f"hl.config({{ animations = {{ enabled = {'true' if enabled else 'false'} }} }})")


class Events:
    """Read the event socket on a thread; hand each event to `callback`.

    `deliver` moves the call onto the main loop (GLib.idle_add in the shell);
    the thread reconnects if Hyprland restarts its socket."""

    def __init__(self, callback, deliver):
        self.callback = callback
        self.deliver = deliver
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="hypr-events", daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _run(self):
        while not self.stop.is_set():
            folder = socket_dir()
            if not folder:
                self.stop.wait(2)
                continue
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                    sock.connect(os.path.join(folder, ".socket2.sock"))
                    buf = b""
                    while not self.stop.is_set():
                        data = sock.recv(4096)
                        if not data:
                            break
                        buf += data
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            name, _, payload = line.decode(errors="replace").partition(">>")
                            self.deliver(self.callback, name, payload)
            except OSError:
                pass
            self.stop.wait(1)
