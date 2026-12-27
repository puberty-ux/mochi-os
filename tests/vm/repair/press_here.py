#!/usr/bin/python3
"""A window that is one big button. Every click on it is a line in /tmp/pressed.  press_here.py [CLASS]"""
import sys

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

app = Gtk.Application(application_id=sys.argv[1] if len(sys.argv) > 1 else "test.press.Here")


def pressed(_button):
    with open("/tmp/pressed", "a", encoding="utf-8") as fh:
        fh.write("pressed\n")


def start(_app):
    button = Gtk.Button(label="Press here")
    button.connect("clicked", pressed)
    win = Gtk.ApplicationWindow(application=app, title="Press here", default_width=900, default_height=600, child=button)
    win.present()


app.connect("activate", start)
app.run()
