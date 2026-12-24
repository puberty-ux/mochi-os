"""How a window looks on its way into the dock and out of it.

fly     it gets smaller, moves to its icon and fades there
genie   an experiment: it is bent into a funnel and pours into its icon

Both only need a picture of the window and GTK. No plugin for Hyprland, so nothing that has to match its
version, and nothing that could get in the way of the window itself."""

from gi.repository import Graphene, Gsk, Gtk

from .ease import bezier

# (milliseconds at normal speed, curve): off with the first picture, and a soft landing
AWAY, BACK = (380, bezier(.33, .08, .3, 1)), (360, bezier(.3, .3, .2, 1))
POUR, RISE = (440, bezier(.3, .12, .35, 1)), (440, bezier(.3, .3, .25, 1))         # the genie has a longer way
STRIPS = 48
SHADOW_GOES = .1


def way(home, bent=False):
    """How long it takes, and how it moves: back to its place, or into the dock."""
    return (RISE if home else POUR) if bent else (BACK if home else AWAY)


def rect(x, y, w, h):
    return Graphene.Rect().init(x, y, w, h)


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def opacity(p):
    """Whole until it is nearly there; gone when it is in its icon."""
    return 1 - smooth((p - .86) / .14)


class Card:
    """A window's picture with everything that belongs to it, so that nobody sees the change from the window to its
    picture: round corners, the fine line, the shadow, and behind glass the softened wallpaper."""

    def __init__(self, picture, wide, high, radius=0, line=None, shadow=None, behind=None):
        self.picture, self.wide, self.high = picture, wide, high
        self.radius, self.line, self.shadow = radius, line, shadow          # line: (px, colour), shadow: a colour
        self.behind = behind                                                # draws what is behind the glass
        self.strips = None

    def outline(self, radius, out=0):
        box = Gsk.RoundedRect()
        box.init_from_rect(rect(-out, -out, self.wide + 2 * out, self.high + 2 * out),
                           min(radius, self.wide / 2, self.high / 2) + (out if radius else 0))
        return box

    def draw(self, s, radius=None, shadow=1.0, line=1.0):
        """In the window's own size, at 0, 0. shadow, line: how much of them is there."""
        radius = self.radius if radius is None else radius
        self.shade(s, radius, shadow)
        s.push_rounded_clip(self.outline(radius))
        if self.behind is not None:
            self.behind(s)
        s.append_scaled_texture(self.picture, Gsk.ScalingFilter.TRILINEAR, rect(0, 0, self.wide, self.high))
        s.pop()
        if self.line is not None and line > 0:
            wide, colour = self.line                                        # Hyprland draws it around the window
            s.append_border(self.outline(radius, wide), [wide] * 4, [faint(colour, line)] * 4)

    def shade(self, s, radius, much):
        if self.shadow is not None and much > 0:
            s.append_outset_shadow(self.outline(radius), faint(self.shadow, much), 0, 10, 7, 13)     # like Hyprland's own

    def cut(self, renderer, flat):
        """All of it in one picture, cut into strips: the genie bends each strip a little."""
        if self.strips is None:
            out = self.line[0] if self.line else 0
            wide, high = self.wide + 2 * out, self.high + 2 * out
            fine = max(1.0, min(2.0, self.picture.get_width() / self.wide))          # a sharp screen has more dots
            s = Gtk.Snapshot()
            s.scale(fine, fine)
            s.translate(Graphene.Point().init(out, out))
            self.draw(s, shadow=0)
            sheet = renderer.render_texture(s.to_node(), rect(0, 0, wide * fine, high * fine))
            self.strips = strips(Gsk.TextureScaleNode.new(sheet, rect(0, 0, wide, high), Gsk.ScalingFilter.LINEAR), wide, high, flat)
        return self.strips


def strips(node, wide, high, flat=False):
    """Something drawn, cut across the way it will pour: (where a strip begins, where it ends, the strip)."""
    found, long = [], wide if flat else high
    for i in range(STRIPS):
        a, b = long * i / STRIPS, min(long, long * (i + 1) / STRIPS + 1.5)       # they overlap: no gaps
        part = rect(a, 0, b - a, high) if flat else rect(0, a, wide, b - a)
        found.append((a / long, b / long, Gsk.ClipNode.new(node, part)))
    return found


def faint(colour, much):
    if much >= 1:
        return colour
    paler = colour.copy()
    paler.alpha *= much
    return paler


