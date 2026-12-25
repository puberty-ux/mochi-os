"""How this PC's graphics card draws the desktop, and the three choices that follow.

pointer   who draws the mouse pointer: the graphics card ("card") or Hyprland
          ("desktop"). Most drivers take all changes of the screen in one go
          ("atomic"). For those that still take them one by one, Hyprland's display
          library erases the card's pointer with every new picture in which the mouse
          didn't move (docs/repair/PHASE0-AUDIT.md, B01). There Hyprland draws it.
drawing   how GTK programs draw: with the card, through Vulkan ("vulkan") or OpenGL
          ("gl"), or with the processor ("cairo"). GTK chooses by itself unless
          GSK_RENDERER says otherwise. Mochi only interferes where a way is known, or
          was found, to go wrong.
glass     how strongly Hyprland softens what is behind panels and windows: as designed, or
          "light" where the driver can't run the card at full speed (mochi_theme.py).

mochi-session asks before the desktop starts (`mochi-graphics start`), every time,
because an update can change the answer. A person's choice in Mochi Settings, Graphics
always wins. A way of drawing that crashes the desktop twice in a row is left out until
the driver changes. Every change is written down with its reason.

Nothing here may keep the desktop from starting: what can't be found out is left alone.
"""

import array
import contextlib
import errno
import fcntl
import glob
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time

SYSFS = os.environ.get("MOCHI_SYSFS", "/sys")
DRI = os.environ.get("MOCHI_DRI_DIR", "/dev/dri")
LIBS = os.environ.get("MOCHI_LIB_DIR", "/usr/lib64")

WAYS = ("vulkan", "gl", "cairo")
NAMES = {"vulkan": "Vulkan", "gl": "OpenGL", "cairo": "the processor"}
POINTERS = ("card", "desktop")
CHOICES = ("pointer", "drawing", "glass")
NVIDIA, TURING = 0x10de, 0x1e00      # NVIDIA counts its chips up: Turing (GTX 16, RTX 20) starts at 1e00
USUAL = "the usual way"
CRASHES = ("SEGV", "ABRT", "BUS", "ILL", "TRAP", "FPE", "SYS")
IN_A_ROW = 120                       # seconds between two crashes that belong together


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _hex(text):
    try:
        return int(text, 16)
    except ValueError:
        return 0


# ---------------------------------------------------------------- what is in this PC
SET_CLIENT_CAP = 0x4010640d          # DRM_IOCTL_SET_CLIENT_CAP
CAP_ATOMIC = 3                       # DRM_CLIENT_CAP_ATOMIC


