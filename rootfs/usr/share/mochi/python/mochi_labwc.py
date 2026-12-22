"""Windows and workspaces in the safe session (labwc).

labwc can't be asked things the way Hyprland can, but it speaks two Wayland
protocols made for bars and docks: wlr-foreign-toplevel-management (windows) and
ext-workspace. This module keeps its own small connection for them, reads it on
the GLib main loop, and offers the same function names and the same plain data
as mochi_hypr, so the shell treats both alike.

What these protocols can't do isn't pretended: there is no tile, float, "move to
workspace", window position or picture here, and the shell greys those out.
"""

import itertools
import struct

from gi.repository import GLib
from pywayland.client import Display
from pywayland.protocol.wayland import WlOutput, WlSeat, WlSurface
from pywayland.protocol_core import Argument, ArgumentType, Global, Interface, Proxy, Resource


# ---------------------------------------------------------------- the two protocols
# wlr-foreign-toplevel-management-unstable-v1 version 3 (Copyright 2018 Ilia
# Bozhinov) and ext-workspace-v1 (Copyright 2019 Christopher Billington, 2020
# Ilia Bozhinov, 2022 Victoria Brekenfeld), both under the HPND licence: use,
# copying, change and distribution are granted without fee. Written out here
# because the Python library lacks the first, and its copy of the second can't
# be imported (0.4.17). Order matters: it is each message's number.
class Toplevel(Interface):
    name, version = "zwlr_foreign_toplevel_handle_v1", 3


class Toplevels(Interface):
    name, version = "zwlr_foreign_toplevel_manager_v1", 3


class Space(Interface):
    name, version = "ext_workspace_handle_v1", 1


class SpaceGroup(Interface):
    name, version = "ext_workspace_group_handle_v1", 1


class Spaces(Interface):
    name, version = "ext_workspace_manager_v1", 1


def _message(kind, name, *arguments, since=None):
    def method(self, *_args):
        raise NotImplementedError
    method.__name__ = name
    kind(*arguments, version=since)(method)


def _describe():
    text, whole, bits, block = (Argument(getattr(ArgumentType, k)) for k in ("String", "Int", "Uint", "Array"))

    def thing(interface, **extra):
        return Argument(ArgumentType.Object, interface=interface, **extra)

    def new(interface):
        return Argument(ArgumentType.NewId, interface=interface)
    talk = {
        Toplevel: ([("set_maximized",), ("unset_maximized",), ("set_minimized",), ("unset_minimized",),
                    ("activate", thing(WlSeat)), ("close",),
                    ("set_rectangle", thing(WlSurface), whole, whole, whole, whole), ("destroy",),
                    ("set_fullscreen", thing(WlOutput, nullable=True)), ("unset_fullscreen",)],
                   [("title", text), ("app_id", text), ("output_enter", thing(WlOutput)),
                    ("output_leave", thing(WlOutput)), ("state", block), ("done",), ("closed",),
                    ("parent", thing(Toplevel, nullable=True))]),
        Toplevels: ([("stop",)], [("toplevel", new(Toplevel)), ("finished",)]),
        Space: ([("destroy",), ("activate",), ("deactivate",), ("assign", thing(SpaceGroup)), ("remove",)],
                [("id", text), ("name", text), ("coordinates", block), ("state", bits), ("capabilities", bits),
                 ("removed",)]),
        SpaceGroup: ([("create_workspace", text), ("destroy",)],
                     [("capabilities", bits), ("output_enter", thing(WlOutput)), ("output_leave", thing(WlOutput)),
                      ("workspace_enter", thing(Space)), ("workspace_leave", thing(Space)), ("removed",)]),
        Spaces: ([("commit",), ("stop",)],
                 [("workspace_group", new(SpaceGroup)), ("workspace", new(Space)), ("done",), ("finished",)]),
    }
    since = {"set_fullscreen": 2, "unset_fullscreen": 2, "parent": 3}
    for interface, (requests, events) in talk.items():
        for kind, messages in ((interface.request, requests), (interface.event, events)):
            for name, *arguments in messages:
                _message(kind, name, *arguments, since=since.get(name))
    for interface in talk:
        interface._gen_c()
        for what, base in (("proxy", Proxy), ("resource", Resource), ("global", Global)):
            setattr(interface, what + "_class", type(interface.__name__ + what.title(), (base,), {"interface": interface}))


_describe()
MAXIMISED, MINIMISED, ACTIVE, FULLSCREEN = range(4)          # numbers in a window's "state"


def ask(proxy, request, *arguments):
    """Send one request to a window, a workspace or their manager."""
    names = [m.name for m in type(proxy).interface.requests]
    proxy._marshal(names.index(request), *arguments)


class LabwcError(Exception):
    pass


