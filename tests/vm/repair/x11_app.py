#!/usr/bin/python3
"""An X11 program with one window, a menu and a hint, as they have been written for thirty years.  x11_app.py [SECONDS]

The menu and the hint are little windows of their own that ask the window manager to keep out ("override redirect"), and
say what they are. Hyprland lists all three alike."""

import ctypes
import sys
import time

x = ctypes.CDLL("libX11.so.6")
x.XOpenDisplay.restype = ctypes.c_void_p
x.XInternAtom.restype = ctypes.c_ulong
x.XCreateWindow.restype = x.XCreateSimpleWindow.restype = x.XDefaultRootWindow.restype = ctypes.c_ulong
seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20
display = ctypes.c_void_p(x.XOpenDisplay(None))
if not display:
    sys.exit("no X11 here")
root = ctypes.c_ulong(x.XDefaultRootWindow(display))
ATOM, STRING = 4, 31


def atom(name):
    return x.XInternAtom(display, name.encode(), 0)


def tell(window, name, kind, size, data, count):
    x.XChangeProperty(display, window, ctypes.c_ulong(atom(name)), ctypes.c_ulong(kind), size, 0, data, count)


def make(title, kind, at, size, colour, aside):
    window = ctypes.c_ulong(x.XCreateSimpleWindow(display, root, *at, *size, 0, ctypes.c_ulong(0), ctypes.c_ulong(colour)))
    tell(window, "WM_CLASS", STRING, 8, b"old-program\0Old-program\0", 24)
    tell(window, "WM_NAME", STRING, 8, title.encode(), len(title))
    tell(window, "_NET_WM_WINDOW_TYPE", ATOM, 32, (ctypes.c_ulong * 1)(atom("_NET_WM_WINDOW_TYPE_" + kind)), 1)
    if aside:
        class Attributes(ctypes.Structure):
            _fields_ = [("a", ctypes.c_ulong * 4), ("b", ctypes.c_int * 3), ("c", ctypes.c_ulong * 2), ("d", ctypes.c_int),
                        ("e", ctypes.c_long * 2), ("override_redirect", ctypes.c_int), ("f", ctypes.c_ulong * 2)]
        wish = Attributes(override_redirect=1)
        x.XChangeWindowAttributes(display, window, ctypes.c_ulong(1 << 9), ctypes.byref(wish))
    x.XMapRaised(display, window)
    x.XSync(display, 0)
    return window


make("Old program", "NORMAL", (300, 200), (480, 320), 0x6f8f7f, False)
time.sleep(1)
make("a menu", "POPUP_MENU", (340, 260), (160, 200), 0xf0f0f0, True)
make("a hint", "TOOLTIP", (520, 300), (150, 26), 0xffffd0, True)
time.sleep(seconds)
