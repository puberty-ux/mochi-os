"""Mochi AI: the local AI engine (Ollama) and the memory pool it runs in.

Shared by the `mochi-ai` command and the Mochi AI panel.

The "pool" is every kind of memory a model can live in, fastest first:
  1. graphics card memory (VRAM), when a driver the engine can use is loaded
  2. RAM, used by the processor
  3. compressed RAM (zram): other apps get squeezed so the model fits
  4. the disk the downloaded models are kept on
Ollama does the actual splitting (layers that fit go to the graphics card,
the rest run on the processor). This module measures the pool and predicts
where a model will land before it is loaded, or even downloaded.

Environment overrides (used by the tests):
  MOCHI_OLLAMA_URL   engine address           (default http://127.0.0.1:11434)
  MOCHI_REGISTRY     model registry           (default https://registry.ollama.ai)
  MOCHI_LOWRAM       memory status tool       (default /usr/bin/mochi-lowram)
  MOCHI_MODELS_DIR   where models are stored  (default /var/lib/ollama)
  MOCHI_SYSROOT      fake / for /proc/cmdline
  MOCHI_SYSTEMCTL    systemctl to use
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

OLLAMA_URL = os.environ.get("MOCHI_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
REGISTRY = os.environ.get("MOCHI_REGISTRY", "https://registry.ollama.ai").rstrip("/")
LOWRAM = os.environ.get("MOCHI_LOWRAM", "/usr/bin/mochi-lowram")
MODELS_DIR = os.environ.get("MOCHI_MODELS_DIR", "/var/lib/ollama")
SYSROOT = os.environ.get("MOCHI_SYSROOT", "/")
SYSTEMCTL = os.environ.get("MOCHI_SYSTEMCTL", "systemctl")
SERVICE = "ollama.service"

MB = 1024 * 1024
GB = 1024 * MB
DEFAULT_CONTEXT = 4096          # Ollama's default context length (tokens)

# Small models worth suggesting, smallest first. Sizes are looked up live
# from the registry; these are only the names.
SUGGESTED = [
    ("qwen3:0.6b", "Tiny and quick. Fine for short questions on any PC."),
    ("gemma3:1b", "Small Google model. Good for simple writing help."),
    ("qwen3:1.7b", "Small but smarter. Good start on 8 GB PCs."),
    ("llama3.2:3b", "Meta's small model. Solid all-rounder."),
    ("qwen3:4b", "Clever for its size. Wants 8 GB RAM or a graphics card."),
    ("gemma3:4b", "Also understands pictures. Wants a graphics card."),
    ("qwen3:8b", "Strong. Best with a graphics card with 8 GB or more."),
]

MODEL_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)?(:[A-Za-z0-9][A-Za-z0-9._-]*)?$")


class EngineError(Exception):
    """The engine is not running or refused a request; message is for people."""


# ---------------------------------------------------------------- helpers ---

def human(num, memory=False):
    """Sizes as people see them elsewhere.

    Downloads and disk space the way the Ollama website and file managers
    show them (1 GB = 1000^3 bytes). Memory (memory=True) the way it is sold
    and printed on the box: a "16 GB" PC has 16 x 1024^3 bytes of RAM.
    """
    if num is None:
        return "?"
    unit = 1024 if memory else 1000
    if num >= unit ** 3:
        return f"{num / unit ** 3:.1f} GB"
    return f"{num / unit ** 2:.0f} MB"


def mem(num):
    return human(num, memory=True)


def valid_model_name(name):
    return bool(name) and len(name) < 200 and bool(MODEL_NAME.match(name))


def _request(path, body=None, timeout=10, base=None):
    url = (base or OLLAMA_URL) + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def api(path, body=None, timeout=10, method=None):
    """Call the engine; returns parsed JSON (or {} for empty replies)."""
    url = OLLAMA_URL + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"},
                                 method=method or ("POST" if data is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as err:
        try:
            message = json.loads(err.read()).get("error", "")
        except (ValueError, OSError):
            message = ""
        raise EngineError(message or f"the AI engine said {err.code}") from err
    except (urllib.error.URLError, OSError) as err:
        raise EngineError("The AI engine is not running.") from err
    return json.loads(raw) if raw.strip() else {}


def stream(path, body, timeout=600):
    """POST and yield each JSON line of a streamed reply."""
    try:
        resp = _request(path, body, timeout=timeout)
    except urllib.error.HTTPError as err:
        try:
            message = json.loads(err.read()).get("error", "")
        except (ValueError, OSError):
            message = ""
        raise EngineError(message or f"the AI engine said {err.code}") from err
    except (urllib.error.URLError, OSError) as err:
        raise EngineError("The AI engine is not running.") from err
    with resp:
        for line in resp:
            if line.strip():
                item = json.loads(line)
                if item.get("error"):
                    raise EngineError(item["error"])
                yield item


def is_live():
    try:
        with open(os.path.join(SYSROOT, "proc/cmdline"), encoding="utf-8") as handle:
            return " rd.live.image " in f" {handle.read().strip()} "
    except OSError:
        return False


# ----------------------------------------------------------------- engine ---

def engine_running():
    try:
        api("/api/version", timeout=2)
        return True
    except EngineError:
        return False


def engine_version():
    try:
        return api("/api/version", timeout=2).get("version")
    except EngineError:
        return None


def _systemctl(*args):
    try:
        return subprocess.run([SYSTEMCTL, *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as err:
        return subprocess.CompletedProcess(args, 1, "", str(err))


def start_engine(wait=20.0):
    """Start the engine service and wait until it answers."""
    result = _systemctl("start", SERVICE)
    if result.returncode != 0:
        raise EngineError("Could not start the AI engine: " + (result.stderr.strip() or "permission denied"))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if engine_running():
            return True
        time.sleep(0.3)
    raise EngineError("The AI engine started but is not answering yet. Try again in a moment.")


def stop_engine():
    result = _systemctl("stop", SERVICE)
    if result.returncode != 0:
        raise EngineError("Could not stop the AI engine: " + (result.stderr.strip() or "permission denied"))
    return True


# ------------------------------------------------------------------- pool ---

def pool():
    """Measure every tier of memory a model can use."""
    try:
        out = subprocess.run([LOWRAM, "status", "--json"], capture_output=True, text=True,
                             timeout=10, check=True).stdout
        hw = json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError):
        hw = {"ram": {"total": 0, "available": 0}, "zram": [], "gpus": [], "lowram_mode": "off"}
    gpus = []
    for g in hw.get("gpus", []):
        usable = (g.get("vram_total") or 0) > 0 and (
            (g["vendor"] == "NVIDIA" and g.get("driver") == "nvidia") or
            (g["vendor"] == "AMD" and g.get("driver") == "amdgpu"))
        total = g.get("vram_total") or 0
        used = g.get("vram_used") or 0
        gpus.append({"vendor": g["vendor"], "driver": g.get("driver"), "usable": usable,
                     "total": total, "free": max(total - used, 0) if usable else 0})
    ram = hw.get("ram", {})
    zram_size = sum(z.get("size", 0) for z in hw.get("zram", []))
    zram_stored = sum(z.get("stored", 0) for z in hw.get("zram", []))
    disk_free = None
    try:
        st = os.statvfs(MODELS_DIR if os.path.exists(MODELS_DIR) else os.path.dirname(MODELS_DIR))
        disk_free = st.f_bavail * st.f_frsize
    except OSError:
        pass
    total = ram.get("total", 0)
    return {
        "gpus": gpus,
        "vram_free": sum(g["free"] for g in gpus),
        "ram_total": total,
        "ram_available": ram.get("available", 0),
        # what the desktop itself keeps, so the PC stays usable
        "ram_reserve": max(512 * MB, total // 8),
        "zram_size": zram_size,
        "zram_stored": zram_stored,
        "disk_free": disk_free,
        "ai_boost": hw.get("lowram_mode", "off") == "on",
        "live": is_live(),
    }


# --------------------------------------------------------------- estimate ---

def kv_cache_bytes(model_info, context=DEFAULT_CONTEXT):
    """Memory for the model's short-term memory (KV cache) at full context, f16."""
    arch = model_info.get("general.architecture")
    if not arch:
        return None
    layers = model_info.get(f"{arch}.block_count")
    heads = model_info.get(f"{arch}.attention.head_count")
    kv_heads = model_info.get(f"{arch}.attention.head_count_kv") or heads
    head_dim = model_info.get(f"{arch}.attention.key_length")
    if not head_dim and heads:
        embedding = model_info.get(f"{arch}.embedding_length")
        head_dim = embedding // heads if embedding else None
    if isinstance(kv_heads, list):          # some models vary per layer
        kv_heads = max(kv_heads) if kv_heads else None
    if not (layers and kv_heads and head_dim):
        return None
    return 2 * layers * kv_heads * head_dim * context * 2