def atomic(node, wait=1.0):
    """Does this card take changes in one go? The question Hyprland's display library
    asks, asked the same way. None: it couldn't be asked."""
    if os.environ.get("AQ_NO_ATOMIC", "0") not in ("", "0"):
        return False                 # the library was told to use the old way anyway
    until = time.monotonic() + wait
    while True:
        try:
            fd = os.open(node, os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
            break
        except OSError as err:       # right after login the permission can still be on its way
            if err.errno != errno.EACCES or time.monotonic() > until:
                return None
            time.sleep(.1)
    try:
        fcntl.ioctl(fd, SET_CLIENT_CAP, struct.pack("QQ", CAP_ATOMIC, 1))
        return True
    except OSError as err:
        return None if err.errno == errno.ENOTTY else False
    finally:
        os.close(fd)


CRTC = 0xcccccccc                    # what feeds a screen, in the kernel's words


def matrix(node):
    """Can this card tint a whole screen by itself? It says so with a property called CTM on what feeds the screen, and
    Hyprland uses that only for cards that take all changes in one go. None: it couldn't be asked."""
    if not atomic(node, wait=0):
        return False

    def ask(number, layout, *values):
        """One question to the kernel (DRM_IOWR); it fills in the same numbers."""
        data = bytearray(struct.pack(layout, *values))
        fcntl.ioctl(fd, 3 << 30 | len(data) << 16 | 0x64 << 8 | number, data)
        return struct.unpack(layout, data)

    def room(count, kind="I"):
        found = array.array(kind, [0] * count)
        return found, found.buffer_info()[0]
    try:
        fd = os.open(node, os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        count = ask(0xa0, "=4Q8I", *[0] * 12)[5]                             # GETRESOURCES: how many, then which
        crtcs, there = room(count)
        ask(0xa0, "=4Q8I", 0, there, 0, 0, 0, count, *[0] * 6)
        for crtc in crtcs:
            count = ask(0xb9, "=2Q3I4x", 0, 0, 0, crtc, CRTC)[2]            # OBJ_GETPROPERTIES, the same way
            (props, there), (values, beside) = room(count), room(count, "Q")
            ask(0xb9, "=2Q3I4x", there, beside, count, crtc, CRTC)
            del values                                                       # only now: the kernel has written into it
            if not any(ask(0xaa, "=2Q2I32s2I", 0, 0, prop, 0, b"", 0, 0)[4].rstrip(b"\0") == b"CTM" for prop in props):
                return False
        return bool(crtcs)
    except OSError as err:
        return None if err.errno == errno.ENOTTY else False
    finally:
        os.close(fd)


def tints():
    """Can every screen in use be tinted by its card? Else Hyprland has to do it while it draws (Night Light)."""
    found = cards()
    return all(matrix(os.path.join(DRI, c["name"])) is not False for c in [c for c in found if c["screens"]] or found)


def cards():
    """The graphics cards, the main one first."""
    out = []
    for folder in glob.glob(os.path.join(SYSFS, "class/drm/card*")):
        name = os.path.basename(folder)
        if not re.fullmatch(r"card\d+", name):
            continue                 # card0-HDMI-A-1 and so on: its sockets
        device = os.path.join(folder, "device")
        driver = os.path.join(device, "driver")
        driver = os.path.basename(os.path.realpath(driver)) if os.path.exists(driver) else ""
        one_go = atomic(os.path.join(DRI, name))
        if one_go is None and driver in ("nouveau", "radeon"):
            one_go = False           # the two that were still like this when this was written
        out.append({"name": name, "driver": driver, "vendor": _hex(_read(os.path.join(device, "vendor"))),
                    "device": _hex(_read(os.path.join(device, "device"))),
                    "main": _read(os.path.join(device, "boot_vga")) == "1", "atomic": one_go,
                    "screens": [os.path.basename(s).split("-", 1)[1] for s in sorted(glob.glob(folder + "-*"))
                                if _read(os.path.join(s, "status")) == "connected"]})
    return sorted(out, key=lambda c: (not c["main"], not c["screens"], int(c["name"][4:])))


def has_3d():
    """Is there a driver that can calculate pictures, not only show them?"""
    return bool(glob.glob(os.path.join(DRI, "renderD*")))


def installed(found):
    """The versions that decide how pictures turn out. Another answer than last time
    means: what failed before deserves a new try."""
    def version(pattern, after):
        hit = next(iter(sorted(glob.glob(os.path.join(LIBS, pattern)))), "")
        return re.sub(r"\.so$", "", os.path.basename(hit).removeprefix(after)) or "?"
    main = found[0] if found else {"driver": "none", "device": 0}
    own = _read(os.path.join(SYSFS, "module/nvidia/version"))
    gtk = re.sub(r"^(\d+)(\d\d)\.", r"4.\1.", version("libgtk-4.so.1.*", "libgtk-4.so.1."))       # 2400.2 is 4.24.2
    return (f"{main['driver'] or 'no driver'} {own or os.uname().release}, card {main['device']:04x}, "
            f"Mesa {version('libgallium-*.so', 'libgallium-')}, GTK {gtk}")


# ---------------------------------------------------------------- what Mochi remembers
EMPTY = {"for": "",                  # the versions the rest belongs to
         "crashes": [],              # when the desktop's drawing crashed lately
         "crashed": {},              # way -> why it is left out
         "tests": {},                # way -> "" (correct) or what the picture test saw
         "last": {},                 # the choice at the last login
         "tell": "",                 # what the person should hear once
         "history": []}              # [when, what and why], newest last


def _file(kind="STATE", folder=".local/state", name="graphics.json"):
    base = os.environ.get(f"XDG_{kind}_HOME") or os.path.join(os.path.expanduser("~"), folder)
    return os.path.join(base, "mochi", name)


def remembered():
    try:
        with open(_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    state = {k: data[k] if isinstance(data.get(k), type(v)) else type(v)(v) for k, v in EMPTY.items()}
    state["crashes"] = [t for t in state["crashes"] if isinstance(t, (int, float))]
    state["history"] = [h for h in state["history"] if isinstance(h, list) and list(map(type, h)) == [str, str]]
    for key in ("crashed", "tests"):
        state[key] = {way: why for way, why in state[key].items() if way in WAYS and isinstance(why, str)}
    return state


@contextlib.contextmanager
def _memory():
    """Read, change, write back; one program at a time."""
    os.makedirs(os.path.dirname(_file()), exist_ok=True)
    with open(_file() + ".lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = remembered()
        yield state
        with open(_file() + ".tmp", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(_file() + ".tmp", _file())


def _note(state, text):
    state["history"] = state["history"][-19:] + [[time.strftime("%Y-%m-%d %H:%M"), text]]


def message():
    """Something the person should hear, once."""
    if not remembered()["tell"]:
        return ""
    with _memory() as state:
        text, state["tell"] = state["tell"], ""
    return text


# ---------------------------------------------------------------- the choice
def wishes():
    """The person's own choices (Mochi Settings). Read directly: this runs before the
    desktop starts and shouldn't load more than it needs."""
    try:
        with open(_file("CONFIG", ".config", "shell.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    data = data if isinstance(data, dict) else {}
    return {key: data[key] for key, known in (("pointer", POINTERS), ("drawing", WAYS)) if data.get(key) in known}


def decide(found, state, wish):
    """{"pointer": (choice, why), "drawing": (choice or "" for GTK's own, why), "glass": ("light"
    or "", why), "known": is this a card with a known fault}"""
    old = [c for c in ([c for c in found if c["screens"]] or found) if c["atomic"] is False]
    if wish.get("pointer"):
        pointer = wish["pointer"], "you chose this"
    elif old:
        pointer = "desktop", f"this graphics driver ({old[0]['driver'] or 'unknown'}) would make its own pointer flicker"
    else:
        pointer = "card", USUAL

    main = found[0] if found else {"driver": "", "vendor": 0, "device": 0}
    known = main["driver"] == "nouveau" and main["vendor"] == NVIDIA and main["device"] < TURING
    # The same cards: nouveau can only raise the clock from Turing on (its page "PowerManagement").
    glass = ("light", "the open NVIDIA driver can't run a card of this age at full speed") if known else ("", USUAL)
    order = ("gl", "cairo") if known else ("", "gl", "cairo")
    if wish.get("drawing"):
        return {"pointer": pointer, "drawing": (wish["drawing"], "you chose this"), "glass": glass, "known": known}
    way = next((w for w in order if (w or "vulkan") not in state["crashed"]), "cairo")
    if way != order[0]:
        why = f"{NAMES[order[0] or 'vulkan']} is left out: {state['crashed'][order[0] or 'vulkan']}"
    elif known:
        why = "the open NVIDIA driver drew broken rings and shadows on a card of this age"
    else:
        why = USUAL
    return {"pointer": pointer, "drawing": (way, why), "glass": glass, "known": known}


def in_words(what, choice, why):
    if what == "pointer":
        return f"Pointer drawn by the {'desktop' if choice == 'desktop' else 'graphics card'}: {why}."
    if what == "glass":
        return f"Glass softened lightly: {why}." if choice else "Glass softened as designed."
    if not choice:
        return "Apps and panels drawn the usual way."
    return f"Apps and panels drawn {'by the processor' if choice == 'cairo' else 'with ' + NAMES[choice]}: {why}."


def now():
    """The choice as it would be at the next login."""
    return decide(cards(), remembered(), wishes())


def start():
    """For mochi-session: the choices as KEY=value on the output, the reasons on the error output."""
    found = cards()
    state, choice = remembered(), None
    try:
        with _memory() as state:
            have = installed(found)
            if state["for"] != have:
                if state["crashed"]:
                    _note(state, "Another driver or toolkit version: the ways of drawing that were left out get a new try.")
                state.update({"for": have, "crashes": [], "crashed": {}, "tests": {}})
            choice = decide(found, state, wishes())
            for what, first in (("pointer", None), ("drawing", None), ("glass", ["", USUAL])):
                if state["last"].get(what, first) != list(choice[what]):
                    _note(state, in_words(what, *choice[what]))
            state["last"] = {what: list(choice[what]) for what in CHOICES}
    except OSError as err:                       # a full or read-only disk: decide without a memory
        print(f"can't write {_file()}: {err}", file=sys.stderr)
        choice = choice or decide(found, state, wishes())
    for c in found:
        print(f"{c['name']}: {c['driver'] or 'no driver'} [{c['vendor']:04x}:{c['device']:04x}], changes "
              f"{ {True: 'in one go', False: 'one by one', None: 'unknown'}[c['atomic']]}, screens: {', '.join(c['screens']) or 'none'}",
              file=sys.stderr)
    for what in CHOICES:
        print(in_words(what, *choice[what]), file=sys.stderr)
    # What this card needs, not what the person chose: a choice is written in look.lua, and
    # going back to "Automatic" has to work without a new login.
    print(f"MOCHI_POINTER={decide(found, state, {})['pointer'][0]}")
    if choice["glass"][0]:
        print(f"MOCHI_GLASS={choice['glass'][0]}")
    if choice["drawing"][0]:
        print(f"GSK_RENDERER={choice['drawing'][0]}")


# ---------------------------------------------------------------- a change without a new login
def in_use():
    """How programs that start now are told to draw: a way, or "" for GTK's own choice."""
    try:
        said = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return os.environ.get("GSK_RENDERER", "")
    return next((line.partition("=")[2] for line in said.splitlines() if line.startswith("GSK_RENDERER=")), "")


def hand_on(way):
    """Tell everything that starts programs: D-Bus, systemd and Hyprland. An empty value is GTK's
    own choice; only systemd can really forget a variable."""
    import mochi_hypr
    subprocess.run(["dbus-update-activation-environment", "--systemd", f"GSK_RENDERER={way}"], check=True, capture_output=True, timeout=10)
    if not way:
        subprocess.run(["systemctl", "--user", "unset-environment", "GSK_RENDERER"], check=True, capture_output=True, timeout=10)
    if mochi_hypr.available():
        mochi_hypr.evaluate(f'hl.env("GSK_RENDERER", "{way}")')


def switch():
    """Use the chosen way now: the bar, the dock and the panels start again, programs follow
    when they are opened the next time. Returns the way."""
    want = now()["drawing"][0] or ("" if has_3d() else "cairo")
    hand_on(want)
    subprocess.run(["systemctl", "--user", "--no-block", "restart", "mochi-shell.service"], check=True, capture_output=True, timeout=10)
    return want


# ---------------------------------------------------------------- when drawing crashes the desktop
def stopped(code, status, way):
    """For mochi-shell.service, after every stop. Two crashes in a row: draw another way,
    so that the desktop comes back, and say so. Returns the new way, or None."""
    if code not in ("killed", "dumped") or status not in CRASHES or way == "cairo":
        return None
    found = cards()
    with _memory() as state:
        now_ = time.time()
        state["crashes"] = [t for t in state["crashes"] if 0 <= now_ - t < IN_A_ROW] + [now_]
        if len(state["crashes"]) < 2:
            _note(state, f"The desktop crashed ({status}) while drawing with {NAMES[way or 'vulkan']}.")
            return None
        state["crashes"] = []
        state["crashed"][way or "vulkan"] = "the desktop crashed twice while drawing with it"
        new = decide(found, state, {})["drawing"][0]
        if new in ("", way):
            new = "cairo"
        by = "the processor draws it" if new == "cairo" else f"it is drawn with {NAMES[new]}"
        state["tell"] = f"The desktop crashed twice while drawing with {NAMES[way or 'vulkan']}. Now {by}."
        _note(state, state["tell"])
    return new


# ---------------------------------------------------------------- the test picture
WIDE, HIGH = 232, 148
# What is looked at: name -> places in the picture (x, y, w, h).
PLACES = {"rings": [(14, 14, 204, 36), (32, 81, 26, 26), (68, 77, 34, 34)],
          "shadows": [(2, 120, 132, 26), (2, 84, 14, 34), (120, 84, 14, 34), (142, 120, 76, 24), (206, 84, 12, 34)],
          "corners": [(18, 70, 14, 14), (104, 70, 14, 14), (18, 104, 14, 14), (104, 104, 14, 14),
                      (156, 70, 14, 14), (190, 70, 14, 14), (156, 104, 14, 14), (190, 104, 14, 14)]}
SAYS = {"rings": "rings are incomplete", "shadows": "shadows are wrong", "corners": "round corners are wrong"}


def scene(scale):
    """Colour buttons with a ring, a card with a soft shadow, an icon tile: what Mochi's
    windows are made of, with the same drawing commands and sizes."""
    from gi.repository import Gdk, Graphene, Gsk, Gtk

    def colour(text):
        c = Gdk.RGBA()
        c.parse(text)
        return c

    def rect(x, y, w, h):
        return Graphene.Rect().init(x, y, w, h)

    def rounded(x, y, w, h, r):
        shape = Gsk.RoundedRect()
        shape.init_from_rect(rect(x, y, w, h), r)
        return shape

    def fill(shape, paint):
        s.push_rounded_clip(shape)
        s.append_color(colour(paint), shape.bounds)
        s.pop()

    def ring(x, y, size, wide, paint):
        s.append_border(rounded(x, y, size, size, size / 2), [wide] * 4, [colour(paint)] * 4)
    s = Gtk.Snapshot()
    s.scale(scale, scale)
    s.append_color(colour("#1b2523"), rect(0, 0, WIDE, 56))
    s.append_color(colour("#dfe7e4"), rect(0, 56, WIDE, HIGH - 56))      # shadows show on something light
    for i, paint in enumerate(("#7fe3c0", "#8fb8ff", "#c7b6ff", "#ffb7a8", "#e8d08a")):
        dot = rounded(18 + 42 * i, 18, 28, 28, 14)
        fill(dot, paint)
        s.append_inset_shadow(dot, colour("rgba(128,128,128,.5)"), 0, 0, 1, 0)
        ring(14 + 42 * i, 14, 36, 2, "#ffffff")
    card = rounded(18, 70, 100, 48, 14)
    s.append_outset_shadow(card, colour("rgba(0,0,0,.55)"), 0, 8, 0, 20)
    fill(card, "#24332f")
    s.append_border(card, [1] * 4, [colour("rgba(255,255,255,.3)")] * 4)
    ring(34, 83, 22, 2, "#9fb5ae")
    ring(70, 79, 30, 4, "#7fe3c0")
    tile = rounded(156, 70, 48, 48, 14)
    s.append_outset_shadow(tile, colour("rgba(0,0,0,.55)"), 0, 6, 0, 14)
    fill(tile, "#7fe3c0")
    s.append_inset_shadow(tile, colour("rgba(255,255,255,.7)"), 0, 1, 0, 0)
    return s.to_node()


# name -> (from this difference on a pixel is off, so many pixels may be off, the average difference
# allowed). Measured: OpenGL and Vulkan reach 23 levels at the edge of a ring and 14 in a shadow, 1.2
# on average; an eighth of one ring missing is 32 pixels, a shadow in steps averages 3 to 4.
LIMITS = {"rings": (70, 14, 6), "shadows": (24, 40, 2.2), "corners": (70, 6, 6)}


def wrong(right, tested, wide, scale):
    """What differs clearly from the processor's picture: a list of names from PLACES.
    Both pictures are rows of 4-byte pixels."""
    found = []
    for name, places in PLACES.items():
        limit, may_be_off, average = LIMITS[name]
        off = total = seen = 0
        for x, y, w, h in places:
            for row in range(round(y * scale), round((y + h) * scale)):
                a = (row * wide + round(x * scale)) * 4
                z = a + round(w * scale) * 4
                seen += z - a
                if right[a:z] == tested[a:z]:
                    continue
                gaps = [abs(p - q) for p, q in zip(right[a:z], tested[a:z])]
                total += sum(gaps)
                off += sum(1 for i in range(0, z - a, 4) if max(gaps[i:i + 3]) > limit)
        if off > may_be_off * scale * scale or total > average * seen * .75:      # a quarter of the bytes is opacity
            found.append(name)
    return found


def draw(way, path, scale=1):
    """Draw the picture one way, off the screen, and compare it with the processor's.
    Runs in a program of its own (`mochi-graphics draw`): a broken driver may take it down."""
    import gi
    for name, version in (("Gtk", "4.0"), ("Gdk", "4.0"), ("Gsk", "4.0"), ("Graphene", "1.0")):
        gi.require_version(name, version)
    from gi.repository import Gdk, Graphene, Gsk, Gtk
    if not Gtk.init_check():
        raise RuntimeError("there is no screen to draw for")
    area = Graphene.Rect().init(0, 0, WIDE * scale, HIGH * scale)
    pixels = []
    for kind in ("cairo", way) if way != "cairo" else ("cairo",):
        renderer = {"cairo": Gsk.CairoRenderer, "gl": Gsk.GLRenderer, "vulkan": getattr(Gsk, "VulkanRenderer", None)}[kind]()
        renderer.realize_for_display(Gdk.Display.get_default())
        texture = renderer.render_texture(scene(scale), area)
        take = Gdk.TextureDownloader.new(texture)
        take.set_format(Gdk.MemoryFormat.R8G8B8A8)
        data, stride = take.download_bytes()
        data = data.get_data()
        pixels.append(b"".join(data[r * stride:r * stride + texture.get_width() * 4] for r in range(texture.get_height())))
        texture.save_to_png(path)
        by = _gl_name() if kind == "gl" else ""
        renderer.unrealize()
    return {"wrong": wrong(pixels[0], pixels[-1], WIDE * scale, scale), "by": by}


def _gl_name():
    """What OpenGL calls the card (NV137, llvmpipe…)."""
    import ctypes
    try:
        egl = ctypes.CDLL("libEGL.so.1")
        egl.eglGetProcAddress.restype = ctypes.c_void_p
        ask = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_uint)(egl.eglGetProcAddress(b"glGetString"))
        return (ask(0x1F01) or b"").decode(errors="replace")
    except (OSError, TypeError, AttributeError):
        return ""


def test(ways=WAYS, scale=1, folder=None, patience=25):
    """Draw the picture every way. way -> {"ok", "says", "by", "picture", "soft"}; ok is None where
    the way isn't there at all."""
    folder = folder or _file("CACHE", ".cache", "graphics")
    os.makedirs(folder, exist_ok=True)
    out = {}
    for way in ways:
        path = os.path.join(folder, way + ".png")
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        env = {k: v for k, v in os.environ.items() if k != "GSK_RENDERER"}
        env["GDK_DEBUG"] = "vulkan"                  # makes GTK name the card it uses for Vulkan
        try:
            run = subprocess.run([shutil.which("mochi-graphics") or "/usr/bin/mochi-graphics", "draw", way, path, str(scale)],
                                 capture_output=True, text=True, errors="replace", timeout=patience, env=env)
        except subprocess.TimeoutExpired:
            out[way] = {"ok": False, "says": "took too long", "by": "", "picture": "", "soft": False}
            continue
        line = next((ln for ln in reversed(run.stdout.splitlines()) if ln.startswith("{")), "")
        got = json.loads(line) if line else {}
        by = got.get("by") or (_vulkan_name(run.stdout, run.stderr) if way == "vulkan" else "")
        res = {"by": by, "picture": path if run.returncode == 0 and os.path.exists(path) else "", "soft": "llvmpipe" in by or "(CPU)" in by}
        if run.returncode < 0:
            res.update(ok=False, says=f"crashed ({signal.Signals(-run.returncode).name})")
        elif "error" in got or not got:
            res.update(ok=None, says="isn't available here")
        else:
            res.update(ok=not got["wrong"], says=" and ".join(SAYS[w] for w in got["wrong"]) or "correct")
        out[way] = res
    with contextlib.suppress(OSError), _memory() as state:
        for way, res in out.items():
            if res["ok"] is not None:
                state["tests"][way] = "" if res["ok"] else res["says"]
        _note(state, "Picture test: " + "; ".join(f"{NAMES[w]} {r['says']}" + (" (without the card)" if r["soft"] else "")
                                                   for w, r in out.items()) + ".")
    return out


def _vulkan_name(output, errors):
    """The card GTK took for Vulkan, from its own report."""
    names = re.findall(r"^Vulkan Device \d+:\n\s+(.+)$", output, re.M)
    used = re.search(r"Using Vulkan device (\d+)", errors)
    index = int(used[1]) if used else 0
    return names[index] if index < len(names) else ""
