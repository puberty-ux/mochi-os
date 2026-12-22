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
import socket
import threading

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


def clients():
    """Mapped windows: address, class, title, pid, workspace, focus history."""
    out = []
    for c in query("clients"):
        if not c.get("mapped", True):
            continue
        ws = c.get("workspace") or {}
        out.append({"address": c.get("address", ""), "class": c.get("class") or c.get("initialClass") or "",
                    "title": c.get("title", ""), "pid": c.get("pid", 0),
                    "workspace": ws.get("id", 0), "focus": c.get("focusHistoryID", 99)})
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
            "pid": w.get("pid", 0)}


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


def focus_window(address):
    return dispatch(f"hl.dsp.focus({{ window = {lua_string('address:' + address)} }})")


def close_window(address):
    return dispatch(f"hl.dsp.window.close({{ window = {lua_string('address:' + address)} }})")


def focus_workspace(number):
    return dispatch(f"hl.dsp.focus({{ workspace = {int(number)} }})")


def exit_session():
    return dispatch("hl.dsp.exit()")


def evaluate(code):
    """Run Lua in Hyprland's config state (used for live settings changes)."""
    answer = request("eval " + code).strip()
    if answer != "ok":
        raise HyprError(answer or "no answer")
    return True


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
