"""Phase 6, second half: the first start of an installed Mochi.

  The guide      it opens by itself; every page; nothing needs the internet (there is no way to it meanwhile)
  The tour       a light goes over the real desktop
  Persian        chosen in Settings, there after the next login: Files and LibreOffice speak it, Mochi's own windows stay as they are; and back"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_nvidia import root  # noqa: E402

INSTALLED = True
STEPS = ("welcome", "language", "look", "wifi", "pc", "keyboard", "privacy", "apps", "ai", "done")


def guide(t):
    wins = [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]
    t.check(wins, "the guide opens at the first login")
    if not wins:
        t.guest("systemd-run --user --collect --quiet mochi-welcome --force; sleep 4")
        wins = [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]
    root(t, "ip route save default > /tmp/way; ip route del default")        # no internet; the PC that runs this one stays in reach
    t.check("OK" not in t.guest("curl -s -m 4 http://fedoraproject.org/static/hotspot.txt"), "there is no internet now")
    x, y = wins[0]["at"]
    w, h = wins[0]["size"]

    def through():
        for name in STEPS[:-1]:
            t.pause(5 if name == "pc" else 1.3)      # it looks at the graphics card
            t.shot("guide-" + name)
            t.click(x + w - 90, y + h - 52, .6)
        t.pause(1.5)
        t.shot("guide-done")
    t.step("The first start", "Language, look, Wi-Fi, drivers, keyboard, privacy. Nothing has to be done, and nothing needs the internet", through)
    wins = [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]
    t.check(wins, "the guide went through all its pages without a network")
    around(t, wins)


def around(t, wins):

    def walk():
        t.click(wins[0]["at"][0] + wins[0]["size"][0] - 132, wins[0]["at"][1] + 301, 2.2)        # Show me around
        for n in range(7):
            t.shot(f"tour-{n + 1}")
            t.pause(1.2)
            t.key("right", .9)
    t.step("A short tour", "A light goes over the real desktop. Seven stops", walk)
    s = t.state()
    t.check(not s["tour"], "after the last stop it is over", s["tour"])
    t.check(not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"], "the guide made room")
    t.guest("(sleep 1; mochi-shell-ctl tour) > /dev/null 2>&1 &")
    time.sleep(2.5)
    s = t.state()
    t.check(s["tour"] and s["tour"]["title"] == "The hand", "it can be had again: mochi-shell-ctl tour", s["tour"])
    t.key("esc", 1)
    root(t, "ip route restore < /tmp/way")


def persian(t):
    say(t, "what the system has", "rpm -q langpacks-fa libreoffice-langpack-fa hunspell-fa vazirmatn-vf-fonts firefox-langpacks; locale -a | grep -cE '.'; fc-match 'sans:lang=fa'; fc-match 'sans:lang=ps'")
    tour(t, "open_settings")(t, "language")
    t.shot("language")

    def choose():
        t.settings_say("mark:فارسی · دری (Persian and Dari)")
        t.pause(2)
        t.shot("language-chosen")
        t.set("Log out…", 1.5)
        t.set("Log out", 2)
    t.step("Another language", "Persian and Dari, Pashto, and fifty others", choose)
    time.sleep(6)
    t.check(t.log_in(), "logged in again")
    t.helper()
    t.close_all()
    env = t.guest("systemctl --user show-environment | grep -E '^(LANG|LC_)'; cat ~/.config/locale.conf; tail -5 ~/.local/state/mochi/session.log")
    t.check("LANG=fa_IR.UTF-8" in env, "the session speaks Persian", env)
    s = t.state()
    seen(t, "the clock", s["bars"][0]["clock"])
    before = {c["address"] for c in t.clients()}
    t.guest("(systemd-run --user --collect --quiet nautilus --new-window) > /dev/null 2>&1")
    w = t.wait_window(before, 30)
    time.sleep(3)
    t.shot("files-persian")
    t.check(w and any("؀" <= ch <= "ۿ" for ch in w["title"]), "Files speaks Persian", w and w["title"])
    t.close_all()
    before = {c["address"] for c in t.clients()}
    t.guest("(systemd-run --user --collect --quiet libreoffice --writer --norestore) > /dev/null 2>&1")
    w = t.wait_window(before, 60)
    time.sleep(9)
    t.shot("writer-persian")
    wins = [c["title"] for c in t.clients()]
    t.check(any("؀" <= ch <= "ۿ" for title in wins for ch in title), "LibreOffice speaks Persian, without the internet", wins)
    t.close_all()
    tour(t, "open_settings")(t, "language")
    t.shot("settings-in-persian-system")
    win = next(c for c in t.clients() if c["class"] == "org.mochi.Settings")
    x, _y = t.control("Home")
    t.check(x < win["at"][0] + 250, "Mochi's own window stays the way round that its English words want", (x, win["at"], win["size"]))
    for name in ("quick-settings", "launcher", "notifications", "calendar"):
        t.guest(f"mochi-shell-ctl {name}")
        time.sleep(1.2)
        t.shot("persian-" + name)
        t.guest(f"mochi-shell-ctl {name}")
        time.sleep(.6)
    log = t.guest("journalctl --user -b --no-pager -u mochi-shell | grep -A3 Traceback | tail -8")
    t.check(not log, "the desktop has no trouble with it", log)
    t.settings_say("mark:English (United States)")
    time.sleep(1.5)
    t.check("en_US" in t.guest("cat ~/.config/locale.conf"), "and back to English", t.guest("cat ~/.config/locale.conf"))


PARTS = (("The guide", guide), ("Persian", persian))


def scene(t):
    for name, fn in chosen(PARTS):
        part(t, name, fn)
