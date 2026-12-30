#!/usr/bin/python3
"""Minimised windows come back to where they were: Mochi's windows.lua in a pretend Hyprland (windows_sim.lua).

Run with the Lua library that Hyprland itself uses; no Hyprland, no screen.
"""

import ctypes
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "../rootfs/usr/share/mochi/hypr/windows.lua")


class Lua:
    """Just enough of Lua's C interface to load a file and call a function with texts and numbers."""

    def __init__(self):
        lib = ctypes.CDLL("liblua-5.5.so")
        state, text, whole = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
        for name, result, arguments in (
                ("luaL_newstate", state, []), ("luaL_openselectedlibs", None, [state, whole, whole]),
                ("luaL_loadfilex", whole, [state, text, text]), ("lua_getglobal", whole, [state, text]),
                ("lua_pushstring", text, [state, text]), ("lua_pushinteger", None, [state, ctypes.c_longlong]),
                ("lua_pcallk", whole, [state, whole, whole, whole, ctypes.c_ssize_t, ctypes.c_void_p]),
                ("lua_tolstring", text, [state, whole, ctypes.c_void_p]), ("lua_settop", None, [state, whole]),
                ("lua_close", None, [state])):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = result, arguments
        self.lib, self.state = lib, lib.luaL_newstate()
        lib.luaL_openselectedlibs(self.state, ~0, 0)

    def _call(self, arguments, results):
        if self.lib.lua_pcallk(self.state, arguments, results, 0, 0, None):
            raise RuntimeError(self.lib.lua_tolstring(self.state, -1, None).decode())

    def file(self, path):
        if self.lib.luaL_loadfilex(self.state, path.encode(), None):
            raise RuntimeError(self.lib.lua_tolstring(self.state, -1, None).decode())
        self._call(0, 0)

    def call(self, name, *arguments):
        self.lib.lua_getglobal(self.state, name.encode())
        for a in arguments:
            if isinstance(a, int):
                self.lib.lua_pushinteger(self.state, a)
            else:
                self.lib.lua_pushstring(self.state, a.encode())
        self._call(len(arguments), 1)
        said = self.lib.lua_tolstring(self.state, -1, None)
        self.lib.lua_settop(self.state, 0)
        return said.decode()


class WindowTests(unittest.TestCase):
    def test_windows_come_back(self):
        lua = Lua()
        lua.file(os.path.join(HERE, "windows_sim.lua"))
        report = lua.call("run", FILE, int(os.environ.get("SEED", 20261224)))
        if "-v" in sys.argv:
            print(report)
        bad = [line for line in report.split("\n") if not line.startswith("ok ")]
        self.assertEqual(bad, [])
        self.assertGreater(len(report.split("\n")), 60)


if __name__ == "__main__":
    unittest.main()
