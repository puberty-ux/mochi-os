"""Mochi AI at hand (Super + A): ask something without opening a window.

Uses the same local engine and models as the Mochi AI app; nothing leaves the
PC. It says what is missing (engine off, no model yet) and offers the one
button that fixes it. The desktop works the same without any of this.
"""

from gi.repository import GLib, Gtk, Pango

import mochi_ai
from mochi_tiles import tile

from . import services
from .common import Popup, clear, column, icon_button, label_for, row, set_icon, text
from .quick import lowram_state, set_lowram

WIDE = 380


class Assistant(Popup):
    name = "assistant"
    namespace = "mochi-assistant"
    origin = (0.7, 0.0)

    def build(self):
        self.messages, self.busy, self.model, self.models = [], False, None, []
        self.stop = {"now": False}             # one for every answer
        self.state = text("Looking for the engine…", ("small", "dim"))
        self.boost = icon_button("rocket-launch", "AI Boost", self.toggle_boost, ("round", "tiny"))
        head = row(tile(38, key=None, app={"id": "org.mochi.AI", "icon": None}),
                   column(text("Mochi AI", ("title",)), self.state, hexpand=True, valign=Gtk.Align.CENTER),
                   self.boost,
                   icon_button("arrow-clockwise", "New chat", self.new_chat, ("round", "tiny"), line=True),
                   icon_button("arrow-square-out", "Open Mochi AI", self.open_app, ("round", "tiny"), line=True),
                   spacing=8)
        self.talk = column(spacing=8)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroller.set_child(self.talk)
        # With the first question the panel takes all the room a chat may need: the Stop button under it
        # must not run away from the pointer while an answer grows.
        self.body = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vhomogeneous=False, interpolate_size=True)
        self.scroller.set_valign(Gtk.Align.START)
        self.body.add_named(Gtk.Box(height_request=9), "empty")      # as much air as the design has there
        self.body.add_named(self.scroller, "talk")
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="Ask anything. It stays on this PC.")
        self.entry.add_css_class("ask")
        self.entry.connect("activate", lambda *_: self.send())
        self.send_btn = icon_button("arrow-right", "Send", self.send_or_stop, ("round", "tiny", "on"), line=True)
        ask = row(self.entry, self.send_btn, spacing=8, css=("card", "ask-box"))
        self.model_row = row(spacing=6)
        box = column(head, self.body, ask, self.model_row, spacing=12, css=("glass", "quick"))
        box.set_size_request(WIDE, -1)
        return box

    def before_open(self):
        _, high = self.screen()
        self.high = max(160, min(460, high - self.top - 260))
        self.scroller.set_size_request(-1, self.high)
        self.body.set_transition_duration(self.shell.time(260, "panels"))
        self.refresh()
        self.render_boost()

    def most(self):
        wide, high = self.natural()
        return wide, high + 44 + (self.high if self.body.get_visible_child_name() == "empty" else 0)     # and a line of models

    def after_open(self):
        self.entry.grab_focus()

    # ---- what is there
    def refresh(self):
        def read():
            running = mochi_ai.engine_running()
            return running, (mochi_ai.installed() if running else []), (mochi_ai.loaded() if running else [])

        def done(result, error):
            running, installed, loaded = result or (False, [], [])
            self.models = [m["name"] for m in sorted(installed, key=lambda m: m["size"])]
            if self.model not in self.models:
                self.model = loaded[0]["name"] if loaded else (self.models[0] if self.models else None)
            self.show_state(running, bool(loaded), error)
        services.run_bg(read, done=done)

    def show_state(self, running, warm, error=None):
        ready = running and bool(self.models)
        self.entry.set_sensitive(ready)
        self.send_btn.set_sensitive(ready or self.busy)
        clear(self.model_row)
        if error:
            self.state.set_label(str(error))
        elif not running:
            self.state.set_label("The engine is off")
            self._offer("Start the engine", self.start)
        elif not self.models:
            self.state.set_label("No model on this PC yet")
            self._offer("Choose a model", self.open_app)
        else:
            self.state.set_label(f"{self.model}, {'in memory' if warm else 'ready'}")
            if len(self.models) > 1:
                for name in self.models[:4]:
                    chip = Gtk.Button(child=text(name, chars=16))
                    chip.add_css_class("chip")
                    if name == self.model:
                        chip.add_css_class("on")
                    chip.connect("clicked", lambda _b, n=name: self.pick(n))
                    self.model_row.append(chip)
        self.model_row.set_visible(self.model_row.get_first_child() is not None)
        if ready:
            self.entry.grab_focus()

    def _offer(self, label, run):
        btn = Gtk.Button(child=Gtk.Label(label=label))
        btn.add_css_class("chip")
        btn.add_css_class("on")
        btn.connect("clicked", lambda *_: run())
        self.model_row.append(btn)

    def pick(self, name):
        self.model = name
        self.refresh()

    def start(self):
        self.state.set_label("Starting the engine…")
        services.run_bg(mochi_ai.start_engine, done=lambda _r, err: self.show_state(False, False, err) if err
                        else self.refresh())

    def open_app(self):
        self.close()
        self.shell.spawn(["mochi-ai-panel"])

    # ---- AI Boost
    def render_boost(self, on=None):
        def show(state, _error):
            self.boost.set_sensitive(state is not None)
            (self.boost.add_css_class if state else self.boost.remove_css_class)("on")
            label_for(self.boost, "AI Boost is on: more memory for the model" if state else
                      "AI Boost: free memory for the model" if state is not None else "AI Boost status couldn't be read")
        if on is None:
            services.run_bg(lowram_state, done=show)
        else:
            show(on, None)

    def toggle_boost(self):
        self.boost.set_sensitive(False)
        services.run_bg(lambda: set_lowram(not lowram_state()),
                        done=lambda r, err: (self.render_boost(r if not err else None),
                                             err and self.say(str(err), "ai")))

    # ---- talking
    def new_chat(self):
        self.stop["now"] = True
        self.messages = []
        clear(self.talk)
        self.body.set_visible_child_name("empty")
        self.entry.grab_focus()

    def describe(self):
        """What the tests read."""
        if self.win is None:
            return {"state": "", "busy": False, "last": ""}
        said = [m["content"] for m in self.messages if m["role"] == "assistant"]
        return {"state": self.state.get_label(), "busy": self.busy, "last": said[-1] if said else ""}

    def say(self, words, who):
        label = Gtk.Label(label=words, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=who == "ai",
                          max_width_chars=42)
        label.set_can_focus(False)
        bubble = row(label, css=("bubble", who), halign=Gtk.Align.END if who == "me" else Gtk.Align.START)
        self.talk.append(bubble)
        self.body.set_visible_child_name("talk")
        self._down()
        return label

    def _down(self):
        def go():
            view = self.scroller.get_vadjustment()
            view.set_value(view.get_upper())
            return False
        GLib.timeout_add(40, go)

    def send_or_stop(self):
        if self.busy:
            self.stop["now"] = True
        else:
            self.send()

    def talking(self, on):
        """While an answer comes, the send button is the stop button."""
        self.busy = on
        set_icon(self.send_btn.get_child(), "stop" if on else "arrow-right", line=not on)
        label_for(self.send_btn, "Stop" if on else "Send")
        self.send_btn.set_sensitive(True)

    def send(self):
        question = self.entry.get_text().strip()
        if not question or self.busy or not self.model:
            return
        self.entry.set_text("")
        self.talking(True)
        self.say(question, "me")
        chat, stop, got = self.messages, {"now": False}, []
        self.stop = stop
        chat.append({"role": "user", "content": question})
        answer = self.say("Thinking…", "ai")
        self.state.set_label(f"{self.model} is thinking")

        def show():
            answer.set_label("".join(got).strip() or "Thinking…")
            self._down()
            return False

        def work():
            for piece in mochi_ai.chat(self.model, list(chat), stopped=lambda: stop["now"]):
                got.append(piece)
                GLib.idle_add(show)
            return "".join(got).strip()

        def done(result, error):
            self.talking(False)
            if error:
                answer.set_label(str(error))
                chat.pop()
            else:
                chat.append({"role": "assistant", "content": result})
                answer.set_label(result or ("(stopped)" if stop["now"] else "(no answer)"))
            self.refresh()
            self._down()
        services.run_bg(work, done=done)
