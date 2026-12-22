"""Scene: is there any blur at all, and which way of asking for it works?"""
import os
import shutil
import time

OVERLAY = False


def scene(t):
    here = os.path.dirname(os.path.abspath(__file__))
    shutil.copy(os.path.join(here, "blurtest.py"), t.serve)
    t.guest(f"curl -s -o /tmp/blurtest.py {t.share}/blurtest.py; ls -la /tmp/blurtest.py")
    t.close_all()
    t.shot("desktop-now")
    t.guest("hyprctl eval 'hl.layer_rule({ name = \"bt\", match = { namespace = \"^blurtest\" }, blur = true, ignore_alpha = 0.2 })'")
    for r in ("cairo", "gl"):
        t.guest(f"GSK_RENDERER={r} setsid python3 /tmp/blurtest.py {r} 9 > /tmp/bt-{r}.txt 2>&1 &")
        time.sleep(5)
        t.shot("blur-" + r)
        time.sleep(6)
        print(t.guest(f"cat /tmp/bt-{r}.txt"))
    print(t.guest("hyprctl layers | head -40; rpm -q gtk4 hyprland"))
