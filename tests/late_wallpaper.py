"""For tests/test_shell_ui.py: on a slow start the glass of the bar is drawn before the desktop behind it
has a size. It has to fill itself as soon as that is there. Prints the colour in its middle."""
import os
import sys

sys.path.insert(0, os.environ["MOCHI_PYDIR"])
import mochishell.common  # noqa: E402, F401  (chooses the versions of GTK and its friends)
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402
from mochishell.desktop import Backdrop, Frost  # noqa: E402


def plain(colour):
    picture = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 40)
    picture.fill(colour)
    return Gdk.Texture.new_for_pixbuf(picture)


def run(app):
    picture = Backdrop()
    frost = Frost(picture)
    frost.set_size_request(200, 40)
    Gtk.ApplicationWindow(application=app, child=frost).present()
    picture.show(plain(0xffffffff), plain(0xff0000ff), 0, 0)      # white, and its soft copy: red

    def desktop_comes():
        print("width of the picture until now:", picture.get_width())
        Gtk.ApplicationWindow(application=app, child=picture, default_width=400, default_height=250).present()
        GLib.timeout_add(900, look)
        return False

    def look():
        snapshot = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(frost).snapshot(snapshot, 200, 40)
        node = snapshot.to_node()
        if node is None or not node.get_bounds().get_width():
            print("the glass is empty")
        else:
            take = Gdk.TextureDownloader.new(frost.get_native().get_renderer().render_texture(node, None))
            take.set_format(Gdk.MemoryFormat.R8G8B8A8)
            data, line = take.download_bytes()
            print("the glass shows", *data.get_data()[20 * line + 400:20 * line + 403])
        app.quit()
        return False
    GLib.timeout_add(900, desktop_comes)


app = Gtk.Application(application_id="org.mochi.Late")
app.connect("activate", run)
app.run([])
