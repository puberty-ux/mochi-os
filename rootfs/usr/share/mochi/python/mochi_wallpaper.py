"""Wallpapers: the gallery, which one shows where and when, and drawing it to size.

A wallpaper is a Mochi one (its id in gallery.json) or the path of a picture.
render() returns a picture that already has the screen's exact size, so the
desktop never keeps a bigger one in memory. backdrop() measures how light and
dark it is behind each panel; the theme uses that to keep text readable.
"""

import array
import ctypes
import datetime
import json
import math
import os

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

import mochi_theme  # noqa: E402

try:
    # A freed picture goes straight back to the system. Left to itself, the C library learns from the first one that big
    # pieces are normal here and keeps up to two of them for the next time, in every arena (there is one per busy
    # thread): 60 MB after a few other wallpapers.
    _c = ctypes.CDLL(None)
    _c.mallopt(-3, 1 << 20)           # M_MMAP_THRESHOLD: from 1 MB on, every piece is on its own
    _c.mallopt(-1, 4 << 20)           # M_TRIM_THRESHOLD: more than 4 MB free at the end of an arena go back, too
except (OSError, AttributeError):     # another C library
    pass

FOLDER = os.environ.get("MOCHI_WALLPAPERS", "/usr/share/mochi/wallpapers")
DEFAULT = "first-light"
KINDS = ("Monochrome", "Colourful", "Original")
YOURS = "Yours"
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".bmp", ".tif", ".tiff", ".gif", ".svg")
SMALL = 4            # soft() starts from a copy this many times smaller: enough for something without edges
FINE = .22           # and the softer it gets, the fewer pixels it needs: one every .22 of the blur's width

# Where each panel sits on the screen (left, top, right, bottom, as fractions).
SPOTS = {"bar": (0, 0, 1, .06), "dock": (.18, .86, .82, 1), "launcher": (.05, .15, .56, .90),
         "quick": (.76, .04, 1, .90), "notifications": (.76, .04, 1, .90), "widgets": (.80, .80, 1, 1),
         "menu": (0, .04, .5, .5), "window": (0, 0, 1, 1)}


def gallery():
    """[{id, name, kind, file, by}] of the wallpapers that come with Mochi."""
    try:
        with open(os.path.join(FOLDER, "gallery.json"), encoding="utf-8") as fh:
            items = json.load(fh)["wallpapers"]
    except (OSError, ValueError, KeyError):
        items = []
    out = []
    for w in items:
        path = os.path.join(FOLDER, w["file"])
        if os.path.isfile(path):
            out.append(dict(w, path=path))
    return out


def file_for(choice):
    """The picture file of an id or path; Mochi's first one when it is gone."""
    if choice and os.path.isabs(choice) and os.path.isfile(choice):
        return choice
    items = {w["id"]: w["path"] for w in gallery()}
    return items.get(choice) or items.get(DEFAULT) or next(iter(items.values()), "")


def name_of(choice):
    for w in gallery():
        if w["id"] == choice:
            return w["name"]
    return os.path.splitext(os.path.basename(choice))[0] if choice else ""


def is_picture(path):
    return os.path.isfile(path) and path.lower().endswith(PICTURES)


def group(prefs, choice):
    """The wallpapers `choice` belongs to: a kind, or the person's own pictures."""
    items = gallery()
    kind = next((w["kind"] for w in items if w["id"] == choice), YOURS)
    if kind == YOURS:
        mine = [p for p in prefs["pictures"] if os.path.isfile(p)]
        return mine or [choice]
    return [w["id"] for w in items if w["kind"] == kind]


def chosen(prefs, now=None):
    """The wallpaper for now, before any screen or workspace of its own."""
    now = now or datetime.datetime.now()
    choice = prefs["wallpaper"]
    if prefs["wallpaper_change"] == "daily":
        ids = group(prefs, choice)
        start = ids.index(choice) if choice in ids else 0
        since = prefs.get("wallpaper_since") or now.date().toordinal()
        return ids[(start + now.date().toordinal() - since) % len(ids)]
    if prefs["wallpaper_change"] == "times" and prefs["wallpaper_times"]:
        times = sorted((t, w) for t, w in prefs["wallpaper_times"])
        clock = now.strftime("%H:%M")
        past = [w for t, w in times if t <= clock]
        return past[-1] if past else times[-1][1]
    return choice


