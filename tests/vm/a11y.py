#!/usr/bin/python3
"""Use a program the way a screen reader does: by what its buttons and fields say.

  a11y.py apps                          the programs that can be used this way
  a11y.py list APP                      everything with a name that is on screen
  a11y.py press APP WORDS               press the button, link or box called WORDS (or starting with them)
  a11y.py focus APP WORDS               put the text mark into the field called WORDS
                                        ("password 2": the second password field)
  a11y.py state APP WORDS               its states (enabled, checked…)
  a11y.py where APP WORDS               "x y": its middle, counted from the corner of its window, for a real mouse

APP is a part of the program's name. Runs inside the virtual PC; the installer
test uses it, because the installer is a web page in Firefox. APP must be started
after accessibility was switched on (what `mochi-screen-reader on` does).
"""
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402

PRESS = ("button", "push button", "toggle button", "link", "check box", "radio button", "menu item", "list item", "page tab", "switch")
FIELDS = ("entry", "password text", "text", "spin button")


def everything(node, depth=0):
    """Every showing thing under node, in reading order."""
    if node is None or depth > 60:
        return
    try:
        n = node.get_child_count()
    except Exception:  # noqa: BLE001 - it closed while we looked
        return
    for i in range(min(n, 400)):
        try:
            child = node.get_child_at_index(i)
            states = child.get_state_set()
        except Exception:  # noqa: BLE001
            continue
        if states.contains(Atspi.StateType.SHOWING) or depth < 4:
            yield child
            yield from everything(child, depth + 1)


def called(node):
    name = (node.get_name() or "").strip()
    return " ".join(name.split())


def app(words):
    desktop = Atspi.get_desktop(0)
    found = [desktop.get_child_at_index(i) for i in range(desktop.get_child_count())]
    return [a for a in found if a is not None and words.casefold() in (a.get_name() or "").casefold()]


def find(words, name, roles):
    if roles is FIELDS and name.startswith("password ") and name[9:].isdigit():      # password fields often have no name
        fields = [n for a in app(words) for n in everything(a) if n.get_role_name() == "password text"]
        return (fields[int(name[9:]) - 1:] or [None])[0]
    exact, start, inside = [], [], []
    for a in app(words):
        for node in everything(a):
            if not roles or node.get_role_name() in roles:
                said = called(node).casefold()
                want = name.casefold()
                (exact if said == want else start if said.startswith(want) else inside if want in said else []).append(node)
    return (exact + start + inside or [None])[0]


def main():
    if sys.argv[1] == "apps":
        desktop = Atspi.get_desktop(0)
        for i in range(desktop.get_child_count()):
            a = desktop.get_child_at_index(i)
            print(repr(a.get_name()) if a is not None else None, a and a.get_process_id(), a and a.get_child_count())
        return 0
    what, words = sys.argv[1:3]
    if what == "list":
        for a in app(words):
            print("APP", a.get_name())
            for node in everything(a):
                name = called(node)
                role = node.get_role_name()
                if name or role in FIELDS:
                    s = node.get_state_set()
                    box = node.get_extents(Atspi.CoordType.WINDOW)
                    marks = [w for w, k in (("off", not s.contains(Atspi.StateType.SENSITIVE)), ("checked", s.contains(Atspi.StateType.CHECKED)),
                                            ("focus", s.contains(Atspi.StateType.FOCUSED))) if k]
                    print(f"{role} | {name[:90]} | {' '.join(marks)} | {box.x},{box.y} {box.width}x{box.height}")
        return 0
    name = sys.argv[3]
    node = find(words, name, FIELDS if what == "focus" else PRESS)
    if node is None and what == "where":                 # a file in Files, a word on a page
        node = find(words, name, ())
    if node is None:
        print(f"nothing called {name!r}")
        return 1
    if what == "press":
        node.do_action(0)
        print("pressed", called(node))
    elif what == "focus":
        node.grab_focus()
        time.sleep(.2)
        print("focus on", called(node))
    elif what == "where":
        box = node.get_extents(Atspi.CoordType.WINDOW)
        print(box.x + box.width // 2, box.y + box.height // 2)
    else:
        print(called(node), [s.value_nick for s in node.get_state_set().get_states()])
    return 0


if __name__ == "__main__":
    sys.exit(main())
