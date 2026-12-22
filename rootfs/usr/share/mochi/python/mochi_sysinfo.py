"""What's running and what this PC is made of — for Task Manager and Settings.

Processes and usage come from psutil (/proc); hardware from /sys, os-release
and lsblk. Apps are recognised by the systemd scope they run in
(app-<launcher>-<name>-….scope, the freedesktop convention) or by their
Hyprland window, so "Apps" lists what the person started, and everything
else of theirs is a background process. Other users' and system processes
are listed read-only: ending them would need root, which this never asks for.
"""

import glob
import json
import os
import platform
import re
import signal
import subprocess
import time

import psutil

SYSROOT = os.environ.get("MOCHI_SYSROOT", "/")


def _read(path, default=""):
    try:
        with open(os.path.join(SYSROOT, path.lstrip("/")), encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


# ---- processes -----------------------------------------------------------

def cgroup_unit(pid):
    """The systemd unit a process runs in, e.g. app-mochi-firefox-123.scope."""
    text = _read(f"/proc/{pid}/cgroup")
    path = text.rsplit("::", 1)[-1] if text else ""
    parts = [p for p in path.split("/") if p.endswith((".scope", ".service"))]
    return parts[-1] if parts else ""


# app-<launcher>-<app id>-<random>.scope (launchers: mochi, gnome, flatpak…),
# or app-<name>@autostart.service for startup apps.
APP_UNIT = re.compile(r"^app-(?:(?:mochi|gnome|flatpak|Hyprland|hyprland)-)?(.+?)(?:-[0-9a-f]+)*(?:@[^.]*)?\.(?:scope|service)$")


def app_from_unit(unit):
    m = APP_UNIT.match(unit or "")
    return m.group(1).replace("\\x2d", "-") if m else None


INTERPRETER = re.compile(r"^(python[0-9.]*|perl|ruby|node|bash|sh|gjs)$")


class ProcessTable:
    """CPU % is measured between two refreshes: psutil.process_iter() keeps
    the same Process objects from one call to the next, which is what makes
    cpu_percent(None) work. The first reading of a new process is 0."""

    def __init__(self):
        self.uid = os.getuid()

    def snapshot(self):
        out = []
        cores = psutil.cpu_count() or 1
        for p in psutil.process_iter(["pid", "ppid", "name", "username", "uids", "memory_info", "cmdline",
                                      "exe", "status"]):
            pid = p.pid
            try:
                cpu = p.cpu_percent(None) / cores
                info = p.info
                mem = info["memory_info"].rss if info.get("memory_info") else 0
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            uids = info.get("uids")
            mine = bool(uids and uids.real == self.uid)
            cmd = info.get("cmdline") or []
            name = info.get("name") or "?"
            # "python3 /usr/bin/mochi-shell" reads better as "mochi-shell".
            if INTERPRETER.match(name) and len(cmd) > 1 and cmd[1].startswith("/"):
                name = os.path.basename(cmd[1])
            out.append({"pid": pid, "ppid": info.get("ppid"), "name": name,
                        "cmdline": cmd, "exe": info.get("exe") or "", "cpu": cpu, "memory": mem,
                        "user": info.get("username") or "", "mine": mine,
                        "unit": cgroup_unit(pid) if mine else "", "status": info.get("status") or "",
                        "kernel": not cmd and (info.get("ppid") in (0, 2) or pid == 2)})
        return out


def group_apps(procs, windows=None):
    """Split into apps (with every process belonging to them), background
    processes of this user, and other processes.

    windows: {pid: app-id} from the compositor (Hyprland's client list)."""
    windows = windows or {}
    by_pid = {p["pid"]: p for p in procs}
    apps = {}

    def root_app(p):
        seen = 0
        cur = p
        while cur is not None and seen < 64:
            if cur["pid"] in windows:
                return windows[cur["pid"]]
            name = app_from_unit(cur["unit"])
            if name:
                return name
            cur = by_pid.get(cur["ppid"])
            seen += 1
        return None

    background, other = [], []
    for p in procs:
        if p["kernel"]:
            continue
        if not p["mine"]:
            other.append(p)
            continue
        app = root_app(p)
        if app:
            a = apps.setdefault(app, {"id": app, "procs": [], "cpu": 0.0, "memory": 0})
            a["procs"].append(p)
            a["cpu"] += p["cpu"]
            a["memory"] += p["memory"]
        else:
            background.append(p)
    return list(apps.values()), background, other


def end(pid, force=False):
    """Ask a process to close (SIGTERM), or force it (SIGKILL). Own processes only."""
    proc = psutil.Process(pid)
    if proc.uids().real != os.getuid():
        raise PermissionError("That process belongs to the system or another user; Mochi won't end it.")
    proc.send_signal(signal.SIGKILL if force else signal.SIGTERM)


def _alive(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def wait_gone(pids, timeout=5.0):
    """True when all of pids have exited (checks at least once)."""
    deadline = time.monotonic() + timeout
    while True:
        if not [p for p in pids if _alive(p)]:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


# ---- usage ---------------------------------------------------------------

class Usage:
    """Rates (per second) need two readings; call sample() every second or two."""

    def __init__(self):
        self.last_disk = psutil.disk_io_counters(perdisk=False)
        self.last_net = psutil.net_io_counters()
        self.last_time = time.monotonic()
        psutil.cpu_percent(None, percpu=True)

    def sample(self):
        now = time.monotonic()
        dt = max(now - self.last_time, 0.001)
        disk = psutil.disk_io_counters(perdisk=False)
        net = psutil.net_io_counters()
        per_cpu = psutil.cpu_percent(None, percpu=True)
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        out = {
            "cpu": sum(per_cpu) / max(len(per_cpu), 1), "per_cpu": per_cpu,
            "freq": (psutil.cpu_freq().current if psutil.cpu_freq() else None),
            "mem_used": vm.total - vm.available, "mem_total": vm.total, "mem_percent": vm.percent,
            "swap_used": sw.used, "swap_total": sw.total,
            "disk_read": (disk.read_bytes - self.last_disk.read_bytes) / dt if disk and self.last_disk else 0,
            "disk_write": (disk.write_bytes - self.last_disk.write_bytes) / dt if disk and self.last_disk else 0,
            "net_down": (net.bytes_recv - self.last_net.bytes_recv) / dt,
            "net_up": (net.bytes_sent - self.last_net.bytes_sent) / dt,
            "gpus": gpu_usage(),
            "load": os.getloadavg(),
            "uptime": time.time() - psutil.boot_time(),
        }
        self.last_disk, self.last_net, self.last_time = disk, net, now
        return out


def gpu_usage():
    """Busy % and video memory where the driver reports it (amdgpu does;
    i915/xe and nouveau don't expose a busy %; NVIDIA's driver via nvidia-smi)."""
    out = []
    for card in sorted(glob.glob(os.path.join(SYSROOT, "sys/class/drm/card[0-9]"))):
        dev = os.path.join(card, "device")
        vendor = _read(os.path.join(dev, "vendor"))
        busy = _read(os.path.join(dev, "gpu_busy_percent"))
        used = _read(os.path.join(dev, "mem_info_vram_used"))
        total = _read(os.path.join(dev, "mem_info_vram_total"))
        driver = os.path.basename(os.path.realpath(os.path.join(dev, "driver"))) \
            if os.path.exists(os.path.join(dev, "driver")) else ""
        out.append({"card": os.path.basename(card), "vendor": VENDORS.get(vendor, vendor or "?"),
                    "driver": driver, "busy": int(busy) if busy.isdigit() else None,
                    "vram_used": int(used) if used.isdigit() else None,
                    "vram_total": int(total) if total.isdigit() else None})
    if any(g["driver"] == "nvidia" for g in out):
        try:
            res = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            vals = [v.strip() for v in res.stdout.splitlines()[0].split(",")]
            for g in out:
                if g["driver"] == "nvidia":
                    g["busy"] = int(vals[0])
                    g["vram_used"], g["vram_total"] = int(vals[1]) * 2**20, int(vals[2]) * 2**20
                    break
        except (OSError, IndexError, ValueError, subprocess.SubprocessError):
            pass
    return out


VENDORS = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel", "0x1af4": "Virtual (virtio)",
           "0x1234": "Virtual (QEMU)", "0x15ad": "Virtual (VMware)", "0x80ee": "Virtual (VirtualBox)"}


# ---- hardware and system ---------------------------------------------------

def os_release():
    info = {}
    for line in _read("/etc/os-release").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            info[k] = v.strip('"')
    return info


def system_name():
    """"Mochi OS 0.4, based on Fedora Linux 45"."""
    osr = os_release()
    version = _read("/usr/share/mochi/version")
    return f"Mochi OS {version}".strip() + f", based on Fedora Linux {osr.get('VERSION_ID', '')}".rstrip()


def cpu_model():
    for line in _read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return platform.processor() or "Unknown processor"


def gpu_names():
    """Graphics cards by name (lspci knows names; sysfs only numbers)."""
    names = []
    try:
        res = subprocess.run(["lspci", "-mm"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines():
            parts = re.findall(r'"([^"]*)"', line)
            if len(parts) >= 3 and ("VGA" in parts[0] or "3D" in parts[0] or "Display" in parts[0]):
                names.append(f"{parts[1]} {parts[2]}".replace(" Corporation", ""))
    except (OSError, subprocess.SubprocessError):
        pass
    return names


def disks():
    try:
        res = subprocess.run(["lsblk", "-J", "-b", "-d", "-o", "NAME,MODEL,SIZE,ROTA,TYPE,TRAN,RM"],
                             capture_output=True, text=True, timeout=5)
        devs = json.loads(res.stdout).get("blockdevices", [])
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    out = []
    for d in devs:
        if d.get("type") != "disk" or d["name"].startswith(("zram", "loop")) or int(d.get("size") or 0) < 64 * 2**20:
            continue  # memory swap, images, empty card-reader slots
        kind = "HDD" if d.get("rota") in (True, "1", 1) else ("NVMe SSD" if d["name"].startswith("nvme") else "SSD")
        if d.get("rm") in (True, "1", 1) or d.get("tran") == "usb":
            kind = "USB / removable"
        out.append({"name": d["name"], "model": (d.get("model") or "").strip() or d["name"],
                    "size": int(d.get("size") or 0), "kind": kind})
    return out


def specs():
    osr = os_release()
    vm = psutil.virtual_memory()
    dmi = {k: _read(f"/sys/class/dmi/id/{k}") for k in ("sys_vendor", "product_name", "board_vendor",
                                                         "board_name", "bios_version", "chassis_type")}
    return {
        "os": osr.get("PRETTY_NAME", "Linux"), "kernel": platform.release(),
        "live": " rd.live.image " in f" {_read('/proc/cmdline')} ",
        "cpu": cpu_model(), "cores": psutil.cpu_count(logical=False) or 0,
        "threads": psutil.cpu_count() or 0,
        "max_mhz": (psutil.cpu_freq().max if psutil.cpu_freq() else 0) or 0,
        "ram": vm.total, "gpus": gpu_names(), "disks": disks(),
        "maker": " ".join(x for x in (dmi["sys_vendor"], dmi["product_name"]) if x and "O.E.M" not in x),
        "board": " ".join(x for x in (dmi["board_vendor"], dmi["board_name"]) if x),
        "bios": dmi["bios_version"],
        "firmware": "UEFI" if os.path.isdir(os.path.join(SYSROOT, "sys/firmware/efi")) else "BIOS (legacy)",
        "hostname": platform.node(),
    }


def human(num, per_second=False):
    value = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            text = f"{value:.0f} {unit}" if unit in ("B", "KB") else f"{value:.1f} {unit}"
            return text + ("/s" if per_second else "")
        value /= 1000
    return f"{value:.1f} TB"


def human_bin(num):
    value = float(num or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit in ("B", "KiB") else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


# ---- startup apps (XDG autostart, run by systemd's autostart generator) ----

def _autostart_dirs():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    system = [os.path.join(d, "autostart") for d in
              (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if d]
    return os.path.join(home, "autostart"), system


def _parse_desktop(path):
    entry = {}
    section = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    section = line
                    continue
                if section == "[Desktop Entry]" and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    entry.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    return entry


def _shows_here(entry, desktops):
    only = [d for d in entry.get("OnlyShowIn", "").split(";") if d]
    nots = [d for d in entry.get("NotShowIn", "").split(";") if d]
    if only and not set(only) & set(desktops):
        return False
    if nots and set(nots) & set(desktops):
        return False
    return True


def startup_entries(desktops=None):
    """Startup apps for this desktop: name, enabled, whether it is the
    system's entry, and where the file is."""
    desktops = desktops or [d for d in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if d]
    user_dir, system_dirs = _autostart_dirs()
    found = {}
    for d in reversed(system_dirs):
        for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            found[os.path.basename(path)] = {"system": path, "user": None}
    for path in sorted(glob.glob(os.path.join(user_dir, "*.desktop"))):
        found.setdefault(os.path.basename(path), {"system": None, "user": None})["user"] = path
    out = []
    for fname, where in sorted(found.items()):
        entry = _parse_desktop(where["user"] or where["system"])
        if entry is None or entry.get("Type", "Application") != "Application":
            continue
        base = _parse_desktop(where["system"]) if where["system"] else entry
        if not _shows_here(base or entry, desktops) or (base or entry).get("X-systemd-skip") == "true":
            continue
        enabled = entry.get("Hidden", "false") != "true" and \
            entry.get("X-GNOME-Autostart-enabled", "true") != "false"
        out.append({"file": fname, "name": entry.get("Name", fname[:-8]), "comment": entry.get("Comment", ""),
                    "exec": entry.get("Exec", ""), "icon": entry.get("Icon", ""), "enabled": enabled,
                    "system": where["system"] is not None, "user_path": where["user"]})
    return out


def set_startup(fname, enabled):
    """Turn a startup app on or off for this user (the system's file is never touched)."""
    user_dir, system_dirs = _autostart_dirs()
    os.makedirs(user_dir, exist_ok=True)
    target = os.path.join(user_dir, fname)
    system = next((os.path.join(d, fname) for d in system_dirs if os.path.exists(os.path.join(d, fname))), None)
    if enabled:
        if system and os.path.exists(target) and _parse_desktop(target).get("Hidden") == "true":
            os.remove(target)  # back to the system's own entry
            return
        entry_path = target if os.path.exists(target) else system
        if entry_path is None:
            raise FileNotFoundError(fname)
        _write_override(entry_path, target, hidden=False)
    else:
        source = target if os.path.exists(target) else system
        if source is None:
            raise FileNotFoundError(fname)
        _write_override(source, target, hidden=True)


def _write_override(source, target, hidden):
    with open(source, encoding="utf-8", errors="replace") as f:
        lines = [ln for ln in f.read().splitlines()
                 if not ln.startswith(("Hidden=", "X-GNOME-Autostart-enabled="))]
    out, placed = [], False
    for ln in lines:
        out.append(ln)
        if ln.strip() == "[Desktop Entry]" and not placed:
            out.append(f"Hidden={'true' if hidden else 'false'}")
            placed = True
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, target)


def add_startup(desktop_path):
    """Start an installed app at login (copies its desktop entry)."""
    user_dir, _ = _autostart_dirs()
    os.makedirs(user_dir, exist_ok=True)
    target = os.path.join(user_dir, os.path.basename(desktop_path))
    _write_override(desktop_path, target, hidden=False)
    return target


def remove_startup(fname):
    """Remove an app this user added (only user entries can be removed)."""
    user_dir, system_dirs = _autostart_dirs()
    if any(os.path.exists(os.path.join(d, fname)) for d in system_dirs):
        raise PermissionError("System startup entries can be turned off, not removed.")
    os.remove(os.path.join(user_dir, fname))
