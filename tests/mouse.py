"""A mouse for tests on a screen without one, plugged in once and for good, like on a real PC.

`wlrctl` plugs a new one in for every single movement and click. A program that is busy at that
moment gets to know the new mouse too late, and the click is lost. This one speaks the Wayland
protocol zwlr_virtual_pointer_v1 itself: a few numbers written to the compositor's socket."""

import os
import socket
import struct
import time

LEFT, RIGHT = 0x110, 0x111


class Mouse:
    def __init__(self, socket_path, wide, high):
        self.wide, self.high = wide, high
        self.wire = socket.socket(socket.AF_UNIX)
        self.wire.settimeout(10)
        self.wire.connect(socket_path)
        self._send(1, 1, struct.pack("I", 2))                     # wl_display.get_registry -> object 2
        self._send(1, 0, struct.pack("I", 3))                     # wl_display.sync -> object 3: "that was all"
        found, heard = {}, b""
        while True:
            heard += self.wire.recv(65536)
            done = False
            while len(heard) >= 8:
                who, what = struct.unpack_from("II", heard)
                size = what >> 16
                if len(heard) < size:
                    break
                if who == 2 and what & 0xFFFF == 0:               # wl_registry.global(name, interface, version)
                    name, length = struct.unpack_from("II", heard, 8)
                    found[heard[16:16 + length - 1].decode()] = name
                done = done or who == 3
                heard = heard[size:]
            if done:
                break
        kind = b"zwlr_virtual_pointer_manager_v1\0"
        words = kind + bytes(-len(kind) % 4)
        self._send(2, 0, struct.pack("II", found[kind[:-1].decode()], len(kind)) + words + struct.pack("II", 1, 4))   # bind -> object 4
        self._send(4, 0, struct.pack("II", 0, 5))                 # create_virtual_pointer(no seat) -> object 5

    def _send(self, who, what, data):
        self.wire.sendall(struct.pack("II", who, (len(data) + 8) << 16 | what) + data)

    @staticmethod
    def _now():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(self, x, y):
        self._send(5, 1, struct.pack("5I", self._now(), int(x), int(y), self.wide, self.high))
        self._send(5, 4, b"")

    def press(self, down, button=LEFT):
        self._send(5, 2, struct.pack("3I", self._now(), button, int(down)))
        self._send(5, 4, b"")

    def click(self, x, y, button=LEFT):
        """There, a moment's rest, down and up, as a hand does it."""
        self.move(x, y)
        time.sleep(.1)
        self.press(True, button)
        time.sleep(.05)
        self.press(False, button)


def on_screen(env, wide, high):
    return Mouse(os.path.join(env["XDG_RUNTIME_DIR"], env["WAYLAND_DISPLAY"]), wide, high)
