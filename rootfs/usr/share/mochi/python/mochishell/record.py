"""Record the screen: the whole of it or an area, with or without sound."""

from gi.repository import Gtk

from .common import column, icon, label_for, row, text
from .session import Sheet


class RecordSheet(Sheet):
    name = "record"
    namespace = "mochi-confirm"

    def build(self):
        self.sound = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.sound.update_property([Gtk.AccessibleProperty.LABEL], ["Record sound too"])
        choices = row(spacing=10, halign=Gtk.Align.CENTER)
        for mode, name, symbol in (("full", "Whole screen", "monitor"), ("region", "An area", "selection")):
            btn = Gtk.Button(child=column(icon(symbol, 26), Gtk.Label(label=name), spacing=8, valign=Gtk.Align.CENTER))
            btn.add_css_class("power")
            btn.set_size_request(130, -1)
            label_for(btn, name, tip=False)
            btn.connect("clicked", lambda _b, m=mode: self.go(m))
            choices.append(btn)
        return column(text("Record the screen", ("page-title",), xalign=.5), choices,
                      row(text("Record sound too", hexpand=True), self.sound, spacing=12),
                      text("The red light in the top bar stops it, or Super + Shift + P.", ("small", "dim"), xalign=.5),
                      spacing=16, css=("glass", "menu", "sheet-panel"))

    def go(self, mode):
        self.close()
        self.shell.record(mode, self.sound.get_active())
