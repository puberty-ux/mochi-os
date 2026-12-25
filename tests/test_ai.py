"""Tests for mochi_ai / mochi-ai with a fake Ollama engine, registry and PC."""

import atexit
import http.server
import importlib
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
CLI = os.path.join(ROOT, "rootfs/usr/bin/mochi-ai")
MB, GB = 1024 ** 2, 1024 ** 3

SMOLLM_INFO = {"general.architecture": "llama", "llama.block_count": 30,
               "llama.attention.head_count": 9, "llama.attention.head_count_kv": 3,
               "llama.embedding_length": 576}


class FakeOllama(http.server.BaseHTTPRequestHandler):
    """Answers like Ollama 0.24 (shapes recorded from the real thing)."""
    models = {}       # name -> size
    loaded = {}       # name -> size_vram
    calls = []
    registry = {"library/qwen3/manifests/4b": 2497280480, "library/qwen3/manifests/32b": 20202000000}

    def log_message(self, *args):
        pass

    def reply(self, code, body, lines=None):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if lines is not None:
            for item in lines:
                self.wfile.write((json.dumps(item) + "\n").encode())
        else:
            self.wfile.write(json.dumps(body).encode())

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n)) if n else {}

    def do_GET(self):
        if self.path == "/api/version":
            return self.reply(200, {"version": "0.24.0"})
        if self.path == "/api/tags":
            return self.reply(200, {"models": [
                {"name": n, "model": n, "size": s,
                 "details": {"parameter_size": "134.52M", "quantization_level": "F16"}}
                for n, s in self.models.items()]})
        if self.path == "/api/ps":
            return self.reply(200, {"models": [
                {"name": n, "model": n, "size": self.models[n] + 90 * MB, "size_vram": v,
                 "context_length": 4096, "expires_at": "2026-12-15T08:02:52Z"}
                for n, v in self.loaded.items()]})
        if self.path.startswith("/v2/"):
            size = self.registry.get(self.path[4:])
            if size is None:
                return self.reply(404, {"errors": [{"code": "MANIFEST_UNKNOWN"}]})
            return self.reply(200, {"layers": [
                {"mediaType": "application/vnd.ollama.image.model", "size": size},
                {"mediaType": "application/vnd.ollama.image.template", "size": 1506}]})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        body = self.body()
        FakeOllama.calls.append((self.path, body))
        if self.path == "/api/show":
            if body["model"] not in self.models:
                return self.reply(404, {"error": f"model '{body['model']}' not found"})
            return self.reply(200, {"model_info": SMOLLM_INFO})
        if self.path == "/api/generate" and body.get("keep_alive") == 0:
            self.loaded.pop(body["model"], None)
            return self.reply(200, {"done": True})
        if self.path == "/api/pull":
            if body["model"] == "nope-model":
                return self.reply(200, None, [{"status": "pulling manifest"},
                                              {"error": "pull model manifest: file does not exist"}])
            self.models[body["model"]] = 500 * MB
            return self.reply(200, None, [
                {"status": "pulling manifest"},
                {"status": "pulling abc123", "digest": "sha256:abc", "total": 500 * MB, "completed": 0},
                {"status": "pulling abc123", "digest": "sha256:abc", "total": 500 * MB, "completed": 250 * MB},
                {"status": "pulling abc123", "digest": "sha256:abc", "total": 500 * MB, "completed": 500 * MB},
                {"status": "success"}])
        if self.path == "/api/chat" and body["model"] == "talker":     # doesn't know when to stop
            self.send_response(200)
            self.end_headers()
            for n in range(3000):
                try:
                    self.wfile.write(b'{"message": {"content": "bla "}}\n')
                    self.wfile.flush()
                except OSError:
                    FakeOllama.calls.append(("hung up", n))
                    return None
                time.sleep(0.01)
            return None
        if self.path == "/api/chat":
            return self.reply(200, None, [{"message": {"content": "Four"}}, {"message": {"content": "."}},
                                          {"done": True}])
        self.reply(404, {"error": "not found"})

    def do_DELETE(self):
        body = self.body()
        FakeOllama.calls.append(("DELETE " + self.path, body))
        if self.models.pop(body.get("model"), None) is None:
            return self.reply(404, {"error": "model not found"})
        self.reply(200, {})


SERVER = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{SERVER.server_port}"
DEAD_URL = "http://127.0.0.1:9"     # nothing listens there

TMP = tempfile.mkdtemp(prefix="mochi-ai-test-")
atexit.register(shutil.rmtree, TMP, True)


