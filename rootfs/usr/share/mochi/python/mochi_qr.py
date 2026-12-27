"""The square code that a phone's camera reads. libqrencode makes it (systemd brings it along), this only asks."""

import ctypes

QUIET = 3                               # squares of white around it: cameras need them


class _Code(ctypes.Structure):
    _fields_ = [("version", ctypes.c_int), ("width", ctypes.c_int), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def squares(text):
    """Rows of True (dark) and False. Up to a sixth of it may be hidden or dirty, and it is still read."""
    lib = ctypes.CDLL("libqrencode.so.4", use_errno=True)
    lib.QRcode_encodeData.restype = ctypes.POINTER(_Code)
    lib.QRcode_encodeData.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    lib.QRcode_free.argtypes = [ctypes.POINTER(_Code)]
    lib.QRcode_free.restype = None
    raw = text.encode()
    code = lib.QRcode_encodeData(len(raw), raw, 0, 1)
    if not code:
        raise ValueError("too long for such a code")
    try:
        n, data = code.contents.width, code.contents.data
        return [[bool(data[y * n + x] & 1) for x in range(n)] for y in range(n)]
    finally:
        lib.QRcode_free(code)


def draw(cr, rows, size):
    """Black on white, whatever the look: cameras want it like that. On whole pixels, so its edges stay sharp."""
    n = len(rows) + 2 * QUIET
    one = max(size // n, 1)
    edge = (size - one * len(rows)) // 2
    cr.set_source_rgb(1, 1, 1)
    cr.paint()
    cr.set_source_rgb(.06, .06, .07)
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            if not row[x]:
                x += 1
                continue
            wide = 1
            while x + wide < len(row) and row[x + wide]:
                wide += 1
            cr.rectangle(edge + x * one, edge + y * one, wide * one, one)
            x += wide
    cr.fill()
