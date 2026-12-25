"""A picture of one window, as its app drew it (no round corners, shadow or glass), also when nobody can see it.

The compositor gives it through Wayland's ext-image-copy-capture. This module asks for it itself, over a small
connection of its own. That is a little faster than starting grim, and there is nothing to unpack. And when it is
refused because the window has another size by now, it is asked again; grim 1.5 crashes there.

Meant for a worker thread. take(ID) needs the window's stable id (hyprctl clients: stableId)."""

import mmap
import os
import select
import time

from pywayland.client import Display
from pywayland.protocol.ext_foreign_toplevel_list_v1 import ExtForeignToplevelHandleV1, ExtForeignToplevelListV1
from pywayland.protocol.ext_image_capture_source_v1 import ExtForeignToplevelImageCaptureSourceManagerV1
from pywayland.protocol.ext_image_copy_capture_v1 import ExtImageCopyCaptureManagerV1
from pywayland.protocol.wayland import WlShm

# What a Wayland format is called in GTK (Gdk.MemoryFormat), the best first.
FORMATS = ((WlShm.format.argb8888.value, "B8G8R8A8_PREMULTIPLIED"), (WlShm.format.xrgb8888.value, "B8G8R8X8"))
REASONS = {0: "for no reason", 1: "another size by now", 2: "it is gone"}
WANTED = {i.name: i for i in (WlShm, ExtForeignToplevelListV1, ExtForeignToplevelImageCaptureSourceManagerV1, ExtImageCopyCaptureManagerV1)}


class NoPicture(Exception):
    pass


class Camera:
    """One connection, for one picture."""

    def __init__(self, patience):
        self.until = time.monotonic() + patience
        self.display = Display()
        self.display.connect()
        self.parts, self.windows = {}, {}
        # Messages that bring a new object: the library leaves them undone (0.4.17, as in mochi_labwc.py).
        ExtForeignToplevelListV1.events[0].c_to_arguments = lambda raw: [
            ExtForeignToplevelHandleV1.proxy_class(raw[0].o, self.display)]
        registry = self.display.get_registry()
        registry.dispatcher["global"] = self._found
        self._answers()
        if len(self.parts) < len(WANTED):
            raise NoPicture("this compositor gives no pictures of windows")
        self.parts[ExtForeignToplevelListV1.name].dispatcher["toplevel"] = self._window
        self._answers()                     # the windows …
        self._answers()                     # … and what they are called

    def _found(self, registry, number, name, version):
        if name in WANTED:
            self.parts[name] = registry.bind(number, WANTED[name], min(version, WANTED[name].version))

    def _window(self, _list, handle):
        handle.dispatcher["identifier"] = lambda h, text: self.windows.__setitem__(text, h)

    # ---- listening, but not forever
    def _wait(self, there):
        while not there():
            self.display.flush()
            left = self.until - time.monotonic()
            if left <= 0 or not select.select([self.display.get_fd()], [], [], left)[0]:
                raise NoPicture("the compositor takes too long")
            self.display.read()
            self.display.dispatch()

    def _answers(self):
        """Everything asked so far is answered."""
        said = []
        call = self.display.sync()
        call.dispatcher["done"] = lambda *_: said.append(1)
        self._wait(lambda: said)

    # ---- the picture
    def picture(self, window, hold=None):
        """(width, height, bytes in a row, Gdk.MemoryFormat's name, the bytes)"""
        handle = self.windows.get(window)
        if handle is None:
            raise NoPicture(f"no window has the id {window}")
        refused = []
        while True:
            found = self._sit(handle, refused)
            if found is not None:
                return found
            if time.monotonic() > self.until:
                raise NoPicture(f"refused {len(refused)} times: {', '.join(refused[:3])} … {refused[-1]}")
            if hold and len(refused) == 1:
                hold()
            time.sleep(.004)

    def _sit(self, handle, refused):
        """One try: None when it was refused, for example because the window has another size by now."""
        source = self.parts[ExtForeignToplevelImageCaptureSourceManagerV1.name].create_source(handle)
        session = self.parts[ExtImageCopyCaptureManagerV1.name].create_session(source, 0)
        size, formats, news = [0, 0], [], []
        session.dispatcher["buffer_size"] = lambda _s, w, h: size.__setitem__(slice(None), [w, h])
        session.dispatcher["shm_format"] = lambda _s, f: formats.append(int(f))
        session.dispatcher["done"] = lambda _s: news.append("done")
        session.dispatcher["stopped"] = lambda _s: news.append("stopped")
        self._wait(lambda: news)
        (wide, high), form = size, next(((number, name) for number, name in FORMATS if number in formats), None)
        if "stopped" in news or not wide or not high:
            raise NoPicture("the window is gone")
        if form is None:
            raise NoPicture(f"only in formats that are not known here: {formats}")
        data = self._shoot(session, wide, high, form[0])
        session.destroy()
        source.destroy()
        if isinstance(data, bytes):
            return wide, high, wide * 4, form[1], data
        refused.append(f"{wide}x{high} {REASONS.get(data, data)}")
        return None

    def _shoot(self, session, wide, high, number):
        """The bytes, or why they were refused."""
        fd = os.memfd_create("mochi-still", os.MFD_CLOEXEC)
        try:
            os.ftruncate(fd, wide * high * 4)
            pool = self.parts[WlShm.name].create_pool(fd, wide * high * 4)
            buffer = pool.create_buffer(0, wide, high, wide * 4, number)
            frame, end = session.create_frame(), []
            frame.dispatcher["ready"] = lambda _f: end.append(None)
            frame.dispatcher["failed"] = lambda _f, reason: end.append(int(reason))
            frame.attach_buffer(buffer)
            frame.damage_buffer(0, 0, wide, high)
            frame.capture()
            self._wait(lambda: end)
            for thing in (frame, buffer, pool):
                thing.destroy()
            if end[0] is not None:
                return end[0]
            with mmap.mmap(fd, wide * high * 4, prot=mmap.PROT_READ) as room:
                return room[:]
        finally:
            os.close(fd)

    def close(self):
        self.display.disconnect()


def take(window, patience=.4, hold=None):
    """hold(): called after the first refusal. Whoever can do something against a window that keeps growing does it there."""
    camera = Camera(patience)
    try:
        return camera.picture(window, hold)
    finally:
        camera.close()


def windows(patience=.4):
    """The ids of everything that is a window for people. (Hyprland's own list has an X11 app's hints and menus, too.)"""
    camera = Camera(patience)
    try:
        return set(camera.windows)
    finally:
        camera.close()