def fake_pc(ram_avail, ram_total=8 * GB, gpus=(), zram=(4 * GB, 0), lowram="off", live=False):
    """Write a fake `mochi-lowram status --json` and /proc/cmdline; return env."""
    d = tempfile.mkdtemp(dir=TMP)
    status = {"lowram_mode": lowram, "ram": {"total": ram_total, "available": ram_avail},
              "zram": [{"size": zram[0], "stored": zram[1]}] if zram[0] else [], "gpus": list(gpus)}
    script = os.path.join(d, "mochi-lowram")
    with open(script, "w") as handle:
        handle.write("#!/bin/sh\ncat <<'EOF'\n" + json.dumps(status) + "\nEOF\n")
    os.chmod(script, os.stat(script).st_mode | stat.S_IEXEC)
    os.makedirs(os.path.join(d, "proc"))
    with open(os.path.join(d, "proc/cmdline"), "w") as handle:
        handle.write("quiet rd.live.image\n" if live else "quiet\n")
    systemctl = os.path.join(d, "systemctl")
    with open(systemctl, "w") as handle:
        handle.write(f'#!/bin/sh\necho "$*" >> "{d}/systemctl.calls"\n[ -z "$FAIL" ]\n')
    os.chmod(systemctl, os.stat(systemctl).st_mode | stat.S_IEXEC)
    return {"MOCHI_LOWRAM": script, "MOCHI_SYSROOT": d, "MOCHI_SYSTEMCTL": systemctl,
            "MOCHI_MODELS_DIR": d, "MOCHI_OLLAMA_URL": URL, "MOCHI_REGISTRY": URL}


def load(env):
    os.environ.update(env)
    sys.path.insert(0, PYDIR)
    import mochi_ai
    return importlib.reload(mochi_ai)


def amd(total, used=0):
    return {"vendor": "AMD", "driver": "amdgpu", "vram_total": total, "vram_used": used}


class Reset(unittest.TestCase):
    def setUp(self):
        FakeOllama.models = {"smollm2:135m": 270898672}
        FakeOllama.loaded = {}
        FakeOllama.calls = []


class PoolTests(Reset):
    def test_usable_gpus(self):
        ai = load(fake_pc(6 * GB, gpus=[
            amd(8 * GB, 1 * GB),
            {"vendor": "NVIDIA", "driver": "nouveau", "vram_total": None, "vram_used": None},
            {"vendor": "Intel", "driver": "i915", "vram_total": None, "vram_used": None}]))
        p = ai.pool()
        self.assertEqual(p["vram_free"], 7 * GB)
        self.assertEqual([g["usable"] for g in p["gpus"]], [True, False, False])
        self.assertEqual(p["ram_reserve"], 1 * GB)       # 1/8 of 8 GB
        self.assertFalse(p["live"])

    def test_small_pc_reserve(self):
        p = load(fake_pc(2 * GB, ram_total=2 * GB)).pool()
        self.assertEqual(p["ram_reserve"], 512 * MB)

    def test_broken_lowram_tool(self):
        env = fake_pc(1 * GB)
        env["MOCHI_LOWRAM"] = "/nonexistent"
        p = load(env).pool()
        self.assertEqual(p["ram_total"], 0)
        self.assertEqual(p["gpus"], [])


class EstimateTests(Reset):
    def test_kv_cache_from_model_info(self):
        ai = load(fake_pc(6 * GB))
        # 2 (K and V) x 30 layers x 3 heads x 64 dims x 4096 tokens x 2 bytes
        self.assertEqual(ai.kv_cache_bytes(SMOLLM_INFO), 2 * 30 * 3 * 64 * 4096 * 2)

    def test_matches_real_engine(self):
        # Ollama 0.24 loaded smollm2:135m (270,898,672 bytes) as 363,472,128 bytes.
        ai = load(fake_pc(6 * GB))
        est = ai.estimate(270898672, SMOLLM_INFO)
        self.assertTrue(est["exact"])
        self.assertGreaterEqual(est["total"], 363472128, "never promise less than it really takes")
        self.assertLess(est["total"], 363472128 * 1.15, "but stay close")

    def test_guess_without_info(self):
        ai = load(fake_pc(6 * GB))
        est = ai.estimate(2 * GB)
        self.assertFalse(est["exact"])
        self.assertGreater(est["total"], 2 * GB)
        self.assertLess(est["total"], 3 * GB)

    def test_per_layer_kv_heads(self):
        ai = load(fake_pc(6 * GB))
        info = dict(SMOLLM_INFO, **{"llama.attention.head_count_kv": [3, 3, 6]})
        self.assertEqual(ai.kv_cache_bytes(info), 2 * 30 * 6 * 64 * 4096 * 2)


