"""Notifications: mako stays the one notification service; this reads and
steers it through makoctl (mako 1.9+ prints JSON with -j).

mako keeps the notifications on screen ("list") and the ones that timed out
or were dismissed ("history", capped by max-history). It doesn't record
times, so callers stamp ids when they first see them. "Do not disturb" is
mako's do-not-disturb mode (hidden while on; see /etc/xdg/mako/config).
"""

import json
import shutil
import subprocess

DND_MODE = "do-not-disturb"


class NotifyError(Exception):
    pass


def _run(args, timeout=5):
    if not shutil.which("makoctl"):
        raise NotifyError("The notification service (mako) isn't installed.")
    try:
        res = subprocess.run(["makoctl", *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as err:
        raise NotifyError(str(err)) from err
    if res.returncode != 0:
        raise NotifyError((res.stderr or res.stdout).strip() or "The notification service isn't running.")
    return res.stdout


def available():
    try:
        _run(["mode"])
        return True
    except NotifyError:
        return False


def _items(kind):
    try:
        data = json.loads(_run([kind, "-j"]) or "[]")
    except ValueError as err:
        raise NotifyError("mako sent something unexpected") from err
    out = []
    for n in data:
        out.append({"id": int(n.get("id", 0)), "app": n.get("app_name") or "",
                    "icon": n.get("app_icon") or "", "summary": n.get("summary") or "",
                    "body": n.get("body") or "", "urgency": n.get("urgency") or "normal",
                    "actions": dict(n.get("actions") or {}), "desktop": n.get("desktop_entry") or "",
                    "on_screen": kind == "list"})
    return out


def current():
    return _items("list")


def history():
    return _items("history")


def everything(hidden=()):
    """On-screen and earlier notifications, newest first, one entry per id."""
    seen = {}
    for n in current() + history():
        if n["id"] not in seen and n["id"] not in hidden:
            seen[n["id"]] = n
    return sorted(seen.values(), key=lambda n: -n["id"])


def group(items):
    """Repeated notifications (same app, same title) shown once with a count."""
    groups = []
    index = {}
    for n in items:
        key = (n["app"], n["summary"])
        if key in index:
            g = index[key]
            g["count"] += 1
            g["ids"].append(n["id"])
        else:
            g = dict(n, count=1, ids=[n["id"]])
            index[key] = g
            groups.append(g)
    return groups


def dismiss(nid):
    _run(["dismiss", "-n", str(int(nid))])


def dismiss_all():
    _run(["dismiss", "--all"])


def invoke(nid, action):
    _run(["invoke", "-n", str(int(nid)), str(action)])


def dnd():
    return DND_MODE in _run(["mode"]).split()


def set_dnd(on):
    _run(["mode", "-a" if on else "-r", DND_MODE])
    return dnd()
