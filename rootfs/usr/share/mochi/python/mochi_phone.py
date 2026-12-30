"""Phones and cameras on a cable: which ones are plugged in, and where their files are.

GVfs does the work (gvfs-mtp for Android, gvfs-afc for iPhones, gvfs-gphoto2 for cameras); whoever opens the place sees it in Files."""

from gi.repository import Gio

KINDS = {"mtp": "Android phone or tablet", "afc": "iPhone or iPad", "gphoto2": "Camera, or the photos of a phone"}
HOW = "Plug it in, unlock it, and choose “File transfer” on its screen. An iPhone asks “Trust This Computer?”: say yes."


def describe(name, uri):
    """{"name", "kind", "says", "uri"} for a place that belongs to a phone, else None."""
    kind = uri.split("://")[0]
    if kind not in KINDS:
        return None
    return {"name": " ".join(name.replace("_", " ").split()) or KINDS[kind], "kind": kind, "says": KINDS[kind], "uri": uri}


def plugged(monitor=None):
    """What is on a cable now. An iPhone has two places, its photos and the files of its apps: the photos come first."""
    monitor = monitor or Gio.VolumeMonitor.get()
    found = {}
    for volume in monitor.get_volumes():
        root = volume.get_activation_root()
        said = describe(volume.get_name() or "", root.get_uri()) if root else None
        if said:
            found[said["uri"]] = said
    for mount in monitor.get_mounts():                           # some are only seen when they are open already
        said = None if mount.is_shadowed() else describe(mount.get_name() or "", mount.get_root().get_uri())
        if said and said["uri"] not in found:
            found[said["uri"]] = said
    return sorted(found.values(), key=lambda p: (p["name"], p["kind"] == "afc"))