def for_screen(prefs, screen="", workspace=None, now=None):
    """What one screen shows: its workspace's own, its own, or the common one."""
    own = prefs["wallpaper_spaces"].get(str(workspace)) if workspace else None
    return own or prefs["wallpaper_screens"].get(screen) or chosen(prefs, now)


def for_lock(prefs, now=None):
    return prefs["lock_wallpaper"] or chosen(prefs, now)


# ---------------------------------------------------------------- drawing
def _soften(pix, radius):
    """Blur by shrinking and growing again, twice: smooth, and quick for any size."""
    w, h = pix.get_width(), pix.get_height()
    for part in (1.0, .6):
        f = max(1.0, radius * part / 1.6)
        small = pix.scale_simple(max(2, round(w / f)), max(2, round(h / f)), GdkPixbuf.InterpType.BILINEAR)
        pix = small.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    return pix


def render(path, width, height, fit="fill", x=50, y=50, zoom=130, blur=0):
    """The picture at exactly width x height, as the settings ask for. x, y and
    zoom choose the part that shows with "crop"; the other fits are centred."""
    _fmt, iw, ih = GdkPixbuf.Pixbuf.get_file_info(path)
    if not iw or not ih:
        iw, ih = width, height
    if fit == "stretch":
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, height, False)
    elif fit == "fit":
        scale = min(width / iw, height / ih)
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, max(1, round(iw * scale)), max(1, round(ih * scale)), False)
    else:
        scale = max(width / iw, height / ih) * (zoom / 100 if fit == "crop" else 1)
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, max(width, round(iw * scale)),
                                                      max(height, round(ih * scale)), False)
    pix = pix.apply_embedded_orientation() or pix
    out = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    out.fill(0x0B0C0DFF)
    pw, ph = pix.get_width(), pix.get_height()
    if fit == "fit":
        left, top = (width - pw) // 2, (height - ph) // 2
    elif fit == "crop":
        left, top = round((width - pw) * x / 100), round((height - ph) * y / 100)
    else:
        left, top = round((width - pw) / 2), round((height - ph) / 2)
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(width, left + pw), min(height, top + ph)
    if x1 > x0 and y1 > y0:
        pix.composite(out, x0, y0, x1 - x0, y1 - y0, left, top, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
    return _soften(out, blur) if blur else out


def small(pix):
    """The copy that soft() starts from."""
    return pix.scale_simple(max(2, round(pix.get_width() / SMALL)), max(2, round(pix.get_height() / SMALL)),
                            GdkPixbuf.InterpType.BILINEAR)


class _Vivid(dict):
    """What Hyprland's blur does to a colour besides softening it (blurprepare.glsl, blur1.glsl): a little
    contrast, and more colour where something is bright or colourful, not where it is dark. For the Lens
    style also some milk, (colour, share), mixed in as light, not as numbers (acrylicfinish.frag). Looked up
    by colour, because a soft picture has few: the lowest two bits of red, green and blue are left out."""
    HIGH, LOW = 0xFFFCFCFC, 0x00030303

    def __init__(self, vibrancy, contrast, milk=None):
        super().__init__()
        self.vibrancy, self.contrast = vibrancy, contrast
        colour, self.share = milk or ("#000000", 0)
        self.milk = [mochi_theme.light_of(v / 255) for v in mochi_theme.rgb(colour)]

    def __missing__(self, word):
        def gain(v):
            low = .5 * (2 * min(v, 1 - v)) ** self.contrast
            return low if v < .5 else 1 - low
        # Every growing in soft() rounds up, by half a step on average: three times.
        r, g, b = rgb = [gain(max(0, (word >> s & 255) - 1.5) / 255) for s in (0, 8, 16)]
        top, bottom = max(rgb), min(rgb)
        light = (top + bottom) / 2
        colour = (top - bottom) / (2 * min(light, 1 - light)) if 0 < light < 1 else 0
        more = 1.0
        if colour > 0:
            seen = math.sqrt(.299 * r * r + .587 * g * g + .114 * b * b)
            seen = .8 - math.sqrt(max(0, .64 - seen ** 2)) if seen <= .8 else .8 + math.sqrt(max(0, .04 - (1 - seen) ** 2))
            at = 1 - (1 - colour * math.cos(.93)) ** 2 - (1 - seen * math.sin(.93)) ** 2
            at = max(0, min(1, (at + .22) / .66))
            more = min(1, colour + at * at * (3 - 2 * at) * self.vibrancy) / colour
        out = word & 0xFF000000
        for s, v, white in zip((0, 8, 16), rgb, self.milk):
            v = max(0, light + (v - light) * more)
            if self.share:
                v = mochi_theme.value_of(mochi_theme.light_of(v) * (1 - self.share) + white * self.share)
            out |= max(0, min(252, round(255 * v))) << s
        self[word] = out
        return out


def soft(copy, width, vibrancy=0.0, contrast=1.0, milk=None):
    """The picture as Hyprland's blur shows it behind glass: softened like a Gaussian blur of `width` px on
    the screen, its colours changed the same way. Still small: drawn as big as the screen, any part
    of it fits what is behind a piece of glass there."""
    def sized(part):
        """The copy, `part` times smaller than the screen (never bigger than it came)."""
        part = max(1.0, part / SMALL)
        return max(2, round(wide / part)), max(2, round(high / part)), GdkPixbuf.InterpType.BILINEAR
    wide, high = copy.get_width(), copy.get_height()
    for part in (1, .8, .6):             # smaller and bigger again, three times; together the Gaussian's width
        copy = copy.scale_simple(*sized(math.sqrt(2) * width * part)).scale_simple(*sized(width * FINE))
    w, h = copy.get_width(), copy.get_height()
    vivid, words = _Vivid(vibrancy, contrast, milk), memoryview(copy.add_alpha(False, 0, 0, 0).get_pixels()).cast("I")
    out = array.array("I", [vivid[c & _Vivid.HIGH] + (c & _Vivid.LOW) for c in words])
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(out.tobytes()), GdkPixbuf.Colorspace.RGB, True, 8, w, h, w * 4)