class PlaceTests(Reset):
    def verdict(self, need, **pc):
        ai = load(fake_pc(**pc))
        return ai.place(need, ai.pool())

    def test_gpu(self):
        r = self.verdict(3 * GB, ram_avail=6 * GB, gpus=[amd(8 * GB, 1 * GB)])
        self.assertEqual((r["verdict"], r["gpu_share"]), ("gpu", 100))

    def test_split(self):
        r = self.verdict(6 * GB, ram_avail=6 * GB, gpus=[amd(4 * GB)])
        self.assertEqual(r["verdict"], "split")
        self.assertEqual(r["gpu_share"], 4 * GB * 9 // 10 * 100 // (6 * GB))

    def test_ram_only(self):
        self.assertEqual(self.verdict(3 * GB, ram_avail=6 * GB)["verdict"], "ram")

    def test_tight_suggests_ai_boost(self):
        r = self.verdict(5 * GB + 512 * MB, ram_avail=5 * GB, zram=(4 * GB, 0))
        self.assertEqual(r["verdict"], "tight")
        self.assertIn("AI Boost", r["text"])
        r = self.verdict(5 * GB + 512 * MB, ram_avail=5 * GB, zram=(4 * GB, 0), lowram="on")
        self.assertNotIn("AI Boost", r["text"])

    def test_units(self):
        ai = load(fake_pc(6 * GB))
        self.assertEqual(ai.mem(16 * GB), "16.0 GB")          # RAM as printed on the box
        self.assertEqual(ai.human(2497280480), "2.5 GB")      # downloads as the website shows
        self.assertEqual(ai.human(523 * 10**6), "523 MB")

    def test_too_big(self):
        r = self.verdict(20 * GB, ram_avail=6 * GB, gpus=[amd(8 * GB)])
        self.assertEqual(r["verdict"], "too-big")


class EngineTests(Reset):
    def test_fit_downloaded_model(self):
        ai = load(fake_pc(6 * GB))
        f = ai.fit("smollm2:135m")
        self.assertTrue(f["downloaded"])
        self.assertTrue(f["exact"])
        self.assertEqual(f["verdict"], "ram")

    def test_fit_from_registry(self):
        ai = load(fake_pc(6 * GB, gpus=[amd(8 * GB)]))
        p = dict(ai.pool(), disk_free=100 * GB)          # not how full the disk of this machine is
        f = ai.fit("qwen3:4b", p)
        self.assertFalse(f["downloaded"])
        self.assertEqual(f["download"], 2497280480 + 1506)
        self.assertEqual(f["verdict"], "gpu")
        self.assertEqual(ai.fit("qwen3:32b", p)["verdict"], "too-big")

    def test_fit_unknown_model(self):
        ai = load(fake_pc(6 * GB))
        with self.assertRaisesRegex(ai.EngineError, "no model called"):
            ai.fit("nope-model")

    def test_fit_on_live_usb_warns(self):
        ai = load(fake_pc(6 * GB, live=True, gpus=[amd(8 * GB)]))
        self.assertIn("USB stick", ai.fit("qwen3:4b")["text"])

    def test_live_usb_disk_too_small(self):
        env = fake_pc(6 * GB, live=True, gpus=[amd(8 * GB)])
        ai = load(env)
        p = dict(ai.pool(), disk_free=800 * 10**6)
        f = ai.fit("qwen3:4b", p)
        self.assertEqual(f["verdict"], "no-disk")
        self.assertIn("on the USB stick only 263 MB can be used for models", f["text"])

    def test_loaded_shows_gpu_share(self):
        FakeOllama.loaded = {"smollm2:135m": 0}
        ai = load(fake_pc(6 * GB))
        m = ai.loaded()[0]
        self.assertEqual(m["gpu_share"], 0)
        self.assertEqual(m["context"], 4096)

    def test_unload_all(self):
        FakeOllama.loaded = {"smollm2:135m": 0}
        ai = load(fake_pc(6 * GB))
        self.assertEqual(ai.unload(), ["smollm2:135m"])
        self.assertIn(("/api/generate", {"model": "smollm2:135m", "keep_alive": 0}), FakeOllama.calls)
        self.assertEqual(ai.loaded(), [])

    def test_pull_progress(self):
        ai = load(fake_pc(6 * GB))
        steps = list(ai.pull("qwen3:0.6b"))
        self.assertEqual(steps[0], ("pulling manifest", None))
        self.assertEqual([f for _, f in steps[1:4]], [0.0, 0.5, 1.0])
        self.assertTrue(steps[1][0].startswith("Downloading 524 MB"))
        self.assertIn("qwen3:0.6b", FakeOllama.models)

    def test_pull_unknown(self):
        ai = load(fake_pc(6 * GB))
        with self.assertRaisesRegex(ai.EngineError, "no model called 'nope-model'"):
            list(ai.pull("nope-model"))

    def test_rejects_bad_names(self):
        ai = load(fake_pc(6 * GB))
        for bad in ["", "a b", "x;rm -rf /", "../../etc/passwd", "UPPER", "a/b/c"]:
            self.assertFalse(ai.valid_model_name(bad), bad)
            with self.assertRaises(ai.EngineError):
                list(ai.pull(bad))
        for good in ["qwen3:0.6b", "llama3.2", "hf.co/user:Q4_K_M", "user/model:latest"]:
            self.assertTrue(ai.valid_model_name(good), good)

    def test_delete(self):
        ai = load(fake_pc(6 * GB))
        ai.delete("smollm2:135m")
        self.assertEqual(ai.installed(), [])
        with self.assertRaises(ai.EngineError):
            ai.delete("smollm2:135m")

    def test_chat_streams(self):
        ai = load(fake_pc(6 * GB))
        self.assertEqual("".join(ai.chat("smollm2:135m", [{"role": "user", "content": "2+2?"}])), "Four.")

    def test_chat_a_few_words_at_a_time_until_stopped(self):
        ai = load(fake_pc(6 * GB))
        got, began = [], time.time()
        for piece in ai.chat("talker", [], stopped=lambda: time.time() - began > 0.8):
            got.append(piece)
        self.assertLess(time.time() - began, 3)
        self.assertGreater(len("".join(got).split()), 20)
        self.assertLess(len(got), 12, "a redraw for every word would be dozens")
        end = time.time() + 5
        while time.time() < end and not any(c[0] == "hung up" for c in FakeOllama.calls):
            time.sleep(0.05)
        self.assertTrue(any(c[0] == "hung up" for c in FakeOllama.calls), "the engine notices and stops too")

    def test_engine_off(self):
        env = fake_pc(6 * GB)
        env["MOCHI_OLLAMA_URL"] = DEAD_URL
        ai = load(env)
        self.assertFalse(ai.engine_running())
        s = ai.status()
        self.assertFalse(s["engine"]["running"])
        self.assertEqual(s["installed"], [])
        with self.assertRaisesRegex(ai.EngineError, "not running"):
            ai.installed()

    def test_start_and_stop_use_systemd(self):
        env = fake_pc(6 * GB)
        ai = load(env)
        self.assertTrue(ai.start_engine(wait=2))
        ai.stop_engine()
        with open(os.path.join(env["MOCHI_SYSROOT"], "systemctl.calls")) as handle:
            self.assertEqual(handle.read().split("\n")[:2], ["start ollama.service", "stop ollama.service"])

    def test_start_refused(self):
        ai = load(fake_pc(6 * GB))
        os.environ["FAIL"] = "1"
        try:
            with self.assertRaisesRegex(ai.EngineError, "Could not start"):
                ai.start_engine(wait=1)
        finally:
            del os.environ["FAIL"]


class CliTests(Reset):
    def run_cli(self, *args, env_extra=None):
        env = {**os.environ, **fake_pc(6 * GB, gpus=[amd(8 * GB, 2 * GB)]), "MOCHI_PYDIR": PYDIR,
               **(env_extra or {})}
        return subprocess.run([sys.executable, CLI, *args], env=env, capture_output=True, text=True)

    def test_status(self):
        FakeOllama.loaded = {"smollm2:135m": 360 * MB}
        r = self.run_cli("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("AI engine: on (Ollama 0.24.0)", r.stdout)
        self.assertIn("AMD: 6.0 GB free of 8.0 GB", r.stdout)   # memory in "box" units
        self.assertIn("(graphics card)", r.stdout)                 # 100%, never more
        self.assertIn("smollm2:135m", r.stdout)
        self.assertIn("Loaded now: smollm2:135m", r.stdout)
        self.assertEqual(json.loads(self.run_cli("status", "--json").stdout)["engine"]["version"], "0.24.0")

    def test_fit_and_errors(self):
        r = self.run_cli("fit", "qwen3:4b")
        self.assertIn("graphics card", r.stdout)
        self.assertIn("rough guess", r.stdout)
        r = self.run_cli("fit", "nope-model")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no model called", r.stderr)
        r = self.run_cli("status", env_extra={"MOCHI_OLLAMA_URL": DEAD_URL})
        self.assertIn("AI engine: off", r.stdout)
        r = self.run_cli("unload", env_extra={"MOCHI_OLLAMA_URL": DEAD_URL})
        self.assertIn("mochi-ai start", r.stderr)
        self.assertEqual(self.run_cli("frobnicate").returncode, 2)

    def test_pull_and_ask(self):
        r = self.run_cli("pull", "qwen3:0.6b")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("50%", r.stdout)
        self.assertIn("Downloaded.", r.stdout)
        self.assertEqual(self.run_cli("ask", "qwen3:0.6b", "2+2?").stdout, "Four.\n")


if __name__ == "__main__":
    unittest.main()
