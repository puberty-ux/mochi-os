"""The audit after Phase 7: mochi-net, mochi-bt and mochi-sound beside nmcli, bluetoothctl and wpctl, after somebody else has changed something. With the pretend
Wi-Fi and Bluetooth of tests/vm/laptop (which Secure Boot rightly forbids, so without it)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from audit_live import tools  # noqa: E402
from phase0 import part  # noqa: E402

LAPTOP = True


def scene(t):
    t.close_all()
    part(t, "The tools", tools)
