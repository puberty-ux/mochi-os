"""Mochi sound: outputs, inputs, volume, mute and the default device.

PipeWire has no D-Bus API; its supported tools are the interface. State is
read from `pw-dump` (PipeWire's JSON description of the session) and changes
go through `wpctl` (WirePlumber), both as the logged-in user.

Volumes: PipeWire stores channel volumes on a cubic scale; wpctl and this
module show the familiar 0-100% scale (40% = 0.4^3 = 0.064 stored).

Shared by the `mochi-sound` command and the Mochi Connections window.
"""

import json
import os
import subprocess

PW_DUMP = os.environ.get("MOCHI_PW_DUMP", "pw-dump")
WPCTL = os.environ.get("MOCHI_WPCTL", "wpctl")


class SoundError(Exception):
    """A sound action failed; the message is meant for people."""


def _run(argv, timeout=10):
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as err:
        raise SoundError("The sound tools are not installed (PipeWire / WirePlumber).") from err
    except subprocess.TimeoutExpired as err:
        raise SoundError("The sound service did not answer.") from err
    if res.returncode != 0:
        # PipeWire tools print log lines ("E 02:49:03.9 mod.rt ...") to stderr even when
        # they succeed; only the exit code says whether it worked. Leave the log noise
        # out of the message.
        text = [line for line in (res.stderr or res.stdout).strip().splitlines()
                if not (len(line) > 2 and line[0] in "EWID" and line[1] == " ")]
        msg = text[-1] if text else "failed"
        if "connect" in msg.lower() or "refused" in msg.lower():
            raise SoundError("The sound service (PipeWire) is not running.")
        raise SoundError(f"Sound: {msg}")
    return res.stdout


def _dump():
    out = _run([PW_DUMP])  # no colours: its output goes to a pipe
    try:
        return json.loads(out)
    except ValueError as err:
        raise SoundError("The sound service sent something unreadable.") from err


def _defaults(objs):
    names = {}
    for o in objs:
        if o.get("type", "").endswith("Metadata") and o.get("props", {}).get("metadata.name") == "default":
            for m in o.get("metadata", []):
                value = m.get("value")
                if isinstance(value, dict) and m.get("key") in ("default.audio.sink", "default.audio.source"):
                    names[m["key"]] = value.get("name")
    return names


def devices():
    """{"outputs": [...], "inputs": [...]}, each with volume (0-150 %) and mute."""
    objs = _dump()
    defaults = _defaults(objs)
    out = {"outputs": [], "inputs": []}
    for o in objs:
        if not o.get("type", "").endswith("Node"):
            continue
        props = o.get("info", {}).get("props", {})
        cls = props.get("media.class", "")
        if cls.startswith("Audio/Sink"):
            group, default_key = "outputs", "default.audio.sink"
        elif cls.startswith("Audio/Source"):
            group, default_key = "inputs", "default.audio.source"
        else:
            continue
        params = o.get("info", {}).get("params", {}).get("Props", [])
        p = params[0] if params else {}
        volumes = p.get("channelVolumes") or [p.get("volume", 1.0)]
        level = max(volumes) if volumes else 1.0
        out[group].append({
            "id": o["id"], "name": props.get("node.name", ""),
            "label": props.get("node.description") or props.get("node.nick") or props.get("node.name", "?"),
            "volume": round(max(level, 0.0) ** (1 / 3) * 100),
            "muted": bool(p.get("mute", False)),
            "default": props.get("node.name") == defaults.get(default_key),
            "bluetooth": props.get("device.api") == "bluez5" or props.get("node.name", "").startswith("bluez_"),
            "virtual": cls.endswith("/Virtual"),
        })
    for group in out.values():
        group.sort(key=lambda d: (not d["default"], d["label"].lower()))
    return out


def status():
    try:
        devs = devices()
    except SoundError as err:
        return {"available": False, "error": str(err), "outputs": [], "inputs": []}
    return {"available": True, "error": None, **devs}


class Changes:
    """Reads `pw-dump --monitor` line by line and says when devices() could be different.

    Every program that asks PipeWire something is itself a "client" that comes and goes
    in that list, also this module when it reads the state. Taking those for changes
    means asking again and again, all day. Apps that play sound don't count either."""

    def __init__(self):
        self.lines, self.kinds = [], {}

    def feed(self, line):
        """True when this line ends a batch with a change to a device or the defaults."""
        self.lines.append(line)
        if not line.startswith("]"):
            return False
        text, self.lines = "".join(self.lines), []
        try:
            batch = json.loads(text)
        except ValueError:
            return True                      # unreadable: better look
        return any([self._matters(o) for o in batch])      # every one: each is remembered

    def _matters(self, obj):
        known = self.kinds.get(obj.get("id"), "")
        kind = obj.get("type", "").rsplit(":", 1)[-1]
        if not kind:                         # it is gone
            self.kinds.pop(obj.get("id"), None)
            return known in ("Node", "Device", "Metadata")
        if kind == "Node":
            cls = (obj.get("info") or {}).get("props", {}).get("media.class", "")
            if not cls.startswith("Audio/"):
                kind = "Stream"
        self.kinds[obj.get("id")] = kind
        return kind in ("Node", "Device", "Metadata")


def _find(dev_id):
    devs = devices()
    for d in devs["outputs"] + devs["inputs"]:
        if str(d["id"]) == str(dev_id) or d["name"] == dev_id or d["label"] == dev_id:
            return d
    raise SoundError(f"No sound device '{dev_id}'.")


def set_volume(dev_id, percent):
    """Set a device's volume in percent (0-100; above 100 only boosts and can distort)."""
    dev = _find(dev_id)
    percent = max(0, min(int(percent), 150))
    _run([WPCTL, "set-volume", "-l", "1.5", str(dev["id"]), f"{percent / 100:.2f}"])
    return dev["label"], percent


def set_mute(dev_id, mute):
    """mute: True, False or "toggle"."""
    dev = _find(dev_id)
    arg = "toggle" if mute == "toggle" else ("1" if mute else "0")
    _run([WPCTL, "set-mute", str(dev["id"]), arg])
    return dev["label"]


def set_default(dev_id):
    """Make this the output (or input) that new sound goes to."""
    dev = _find(dev_id)
    _run([WPCTL, "set-default", str(dev["id"])])
    return dev["label"]


def hint(st):
    if not st["available"]:
        return st["error"]
    real = [d for d in st["outputs"] if not d["virtual"]]
    if not st["outputs"]:
        return "No speakers or headphones found."
    default = next((d for d in st["outputs"] if d["default"]), st["outputs"][0])
    state = "muted" if default["muted"] else f"{default['volume']}%"
    extra = "" if real else " (no physical sound card found)"
    return f"Sound out: {default['label']}, {state}{extra}."