def fly(s, card, box, icon, p, there=1.0, dress=1.0):
    """box: the window's place (x, y, width, height); icon: (middle x, middle y, size); p: 0 there, 1 in the dock.
    there: how much of the picture is left; dress: how much of its line and shadow."""
    (x, y, w, h), (ix, iy, size) = box, icon
    alpha = opacity(p) * there
    if alpha <= 0:
        return
    k = 1 - (1 - min(size / w, size / h)) * p
    s.save()
    s.translate(Graphene.Point().init(x + w / 2 + (ix - x - w / 2) * p - w * k / 2, y + h / 2 + (iy - y - h / 2) * p - h * k / 2))
    s.scale(k * w / card.wide, k * h / card.high)
    if alpha < 1:
        s.push_opacity(alpha)
    card.draw(s, card.radius + (size * .27 / k - card.radius) * p * p, dress, dress)
    if alpha < 1:
        s.pop()
    s.restore()


def funnel(box, icon, p, side="bottom"):
    """The genie's shape: for every line across the window (0: its far edge, 1: the edge at the dock) where that line
    begins and ends. For a dock at the bottom: (y, left, right)."""
    x, y, w, h = box
    ix, iy, size = icon
    if side in ("left", "right"):                   # the same, lying down
        x, y, w, h, ix, iy = y, (x if side == "right" else -x - w), h, w, iy, (ix if side == "right" else -ix)
    bend, near, far = smooth(p / .5), smooth(p / .55), smooth((p - .22) / .78)
    top, bottom, mouth = y + (iy - y) * far, y + h + (iy - y - h) * near, size * .5
    long = max(1.0, iy - y)

    def line(u):
        at = top + (bottom - top) * u
        c = smooth((at - y) / long) * bend
        return at, x + (ix - mouth / 2 - x) * c, x + w + (ix + mouth / 2 - x - w) * c
    return line


def genie(s, card, box, icon, p, renderer, side="bottom", there=1.0, dress=1.0):
    """The same way, bent. At its place it is the plain picture."""
    x, y, w, h = box
    out = card.line[0] if card.line else 0
    wide, high, around = card.wide + 2 * out, card.high + 2 * out, (x - out, y - out, w + 2 * out, h + 2 * out)
    flat = side in ("left", "right")
    if p <= 0:
        if card.strips is None:                     # under the picture, unseen: cutting it and loading the graphics
            pour(s, card.cut(renderer, flat), wide, high, around, icon, .0001, side)         # card's programs takes time
        fly(s, card, box, icon, 0, there, dress)
        return
    parts = card.cut(renderer, flat)
    alpha = opacity(p) * there
    if alpha <= 0:
        return
    if p < SHADOW_GOES:                             # a shadow can't be bent: it is gone before anybody sees that
        s.save()
        s.translate(Graphene.Point().init(x, y))
        s.scale(w / card.wide, h / card.high)
        card.shade(s, card.radius, dress * (1 - p / SHADOW_GOES))
        s.restore()
    pour(s, parts, wide, high, around, icon, p, side, alpha)


def pour(s, parts, wide, high, box, icon, p, side="bottom", alpha=1.0):
    """Strips of something wide x high, each where the funnel has it at p."""
    line, nodes = funnel(box, icon, p, side), []
    for a, b, node in parts:
        if side == "left":
            a, b = 1 - b, 1 - a                     # its left edge is at the dock
        nodes.append(Gsk.TransformNode.new(node, _bent(side, wide, high, a, b, line(a), line(b))))
    if alpha < 1:
        s.push_opacity(alpha)
    s.append_node(Gsk.ContainerNode.new(nodes))
    if alpha < 1:
        s.pop()


def _bent(side, wide, high, a, b, begin, end):
    """Moves one strip to its place in the funnel: from a rectangle to a piece that is wider at one end. That is what
    perspective does, so it is written as one."""
    (y0, l0, r0), (y1, l1, r1) = begin, end
    if side in ("left", "right"):
        wide, high = high, wide
    start, part = a * high, (b - a) * high
    turn = max(r0 - l0, .5) / max(r1 - l1, .5)              # how much further away its far end seems
    g = (turn - 1) / part
    across, slant, down = (r0 - l0) / wide, (l1 * turn - l0) / part, (y1 * turn - y0) / part
    at, top, far = l0 - slant * start, y0 - down * start, 1 - g * start
    if side == "bottom":
        rows = (across, 0, 0, 0, slant, down, 0, g, 0, 0, 1, 0, at, top, 0, far)
    elif side == "right":
        rows = (down, slant, 0, g, 0, across, 0, 0, 0, 0, 1, 0, top, at, 0, far)
    else:                                                   # the dock at the left: everything runs backwards
        rows = (down, -slant, 0, -g, 0, across, 0, 0, 0, 0, 1, 0, -top - down * high, at + slant * high, 0, far + g * high)
    return Gsk.Transform.new().matrix(Graphene.Matrix().init_from_float(rows))
