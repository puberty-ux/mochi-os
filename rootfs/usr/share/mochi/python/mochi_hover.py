"""Two things that GTK does with the pointer, corrected: tooltips that it goes through, sliders that follow it.

A tooltip is a little window of its own. On Hyprland the pointer enters it when
it appears under the pointer, the keyboard goes with it, and when the tooltip
closes the keyboard belongs to nobody: what you type in the launcher is lost.
GTK has no switch for this, so every tooltip gets an empty extra part. When that
part appears it knows its window, and tells it to ignore the pointer.
"""

import cairo
from gi.repository import GObject, Gtk

_part = None


def _appeared(part):
    native = part.get_native()
    surface = native.get_surface() if native is not None else None
    if surface is not None:
        surface.set_input_region(cairo.Region())


def _asked(_widget, _x, _y, _keyboard, tooltip):
    tooltip.set_custom(_part)
    return True                                # keep listening


def tooltips_ignore_pointer():
    """Once per program, before its first window."""
    global _part
    if _part is None:
        _part = Gtk.Box()
        _part.connect("map", _appeared)
        GObject.add_emission_hook(Gtk.Widget, "query-tooltip", _asked)


def follow(scale):
    """GTK takes a slider that is held for a second before it is moved for a wish to be exact: from then on it follows only
    a quarter of the way. That looks as if it were stuck. (For whoever wants to be exact it is still there, with Shift.)"""
    held = scale.observe_controllers()
    for n in range(held.get_n_items()):
        if isinstance(held.get_item(n), Gtk.GestureLongPress):
            held.get_item(n).set_propagation_phase(Gtk.PropagationPhase.NONE)
    return scale
