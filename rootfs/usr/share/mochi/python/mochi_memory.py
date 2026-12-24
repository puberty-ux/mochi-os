"""Memory that Mochi's programs have freed goes back to the system.

Left to itself, the C library keeps it for the next time. It learns from the first big picture that is freed that big
pieces are normal here, and from then on keeps up to two of them in every arena (there is one per busy thread): 60 MB
after a few other wallpapers. And it keeps the holes between what is still used: 50 MB after a second screen, on a PC
that draws with OpenGL.
"""

import ctypes
import gc

_c = ctypes.CDLL(None)
THRESHOLD, TRIM = -3, -1              # M_MMAP_THRESHOLD and M_TRIM_THRESHOLD of glibc's malloc.h


def settle():
    """Fixed limits instead of learned ones: from 1 MB on every piece is on its own and goes when it is freed, and more
    than 4 MB free at the end of an arena go, too. (Another C library may not know this: then nothing changes.)"""
    if hasattr(_c, "mallopt"):
        _c.mallopt(THRESHOLD, 1 << 20)
        _c.mallopt(TRIM, 4 << 20)


def give_back():
    """The holes as well. It takes some 20 ms, so it is for a moment when nothing moves."""
    gc.collect()
    if hasattr(_c, "malloc_trim"):
        _c.malloc_trim(0)
