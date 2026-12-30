#!/usr/bin/python3
"""A steady hand inside the virtual PC: 125 positions a second, like an ordinary mouse, however busy the PC around it is.

  hand.py X0 Y0 X1 Y1 SECONDS [HOLD]     goes to the first place, presses, waits HOLD seconds, drags to the second, lets go
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mouse  # noqa: E402

x0, y0, x1, y1, seconds, hold = (float(a) for a in (*sys.argv[1:], 0)[:6])
hand = mouse.on_screen(os.environ, 1280, 800)
hand.move(x0, y0)
time.sleep(.4)
hand.press(True)
time.sleep(.08 + hold)
began = time.monotonic()
while time.monotonic() - began < seconds:
    t = (time.monotonic() - began) / seconds
    t = t * t * (3 - 2 * t)
    hand.move(round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t))
    time.sleep(.008)
hand.move(x1, y1)
time.sleep(.25)
hand.press(False)
time.sleep(.1)
