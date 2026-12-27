"""Tests for mochi_sound / mochi-sound.

FakeToolTests replay a real `pw-dump` capture (tests/fixtures/pw-dump.json:
PipeWire 1.6.12 with two null sinks and a virtual microphone) and log what
would be sent to wpctl.

RealPipeWireTests start a real PipeWire + WirePlumber with pretend devices and
change volume, mute and the default device for real. They are skipped when
PipeWire isn't installed.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
CLI = os.path.join(ROOT, "rootfs/usr/bin/mochi-sound")
FIXTURE = os.path.join(ROOT, "tests/fixtures/pw-dump.json")
sys.path.insert(0, PYDIR)


def executable(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    return path


def load_module(env):
    import importlib
    os.environ.update(env)
    import mochi_sound
    return importlib.reload(mochi_sound)


def start_pipewire(env, log):
    """A real PipeWire with pretend speakers, headphones and a microphone. Returns its processes."""
    procs = [subprocess.Popen(["pipewire"], env=env, stdout=log, stderr=log)]
    time.sleep(1)
    procs += [subprocess.Popen([p], env=env, stdout=log, stderr=log) for p in ("wireplumber", "pipewire-pulse")]
    for _ in range(50):
        if subprocess.run(["pactl", "info"], env=env, capture_output=True).returncode == 0:
            break
        time.sleep(0.2)
    for args in (["sink_name=speakers", "sink_properties=device.description=Speakers"],
                 ["sink_name=headphones", "sink_properties=device.description=Headphones"],
                 ["media.class=Audio/Source/Virtual", "sink_name=mic", "sink_properties=device.description=Microphone"]):
        # pipewire-pulse can answer "info" a moment before it accepts modules
        # (seen once on a busy CI runner): retry briefly, then fail loudly.
        for _ in range(10):
            res = subprocess.run(["pactl", "load-module", "module-null-sink", *args], env=env, capture_output=True, text=True)
            if res.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"pactl load-module {args[0]} failed: {res.stderr.strip()}")
    return procs


def play_silence(env, name, *props):
    """A real program that plays (silence), as somebody's app."""
    return subprocess.Popen(["pacat", "--playback", "--raw", "--latency-msec=50", f"--client-name={name}", *[f"--property={p}" for p in props],
                             "/dev/zero"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class FakeToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "wpctl.log")
        self.env = {"MOCHI_PW_DUMP": executable(os.path.join(self.tmp.name, "pw-dump"), f"#!/bin/sh\ncat '{FIXTURE}'\n"),
                    "MOCHI_WPCTL": executable(os.path.join(self.tmp.name, "wpctl"),
                                              f"#!/bin/sh\necho \"$*\" >> '{self.log}'\n")}
        self.sound = load_module(self.env)

    def tearDown(self):
        self.tmp.cleanup()

    def sent(self):
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_devices_from_real_capture(self):
        devs = self.sound.devices()
        outs = {d["label"]: d for d in devs["outputs"]}
        self.assertEqual(list(outs), ["Speakers", "Headphones"], "default output first")
        self.assertTrue(outs["Speakers"]["default"])
        self.assertTrue(outs["Speakers"]["muted"])
        self.assertEqual(outs["Headphones"]["volume"], 40, "0.064 stored = 40% (cubic scale)")
        self.assertEqual(outs["Speakers"]["volume"], 100)
        mic = devs["inputs"][0]
        self.assertEqual((mic["label"], mic["default"], mic["virtual"]), ("Microphone", True, True))

    def test_hint(self):
        self.assertEqual(self.sound.hint(self.sound.status()), "Sound out: Speakers, muted.")

    def test_only_real_changes_count(self):
        def batch(*objs):
            return "".join(["[\n"] + [json.dumps(o, indent=2) + ",\n" for o in objs[:-1]] + [json.dumps(objs[-1], indent=2) + "\n", "]\n"])

        def node(i, cls):
            return {"id": i, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": cls}}}
        changes = self.sound.Changes()

        def said(text):
            return [changes.feed(line) for line in text.splitlines(True)].count(True)
        client = {"id": 47, "type": "PipeWire:Interface:Client", "info": {"props": {}}}
        self.assertEqual(said(batch(client, node(48, "Audio/Sink"), node(60, "Stream/Output/Audio"))), 1, "the first list")
        self.assertEqual(said(batch(client)), 0, "a program that looks")
        self.assertEqual(said(batch({"id": 47, "info": None})), 0, "and goes")
        self.assertEqual(said(batch(node(60, "Stream/Output/Audio"))), 0, "an app that plays")
        self.assertEqual(said(batch({"id": 60, "info": None})), 0)
        self.assertEqual(said(batch(node(48, "Audio/Sink"))), 1, "volume of a speaker")
        self.assertEqual(said(batch({"id": 48, "info": None})), 1, "a speaker unplugged")
        self.assertEqual(said(batch({"id": 32, "type": "PipeWire:Interface:Metadata", "props": {}, "metadata": []})), 1, "another default")
        self.assertEqual(said("[\nnot json\n]\n"), 1, "when in doubt, look")

    def test_changes_go_through_wpctl(self):
        self.assertEqual(self.sound.set_volume("Headphones", 55), ("Headphones", 55))
        self.sound.set_volume(48, 400)
        self.sound.set_mute(48, False)
        self.sound.set_mute("mic", "toggle")
        self.sound.set_default("headphones")
        self.assertEqual(self.sent(), ["set-volume -l 1.5 49 0.55", "set-volume -l 1.5 48 1.50",
                                       "set-mute 48 0", "set-mute 55 toggle", "set-default 49"])

    def test_log_noise_is_not_an_error(self):
        noisy = executable(os.path.join(self.tmp.name, "wpctl-noisy"),
                           "#!/bin/sh\necho 'W 02:49:03.9 mod.rt: Portal not found on session bus' >&2\nexit 0\n")
        sound = load_module({"MOCHI_WPCTL": noisy})
        self.assertEqual(sound.set_mute(48, True), "Speakers")

    def test_unknown_device(self):
        with self.assertRaisesRegex(self.sound.SoundError, "No sound device 'Tuba'"):
            self.sound.set_volume("Tuba", 10)

    def test_pipewire_not_running(self):
        bad = executable(os.path.join(self.tmp.name, "pw-dump-bad"),
                         "#!/bin/sh\necho 'can'\"'\"'t connect: Host is down' >&2\nexit 1\n")
        sound = load_module({"MOCHI_PW_DUMP": bad})
        st = sound.status()
        self.assertFalse(st["available"])
        self.assertIn("not running", sound.hint(st))
        sound = load_module({"MOCHI_PW_DUMP": os.path.join(self.tmp.name, "missing")})
        self.assertIn("not installed", sound.status()["error"])

    def test_cli(self):
        env = dict(os.environ, MOCHI_PYDIR=PYDIR, **self.env)
        out = subprocess.run([sys.executable, CLI, "status"], env=env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Headphones", out.stdout)
        self.assertIn("40%", out.stdout)
        out = subprocess.run([sys.executable, CLI, "volume", "49", "120"], env=env, capture_output=True, text=True)
        self.assertIn("can distort", out.stdout)
        self.assertEqual(subprocess.run([sys.executable, CLI, "volume", "49", "loud"], env=env).returncode, 2)


@unittest.skipUnless(shutil.which("pipewire") and shutil.which("wireplumber") and shutil.which("pactl")
                     and shutil.which("dbus-daemon"), "PipeWire, WirePlumber, pactl and dbus-daemon needed")
class RealPipeWireTests(unittest.TestCase):
    """A real PipeWire session with pretend speakers, headphones and microphone."""

    @classmethod
    def setUpClass(cls):
        cls.rt = tempfile.mkdtemp(prefix="mochi-pw-")
        os.chmod(cls.rt, 0o700)
        # WirePlumber remembers how loud each app was: not from the last run of these tests.
        env = dict(os.environ, XDG_RUNTIME_DIR=cls.rt, XDG_STATE_HOME=os.path.join(cls.rt, "state"), PIPEWIRE_LOG_SYSTEMD="false")
        bus = subprocess.run(["dbus-daemon", "--session", "--fork", "--print-address=1", "--print-pid=1"],
                             capture_output=True, text=True, env=env, check=True).stdout.split()
        env["DBUS_SESSION_BUS_ADDRESS"] = bus[0]
        cls.bus_pid = int(bus[1])
        cls.env = env
        log = open(os.path.join(cls.rt, "pw.log"), "w")
        cls.procs = start_pipewire(env, log)
        time.sleep(1.5)
        os.environ.update({"XDG_RUNTIME_DIR": cls.rt, "DBUS_SESSION_BUS_ADDRESS": bus[0]})
        cls.sound = load_module({"MOCHI_PW_DUMP": "pw-dump", "MOCHI_WPCTL": "wpctl"})

    @classmethod
    def tearDownClass(cls):
        for p in cls.procs:
            p.terminate()
            p.wait(timeout=10)
        os.kill(cls.bus_pid, 15)
        shutil.rmtree(cls.rt, ignore_errors=True)

    def wait_for(self, check, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            value = check()
            if value:
                return value
            time.sleep(0.2)
        return check()

    def by_label(self, label):
        devs = self.sound.devices()
        return next(d for d in devs["outputs"] + devs["inputs"] if d["label"] == label)

    def test_lists_pretend_devices(self):
        devs = self.sound.devices()
        self.assertEqual(sorted(d["label"] for d in devs["outputs"]), ["Headphones", "Speakers"])
        self.assertIn("Microphone", [d["label"] for d in devs["inputs"]])
        self.assertEqual(sum(d["default"] for d in devs["outputs"]), 1, "exactly one default output")

    def test_volume_mute_default_for_real(self):
        self.sound.set_volume("Headphones", 40)
        self.assertTrue(self.wait_for(lambda: self.by_label("Headphones")["volume"] == 40))
        out = subprocess.run(["wpctl", "get-volume", str(self.by_label("Headphones")["id"])],
                             env=self.env, capture_output=True, text=True).stdout
        self.assertIn("0.40", out, "the same number wpctl shows")
        self.sound.set_mute("Speakers", True)
        self.assertTrue(self.wait_for(lambda: self.by_label("Speakers")["muted"]))
        self.sound.set_mute("Speakers", "toggle")
        self.assertTrue(self.wait_for(lambda: not self.by_label("Speakers")["muted"]))
        self.sound.set_default("Headphones")
        self.assertTrue(self.wait_for(lambda: self.by_label("Headphones")["default"]))

    def play(self, name, *props):
        proc = play_silence(self.env, name, *props)
        self.addCleanup(lambda: (proc.kill(), proc.wait()))
        return proc

    def app(self, label):
        return next((a for a in self.sound.apps() if a["label"] == label), None)

    def test_every_app_has_its_own_volume(self):
        first = self.play("Music", "application.process.binary=music")
        self.play("Music", "application.process.binary=music")
        self.play("Film", "application.process.binary=film")
        self.play("Ping", "application.process.binary=ping", "media.role=event")
        self.assertTrue(self.wait_for(lambda: self.app("Film") and self.app("Music") and len(self.app("Music")["ids"]) == 2))
        self.assertIsNone(self.app("Ping"), "a short sound is no app")
        self.sound.set_volume("Music", 30)
        self.assertTrue(self.wait_for(lambda: self.app("Music")["volume"] == 30))
        self.assertEqual(self.app("Film")["volume"], 100, "nobody else's")
        for i in self.app("Music")["ids"]:
            out = subprocess.run(["wpctl", "get-volume", str(i)], env=self.env, capture_output=True, text=True).stdout
            self.assertIn("0.30", out, "both of its streams, says wpctl")
        self.sound.set_mute("Film", "toggle")
        self.assertTrue(self.wait_for(lambda: self.app("Film")["muted"]))
        self.assertFalse(self.app("Music")["muted"])
        first.kill()
        self.assertTrue(self.wait_for(lambda: len(self.app("Music")["ids"]) == 1), "a stream that ended is gone")

    def test_two_python_programs_are_two_apps(self):
        self.play("Video Player", "application.process.binary=python3.15")
        self.play("Audio Book", "application.process.binary=python3.15")
        self.assertTrue(self.wait_for(lambda: self.app("Video Player") and self.app("Audio Book")))
        self.assertNotEqual(self.app("Video Player")["id"], self.app("Audio Book")["id"])
        self.assertEqual(self.sound.called(self.app("Audio Book")), ["Audio Book", "Audio Book"])
        import mochi_apps
        known = [{"id": "org.gnome.Showtime", "name": "Video Player", "exec": "showtime", "wmclass": ""}]
        self.assertIs(mochi_apps.match_sound(known, self.sound.called(self.app("Video Player"))), known[0], "found by its name")

    def test_an_app_that_plays_is_news_once(self):
        news = []
        stop = self.sound.watch(lambda: news.append(time.time()))
        self.addCleanup(stop)
        self.assertTrue(self.wait_for(lambda: news))
        time.sleep(1.5)
        before = len(news)
        self.play("Radio", "application.process.binary=radio")
        self.assertTrue(self.wait_for(lambda: len(news) > before), "it came")
        time.sleep(2)
        came = len(news)
        self.assertLess(came - before, 8, "not whenever PipeWire has something to say")
        time.sleep(3)
        self.assertEqual(len(news), came, "while it only plays, there is no news")
        self.sound.set_volume("Radio", 55)
        self.assertTrue(self.wait_for(lambda: len(news) > came), "it got quieter")

    def test_looking_is_not_a_change(self):
        """The desktop once asked PipeWire six times a second, all day: each look seemed to be news."""
        proc = subprocess.Popen(["pw-dump", "--monitor", "--no-colors"], env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
        news, changes = [], self.sound.Changes()

        def listen():
            for line in proc.stdout:
                if changes.feed(line):
                    news.append(time.time())
        threading.Thread(target=listen, daemon=True).start()
        try:
            self.assertTrue(self.wait_for(lambda: news), "the first list")
            time.sleep(1.5)
            before = len(news)
            for _ in range(4):
                self.sound.devices()
                time.sleep(0.2)
            time.sleep(0.5)
            self.assertEqual(len(news), before, "four looks, no news")
            self.sound.set_volume("Speakers", 61)
            self.assertTrue(self.wait_for(lambda: len(news) > before), "a volume change is news")
        finally:
            proc.terminate()


if __name__ == "__main__":
    unittest.main()
