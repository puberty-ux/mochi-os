"""Files: "Share with Mochi Share" in the menu of files and folders. It lives inside Files, so it takes along as little as possible."""

from gi.repository import Gio, GObject, Nautilus


class MochiShare(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files):
        paths = [f.get_location().get_path() for f in files]
        if not paths or None in paths:                           # not on this PC
            return []
        item = Nautilus.MenuItem(name="MochiShare::share", label="Share with Mochi Share", tip="Other devices get it with their browser")
        item.connect("activate", lambda _item: Gio.Subprocess.new(["mochi-share", *paths], Gio.SubprocessFlags.NONE))
        return [item]