def estimate(weights, model_info=None, context=DEFAULT_CONTEXT):
    """Bytes a model needs once loaded: weights + KV cache + working space."""
    kv = kv_cache_bytes(model_info or {}, context)
    exact = kv is not None
    if kv is None:  # not downloaded yet: a rough share of the weights
        kv = min(max(weights * 15 // 100, 64 * MB), 1 * GB)
    overhead = 32 * MB + weights // 50
    return {"weights": weights, "kv_cache": kv, "overhead": overhead,
            "total": weights + kv + overhead, "exact": exact}


def place(need, p):
    """Where a model of `need` bytes would run, in this pool."""
    gpu = p["vram_free"] * 9 // 10                    # the driver keeps a little back
    ram = max(p["ram_available"] - p["ram_reserve"], 0)
    # Memory other apps would give up if squeezed into zram (~3:1 compression).
    squeeze = max(p["zram_size"] - p["zram_stored"], 0) * 2 // 3
    if gpu and need <= gpu:
        return {"verdict": "gpu", "gpu_share": 100,
                "text": "Runs fully on the graphics card. Fastest."}
    if gpu and need <= gpu + ram:
        share = gpu * 100 // need
        return {"verdict": "split", "gpu_share": share,
                "text": f"About {share}% runs on the graphics card, the rest in RAM. Fast enough."}
    if need <= ram:
        return {"verdict": "ram", "gpu_share": 0,
                "text": "Runs in RAM on the processor. Works; answers come a bit slower."}
    if need <= gpu + p["ram_available"] + squeeze:
        tip = "" if p["ai_boost"] else " Turn on AI Boost first."
        return {"verdict": "tight", "gpu_share": gpu * 100 // need if gpu else 0,
                "text": "Only fits by squeezing other apps into compressed memory. Expect it to be slow." + tip}
    return {"verdict": "too-big", "gpu_share": 0,
            "text": f"Too big for this PC: needs about {mem(need)} of memory. Pick a smaller model."}


def registry_size(name):
    """Download size of a model's weights, from the registry (no download)."""
    if not valid_model_name(name):
        raise EngineError(f"'{name}' is not a model name.")
    repo, _, tag = name.partition(":")
    if "/" not in repo:
        repo = "library/" + repo
    req = urllib.request.Request(f"{REGISTRY}/v2/{repo}/manifests/{tag or 'latest'}",
                                 headers={"Accept": "application/vnd.docker.distribution.manifest.v2+json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            manifest = json.load(resp)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            raise EngineError(f"There is no model called '{name}'.") from err
        raise EngineError(f"The model library said {err.code}.") from err
    except (urllib.error.URLError, OSError, ValueError) as err:
        raise EngineError("Could not reach the model library. Are you online?") from err
    layers = manifest.get("layers", [])
    weights = sum(l.get("size", 0) for l in layers if l.get("mediaType", "").endswith(".model"))
    download = sum(l.get("size", 0) for l in layers)
    return weights or download, download


def fit(name, p=None):
    """Will `name` fit? Uses the local copy if downloaded, else the registry."""
    p = p or pool()
    info, downloaded = None, False
    try:
        shown = api("/api/show", {"model": name}, timeout=10)
        info = shown.get("model_info") or {}
        downloaded = True
        weights = next((m["size"] for m in api("/api/tags").get("models", [])
                        if m.get("name") == name or m.get("model") == name), None)
        download = 0
    except EngineError:
        weights = None
    if weights is None:
        weights, download = registry_size(name)
    est = estimate(weights, info)
    result = {"model": name, "downloaded": downloaded, "download": download, **est,
              **place(est["total"], p)}
    # The last 512 MB of a disk stay free: a full one breaks more than the download.
    if not downloaded and p["disk_free"] is not None and download > p["disk_free"] - 512 * MB:
        result["verdict"] = "no-disk"
        spare = human(max(p["disk_free"] - 512 * MB, 0))
        result["text"] = f"Not enough disk space: it needs {human(download)}, and {spare} can be used for models."
        if p["live"]:
            result["text"] = (f"Needs {human(download)}, but on the USB stick only {spare} can be used for models. "
                              "Install Mochi OS for bigger ones.")
    elif not downloaded and p["live"]:
        result["text"] += " On the USB stick, downloads are kept in RAM until restart."
    return result


# ----------------------------------------------------------------- models ---

def installed():
    return [{"name": m["name"], "size": m.get("size", 0),
             "params": m.get("details", {}).get("parameter_size", ""),
             "quant": m.get("details", {}).get("quantization_level", "")}
            for m in api("/api/tags").get("models", [])]


def loaded():
    """Models in memory now, with how much of each sits on the graphics card."""
    out = []
    for m in api("/api/ps").get("models", []):
        size, vram = m.get("size", 0), m.get("size_vram", 0)
        out.append({"name": m["name"], "size": size, "size_vram": vram,
                    "gpu_share": min(vram * 100 // size, 100) if size else 0,
                    "context": m.get("context_length"), "until": m.get("expires_at")})
    return out


def unload(name=None):
    """Free a loaded model's memory now (all models if name is None)."""
    names = [name] if name else [m["name"] for m in loaded()]
    for n in names:
        api("/api/generate", {"model": n, "keep_alive": 0}, timeout=30)
    return names


def delete(name):
    if not valid_model_name(name):
        raise EngineError(f"'{name}' is not a model name.")
    api("/api/delete", {"model": name}, method="DELETE")


def pull(name):
    """Download a model; yields (status text, fraction 0..1 or None)."""
    if not valid_model_name(name):
        raise EngineError(f"'{name}' is not a model name.")
    try:
        for status, frac in _pull(name):
            yield status, frac
    except EngineError as err:
        if "file does not exist" in str(err) or "not found" in str(err):
            raise EngineError(f"There is no model called '{name}'.") from err
        raise


def _pull(name):
    for item in stream("/api/pull", {"model": name, "stream": True}, timeout=3600):
        total, done = item.get("total"), item.get("completed")
        frac = done / total if total and done is not None else None
        status = item.get("status", "")
        if status.startswith("pulling ") and total:
            status = f"Downloading {human(total)}"
        yield status, frac


def chat(name, messages, stopped=lambda: False, every=0.12):
    """Stream an answer; yields text, a few words at a time: a panel drawn again for every
    word takes more of the PC than the words do. `stopped` ends it (the engine stops too)."""
    waiting, last = "", 0.0
    with contextlib.closing(stream("/api/chat", {"model": name, "messages": messages, "stream": True})) as items:
        for item in items:
            waiting += item.get("message", {}).get("content", "")
            if waiting and time.monotonic() - last >= every:
                yield waiting
                waiting, last = "", time.monotonic()
            if stopped():
                break
    if waiting:
        yield waiting


def status():
    p = pool()
    running = engine_running()
    return {"engine": {"running": running, "version": engine_version() if running else None,
                       "installed": shutil.which("ollama") is not None or "MOCHI_OLLAMA_URL" in os.environ},
            "pool": p,
            "installed": installed() if running else [],
            "loaded": loaded() if running else []}
