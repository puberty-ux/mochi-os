#!/usr/bin/python3
"""Mochi Glass tests: everything the desktop's look is made of, without a screen.

  theme       every look, palette and wallpaper keeps small text readable; every
              glass setting changes what it says it changes
  prefs       old settings files are translated, bad ones survive, two programs
              writing at once lose nothing
  icons       every symbol used anywhere exists as a file
  wallpaper   gallery, drawing to size, screens, workspaces, daily and timed
  files       what Mochi writes for Hyprland, mako, the lock screens, fuzzel, GTK
  calendar    Evolution's files, with repeating events
  the rest    file search, Settings pages, the weather helper's words
"""

import datetime
import importlib.machinery
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARE = os.path.join(ROOT, "rootfs/usr/share/mochi")
PY = os.path.join(SHARE, "python")
sys.path.insert(0, PY)
os.environ["MOCHI_WALLPAPERS"] = os.path.join(SHARE, "wallpapers")
TMP = tempfile.mkdtemp(prefix="mochi-look-")
for key in ("CONFIG", "DATA", "CACHE"):
    os.environ[f"XDG_{key}_HOME"] = os.path.join(TMP, key.lower())
os.environ.pop("MOCHI_GLASS", None)      # what this PC's graphics card needs doesn't matter here

import mochi_calendar  # noqa: E402
import mochi_files  # noqa: E402
import mochi_icons  # noqa: E402
import mochi_look  # noqa: E402
import mochi_pages  # noqa: E402
import mochi_prefs  # noqa: E402
import mochi_theme as T  # noqa: E402
import mochi_wallpaper as W  # noqa: E402

SYMBOLS = os.path.join(SHARE, "icons/hicolor/scalable/actions")


def prefs(**changes):
    p = mochi_prefs.clean({})
    p.update(changes)
    return p


def with_look(look, **changes):
    p = prefs(**changes)
    p.update(mochi_prefs.choose_look(p, look))
    return p


