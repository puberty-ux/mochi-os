"""The part about phones on Settings > Bluetooth & Devices: files without a cable, files over it, and the phone's internet for this PC."""

from gi.repository import Gio, GLib

import mochi_net
import mochi_phone
import mochi_ui as ui

from .system import start


def phones(app):
    """A sheet that follows the cable: it changes when a phone is plugged in or taken out, and when its internet comes and goes."""
    box = ui.box(vertical=True)
    monitor = Gio.VolumeMonitor.get()
    net = {"phones": [], "soon": 0}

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

    def look():
        def told(st, _error):
            net["phones"] = [{"label": d["label"], "state": d["state_text"].capitalize()} for d in (st or {}).get("devices", []) if d["kind"] == "phone"]
            draw()
        net["soon"] = 0
        ui.background(mochi_net.status, done=told)

    def soon(*_):                                                # they come in bunches
        net["soon"] = net["soon"] or GLib.timeout_add(300, look)
    signals = [monitor.connect(name, soon) for name in ("volume-added", "volume-removed", "mount-added", "mount-removed")]
    deaf = mochi_net.listen(soon)

    def leave():
        deaf()
        for s in signals:
            monitor.disconnect(s)
        if net["soon"]:
            GLib.source_remove(net["soon"])
    app.leave.append(leave)
    draw()
    look()
    return box
