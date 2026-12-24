"""Phase 2: the opacity sliders of Settings > Glass, dragged from end to end with the mouse, on a booted ISO.

What a slider says has to be what the glass gets: 0% the thinnest (15% solid), 100% a solid panel."""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, part, say, seen  # noqa: E402
from phase2_glass import PLAIN  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BEYOND = 25                                  # nobody lets go exactly on the last pixel


def drag(t, name, percent):
    """The knob to a place on its line, and past the end of it at 0 and 100."""
    now = t.settings_say("value:" + name)["value"]
    t.move(*t.control(f"{name}={now}"))
    x, y = t.control(f"{name}={percent}")
    t.drag(x + {0: -BEYOND, 100: BEYOND}.get(percent, 0), y, 1.1, 1.2)
    return t.settings_say("value:" + name)["value"], t.state()["alpha"]


def opacity(t):
    t.close_all()
    t.prefs(f"{LOOK}, {PLAIN}")
    t.share_port = type(t).share.rsplit(":", 1)[1]
    shutil.copy(os.path.join(HERE, "../../drive_settings.py"), os.path.join(t.serve, "drive_settings.py"))
    t.guest(f"curl -s -o /tmp/drive_settings.py http://10.0.2.2:{t.share_port}/drive_settings.py; rm -f /tmp/settings-answer.json")
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user python3 /tmp/drive_settings.py /tmp/settings-answer.json glass")
    t.wait_window(before, 40)
    time.sleep(5)
    designed = t.state()["alpha"]
    # "Everything" shows the value of the panels; bar and dock follow in proportion, each from its own design.
    for chip, key, others in (("Everything", "menu", ("dock", "bar")), ("Top bar", "bar", ()), ("Dock", "dock", ())):
        t.set(chip, 1.2)
        out = {}
        for percent in (0, 100, 50):
            value, alpha = drag(t, "Opacity", percent)
            out[percent] = value, round(alpha[key], 3), *(round(alpha[o], 3) for o in others)
            t.shot(f"slider-{chip.replace(' ', '-').lower()}-{percent}")
        seen(t, f"{chip}: [the slider says, {key}{''.join(', ' + o for o in others)}]", out)
        t.check(out[0][0] == 0 and abs(out[0][1] - .15) < .002, f"{chip}: dragged to the left end it is 0%, the thinnest glass", out[0])
        t.check(out[100][0] == 100 and min(out[100][1:]) > .995, f"{chip}: dragged to the right end it is 100%, solid", out[100])
        t.check(44 < out[50][0] < 54 and abs(out[50][1] - (.15 + .85 * out[50][0] / 100)) < .012, f"{chip}: in the middle, half way between", out[50])
    t.set("Everything", 1)
    t.set("Restore defaults", 2)
    after = t.state()["alpha"]
    t.check(all(abs(after[k] - designed[k]) < .002 for k in designed), "Restore defaults brings Mochi's glass back", {k: round(v, 3) for k, v in after.items()})
    t.close_all()


def scene(t):
    part(t, "opacity sliders", opacity)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