def every_look():
    """(name, preferences) for the four looks and all ready palettes."""
    for look in T.LOOKS:
        yield look, with_look(look)
    for key, (_name, custom) in T.PALETTES.items():
        yield key, with_look("custom", custom=custom)


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class ThemeTests(unittest.TestCase):
    def worst(self, part, alpha, backs):
        """Contrast of small text on a panel over the worst place behind it."""
        shines = (0, part["rf"]) if T.luminance(part["fg"]) > .5 else (0,)
        return min(T.contrast(part["fg2"], T.mix(T.over(part["tint"], alpha, b), T.WHITE, s)) for b in backs for s in shines)

    def test_small_text_is_readable_over_anything(self):
        for name, p in every_look():
            t = T.resolve(p)
            for part in ("launcher", "quick", "notifications", "widgets", "menu", "bar", "window"):
                got = self.worst(t.parts[part], t.parts[part]["open_alpha"], (T.BLACK, T.WHITE))
                self.assertGreaterEqual(round(got, 2), T.MIN_TEXT, f"{name}: {part} over any window")

    def test_small_text_is_readable_on_every_wallpaper(self):
        grids = {w["id"]: W.cells(W.render(w["path"], 640, 360)) for w in W.gallery()}
        for name, p in every_look():
            for wid, grid in grids.items():
                wall = W.backdrop([grid])
                t = T.resolve(p, wall=wall)
                for part in ("launcher", "quick", "notifications", "widgets", "bar"):
                    got = self.worst(t.parts[part], t.parts[part]["alpha"], wall(part))
                    self.assertGreaterEqual(round(got, 2), T.MIN_TEXT, f"{name} on {wid}: {part}")

    def test_wallpaper_stays_visible(self):
        """Glass is glass: with the default wallpaper, panels let some of it through."""
        grid = W.cells(W.render(W.file_for("first-light"), 640, 360))
        t = T.resolve(prefs(), wall=W.backdrop([grid]))
        for part in ("bar", "dock", "launcher", "quick", "notifications"):
            self.assertLess(t.parts[part]["alpha"], .85, part)
            self.assertTrue(t.parts[part]["blur"], part)

    def test_accents_are_visible_and_readable(self):
        for name, p in every_look():
            t = T.resolve(p)
            self.assertGreaterEqual(round(T.contrast(t["acc"], t["tint"]), 2), T.MIN_SHAPE, f"{name}: switches on glass")
            self.assertGreaterEqual(round(T.contrast(t["onacc"], t["acc"]), 2), T.MIN_TEXT, f"{name}: text on the accent")
        for accent in [*T.ACCENTS, "#123456", "#fefefe", "#00ff00"]:
            t = T.resolve(with_look("custom", custom={"base": "graphite", "tint": "", "accent": accent}))
            self.assertGreaterEqual(round(T.contrast(t["onacc"], t["acc"]), 2), T.MIN_TEXT, accent)

    def test_shift_and_back(self):
        for base in (.2, .5, .74, .9):
            for amount in (-100, -40, 0, 30, 100):
                self.assertAlmostEqual(T.shift(base, amount), T.shift(base, T.unshift(base, T.shift(base, amount))), 2)
        self.assertEqual(T.shift(.5, 100), 1)
        self.assertEqual(T.shift(.5, -100), 0)

    def test_every_glass_setting_does_something(self):
        plain = T.resolve(prefs())
        names = {"opacity": "wanted", "border": "line", "highlight": "hl", "reflection": "rf", "shadow": "sh"}
        for key, seen in names.items():
            t = T.resolve(prefs(glass={"all": {key: 40}}))
            for part in ("dock", "launcher", "quick", "notifications", "widgets"):
                self.assertGreater(t.parts[part][seen], plain.parts[part][seen], f"{key} on {part}")
        t = T.resolve(prefs(glass={"all": {"radius": 8}}))
        self.assertLess(t.parts["quick"]["r"], plain.parts["quick"]["r"])
        self.assertLess(t.parts["window"]["r"], plain.parts["window"]["r"])

    def test_there_is_always_some_glass(self):
        """0% on a slider is the thinnest glass, not none; the looks themselves stay as designed."""
        base = {"bar": "ba", "dock": "da"}
        for name, p in every_look():
            tok = T.tokens_for(T.look_now(p), p)
            for part in T.PARTS:
                got = [T.resolve(dict(p, glass={"all": {"opacity": a}})).parts[part]["wanted"] for a in (-100, -50, 0, 50, 100)]
                self.assertEqual(got[0], T.THINNEST, f"{name}: {part} at 0%")
                self.assertAlmostEqual(got[2], tok[base.get(part, "pa")], 3, f"{name}: {part} untouched")
                self.assertEqual(got[4], 1, f"{name}: {part} at 100%")
                self.assertEqual(got, sorted(got), f"{name}: {part}: more is more")
        for alpha, shown in ((T.THINNEST, 0), (.05, 0), (1, 1)):
            self.assertEqual(T.solidity(alpha), shown)

    def test_slow_card(self):
        """A graphics card that can't run at full speed: less for Hyprland to soften, the shell's own part stays."""
        wall = W.backdrop([W.cells(W.render(W.file_for("eclipse"), 320, 180))])
        for name, p in every_look():
            full, light = (T.resolve(p, wall=wall, slow=x) for x in (False, True))
            self.assertEqual((full.performance, light.performance), ("premium", "balanced"), name)
            self.assertEqual((full.blur, light.blur, light.soft), (full.soft, T.LIGHT, full.soft), name)
            for part, was in full.parts.items():
                now = light.parts[part]
                self.assertEqual((now["alpha"], now["open_alpha"], now["own"]), (was["alpha"], was["open_alpha"], was["own"]), f"{name}: {part}")
                self.assertGreaterEqual(now["icon_alpha"], was["icon_alpha"], f"{name}: {part}: icons shine through more")
            with mock.patch.dict(os.environ, MOCHI_GLASS="light"):
                self.assertEqual(T.resolve(p).performance, "balanced")
            with mock.patch.dict(os.environ, MOCHI_GLASS="something else"):
                self.assertEqual(T.resolve(p).performance, "premium")
        for chosen in (0, 5, 40):
            t = T.resolve(prefs(blur=chosen), slow=True)
            self.assertEqual((t.blur, t.soft), (chosen, chosen), "a person's own choice wins")
        for mode in T.PERFORMANCE:
            self.assertEqual(T.resolve(prefs(performance=mode), slow=True).performance, mode, "this one, too")
            self.assertEqual(T.resolve(prefs(performance=mode), safe=True).performance, "solid", "safe graphics can't")

    def test_the_four_modes(self):
        """Each asks less of the graphics card than the one before it; colours, shapes and places stay."""
        def lua(t, p):
            return mochi_look.hypr_lua(t, p)
        for name, p in every_look():
            got = {mode: T.resolve(dict(p, performance=mode), slow=False) for mode in T.PERFORMANCE}
            text = {mode: lua(t, dict(p, performance=mode)) for mode, t in got.items()}
            premium, balanced, low, solid = got.values()
            for mode, t in got.items():
                for part, q in t.parts.items():
                    was = premium.parts[part]
                    self.assertEqual([q[k] for k in ("tint", "fg", "fg2", "r", "line", "hl", "rf")], [was[k] for k in ("tint", "fg", "fg2", "r", "line", "hl", "rf")],
                                     f"{name}, {mode}: {part}")
            # Premium is the design.
            self.assertEqual((premium.blur, premium.blur_on, premium.once), (premium.tok["blur"], True, False))
            self.assertTrue(mochi_look.live_overview(premium) and not any(map(mochi_look.live_overview, (balanced, low, solid))))
            # Balanced: a smaller reach, in fewer passes; everything else is the same.
            self.assertEqual(balanced.blur, T.MODERATE)
            self.assertLess(mochi_look.blur_steps(balanced.blur)[1], mochi_look.blur_steps(premium.blur)[1])
            self.assertEqual((balanced.motion, balanced.magnify), (premium.motion, premium.magnify))
            self.assertEqual({k: q["alpha"] for k, q in balanced.parts.items()}, {k: q["alpha"] for k, q in premium.parts.items()})
            self.assertIn("shadow = { enabled = true", text["balanced"])
            # Low resource: glass that shows a kept picture of the wallpaper, so it needn't get more solid over windows.
            self.assertTrue(low.once and low.blur_on and not low.lens)
            self.assertEqual((low.magnify, [q["sh"] for q in low.parts.values()]), (0, [0] * len(low.parts)))
            self.assertLess(T.ms(low, 300), 200, "what moves is quicker")
            for part in ("quick", "launcher", "notifications"):
                self.assertEqual(low.parts[part]["alpha"], premium.parts[part]["alpha"], "still glass")
                self.assertLessEqual(low.parts[part]["open_alpha"], premium.parts[part]["open_alpha"])
            self.assertFalse(low.parts["menu"]["blur"])
            self.assertTrue(low.parts["bar"]["own"] and low.parts["dock"]["own"])
            self.assertIn("xray = true, vibrancy", text["low"])
            self.assertIn("popups = false", text["low"])
            self.assertIn("shadow = { enabled = false", text["low"])
            self.assertNotIn("dim_around = true, ", text["low"].replace("rounding = 30, dim_around = true", ""))
            # The kept picture only where there is glass: every surface that asks for it makes Hyprland renew it.
            pairs = re.findall(r"\}, blur = (\w+), xray = (\w+)", text["low"])
            self.assertEqual({("true", "true"), ("false", "false")}, set(pairs), pairs)
            self.assertNotIn("xray = true", text["premium"] + text["balanced"] + text["solid"])
            self.assertIn("variant = \"kawase\"", lua(T.resolve(dict(p, performance="low", glass_style="lens")), p))
            # Solid: nothing to soften at all.
            self.assertFalse(solid.blur_on)
            self.assertTrue(all(q["alpha"] >= .92 and not q["blur"] and not q["own"] for q in solid.parts.values()), name)
            self.assertEqual((solid.motion, solid.magnify), (premium.motion, premium.magnify))
            self.assertIn("blur = { enabled = false", text["solid"])
        auto = T.resolve(prefs(), slow=False)
        self.assertEqual(lua(auto, prefs()), lua(T.resolve(prefs(performance="premium")), prefs()), "the design unless a card is slow")

    def test_rules_say_everything_every_time(self):
        """Hyprland keeps what a rule said before and a new version doesn't mention."""
        told = {}
        for changes in ({}, *({"performance": mode} for mode in T.PERFORMANCE), {"glass_style": "lens"}, {"dock_autohide": True}, {"reduced_motion": True},
                        {"blur_off": True}, {"glass": {"all": {"blur": False}}}):
            text = mochi_look.hypr_lua(T.resolve(prefs(**changes)), prefs(**changes))
            for name, body in re.findall(r'_rule\(\{ name = "([^"]+)", match = \{.*?\}, (.*?) \}\)', text):
                self.assertEqual(told.setdefault(name, re.findall(r"(\w+) = ", body)), re.findall(r"(\w+) = ", body), f"{name} with {changes}")
        self.assertGreater(len(told), 10)

    def test_who_softens_what(self):
        """The bar and the dock show the soft wallpaper themselves; a dock that hides comes out over windows."""
        def own(**changes):
            t = T.resolve(prefs(**changes))
            return {part for part, p in t.parts.items() if p["own"]}
        self.assertEqual(own(), {"bar", "dock"})
        self.assertEqual(own(dock_autohide=True), {"bar"})
        self.assertEqual(own(glass={"bar": {"blur": False}}), {"dock"})
        for off in ({"blur_off": True}, {"blur": 0}, {"performance": "solid"}):
            self.assertEqual(own(**off), set(), off)

    def test_panels_over_icons(self):
        """Never thinner than over the wallpaper alone, never more solid than over a window."""
        wall = W.backdrop([W.cells(W.render(W.file_for("eclipse"), 320, 180))])
        for name, p in every_look():
            for amount in (-100, 0):
                for blur in (None, 0, 4):
                    t = T.resolve(dict(p, blur=blur, glass={"all": {"opacity": amount}}), wall=wall)
                    for part, q in t.parts.items():
                        self.assertLessEqual(q["alpha"], q["icon_alpha"], f"{name}: {part}")
                        self.assertLessEqual(q["icon_alpha"], q["open_alpha"], f"{name}: {part}")
        shares = [T.left_of_icon(px) for px in (0, 4, 8, 16, 30, 60)]
        self.assertEqual(shares, sorted(shares, reverse=True))
        self.assertEqual(shares[0], 1)
        self.assertLess(T.left_of_icon(30), .5)

    def test_one_part_alone(self):
        plain = T.resolve(prefs())
        t = T.resolve(prefs(glass={"dock": {"opacity": 50, "blur": False}}))
        self.assertGreater(t.parts["dock"]["alpha"], plain.parts["dock"]["alpha"])
        self.assertFalse(t.parts["dock"]["blur"])
        self.assertEqual(t.parts["quick"], plain.parts["quick"], "the other parts keep theirs")

    def test_blur_and_transparency_switches(self):
        self.assertFalse(T.resolve(prefs(blur_off=True)).blur_on)
        self.assertFalse(T.resolve(prefs(blur=0)).blur_on)
        self.assertGreater(T.resolve(prefs(blur_off=True)).parts["quick"]["alpha"],
                           T.resolve(prefs()).parts["quick"]["alpha"] - .001, "without blur panels are more solid")
        for changes in ({"reduce_transparency": True}, {"high_contrast": True}):
            t = T.resolve(prefs(**changes))
            self.assertTrue(all(p["alpha"] >= .92 for p in t.parts.values()), changes)
        self.assertTrue(T.resolve(prefs(high_contrast=True)).parts["quick"]["hard"])

    def test_safe_session_is_solid_and_still(self):
        t = T.resolve(prefs(), safe=True)
        self.assertFalse(t.blur_on)
        self.assertTrue(all(p["alpha"] == 1 and p["sh"] == 0 for p in t.parts.values()))
        self.assertEqual(t.magnify, 0)

    def test_time_and_movement(self):
        t = T.resolve(prefs(motion_speed=2.0, motion_parts={"dock": False}))
        self.assertEqual(T.ms(t, 300), 150)
        self.assertEqual(T.ms(t, 300, "dock"), 0)
        self.assertEqual(t.magnify, 0, "a still dock doesn't magnify")
        self.assertEqual(T.ms(T.resolve(prefs(reduced_motion=True)), 300, "windows"), 0)

    def test_automatic_follows_the_clock(self):
        p = prefs(mode="auto")
        self.assertEqual(T.look_now(p, datetime.datetime(2026, 12, 22, 12)), "pure")
        self.assertEqual(T.look_now(p, datetime.datetime(2026, 12, 22, 22)), "graphite")

    def test_custom_mixes(self):
        t = T.resolve(with_look("custom", custom={"base": "pure", "tint": "green", "accent": "green"}))
        self.assertTrue(t.dark, "a dark glass colour turns the whole look dark")
        self.assertEqual(t["tint"], (12, 40, 36))
        self.assertEqual(t.icons, "accent")
        t = T.resolve(with_look("custom", custom={"base": "graphite", "tint": "#e4dcfb", "accent": ""}))
        self.assertFalse(t.dark)


class PrefsTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(mochi_prefs.path()):
            os.remove(mochi_prefs.path())

    def test_phase_3_file_is_translated(self):
        old = {"theme": "dark", "dock_size": 56, "dock_autohide": True, "reduced_motion": True, "favourites": [],
               "pinned": ["org.gnome.Nautilus", "org.mochi.AI"], "recent": ["foot"], "night_light": True,
               "wallpaper": "/home/me/cat.jpg", "terminal_tips": False, "welcome_done": True}
        write(mochi_prefs.path(), json.dumps(old))
        p = mochi_prefs.load()
        self.assertEqual((p["mode"], p["dock_size"], p["dock_autohide"], p["reduced_motion"]), ("dark", 60, True, True))
        self.assertEqual(p["pinned"], old["pinned"])
        self.assertEqual(p["favourites"], mochi_prefs.DEFAULT_FAVOURITES)
        self.assertEqual((p["wallpaper"], p["pictures"]), ("/home/me/cat.jpg", ["/home/me/cat.jpg"]))
        self.assertTrue(p["night_light"] and p["welcome_done"] and not p["terminal_tips"])

    def test_untouched_phase_3_dock_gets_the_new_apps(self):
        write(mochi_prefs.path(), json.dumps({"theme": "light", "pinned": mochi_prefs.OLD_PINNED, "dock_size": 48}))
        p = mochi_prefs.load()
        self.assertEqual(p["pinned"], mochi_prefs.DEFAULT_PINNED)
        self.assertEqual(p["dock_size"], 52)

    def test_wrong_values_fall_back_one_by_one(self):
        bad = {"version": 2, "mode": "neon", "dock_size": 999, "pinned": "nope", "glass": {"dock": {"opacity": "x"}},
               "bar_left": ["menu", "nonsense"], "wallpaper_times": [["25:00", "x"]], "motion_speed": True,
               "dock_gap": 14, "unknown": 1}
        write(mochi_prefs.path(), json.dumps(bad))
        p = mochi_prefs.load()
        for key in ("mode", "dock_size", "pinned", "glass", "bar_left", "wallpaper_times", "motion_speed"):
            self.assertEqual(p[key], mochi_prefs.DEFAULTS[key], key)
        self.assertEqual(p["dock_gap"], 14, "the good value next to them is kept")
        write(mochi_prefs.path(), "{ broken")
        self.assertEqual(mochi_prefs.load()["mode"], "light")

    def test_a_module_sits_in_one_place(self):
        for old, now in (({"low_resource": True}, "low"), ({"low_resource": False}, "auto"), ({}, "auto"),
                         ({"low_resource": True, "performance": "solid"}, "solid"), ({"performance": "turbo"}, "auto")):
            p = mochi_prefs.clean({"version": 2, **old})
            self.assertEqual((p["performance"], "low_resource" in p), (now, False), "the switch from before there were four modes")
        p = mochi_prefs.clean({"version": 2, "bar_middle": ["clock", "workspaces"]})
        self.assertIn("clock", p["bar_middle"])
        self.assertNotIn("clock", p["bar_right"])

    def test_restore_defaults_of_one_page(self):
        mochi_prefs.update(dock_size=70, dock_position="left", mode="dark")
        self.assertTrue(mochi_prefs.changed(mochi_prefs.load(), "dock"))
        p = mochi_prefs.restore("dock")
        self.assertEqual((p["dock_size"], p["dock_position"]), (52, "bottom"))
        self.assertEqual(p["mode"], "dark", "other pages stay as they are")
        self.assertFalse(mochi_prefs.changed(p, "dock"))
        for page in mochi_prefs.PAGES:
            self.assertTrue(any(s[2] == page for s in mochi_prefs.SCHEMA.values()), page)

    def test_defaults_are_valid_and_unknown_keys_are_refused(self):
        for key, (default, check, _page) in mochi_prefs.SCHEMA.items():
            self.assertTrue(check(default), key)
        with self.assertRaises(KeyError):
            mochi_prefs.update(theme="dark")

    def test_two_programs_at_once(self):
        """The shell and Settings write the same file: nothing gets lost."""
        code = ("import sys; sys.path.insert(0, %r); import mochi_prefs\n"
                "for i in range(25): mochi_prefs.update(**{sys.argv[1]: i + 30 if sys.argv[1] != 'dock_gap' else 2 + i %% 20})" % PY)
        jobs = [subprocess.Popen([sys.executable, "-c", code, key]) for key in ("wallpaper_dim", "wallpaper_blur", "dock_gap")]
        self.assertEqual([j.wait(60) for j in jobs], [0, 0, 0])
        p = mochi_prefs.load()
        self.assertEqual((p["wallpaper_dim"], p["wallpaper_blur"], p["dock_gap"]), (54, 54, 6))

    def test_choosing_looks(self):
        p = prefs()
        self.assertEqual(mochi_prefs.choose_look(p, "graphite"), {"look_dark": "graphite", "mode": "dark"})
        self.assertEqual(mochi_prefs.choose_look(p, "silver"), {"look_light": "silver"})
        p["keep_wallpaper"] = False
        self.assertEqual(mochi_prefs.choose_look(p, "colour")["wallpaper"], "first-light-dusk")

    def test_customising_starts_from_today(self):
        c = mochi_prefs.customise(prefs(), accent="blue")
        self.assertEqual(c["custom"], {"base": "pure", "tint": "", "accent": "blue"})
        self.assertEqual(c["look_light"], "custom")
        self.assertNotIn("wallpaper", c, "the wallpaper stays")
        p = prefs()
        p.update(c)
        again = mochi_prefs.customise(p, tint="green")
        self.assertEqual(again["custom"], {"base": "pure", "tint": "green", "accent": "blue"}, "choices add up")


