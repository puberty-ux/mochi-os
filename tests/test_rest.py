#!/usr/bin/python3
"""Windows that ask for news every few seconds (Task Manager, Mochi AI), with the mouse resting on them: the real programs on a headless compositor.

  tests/test_rest.py      (run inside dbus-run-session)

They may draw when a number changes, but not sixty times a second in between. The lines of the list stay the same widgets: the one under the mouse
doesn't flash, the list stays where it was scrolled to, the chosen line follows its program, and the keyboard keeps its place."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
MOST = 4                        # pictures a second. Thirty, before


def child(path):
    os.environ["MOCHI_PYDIR"] = PYDIR
    sys.path[:0] = [PYDIR, HERE]
    loader = importlib.machinery.SourceFileLoader("app_under_test", path)
    spec = importlib.util.spec_from_loader("app_under_test", loader)
    m = importlib.util.module_from_spec(spec)
    sys.argv = [path]
    loader.exec_module(m)
    import mouse
    from gi.repository import GLib, Gtk
    app = m.App()
    pointer = mouse.on_screen(os.environ, 1280, 800)
    drawn = [0]

    def everything(w):
        yield w
        c = w.get_first_child()
        while c is not None:
            yield from everything(c)
            c = c.get_next_sibling()

    def story():
        """Yields how many ms to wait before the next step."""
        win = app.get_active_window()
        win.get_surface().get_frame_clock().connect("after-paint", lambda *_: drawn.__setitem__(0, drawn[0] + 1))
        for x in (630, 640):
            pointer.move(x, 300)
            yield 100
        yield 4500                                             # the scroll bar shows itself once, and goes
        drawn[0], began = 0, time.time()
        yield 6000
        told = {"pictures a second": round(drawn[0] / (time.time() - began), 1)}
        if hasattr(app, "plist"):
            app.sort = "name"
            app.refresh()
            yield 300
            scroller = next(w for w in everything(win) if isinstance(w, Gtk.ScrolledWindow) and app.plist.is_ancestor(w))
            before = [r for _h, lines in app.sections for r in lines]
            row = app.rows[("proc", os.getpid())] if ("proc", os.getpid()) in app.rows else before[-1]
            app.plist.select_row(row)
            row.grab_focus()
            yield 300
            chosen, at = app.selected, scroller.get_vadjustment().get_value()
            others = [subprocess.Popen(["sleep", "30"]) for _ in range(3)]
            app.refresh()
            yield 500
            after = [r for _h, lines in app.sections for r in lines]
            told["lines kept"] = after[:len(before)] == before
            told["scrolled to"] = [round(at), round(scroller.get_vadjustment().get_value())]
            told["chosen is still chosen"] = [app.selected == chosen, app.plist.get_selected_row() is app.rows.get(chosen), app.current and app.current["key"] == chosen]
            focus = win.get_focus()
            told["keyboard"] = focus is not None and (focus is app.plist or focus.is_ancestor(app.plist))
            for p in others:
                p.kill()
                p.wait()
            app.show_system = True
            app.refresh()
            yield 200
            with_system = len(app.sections)
            app.show_system = False
            app.refresh()
            yield 200
            n, lines = 0, 0
            while app.plist.get_row_at_index(n):
                lines += app.plist.get_row_at_index(n).get_selectable()
                n += 1
            told["system processes, shown and hidden"] = [with_system, len(app.sections), n == len(app.rows) + 2, lines == len(app.rows)]
        print(json.dumps(told), flush=True)
        app.quit()

    steps = []

    def step():
        if not steps:
            if app.get_active_window() is None or not app.get_active_window().get_mapped():
                return True
            steps.append(story())
        wait = next(steps[0], None)
        if wait is not None:
            GLib.timeout_add(wait, step)
        return False
    GLib.timeout_add(1500, step)
    app.run([path])


def main():
    run = tempfile.mkdtemp(prefix="mochi-rest-")
    env = dict(os.environ, XDG_RUNTIME_DIR=run, HOME=run, XDG_CONFIG_HOME=run + "/.config", XDG_CACHE_HOME=run + "/.cache", WLR_BACKENDS="headless", WLR_RENDERER="pixman",
               WLR_LIBINPUT_NO_DEVICES="1", GDK_BACKEND="wayland", GSK_RENDERER="cairo", LANG="C.UTF-8", MOCHI_ICONS=os.path.join(ROOT, "rootfs/usr/share/mochi/icons"))
    for name in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
        env.pop(name, None)
    labwc = subprocess.Popen(["labwc", "-C", run + "/none"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failed = 0
    try:
        for _ in range(100):
            found = [f for f in os.listdir(run) if f.startswith("wayland-") and not f.endswith(".lock")]
            if found:
                break
            time.sleep(.1)
        env["WAYLAND_DISPLAY"] = found[0]
        subprocess.run(["wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "1280x800"], env=env, check=False, capture_output=True)
        for prog in ("mochi-taskmanager", "mochi-ai-panel"):
            done = subprocess.run([sys.executable, "-W", "ignore", os.path.abspath(__file__), "child", os.path.join(ROOT, "rootfs/usr/bin", prog)], env=env, capture_output=True, text=True, timeout=90, check=False)
            line = next((ln for ln in done.stdout.splitlines() if ln.startswith("{")), None)
            told = json.loads(line) if line else {}
            good = {"pictures a second": lambda v: v <= MOST, "scrolled to": lambda v: abs(v[0] - v[1]) <= 60, "chosen is still chosen": all, "system processes, shown and hidden": lambda v: v[0] == 3 and v[1] == 2 and all(v[2:])}
            for what, value in (told or {"nothing": done.stderr[-1500:]}).items():
                ok = bool(told) and good.get(what, bool)(value)
                failed += not ok
                print(f"{'ok  ' if ok else 'FAIL'} {prog}: {what}: {value}")
            trouble = [ln for ln in done.stderr.splitlines() if any(x in ln for x in ("Traceback", "CRITICAL", "Gtk-WARNING"))]
            if trouble:
                failed += 1
                print("FAIL", prog, done.stderr[-1500:])
    finally:
        labwc.terminate()
        labwc.wait()
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        child(sys.argv[2])
    else:
        sys.exit(main())
