"""The part about phones on Settings > Bluetooth & Devices: files without a cable, files over it, and the phone's internet for this PC."""

from gi.repository import Gio

import mochi_net
import mochi_phone
import mochi_ui as ui

from .system import start


def phones(app):
    """A sheet that follows the cable: it changes when a phone is plugged in or taken out."""
    box = ui.box(vertical=True)
    monitor = Gio.VolumeMonitor.get()
    net = {"phones": []}

    def draw(*_):
        ui.clear(box)
        go = ui.chip("Open", lambda: start(["mochi-share"]))
        ui.name_it(go, "Open Mochi Share")
        rows = [ui.row("Send files, both ways", go, sub="Mochi Share: over Wi-Fi, a network of its own, or Bluetooth. The phone needs no app")]
        there = mochi_phone.plugged(monitor)
        for p in there:
            files = ui.chip("Its files", lambda uri=p["uri"]: start(["nautilus", "--new-window", uri]), "folder")
            ui.name_it(files, f"The files of {p['name']}")
            rows.append(ui.row(p["name"], files, sub=f"{p['says']}, on a cable. Copying works in both directions" if p["kind"] == "mtp" else f"{p['says']}, on a cable"))
        if not there:
            rows.append(ui.row("Its files over a cable", sub=mochi_phone.HOW))
        if net["phones"]:
            rows += [ui.row("Its internet for this PC", ui.label(d["state"], "dim"), sub=d["label"]) for d in net["phones"]]
        else:
            rows.append(ui.row("Its internet for this PC", sub="Switch on “USB tethering” or the hotspot on the phone. This PC then uses it by itself"))
        box.append(ui.group(*rows, title="Your phone"))

    def look(*_):
        def told(st, _error):
            net["phones"] = [{"label": d["label"], "state": "Connected" if d["connected"] else "Not connected"} for d in (st or {}).get("devices", []) if d["kind"] == "phone"]
            draw()
        ui.background(mochi_net.status, done=told)
    signals = [monitor.connect(name, look) for name in ("volume-added", "volume-removed", "mount-added", "mount-removed")]
    app.leave.append(lambda: [monitor.disconnect(s) for s in signals])
    draw()
    look()
    return box