class IconTests(unittest.TestCase):
    def exists(self, name, line=False):
        path = os.path.join(SYMBOLS, mochi_icons.symbol(name, line) + ".svg")
        self.assertTrue(os.path.isfile(path), f"missing symbol: {os.path.basename(path)}")

    def test_tables(self):
        for symbol, *_rest in (*mochi_icons.APPS.values(), *mochi_icons.EXTRA.values()):
            self.exists(symbol)
        for symbol in mochi_icons.CHOICES:
            self.exists(symbol)
        for page in (*mochi_pages.PAGES, *mochi_pages.GROUPS):
            self.exists(page[2])

    def test_every_symbol_in_the_code(self):
        """Names written in the shell's code, whatever helper they go to."""
        calls = re.compile(r'\b(?:icon|icon_button|set_icon|_status|_state|_show|show|Symbol|Net|picture)\(\s*(?:[\w.\[\]"]+\.get_child\(\), |[\w.]+, )?"([a-z][a-z0-9-]+)"')
        named = re.compile(r'\b(?:Item|Tile|act)\(\s*(?:f?"[^"]*"(?: if [^,]+ else f?"[^"]*")?),\s*"([a-z][a-z0-9-]+)"')
        found = set()
        for folder in (PY, os.path.join(PY, "mochishell"), os.path.join(ROOT, "rootfs/usr/bin")):
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if os.path.isfile(path) and (name.endswith(".py") or name in ("mochi-settings",)):
                    text = read(path)
                    found |= set(calls.findall(text)) | set(named.findall(text))
        self.assertGreater(len(found), 40)
        for name in sorted(found):
            if not name.endswith("-symbolic"):         # GNOME's own icon names, used by apps
                self.exists(name)

    def test_icon_files_are_fresh(self):
        res = subprocess.run([sys.executable, os.path.join(ROOT, "artwork/icons/build-tiles.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr + "Run artwork/icons/build-tiles.py")

    def test_symbols_that_are_worked_out(self):
        try:
            import gi
            gi.require_version("Gtk4LayerShell", "1.0")
            from mochishell import bar, launcher, symbol
        except (ImportError, ValueError):
            self.skipTest("GTK layer shell not installed")
        for strength in (None, 0, 5, 20, 50, 90):
            self.exists(bar.wifi_icon(strength))
        for dev in (None, {"muted": True, "volume": 50}, {"muted": False, "volume": 0}, {"muted": False, "volume": 20},
                    {"muted": False, "volume": 90}):
            self.exists(bar.volume_icon(dev))
        for state in ("charging", "full", "discharging"):
            for percent in (2, 20, 40, 70, 95):
                self.exists(bar.battery_icon({"state": state, "percent": percent}))
        for mode in ("power-saver", "balanced", "performance", None):
            self.exists(bar.profile_icon(mode))
        for name in launcher.SYMBOLS.values():
            self.exists(name)
        for name in (*symbol.SWITCHED, *symbol.ARRIVES):
            self.exists(name)

    def test_own_icons(self):
        self.assertEqual(mochi_icons.tile_for("org.gnome.Nautilus")[1], "folder")
        self.assertEqual(mochi_icons.tile_for("org.gnome.Nautilus", {"org.gnome.Nautilus": "symbol:heart"})[1], "heart")
        self.assertEqual(mochi_icons.tile_for("x.y", {"x.y": "symbol:rocket-launch"})[1], "rocket-launch")
        self.assertIsNone(mochi_icons.tile_for("x.y"), "apps Mochi doesn't know keep their own icon")
        self.assertEqual(mochi_icons.tile_for("x.y", {"x.y": __file__}), ("picture", __file__))
        self.assertIsNone(mochi_icons.tile_for("x.y", {"x.y": "/gone.png"}))
        self.assertIsNone(mochi_icons.tile_for("x.y", {"x.y": "symbol:../../etc"}))

    def test_accent_tiles_keep_their_symbol_visible(self):
        for _n, acc, onacc in T.ACCENTS.values():
            for tone in "dls":
                top, bottom, ink, _shine = mochi_icons.tile_colours("accent", tone, "#000000", "#000000", acc, onacc)
                self.assertGreaterEqual(T.contrast(ink, T.mix(top, bottom, .5)), 2.6, (acc, tone))


class WallpaperTests(unittest.TestCase):
    def test_gallery(self):
        items = W.gallery()
        self.assertEqual(len(items), 10)
        self.assertEqual({w["kind"] for w in items}, set(W.KINDS))
        self.assertEqual(items[0]["id"], W.DEFAULT)
        self.assertIn("mochi-light", [w["id"] for w in items], "the first Mochi wallpaper stays")
        for look in T.LOOKS.values():
            self.assertIn(look["wallpaper"], [w["id"] for w in items])

    def test_a_missing_picture_falls_back(self):
        self.assertEqual(W.file_for("/gone/cat.jpg"), W.file_for(W.DEFAULT))
        self.assertEqual(W.file_for("nonsense"), W.file_for(W.DEFAULT))

    def test_drawn_to_the_exact_size(self):
        path = W.file_for("eclipse")
        for fit in ("fill", "fit", "stretch", "crop"):
            for size in ((640, 360), (300, 500), (1000, 200)):
                pix = W.render(path, *size, fit=fit, x=20, y=80, zoom=180, blur=6 if fit == "fill" else 0)
                self.assertEqual((pix.get_width(), pix.get_height()), size, fit)

    def test_freed_pictures_go_back(self):
        """Eight threads that each draw two wallpapers, six times: the C library doesn't keep room for the next ones."""
        code = """
import gc, sys, threading
sys.path.insert(0, sys.argv[1])
import mochi_wallpaper as W
def mib():
    gc.collect()
    with open("/proc/self/smaps_rollup") as fh:
        return next(int(line.split()[1]) for line in fh if line.startswith("Private_Dirty:")) / 1024
path, gate, most = W.file_for("eclipse"), threading.Barrier(8), 0
W.render(path, 1920, 1080)
def work():
    pictures = []
    for _ in range(2):
        gate.wait()
        pictures.append(W.render(path, 1920, 1080))
    gate.wait()
before = mib()
for _ in range(6):
    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    most = max(most, mib() - before)
print(most)
"""
        res = subprocess.run([sys.executable, "-c", code, os.path.join(ROOT, "rootfs/usr/share/mochi/python")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(float(res.stdout), 8, "MiB; 2 with the fixed limit, 13 to 31 without")

    def test_fit_leaves_bars_and_fill_does_not(self):
        path = W.file_for("mochi-light")          # a bright one
        fit, fill = (W.cells(W.render(path, 300, 500, fit=f), 3, 9) for f in ("fit", "fill"))
        self.assertLess(T.luminance(fit[0][1]), .02)
        self.assertGreater(T.luminance(fill[0][1]), .1)

    def test_the_soft_copy(self):
        """What the bar and the dock show: small, no edges, as light as the picture itself."""
        def seen(p):
            """The biggest step of brightness between two pixels next to each other, and the average brightness."""
            data, n, line = p.get_pixels(), p.get_n_channels(), p.get_rowstride()
            rows = [[sum(data[y * line + x * n:y * line + x * n + 3]) / 3 for x in range(p.get_width())] for y in range(p.get_height())]
            return (max(abs(a - b) for r in rows for a, b in zip(r, r[1:])),
                    sum(map(sum, rows)) / (p.get_width() * p.get_height()))
        copy = W.small(W.render(W.file_for("first-light"), 1920, 1080))
        self.assertEqual((copy.get_width(), copy.get_height()), (480, 270))
        sharp, light = seen(copy)
        self.assertGreater(sharp, 60)
        size = 480
        for width in (4, 12, 37.6, 80):
            soft = W.soft(copy, width)
            self.assertLessEqual(soft.get_width(), size, "the softer, the smaller")
            size = soft.get_width()
            step, same = seen(soft)
            self.assertAlmostEqual(light, same, delta=1.2)
            if width > 12:                 # black next to white, softened like this, changes by so much from pixel to pixel
                self.assertLess(step, 255 * (1920 / size) / (width * 2.507) + 4)
        self.assertLess(size, 120)

    def test_the_soft_copy_is_as_wide_as_hyprlands_blur(self):
        """A light stripe, softened: its brightness follows the curve that the numbers of Hyprland's shader give."""
        from gi.repository import GdkPixbuf
        stripe = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 1920, 1080)
        stripe.fill(0x3c3c3cff)                                          # 60, and 220 for 120 px in the middle
        stripe.new_subpixbuf(900, 0, 120, 1080).fill(0xdcdcdcff)
        for px, (size, passes) in ((28, (8, 3)), (30, (9, 3)), (32, (10, 3)), (12, (7, 2))):
            self.assertEqual(mochi_look.blur_steps(px), (size, passes))
            # Where the shader looks: going down, half of it 1 pixel x size away; coming up, 1/3 of that all together.
            spread = sum((.5 + 1 / 3) * (size * 2 ** step) ** 2 for step in range(passes)) ** .5
            width = mochi_look.frost(T.resolve(prefs(blur=px)))[0]
            self.assertAlmostEqual(width, spread, 6)
            soft = W.soft(W.small(stripe), width)
            w, row = soft.get_width(), soft.get_pixels()[soft.get_height() // 2 * soft.get_rowstride():]
            off = []
            for x in range(w):
                at = (x + .5) * 1920 / w - 960
                want = 60 + 80 * (math.erf((at + 60) / (spread * 2 ** .5)) - math.erf((at - 60) / (spread * 2 ** .5)))
                off.append(abs(row[x * 4] - want))
            self.assertLess(max(off), 20, f"{px} px: {max(off):.1f} of 160 levels beside the curve")
            too_weak = W._soften(stripe.scale_simple(w, soft.get_height(), GdkPixbuf.InterpType.BILINEAR), px * w / 1920)
            self.assertGreater(max(abs(too_weak.get_pixels()[x * 3] - row[x * 4]) for x in range(w)), 40, "the limit means something")

    def test_colours_behind_the_glass(self):
        """As Hyprland's blur changes them: grey stays grey, dark stays as it is, bright colours get stronger."""
        def after(r, g, b, vibrancy=.33):
            word = W._Vivid(vibrancy, 1.0)[(r | g << 8 | b << 16 | 255 << 24) & W._Vivid.HIGH]
            return [word >> s & 255 for s in (0, 8, 16)]

        def colourful(rgb):
            top, low = max(rgb) / 255, min(rgb) / 255
            return (top - low) / (1 - abs(top + low - 1))
        for v in (0, 40, 128, 200, 252):
            self.assertEqual(len(set(after(v, v, v))), 1)
        self.assertAlmostEqual(colourful(after(40, 24, 24)), colourful((40, 24, 24)), delta=.05)
        self.assertGreater(colourful(after(220, 150, 100)), colourful((220, 150, 100)) + .1)
        self.assertAlmostEqual(colourful(after(220, 150, 100, 0)), colourful((220, 150, 100)), delta=.03)
        milk = mochi_look.frost(T.resolve(prefs(glass_style="lens")))[3]
        self.assertIsNone(mochi_look.frost(T.resolve(prefs()))[3])
        for table in (W._Vivid(.6, mochi_look.CONTRAST), W._Vivid(.33, mochi_look.CONTRAST, milk)):
            steps = range(0, 256, 4)
            for word in (r | g << 8 | b << 16 | 255 << 24 for r in steps for g in steps for b in steps):     # every colour there is
                out = table[word]
                if out >> 24 != 255 or max(out & 255, out >> 8 & 255, out >> 16 & 255) > 252:
                    self.fail(f"{word:x} becomes {out:x}: no room for the two lowest bits that come back later")

    def test_lens_is_milk_glass(self):
        """Lens differs from Frosted in every panel, the bar and the dock included, without a sharp picture in it."""
        looks = [T.resolve(prefs(glass_style=style, mode="dark", look_dark="custom")) for style in ("frosted", "lens")]
        dark = 24 | 24 << 8 | 24 << 16 | 255 << 24
        plain, lens = (W._Vivid(*mochi_look.frost(t)[1:])[dark] & 255 for t in looks)
        self.assertAlmostEqual(lens - plain, 24, delta=3, msg="what the pictures of Hyprland's own Lens show on a dark wallpaper")
        white = 252 | 252 << 8 | 252 << 16 | 255 << 24
        self.assertAlmostEqual(*(W._Vivid(*mochi_look.frost(t)[1:])[white] & 255 for t in looks), delta=2, msg="white stays white")
        text = mochi_look.hypr_lua(looks[1], prefs(glass_style="lens"))
        self.assertIn('variant = "acrylic", acrylic = { refraction = 18, bulb = 30, clarity = 0, aberration = 0.02, tint = "rgba(eef5ff14)" }', text)
        self.assertNotIn("acrylic", mochi_look.hypr_lua(looks[0], prefs()))
        for t in (T.resolve(prefs(glass_style="lens", blur_off=True)), T.resolve(prefs(glass_style="lens"), safe=True)):
            self.assertFalse(t.lens)

    def test_who_shows_what(self):
        p = prefs(wallpaper="drift", wallpaper_screens={"DP-1": "eclipse"}, wallpaper_spaces={"2": "descent"})
        self.assertEqual(W.for_screen(p, "HDMI-1", 1), "drift")
        self.assertEqual(W.for_screen(p, "DP-1", 1), "eclipse")
        self.assertEqual(W.for_screen(p, "DP-1", 2), "descent")
        self.assertEqual(W.for_lock(p), "drift")
        self.assertEqual(W.for_lock(dict(p, lock_wallpaper="eclipse")), "eclipse")

    def test_a_new_one_every_day(self):
        day = datetime.datetime(2026, 12, 22, 9)
        p = prefs(wallpaper="first-light", wallpaper_change="daily", wallpaper_since=day.date().toordinal())
        week = [W.chosen(p, day + datetime.timedelta(days=i)) for i in range(6)]
        self.assertEqual(week[0], "first-light")
        self.assertEqual(len(set(week[:5])), 5, "the five monochrome ones, one a day")
        self.assertEqual(week[5], week[0])
        self.assertAlmostEqual(W.next_change(p, day), 15 * 3600, delta=3)

    def test_at_set_times(self):
        p = prefs(wallpaper_change="times")
        for hour, want in ((8, "first-light"), (19, "first-light-dusk"), (23, "eclipse"), (3, "eclipse")):
            self.assertEqual(W.chosen(p, datetime.datetime(2026, 12, 22, hour)), want, hour)
        self.assertAlmostEqual(W.next_change(p, datetime.datetime(2026, 12, 22, 17)), 3600, delta=3)
        self.assertIsNone(W.next_change(prefs()))

    def test_own_pictures_are_copied(self):
        source = os.path.join(TMP, "usb", "cat.jpg")
        write(source, b"picture", "wb")
        first = W.import_picture(source)
        self.assertTrue(first.startswith(os.environ["XDG_DATA_HOME"]))
        self.assertEqual(W.import_picture(source), first, "the same file isn't copied twice")
        write(source, b"another picture", "wb")
        self.assertNotEqual(W.import_picture(source), first)

    def test_dimming_counts_for_readability(self):
        grid = [[(255, 255, 255)] * 32] * 18
        self.assertEqual(W.backdrop([grid], 50)("bar")[1], (127.5, 127.5, 127.5))
        self.assertIsNone(W.backdrop([]))


class LookFileTests(unittest.TestCase):
    def test_everything_is_written_once(self):
        t = T.resolve(prefs())
        first = mochi_look.apply(t, prefs(), live=False)
        self.assertEqual(sorted(first), ["fuzzel", "gtk", "hyprland", "lock", "mako"])
        self.assertEqual(mochi_look.apply(t, prefs(), live=False), [], "nothing changed, nothing written")
        self.assertEqual(mochi_look.apply(T.resolve(prefs(motion_speed=2.0)), prefs(), live=False), ["hyprland", "lock"])

    def test_hyprland(self):
        lua = mochi_look.hypr_lua(T.resolve(prefs()), prefs())
        self.assertIn("rounding = 18", lua)
        self.assertIn("gaps_in = 7, gaps_out = 14", lua)
        self.assertIn('leaf = "windowsIn", enabled = true, speed = 3.20', lua)
        self.assertIn("animations = { enabled = true }", lua)
        still = mochi_look.hypr_lua(T.resolve(prefs(reduced_motion=True)), prefs())
        self.assertIn("animations = { enabled = false }", still)
        flat = mochi_look.hypr_lua(T.resolve(prefs(blur_off=True)), prefs())
        self.assertIn("blur = { enabled = false", flat)
        lens = mochi_look.hypr_lua(T.resolve(prefs(glass_style="lens")), prefs())
        self.assertIn('variant = "acrylic"', lens)
        half = mochi_look.hypr_lua(T.resolve(prefs(motion_parts={"workspaces": False})), prefs())
        self.assertIn('leaf = "workspaces", enabled = false', half)

    def test_night_light_without_the_card(self):
        """Only where the card can't warm the screen Hyprland does, and a filter of the person's own is left alone."""
        ours = 'decoration = { screen_shader = "/usr/share/mochi/hypr/night.frag" }'
        for wanted, card, there in ((True, False, True), (True, True, False), (False, False, False), (False, True, False)):
            with mock.patch.object(mochi_look.mochi_graphics, "tints", return_value=card):
                lines = [ln for ln in mochi_look.hypr_lua(T.resolve(prefs()), prefs(night_light=wanted)).splitlines() if "screen_shader" in ln]
            self.assertEqual(len(lines), 1)
            if there:
                self.assertEqual(lines[0], f"hl.config({{ {ours} }})")
            else:
                self.assertRegex(lines[0], r'^if hl\.get_config\("decoration\.screen_shader"\) == "/usr/share/mochi/hypr/night\.frag" then .*screen_shader = ""')
        shader = read(mochi_look.NIGHT.replace("/usr/share/mochi", SHARE))
        warm = [float(n) for n in re.search(r"vec3\(([\d., ]+)\)", shader)[1].split(",")]
        self.assertEqual(warm[0], 1.0)
        self.assertTrue(.8 < warm[1] < .9 and .7 < warm[2] < .8, warm)

    def test_frosting_never_switches_itself_off(self):
        """Hyprland leaves out what is more see-through than ignore_alpha: glass must stay above that."""
        spaces = {"bar": ["bar"], "dock": ["dock"], "launcher": ["launcher"], "quick": ["quick", "notifications"], "calendar": ["quick"],
                  "assistant": ["quick"], "notes": ["notifications"], "toasts": ["notifications"], "menu": ["menu"], "session": ["menu"],
                  "confirm": ["menu"], "shortcuts": ["menu"]}
        dark = W.backdrop([W.cells(W.render(W.file_for("eclipse"), 320, 180))])
        for name, p in every_look():
            for glass in (*({"all": {"opacity": amount}} for amount in (-100, -60, 0, 60)), *({part: {"opacity": -100}} for part in T.PARTS)):
                for wall in (None, dark):
                    t = T.resolve(dict(p, glass=glass), wall=wall)
                    rules = re.findall(r'layer_rule\(\{ name = "[^"]+", match = \{ namespace = "\^\((.*?)\)\$" \}, (.*?) \}\)', mochi_look.hypr_lua(t, p))
                    limits = {space: float(m.group(1)) for space in spaces for match, body in rules if re.fullmatch(match, "mochi-" + space)
                              for m in [re.search(r"ignore_alpha = ([\d.]+)", body)] if m}
                    self.assertEqual(set(limits), set(spaces))
                    for space, parts in spaces.items():
                        thin = min(t.parts[part][at] for part in parts for at in ("alpha", "open_alpha"))
                        self.assertLess(limits[space], thin - .01, f"{name} with {glass}: {space}")

    def test_hyprland_leaves_the_bar_and_the_dock_alone(self):
        """What the shell softens itself isn't softened again with every picture."""
        def blurred(**changes):
            text = mochi_look.hypr_lua(T.resolve(prefs(**changes)), prefs(**changes))
            return [re.search(rf'name = "mochi-{part}", .*?blur = (true|false)', text).group(1) for part in ("bar", "dock", "menus", "launcher")]
        self.assertEqual(blurred(), ["false", "false", "true", "true"])
        self.assertEqual(blurred(dock_autohide=True), ["false", "true", "true", "true"])

    def test_who_draws_the_pointer(self):
        """Found out before the start unless a person chose; the same words before look.lua exists."""
        rule = 'no_hardware_cursors = os.getenv("MOCHI_POINTER") == "desktop" and 1 or 2 }'
        for choice, line in (("auto", rule), ("desktop", "no_hardware_cursors = 1 }"), ("card", "no_hardware_cursors = 0 }")):
            self.assertIn(line, mochi_look.hypr_lua(T.resolve(prefs()), prefs(pointer=choice)))
        with open(os.path.join(ROOT, "rootfs/usr/share/mochi/hypr/mochi.lua"), encoding="utf-8") as fh:
            setup = fh.read()
        self.assertIn(rule, setup)
        self.assertLess(setup.index(rule), setup.index('settings_file("look.lua")'), "a person's choice comes later and wins")

    def test_blur_steps(self):
        sizes = [mochi_look.blur_steps(px) for px in (2, 10, 28, 60)]
        self.assertEqual([p for _s, p in sizes], [1, 2, 3, 4])
        self.assertTrue(all(1 <= s <= 20 for s, _p in sizes))
        self.assertEqual(mochi_look.blur_steps(T.LIGHT), (5, 2), "with one pass, text shows through the glass")

    def test_do_not_disturb_and_the_shells_own_cards(self):
        conf = mochi_look.mako_conf(T.resolve(prefs()))
        self.assertLess(conf.index("[mode=mochi-shell]"), conf.index("[mode=do-not-disturb]"))
        self.assertIn("[mode=do-not-disturb urgency=critical]\ninvisible=0", conf)
        self.assertLess(conf.index("[mode=do-not-disturb urgency=critical]"),
                        conf.index("[mode=mochi-shell urgency=critical]"), "the shell draws those itself")

    def test_important_messages_stay(self):
        """mako takes the last value of all sections that match."""
        conf = mochi_look.mako_conf(T.resolve(prefs()))
        for modes in ((), ("mochi-shell",), ("do-not-disturb",), ("mochi-shell", "do-not-disturb")):
            for urgency, stays in (("critical", True), ("normal", False)):
                section, value = "", None
                for line in conf.splitlines():
                    if line.startswith("["):
                        section = line.strip("[]")
                    wanted = [w.split("=") for w in section.split()]
                    if line.startswith("default-timeout=") and all(v in modes if k == "mode" else v == urgency for k, v in wanted):
                        value = int(line.split("=")[1])
                self.assertEqual(value == 0, stays, (modes, urgency, value))

    def test_lock_screens_use_the_lock_picture(self):
        p = prefs(lock_wallpaper="eclipse")
        mochi_look.apply(T.resolve(p), p, live=False)
        for name in ("hyprlock.conf", "swaylock.conf"):
            self.assertIn(W.file_for("eclipse"), read(mochi_look.config("mochi", name)))

    def test_personal_files_are_kept(self):
        css, mako = mochi_look.config("gtk-4.0", "gtk.css"), mochi_look.config("mako", "config")
        write(css, "window { color: red; }\n")
        write(mako, "max-history=5\n")
        mochi_look.link_user_files()
        mochi_look.link_user_files()
        self.assertTrue(read(css).startswith(mochi_look.GTK_LINK))
        self.assertIn("window { color: red; }", read(css))
        self.assertEqual(read(css).count("@import"), 1)
        self.assertTrue(read(mako).endswith("max-history=5\n"))
        write(css, "/* Mochi's lavender accent */\n:root { --accent-bg-color: #7658ec; --accent-fg-color: #ffffff; }\n")
        mochi_look.link_user_files()
        self.assertNotIn("#7658ec", read(css), "the old Mochi accent makes way")

    def test_old_untouched_configs_make_way(self):
        import hashlib
        lua, lock = mochi_look.config("hypr", "hyprland.lua"), mochi_look.config("hypr", "hyprlock.conf")
        new = os.path.join(TMP, "skel.lua")
        write(new, "new\n")
        known = {"hyprland.lua": [hashlib.sha256(b"old\n").hexdigest()], "hyprlock.conf": [hashlib.sha256(b"oldlock\n").hexdigest()]}
        write(lua, "old\n-- mine\n")
        write(lock, "oldlock\n-- mine\n")
        self.assertFalse(mochi_look.update_old_configs(new, known))
        self.assertIn("-- mine", read(lua), "a changed file stays")
        self.assertTrue(os.path.exists(lock))
        write(lua, "old\n")
        write(lock, "oldlock\n")
        self.assertTrue(mochi_look.update_old_configs(new, known))
        self.assertEqual(read(lua), "new\n")
        self.assertEqual(read(lua + ".before-glass"), "old\n")
        self.assertFalse(os.path.exists(lock))
        self.assertFalse(mochi_look.update_old_configs(new, known), "only once")

    def test_shipped_defaults_are_fresh(self):
        res = subprocess.run([sys.executable, os.path.join(ROOT, "scripts/update-skel.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + "\nrun scripts/update-skel.py")


ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Dentist\\, again
DTSTART:20261222T093000
DTEND:20261222T100000
BEGIN:VALARM
SUMMARY:not an event
END:VALARM
END:VEVENT
BEGIN:VEVENT
SUMMARY:Holiday
DTSTART;VALUE=DATE:20261224
DTEND;VALUE=DATE:20261227
END:VEVENT
BEGIN:VEVENT
SUMMARY:Standup
DTSTART:20261201T080000
DTEND:20261201T081500
RRULE:FREQ=WEEKLY;BYDAY=TU,TH;UNTIL=20261231T000000Z
EXDATE:20261217T080000
END:VEVENT
BEGIN:VEVENT
SUMMARY:Rent
DTSTART;VALUE=DATE:20260131
RRULE:FREQ=MONTHLY;COUNT=4
END:VEVENT
BEGIN:VEVENT
SUMMARY:Called off
DTSTART:20261222T120000
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR
"""


class CalendarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        write(os.path.join(os.environ["XDG_DATA_HOME"], "evolution/calendar/system/calendar.ics"), ICS)

    def days(self, first, last):
        d = datetime.date
        return mochi_calendar.between(d(*first), d(*last))

    def test_a_month(self):
        got = self.days((2026, 12, 1), (2026, 12, 31))
        at = {day.day: [e["title"] for e in events] for day, events in got.items()}
        self.assertEqual(at[22], ["Standup", "Dentist, again"])
        self.assertEqual([at[n] for n in (24, 25, 26)], [["Holiday", "Standup"], ["Holiday"], ["Holiday"]])
        self.assertNotIn(27, at)
        self.assertNotIn(17, at, "the skipped date")
        self.assertEqual(sorted(n for n in at if "Standup" in at[n]), [1, 3, 8, 10, 15, 22, 24, 29, 31])

    def test_short_months_are_skipped(self):
        got = self.days((2026, 1, 1), (2026, 12, 31))
        self.assertEqual([d for d, e in sorted(got.items()) if e[0]["title"] == "Rent"],
                         [datetime.date(2026, m, 31) for m in (1, 3, 5, 7)])


class OtherTests(unittest.TestCase):
    def test_file_search(self):
        root = os.path.join(TMP, "home")
        for name in ("Documents/Holiday plans.odt", "Documents/deep/Holiday.txt", ".secret/Holiday.key", "Résumé.pdf"):
            write(os.path.join(root, name), "x")
        index = mochi_files.Index(root)
        index.read()
        self.assertEqual([os.path.basename(p) for p, _d in index.search("holiday")], ["Holiday plans.odt", "Holiday.txt"])
        self.assertEqual(index.search("resume")[0][0], os.path.join(root, "Résumé.pdf"))
        self.assertTrue(index.search("documents")[0][1])
        self.assertEqual(index.search("h"), [])

    def test_moving_top_bar_modules(self):
        from mochisettings import desk
        p = prefs()
        self.assertEqual(p["bar_right"], ["search", "ai", "network", "bluetooth", "sound", "battery", "notifications", "clock", "user"])
        self.assertEqual(desk.move_module(p, "clock", "bar_middle"),
                         {"bar_middle": ["workspaces", "clock"], "bar_right": [m for m in p["bar_right"] if m != "clock"]})
        self.assertEqual(desk.move_module(p, "clock", "bar_right", 0), {"bar_right": ["clock", *[m for m in p["bar_right"] if m != "clock"]]})
        # "Later" = before the module after the next one.
        self.assertEqual(desk.move_module(p, "app", "bar_left", 3), {"bar_left": ["menu", "window", "app", "go", "help"]})
        self.assertEqual(desk.move_module(p, "app", "bar_left", 0), {"bar_left": ["app", "menu", "window", "go", "help"]})
        gone = desk.move_module(p, "go", None)
        self.assertEqual(gone, {"bar_left": ["menu", "app", "window", "help"]})
        p.update(gone)
        self.assertEqual(desk.come_back(p, "go"), {"bar_left": ["menu", "app", "window", "go", "help"]}, "back in its usual place")
        self.assertEqual(desk.come_back(p, "weather")["bar_right"][0], "weather", "new ones start the right side, before the clock")

    def test_restore_defaults_covers_what_the_page_shows(self):
        from mochisettings import app
        p = prefs(icons="colour", dock_size=70, glass={"dock": {"opacity": .3, "border": .2}, "all": {"opacity": .1}})
        self.assertEqual(app.own_values("appearance", p)["icons"], "auto")
        own = app.own_values("dock", p)
        self.assertEqual((own["dock_size"], own["glass"]), (52, {"dock": {"border": .2}, "all": {"opacity": .1}}))
        self.assertNotIn("pinned", own, "the apps a person pinned are theirs")
        for page in app.RESTORES:
            self.assertFalse(any(prefs()[k] != v for k, v in app.own_values(page, prefs()).items()), page)

    def test_glass_values_of_one_part(self):
        from mochisettings import look
        glass = look.with_glass({}, "dock", "opacity", .4)
        self.assertEqual(glass, {"dock": {"opacity": .4}})
        glass = look.with_glass(glass, "all", "opacity", .2)
        self.assertEqual((look.glass_amount(glass, "dock", "opacity"), look.glass_amount(glass, "bar", "opacity")), (.4, .2))
        self.assertEqual(look.with_glass(glass, "dock", "opacity", .2), {"all": {"opacity": .2}}, "the shared value isn't kept twice")

    def test_settings_command_line(self):
        from mochisettings import app
        self.assertEqual(app.arguments(["--page", "glass"]), ("glass", None))
        self.assertEqual(app.arguments(["--page", "icons", "--app", "org.mozilla.firefox"]), ("icons", "org.mozilla.firefox"))
        self.assertEqual(app.arguments(["--page"]), (None, None))
        for old, new in mochi_pages.RENAMED.items():
            self.assertEqual(app.arguments(["--page", old]), (new, None))
            self.assertIn(new, mochi_pages.KEYS)

    def test_what_settings_opens_comes_in_front_of_it(self):
        """A tiled window is always behind a floating one like Settings: Hyprland is asked for a floating one first."""
        from mochisettings import system
        order = []
        with mock.patch.object(system.mochi_hypr, "in_front", side_effect=lambda: order.append("in front")), \
                mock.patch.object(system.mochi_apps, "start_scoped", side_effect=lambda argv, name=None: order.append(argv[0])):
            system.start(["gnome-logs"])
            system.start(["mochi-shell-ctl", "shortcuts"])      # a panel, no window
        self.assertEqual(order, ["in front", "gnome-logs", "mochi-shell-ctl"])

    def test_saved_displays(self):
        from mochisettings import system
        path = os.path.join(TMP, "config", "mochi", "monitors.lua")
        screen = {"name": "DP-1", "width": 1920, "height": 1080, "refreshRate": 60, "scale": 1}
        system.save_monitor("DP-1", system.lua_monitor(screen, "1920x1080@60.00", 1.0))
        system.save_monitor("HDMI-A-1", system.lua_monitor(dict(screen, name="HDMI-A-1"), "1280x720@60.00", 1.25))
        system.save_monitor("DP-1", system.lua_monitor(screen, "2560x1440@144.00", 1.5))
        with open(path, encoding="utf-8") as fh:
            lines = [ln for ln in fh.read().splitlines() if not ln.startswith("--")]
        self.assertEqual(len(lines), 2, "one line per screen, the newest wins")
        self.assertIn('hl.monitor({ output = "DP-1", mode = "2560x1440@144.00", position = "auto", scale = 1.5 })', lines)

    def test_settings_pages(self):
        self.assertEqual(len(set(mochi_pages.KEYS)), len(mochi_pages.KEYS))
        for query, want in (("wallp", "wallpaper"), ("dark", "appearance"), ("blur", "glass"), ("wifi", "network"),
                            ("magnifier", "access"), ("nvidia", "graphics")):
            self.assertEqual(mochi_pages.find(query)[0][0], want, query)
        self.assertEqual(mochi_pages.find("zzz"), [])
        # In the sidebar: Home and eleven groups. Every page is in one of them, and only in one.
        self.assertEqual(len(mochi_pages.GROUPS), 12)
        self.assertEqual([page for group in mochi_pages.GROUPS for page in group[3]], mochi_pages.KEYS)
        self.assertFalse({g[0] for g in mochi_pages.GROUPS} & set(mochi_pages.KEYS) - {"home"}, "a group is no page of its own")

    def test_weather_words(self):
        try:
            import gi
            gi.require_version("GWeather", "4.0")
        except (ImportError, ValueError):
            self.skipTest("GWeather not installed")
        path = os.path.join(ROOT, "rootfs/usr/libexec/mochi/mochi-weather")
        loader = importlib.machinery.SourceFileLoader("mochi_weather", path)
        spec = importlib.util.spec_from_loader("mochi_weather", loader)
        tool = importlib.util.module_from_spec(spec)
        loader.exec_module(tool)
        self.assertEqual(tool.sky("weather-few-clouds-night-symbolic"), ("cloud-moon", "Partly cloudy"))
        self.assertEqual(tool.sky("weather-clear-symbolic"), ("sun", "Clear"))
        self.assertEqual(tool.sky(None)[0], "cloud")
        for _start, day, night, _words in tool.SKIES:
            for name in (day, night, "map-pin", "cloud"):
                self.assertTrue(os.path.isfile(os.path.join(SYMBOLS, f"mochi-{name}-symbolic.svg")), name)
        with mock.patch.object(tool, "saved_city", return_value=None), mock.patch("builtins.print") as said:
            tool.main()
        self.assertIn("Choose your city", said.call_args[0][0])


class StyleTests(unittest.TestCase):
    def test_every_look_is_good_css(self):
        try:
            import gi
            gi.require_version("Gtk", "4.0")
            gi.require_version("Gtk4LayerShell", "1.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("GTK 4 not installed")
        from mochishell import style
        variants = [p for _n, p in every_look()] + [
            prefs(**c) for c in ({"high_contrast": True}, *({"performance": k} for k in T.PERFORMANCE), {"reduced_motion": True}, {"blur_off": True},
                                 {"icons": "colour"}, {"icons": "accent"}, {"icons": "theme"}, {"glass": {"all": {"radius": 0}}})]
        for p in variants:
            t = T.resolve(p)
            look = style.sheet(t, p["dock_size"], p["bar_height"])
            for text in (look, style.swap(t, look), mochi_look.app_css(t),
                         mochi_look.gtk4_css(t), mochi_look.gtk3_css(t)):
                errors = []
                provider = Gtk.CssProvider()
                provider.connect("parsing-error", lambda _p, s, err: errors.append(f"{s.to_string()}: {err.message}"))
                provider.load_from_string(text)
                self.assertEqual(errors, [], T.look_now(p))
        still = T.resolve(prefs(reduced_motion=True))
        self.assertEqual(style.swap(still, style.sheet(still)), "")
        t = T.resolve(prefs())
        everything, own = style.swap(t, style.sheet(t)).strip().split("\n")
        self.assertNotRegex(everything, r"[ ,]color ", "letters go along with what they stand on (B59)")
        self.assertRegex(own, r"^window\.mochi-layer, \.glass\.launcher, .*button\.qs-tile, button\.qs-tile\.on, .* color \d+ms ")
        self.assertNotRegex(style.sheet(still), r"transition: [a-z-]+ \d", "reduced motion: nothing glides")

    def test_text_size_is_followed(self):
        from mochishell import style
        self.assertNotIn("font-size: 14px", style.sheet(T.resolve(prefs())))
        self.assertIn("font-size: 10.5pt", style.sheet(T.resolve(prefs())))


if __name__ == "__main__":
    unittest.main()
