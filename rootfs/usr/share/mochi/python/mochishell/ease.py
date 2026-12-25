"""Mochi's movement curves, for things the stylesheet can't move itself."""


def bezier(x1, y1, x2, y2):
    """A CSS cubic-bezier() as a function from time (0-1) to progress."""
    def curve(a, b, s):
        return 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3

    def ease(t):
        if t <= 0:
            return 0.0
        if t >= 1:
            return 1.0
        low, high = 0.0, 1.0
        for _ in range(18):
            mid = (low + high) / 2
            if curve(x1, x2, mid) < t:
                low = mid
            else:
                high = mid
        return curve(y1, y2, (low + high) / 2)
    return ease


GLIDE = bezier(.22, 1, .36, 1)      # things that appear
SETTLE = bezier(.32, .72, 0, 1)     # things that move
LEAVE = bezier(.4, 0, 1, 1)         # things that go
SWAP = bezier(.65, 0, .35, 1)       # things that change where they are
DRAW = bezier(.3, .2, .3, 1)        # lines that are drawn, levels that rise and fall: starts at once, arrives softly


class Tween:
    """One number on its way somewhere. at(now) gives its value; now in microseconds."""

    def __init__(self, value=0.0):
        self.start = self.end = value
        self.began, self.length, self.ease = 0, 0, GLIDE

    def go(self, to, ms, now, ease=GLIDE):
        self.start = self.at(now)
        self.end, self.began, self.length, self.ease = to, now, ms * 1000, ease
        return self

    def set(self, value):
        self.start = self.end = value
        self.length = 0

    def at(self, now):
        if self.length <= 0 or now >= self.began + self.length:
            return self.end
        return self.start + (self.end - self.start) * self.ease((now - self.began) / self.length)

    def busy(self, now):
        return self.length > 0 and now < self.began + self.length
