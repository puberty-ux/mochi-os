#!/usr/bin/python3
"""Inside the virtual PC, as root: Hyprland is asked something five times a second, and every silence of more than 0.3 s is written down.
What did its main thread do meanwhile: its own work, or did the kernel have to bring its memory back?"""

import glob
import socket
import subprocess
import time

pid = int(subprocess.run(["pidof", "-s", "Hyprland"], capture_output=True, text=True, check=True).stdout)
began = time.monotonic()


def say(*words):
    print(f"{time.monotonic() - began:8.1f}", *words, flush=True)


def work():
    """Seconds of its own, seconds of the kernel for it, and how often it had to wait for memory that wasn't there."""
    with open(f"/proc/{pid}/task/{pid}/stat", encoding="ascii") as f:
        now = f.read().rpartition(")")[2].split()
    return int(now[11]) / 100, int(now[12]) / 100, int(now[9])


def answers():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(.3)
        try:
            s.connect(glob.glob("/run/user/1000/hypr/*/.socket.sock")[0])
            s.sendall(b"version")
            return bool(s.recv(100))
        except OSError:
            return False


say("watching", pid)
while True:
    gone, before = time.monotonic(), work()
    if not answers():
        while not answers():
            pass
        own, kernel, faults = (b - a for a, b in zip(before, work()))
        with open("/proc/pressure/memory", encoding="ascii") as f:
            tight = f.readline().split()[1].partition("=")[2]
        say(f"SILENT for {time.monotonic() - gone:.1f} s: own work {own:.1f} s, the kernel's {kernel:.1f} s, memory brought back {faults} times, memory pressure {tight}%")
    time.sleep(.2)