class Windows:
    """The live list. `changed()` is called on the main loop after every change."""

    def __init__(self, changed):
        self.changed = changed
        self.windows = {}              # address -> dict of what labwc said
        self.spaces = {}               # workspace proxy -> {"name", "active", "order"}
        self.count = itertools.count(1)
        self.turn = itertools.count(1)
        self.seat = self.manager = self.workspaces = None
        self.pending = 0
        self.groups = []
        self.display = Display()
        self.display.connect()
        for message, interface in ((Toplevels.events[0], Toplevel), (Spaces.events[0], SpaceGroup),
                                   (Spaces.events[1], Space)):
            message.c_to_arguments = self._fresh(interface)
        registry = self.display.get_registry()
        registry.dispatcher["global"] = self._found
        self.registry = registry
        self.display.roundtrip()
        self.display.roundtrip()
        if self.manager is None:
            self.display.disconnect()
            raise LabwcError("this compositor doesn't share its window list")
        self.watch = GLib.io_add_watch(self.display.get_fd(), GLib.PRIORITY_DEFAULT,
                                       GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR, self._readable)

    def _fresh(self, interface):
        """Messages that bring a new object: the library leaves them undone (0.4.17).
        libwayland has made the object already, so it only needs its Python side."""
        return lambda raw: [interface.proxy_class(raw[0].o, self.display)]

    def _found(self, registry, number, name, version):
        if name == Toplevels.name:
            self.manager = registry.bind(number, Toplevels, min(version, 3))
            self.manager.dispatcher["toplevel"] = self._window
        elif name == "wl_seat" and self.seat is None:
            self.seat = registry.bind(number, WlSeat, 1)
        elif name == Spaces.name:
            self.workspaces = registry.bind(number, Spaces, 1)
            self.workspaces.dispatcher["workspace"] = self._space
            self.workspaces.dispatcher["workspace_group"] = lambda _p, group: self.groups.append(group)
            self.workspaces.dispatcher["done"] = lambda _p: self._tell()

    def _readable(self, _fd, condition):
        if condition & (GLib.IOCondition.HUP | GLib.IOCondition.ERR):
            return False                       # labwc is gone, and so is the session
        try:
            self.display.read()
            self.display.dispatch(block=False)
            self.display.flush()
        except RuntimeError:
            return False
        return True

    def _tell(self):
        """One call after a burst of changes."""
        if not self.pending:
            self.pending = GLib.timeout_add(30, self._fire)

    def _fire(self):
        self.pending = 0
        self.changed()
        return False

    # ---- what labwc tells us
    def _window(self, _manager, handle):
        address = f"w{next(self.count)}"
        w = {"handle": handle, "title": "", "class": "", "states": set(), "used": 0}
        self.windows[address] = w

        def closed(_h):
            self.windows.pop(address, None)
            ask(handle, "destroy")
            handle._destroy()
            self._tell()

        def state(_h, raw):
            data = bytes(raw)
            w["states"] = set(struct.unpack(f"={len(data) // 4}I", data[:len(data) // 4 * 4]))
            if ACTIVE in w["states"]:
                w["used"] = next(self.turn)
        d = handle.dispatcher
        d["title"] = lambda _h, text: w.update(title=text)
        d["app_id"] = lambda _h, text: w.update({"class": text})
        d["state"] = state
        d["done"] = lambda _h: self._tell()
        d["closed"] = closed

    def _space(self, _manager, space):
        s = {"name": "", "active": False, "order": len(self.spaces)}
        self.spaces[space] = s
        d = space.dispatcher
        d["name"] = lambda _s, text: s.update(name=text)
        d["state"] = lambda _s, bits: s.update(active=bool(bits & 1))
        d["removed"] = lambda _s: (self.spaces.pop(space, None), self._tell())

    # ---- the same answers as mochi_hypr
    def _ordered(self):
        return sorted(self.spaces.items(), key=lambda item: item[1]["order"])

    def active_space(self):
        return next((n for n, (_p, s) in enumerate(self._ordered(), 1) if s["active"]), 1)

    def state(self):
        here = self.active_space()
        recent = sorted(self.windows, key=lambda a: -self.windows[a]["used"])
        clients = []
        for address, w in self.windows.items():
            if not w["class"] and not w["title"]:
                continue
            clients.append({"address": address, "class": w["class"], "title": w["title"], "pid": 0, "workspace": here,
                            "focus": recent.index(address), "rect": (0, 0, 0, 0), "floating": True,
                            "fullscreen": FULLSCREEN in w["states"], "monitor": 0,
                            "minimised": MINIMISED in w["states"], "id": ""})
        active = next((c for c in clients if ACTIVE in self.windows[c["address"]]["states"]), None)
        spaces = [{"id": n, "name": s["name"], "windows": 0, "monitor": ""}
                  for n, (_p, s) in enumerate(self._ordered(), 1)]
        return {"available": True, "clients": clients, "workspaces": spaces, "active": active, "active_ws": here,
                "monitors": []}

    # ---- doing things
    def _send(self, address, request, *arguments):
        w = self.windows.get(address)
        if w is None:
            raise LabwcError("That window is gone")
        ask(w["handle"], request, *arguments)
        self.display.flush()

    def focus_window(self, address):
        self._send(address, "unset_minimized")
        self._send(address, "activate", self.seat)

    def close_window(self, address):
        self._send(address, "close")

    def minimise(self, address):
        self._send(address, "set_minimized")

    def restore(self, address, _workspace=None):
        self.focus_window(address)

    def fullscreen(self, address):
        if FULLSCREEN in self.windows.get(address, {"states": ()})["states"]:
            self._send(address, "unset_fullscreen")
        else:
            self._send(address, "set_fullscreen", None)

    def focus_workspace(self, number):
        spaces = self._ordered()
        if not 1 <= number <= len(spaces):
            raise LabwcError(f"There is no workspace {number}")
        ask(spaces[number - 1][0], "activate")
        ask(self.workspaces, "commit")
        self.display.flush()

    def step_workspace(self, step):
        count = len(self.spaces)
        if count:
            self.focus_workspace((self.active_space() - 1 + step) % count + 1)
