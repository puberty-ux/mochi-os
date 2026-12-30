"""All radios of this PC together: airplane mode.

Linux has no airplane mode of its own, only a switch for every radio: NetworkManager's for Wi-Fi and for mobile
broadband, BlueZ's for Bluetooth. Airplane mode on means that all of them are off. What was on before is written
down, so that airplane mode off brings back just that, also after a restart.
"""

import json
import os

import mochi_bt
import mochi_net

NAMES = ("wifi", "wwan", "bluetooth")


def _file():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local/state")
    return os.path.join(base, "mochi", "airplane.json")


def switches(net, bt):
    """Every radio's switch, from what the two services said: {"wifi": True, "wwan": True, "bluetooth": False}."""
    out = {}
    if net.get("available"):
        out.update(wifi=bool(net.get("wifi_enabled")), wwan=bool(net.get("wwan_enabled")))
    if bt.get("available") and bt.get("adapters"):
        out["bluetooth"] = bool(bt["adapters"][0]["powered"])
    return out


def sending(net, bt):
    """The radios that this PC really has: which of them are on? {} when it has none."""
    kinds = {d["kind"] for d in net.get("devices") or []}
    has = {"wifi": "wifi" in kinds, "wwan": "modem" in kinds, "bluetooth": True}
    return {name: on for name, on in switches(net, bt).items() if has[name]}


def remembered():
    try:
        with open(_file(), encoding="utf-8") as f:
            names = json.load(f)
    except (OSError, ValueError):
        return []
    return [n for n in names if n in NAMES] if isinstance(names, list) else []


def airplane(on, net, bt):
    """Switch airplane mode, given what the services said last. Whatever can be switched is, before anything fails."""
    now, errors = switches(net, bt), []
    if on:
        change = {name: False for name, was in now.items() if was}
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as f:
            json.dump(sorted(change), f)
    else:
        before = remembered()
        if not set(before) & set(sending(net, bt)):
            before = NAMES                   # each radio was switched off by itself, or that one isn't there any more
        change = {name: True for name in now if name in before}
    for name, to in change.items():
        try:
            {"wifi": mochi_net.set_wifi, "wwan": mochi_net.set_wwan, "bluetooth": mochi_bt.set_powered}[name](to)
        except (mochi_net.NetError, mochi_bt.BtError) as err:
            errors.append(str(err))
    if errors:
        raise RuntimeError(" ".join(errors))
    if not on and os.path.exists(_file()):
        os.unlink(_file())
    return on