def cells(pix, across=32, down=18):
    """The picture as a coarse grid of average colours (rows of (r, g, b))."""
    small = pix.scale_simple(across, down, GdkPixbuf.InterpType.BILINEAR)
    data, stride, n = small.get_pixels(), small.get_rowstride(), small.get_n_channels()
    return [[tuple(data[r * stride + c * n:r * stride + c * n + 3]) for c in range(across)] for r in range(down)]


def backdrop(grids, dim=0):
    """wall(part) for mochi_theme.resolve: the darkest and the lightest colour
    behind a panel, over every wallpaper in use, after dimming."""
    keep = 1 - dim / 100
    found = {}

    def wall(part):
        if part not in found:
            left, top, right, bottom = SPOTS.get(part, SPOTS["window"])
            seen = []
            for grid in grids:
                rows, cols = len(grid), len(grid[0])
                for r in range(int(top * rows), max(int(top * rows) + 1, round(bottom * rows))):
                    for c in range(int(left * cols), max(int(left * cols) + 1, round(right * cols))):
                        seen.append(tuple(v * keep for v in grid[min(r, rows - 1)][min(c, cols - 1)]))
            seen.sort(key=mochi_theme.luminance)
            found[part] = (seen[0], seen[-1])
        return found[part]
    return wall if grids else None


def next_change(prefs, now=None):
    """Seconds until the wallpaper changes by itself (None: it doesn't)."""
    now = now or datetime.datetime.now()
    if prefs["wallpaper_change"] == "daily":
        midnight = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time(0, 0, 1))
        return (midnight - now).total_seconds()
    if prefs["wallpaper_change"] == "times" and prefs["wallpaper_times"]:
        best = None
        for t, _w in prefs["wallpaper_times"]:
            hour, minute = (int(v) for v in t.split(":"))
            at = now.replace(hour=hour, minute=minute, second=1, microsecond=0)
            if at <= now:
                at += datetime.timedelta(days=1)
            left = (at - now).total_seconds()
            best = left if best is None else min(best, left)
        return best
    return None


def import_picture(path):
    """Copy a chosen picture into Mochi's own folder, so it stays when a USB stick
    or a download goes away. Returns the new path."""
    folder = os.path.join(GLib.get_user_data_dir(), "mochi", "wallpapers")
    if os.path.dirname(os.path.abspath(path)) == folder:
        return path
    os.makedirs(folder, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(path))
    target, n = os.path.join(folder, base + ext), 1
    while os.path.exists(target):
        if os.path.getsize(target) == os.path.getsize(path):
            return target
        n += 1
        target = os.path.join(folder, f"{base}-{n}{ext}")
    with open(path, "rb") as src, open(target + ".part", "wb") as dst:
        while chunk := src.read(1 << 20):
            dst.write(chunk)
    os.replace(target + ".part", target)
    return target
