"""Phase 5, a look: once the sound came back more than 1.2 s after the click on its picture. How long does it take, sixty times?"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import seen, share  # noqa: E402
from phase5_truth import Meanwhile, quick  # noqa: E402


def scene(t):
    t.share_port = int(t.share.rpartition(":")[2])
    share(t, "ask_shell.py")
    quick(t)
    spot = t.state()["at"]["quick"][0] + 40, t.where("Choose the volume device")[1]
    t.move(*spot, .3)
    service, picture, wrong = [], [], 0
    for n in range(60):
        want = n % 2 == 0
        story = Meanwhile(t, "story", 2, '["MUTED" in sh("wpctl get-volume @DEFAULT_AUDIO_SINK@"), q["vol"]["icon"] == "speaker-x"]', seconds=2)
        t.button(True)
        t.button(False)
        told = story.told()
        wrong += told[-1][1] != [want, want]
        service.append(next((at for at, row in told if row[0] == want), None))
        picture.append(next((at for at, row in told if row[1] == want), None))
    seen(t, "ms until the sound service knows (from the start of the watch, which comes a moment before the click)", service)
    seen(t, "ms until the picture shows it", picture)
    t.check(not wrong, "sixty clicks on the speaker, sixty changes", wrong)
