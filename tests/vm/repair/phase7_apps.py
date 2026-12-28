"""Phase 7: the apps, with real files. Every kind of file that people have is opened the way Files does it, and has to be seen, heard or read.

  Films, music   nearly every format there is: does the right app open, does it play on, is there a picture and a sound?
  Pictures       also what phones take (HEIC, AVIF) and the web uses (WebP, SVG)
  Office         Word, Excel, PowerPoint, OpenDocument, PDF; something is typed and saved, and it is still a Word file with those words
  The browser    a page from the internet, and four kinds of film in a page
  Files          a real double click, a new folder, copy, rename, bin, and an archive"""
import json
import os
import random
import shlex
import shutil
import site
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, say, seen  # noqa: E402

FILM = ["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-f", "lavfi", "-i", "sine=frequency=440"]
TONE = ["-f", "lavfi", "-i", "sine=frequency=523"]
STILL = ["-f", "lavfi", "-i", "testsrc2=size=800x500", "-frames:v", "1"]
SHORT = ["-t", "14"]
H264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
FILMS = {"h264-aac.mp4": [*H264, "-c:a", "aac"], "hevc-aac.mp4": ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-tag:v", "hvc1", "-c:a", "aac"],
         "hevc-10bit.mkv": ["-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-c:a", "ac3"], "h264-eac3.mkv": [*H264, "-c:a", "eac3"], "h264-dts.mkv": [*H264, "-c:a", "dca", "-strict", "-2"],
         "av1-opus.mkv": ["-c:v", "libsvtav1", "-preset", "10", "-c:a", "libopus"], "vp9-opus.webm": ["-c:v", "libvpx-vp9", "-b:v", "300k", "-c:a", "libopus"],
         "vp8-vorbis.webm": ["-c:v", "libvpx", "-b:v", "300k", "-c:a", "libvorbis"], "xvid-mp3.avi": ["-c:v", "mpeg4", "-vtag", "XVID", "-c:a", "libmp3lame"],
         "mpeg2.mpg": ["-c:v", "mpeg2video", "-c:a", "mp2"], "wmv.wmv": ["-c:v", "wmv2", "-c:a", "wmav2"], "flash.flv": ["-c:v", "flv", "-c:a", "libmp3lame", "-ar", "44100"],
         "phone.3gp": [*H264, "-c:a", "aac"], "camera.mov": [*H264, "-c:a", "pcm_s16le"], "tv.ts": [*H264, "-c:a", "aac"], "theora.ogv": ["-c:v", "libtheora", "-c:a", "libvorbis"],
         "camera.mxf": ["-c:v", "mpeg2video", "-c:a", "pcm_s16le", "-ar", "48000"]}
SOUNDS = {"song.mp3": ["-c:a", "libmp3lame"], "song.m4a": ["-c:a", "aac"], "song.flac": ["-c:a", "flac"], "song.ogg": ["-c:a", "libvorbis"], "song.opus": ["-c:a", "libopus"],
          "song.wav": [], "song.wma": ["-c:a", "wmav2"], "alac.m4a": ["-c:a", "alac"], "song.aac": ["-c:a", "aac"], "song.aiff": [], "song.wv": ["-c:a", "wavpack"], "song.tta": ["-c:a", "tta"],
          "voice.amr": ["-ar", "8000", "-ac", "1", "-c:a", "libopencore_amrnb"], "film.ac3": ["-c:a", "ac3"], "film.dts": ["-c:a", "dca", "-strict", "-2"], "radio.mp2": ["-c:a", "mp2"],
          "film.mka": ["-c:a", "aac"], "voice.spx": ["-c:a", "libspeex"]}
PICTURES = {"photo.jpg": [], "photo.png": [], "photo.webp": ["-c:v", "libwebp"], "photo.gif": [], "photo.bmp": [], "photo.tiff": [], "photo.avif": ["-c:v", "libaom-av1", "-still-picture", "1", "-pix_fmt", "yuv420p"]}
WORDS = "Mochi reads this"
WEB = """<!doctype html><meta charset=utf-8><title>Films in a page</title><body style="font:20px sans-serif;background:#fff"><h1>Films in a page</h1>
<script>
(async () => {
  const out = {agent: navigator.userAgent};
  for (const [name, type] of [["h264-aac.mp4", "video/mp4"], ["vp9-opus.webm", "video/webm"], ["av1-opus.webm", "video/webm"], ["hevc-aac.mp4", "video/mp4"]]) {
    const v = document.createElement("video"); v.src = name; v.muted = true; v.width = 300; document.body.append(v);
    try { await v.play(); await new Promise(r => setTimeout(r, 2500)); out[name] = [Math.round(v.currentTime * 10) / 10, v.getVideoPlaybackQuality().totalVideoFrames, v.videoWidth]; }
    catch (e) { out[name] = String(e).slice(0, 80); }
  }
  await fetch("/up/films.json", {method: "PUT", body: JSON.stringify(out)});
})();
</script>"""


def make(folder):
    """All these files. Made here, because the virtual PC has nothing to make them with."""
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "python-docx", "openpyxl", "python-pptx", "pillow", "pillow-heif", "py7zr", "odfpy"], check=False)
    site.addsitedir(site.getusersitepackages())              # it wasn't there when this program began
    os.makedirs(folder, exist_ok=True)
    jobs = [(n, [*FILM, *SHORT, *a]) for n, a in FILMS.items()] + [(n, [*TONE, *SHORT, *a]) for n, a in SOUNDS.items()] + [(n, [*STILL, *a]) for n, a in PICTURES.items()]
    jobs.append(("av1-opus.webm", [*FILM, *SHORT, "-c:v", "libsvtav1", "-preset", "10", "-c:a", "libopus"]))
    missing = []
    for name, how in jobs:
        done = subprocess.run(["ffmpeg", "-v", "error", "-y", *how, os.path.join(folder, name)], capture_output=True, text=True, check=False)
        if done.returncode:
            missing.append((name, done.stderr.strip()[-160:]))
    here = lambda n: os.path.join(folder, n)
    if "voice.amr" in dict(missing):             # a phone's voice message, and no encoder for it here. Its pieces of 20 ms take any bits: it is a noise, but a valid one
        with open(here("voice.amr"), "wb") as fh:
            fh.write(b"#!AMR\n" + b"".join(b"\x3c" + random.Random(n).randbytes(31) for n in range(700)))
        missing = [m for m in missing if m[0] != "voice.amr"]
    import docx
    import openpyxl
    import pillow_heif
    import pptx
    import py7zr
    from odf.opendocument import OpenDocumentText
    from odf.text import P
    from PIL import Image
    pillow_heif.register_heif_opener()
    Image.open(here("photo.png")).convert("RGB").save(here("photo.heic"), quality=80)
    Image.open(here("photo.png")).convert("RGB").save(here("scan.pdf"))
    d = docx.Document()
    d.add_heading("A letter", 0)
    d.add_paragraph(WORDS)
    d.save(here("letter.docx"))
    b = openpyxl.Workbook()
    for row in (("Rice", 3), ("Tea", 4), ("Sum", "=SUM(B1:B2)")):
        b.active.append(row)
    b.save(here("table.xlsx"))
    p = pptx.Presentation()
    s = p.slides.add_slide(p.slide_layouts[0])
    s.shapes.title.text = WORDS
    p.save(here("talk.pptx"))
    o = OpenDocumentText()
    o.text.addElement(P(text=WORDS))
    o.save(here("letter.odt"))
    text = "BT /F1 24 Tf 72 700 Td (" + WORDS + ") Tj ET"
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
             f"<< /Length {len(text)} >>\nstream\n{text}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    pdf, places = "%PDF-1.4\n", []
    for n, body in enumerate(parts, 1):
        places.append(len(pdf))
        pdf += f"{n} 0 obj\n{body}\nendobj\n"
    table = len(pdf)
    pdf += f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n" + "".join(f"{at:010d} 00000 n \n" for at in places) + f"trailer << /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n"
    files = {"book.pdf": pdf, "notes.txt": WORDS + "\n", "table.csv": "Rice,3\nTea,4\n", "letter.rtf": r"{\rtf1\ansi " + WORDS + r"\par}", "code.py": f"print('{WORDS}')\n",
             "drawing.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300"><rect width="400" height="300" fill="#2a7"/><circle cx="200" cy="150" r="90" fill="#fc3"/></svg>',
             "party.ics": "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//x//EN\r\nBEGIN:VEVENT\r\nUID:1@x\r\nDTSTAMP:20261228T100000Z\r\nDTSTART:20261230T100000Z\r\nSUMMARY:Party\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n",
             "films.html": WEB}
    for name, content in files.items():
        with open(here(name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
    with zipfile.ZipFile(here("box.zip"), "w") as z:
        z.write(here("notes.txt"), "notes.txt")
        z.write(here("photo.jpg"), "photo.jpg")
    with py7zr.SevenZipFile(here("box.7z"), "w") as z:
        z.write(here("notes.txt"), "notes.txt")
    subprocess.run(["tar", "-cJf", here("box.tar.xz"), "-C", folder, "notes.txt"], check=True)
    return missing


PLAYERS = r"""import json, re, subprocess
def run(*a): return subprocess.run(a, capture_output=True, text=True, timeout=20).stdout
out = []
for line in run("busctl", "--user", "list", "--no-legend").splitlines():
    name = line.split()[0]
    if name.startswith("org.mpris.MediaPlayer2."):
        ask = lambda p: run("busctl", "--user", "get-property", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", p).strip()
        at = re.search(r"-?\d+$", ask("Position"))
        out.append([name[23:], ask("PlaybackStatus")[2:].strip('"'), round(int(at[0]) / 1e6, 1) if at else None])
streams = []
for n in json.loads(run("pw-dump") or "[]"):
    p = (n.get("info") or {}).get("props") or {}
    if p.get("media.class") == "Stream/Output/Audio": streams.append([p.get("application.name") or p.get("node.name"), n["info"].get("state")])
print(json.dumps({"players": out, "sounds": streams}))"""


def playing(t):
    return json.loads(t.guest("python3 /tmp/players.py", 40))


def colours(t, w):
    """How many different colours the window shows: a player without a picture has only a few."""
    path = os.path.join(t.work, "look.ppm")
    t.vm.q.shot(path, fmt="ppm")
    with open(path, "rb") as fh:
        _kind, size, _most, data = fh.read().split(b"\n", 3)
    wide = int(size.split()[0])
    x0, y0, ww, hh = *w["at"], *w["size"]
    return len({(data[i] >> 3, data[i + 1] >> 3, data[i + 2] >> 3) for y in range(max(y0, 0) + 60, min(y0 + hh, 795) - 60, 6) for x in range(max(x0, 0) + 40, min(x0 + ww, 1275) - 40, 6) for i in [(y * wide + x) * 3]})


def words(t, app):
    return t.guest(f"python3 /tmp/a11y.py list {app}", 60)


def opened(t, name, seconds=50):
    """What Files does with a double click: the file's own app. The window, and how long it took."""
    for c in t.clients():
        t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")
    for _ in range(12):                              # LibreOffice takes its time, and thinks that it has crashed if somebody helps
        if not t.clients():
            break
        time.sleep(.7)
    t.close_all()
    t.guest("for i in $(seq 20); do pidof soffice.bin > /dev/null || break; sleep .5; done")
    before = {c["address"] for c in t.clients()}
    began = time.time()
    t.guest(f"cd ~/Real; (setsid gio open {shlex.quote(name)} > /dev/null 2>&1 &)")
    w = t.wait_window(before, seconds)
    return w, round(time.time() - began, 1)


def why(t, name):
    """What GStreamer itself says about a file that doesn't play."""
    print("---", name, t.guest(f"timeout 12 gst-launch-1.0 -q filesrc location=$HOME/Real/{name} ! decodebin ! fakesink 2>&1 | tail -6; gio info -a standard::content-type ~/Real/{name} | tail -1; "
                               "for e in rmdemux avdec_rv20 avdec_rv40 avdec_cook auparse; do gst-inspect-1.0 --exists $e && echo $e; done", 40), flush=True)


def prepare(t):
    folder = os.path.join(t.serve, "real")
    missing = make(folder)
    print("could not be made:", missing, flush=True)
    subprocess.run(["tar", "-cf", os.path.join(t.serve, "real.tar"), "-C", folder, "."], check=True)
    for name in ("films.html", "h264-aac.mp4", "vp9-opus.webm", "av1-opus.webm", "hevc-aac.mp4"):
        if os.path.exists(os.path.join(folder, name)):
            shutil.copy(os.path.join(folder, name), t.serve)
    with open(os.path.join(t.serve, "players.py"), "w", encoding="utf-8") as fh:
        fh.write(PLAYERS)
    shutil.copy(os.path.join(HERE, "..", "a11y.py"), t.serve)
    t.guest(f"mkdir -p ~/Real; curl -s {t.share}/real.tar | tar x -C ~/Real; for f in players.py a11y.py; do curl -s -o /tmp/$f {t.share}/$f; done; "
            "gsettings set org.gnome.desktop.interface toolkit-accessibility true; "
            "gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus --method org.freedesktop.DBus.Properties.Set org.a11y.Status IsEnabled '<true>'", 100)
    t.real = set(t.guest("ls ~/Real").split())
    say(t, "files", "ls -la ~/Real; df -h ~ | tail -1; free -m")
    t.times = {}


def films(t):
    bad, good = {}, []
    for name in [n for n in FILMS if n in t.real]:
        w, took = opened(t, name)
        if not w:
            bad[name] = "no window"
            continue
        t.times.setdefault("Video Player", took)
        time.sleep(3)
        one = playing(t)
        time.sleep(1.5)
        two = playing(t)
        many = colours(t, w)
        moved = [b[2] > a[2] for a, b in zip(one["players"], two["players"]) if None not in (a[2], b[2])]
        sound = any(s[1] == "running" for s in two["sounds"])
        t.shot("film-" + name)
        if "howtime" in w["class"] and any(moved) and sound and many > 60:
            good.append(name)
        else:
            bad[name] = {"app": w["class"], "position": (one["players"], two["players"]), "sound": two["sounds"], "colours": many,
                         "says": [ln for ln in words(t, "showtime").splitlines() if any(x in ln.lower() for x in ("error", "missing", "can't", "unable", "codec", "plugin"))][:3]}
    for name in bad:
        why(t, name)
    t.check(not bad, f"{len(good) + len(bad)} kinds of film play, with picture and sound", bad or good)


def music(t):
    bad, good = {}, []
    for name in [n for n in SOUNDS if n in t.real]:
        t.guest("pkill -x rhythmbox; sleep 1")
        w, took = opened(t, name)
        time.sleep(5)
        one = playing(t)
        time.sleep(2)
        two = playing(t)
        plays = [p for p in two["players"] if p[1] == "Playing"]
        if w and plays and any(s[1] == "running" for s in two["sounds"]):
            good.append(f"{name} in {w['class']}")
            t.times.setdefault("Music", took)
        else:
            t.shot("music-" + name)
            bad[name] = {"app": w and w["class"], "players": (one["players"], two["players"]), "sound": two["sounds"]}
    t.guest("pkill -x rhythmbox")
    for name in bad:
        why(t, name)
    t.check(not bad, f"{len(good) + len(bad)} kinds of music play", bad or good)


def pictures(t):
    bad, good = {}, []
    for name in [*PICTURES, "photo.heic", "drawing.svg"]:
        w, took = opened(t, name)
        time.sleep(2.5)
        many = colours(t, w) if w else 0
        t.shot("picture-" + name)
        if w and ("Loupe" in w["class"] or name == "photo.tiff" and "Papers" in w["class"]) and many > (60 if name != "drawing.svg" else 2):       # a .tiff is mostly a scan of several pages
            good.append(name)
            t.times.setdefault("Image Viewer", took)
        else:
            bad[name] = {"app": w and w["class"], "colours": many, "says": words(t, "loupe").splitlines()[:6] if w else None}
    t.check(not bad, f"{len(good) + len(bad)} kinds of picture are shown, also those of phones (HEIC, AVIF)", bad or good)


def office(t):
    bad, good = {}, []
    for name, title in (("letter.docx", "Writer"), ("letter.odt", "Writer"), ("letter.rtf", "Writer"), ("table.xlsx", "Calc"), ("table.csv", "Calc"), ("talk.pptx", "Impress"), ("book.pdf", ""), ("scan.pdf", "")):
        w, took = opened(t, name, 90)
        time.sleep(4)
        w = w and next((c for c in t.clients() if name.split(".")[0] in c["title"] or name in c["title"]), w)
        t.shot("office-" + name)
        if name == "letter.docx":                        # "You are running LibreOffice for the first time" comes a while after the first window, and has to be answered
            for _ in range(8):
                time.sleep(1.5)
                if len(t.clients()) > 1:
                    break
            for _ in range(5):
                if len(t.clients()) < 2:
                    break
                t.key("esc", 1.5)
            t.shot("office-first-time")
        if name.endswith(".csv"):                        # it asks how the columns are divided
            t.key("ret", 4)
            w = next((c for c in t.clients() if "table" in c["title"]), w)
        right = w and (title in w["title"] if title else "Papers" in w["class"] or "papers" in w["class"])
        if right:
            good.append(name)
            t.times.setdefault(title or "Papers", took)
        else:
            bad[name] = w and (w["class"], w["title"])
    t.check(not bad, "documents open in the right app: Word, Excel, PowerPoint, OpenDocument, RTF, CSV, PDF", bad or good)
    w, _took = opened(t, "letter.docx", 90)
    time.sleep(5)
    if len(t.clients()) > 1:                             # "You are running LibreOffice for the first time"
        t.key("esc", 1.5)
    t.shot("office-before-typing")
    t.key("ctrl-end", .5)
    t.type(" and writes that", .8)
    t.key("ctrl-s", 3)
    t.shot("office-save")
    t.click(797, 459, 4)                                 # "Use Word 2010-365 Document Format!", in the middle of the screen, where LibreOffice asks
    t.shot("office-saved")
    kept = t.guest("python3 -c \"import zipfile, re; print(re.sub('<[^>]+>', ' ', zipfile.ZipFile('/home/liveuser/Real/letter.docx').read('word/document.xml').decode()))\"")
    t.check(WORDS in kept and "and writes that" in kept, "a Word file is changed and saved, and it is still a Word file", kept[-160:])


def browser(t):
    t.close_all()
    before = {c["address"] for c in t.clients()}
    began = time.time()
    t.guest(f"systemd-run --user --collect --quiet firefox --new-window {t.share}/films.html")
    w = t.wait_window(before, 60)
    t.times["Firefox"] = round(time.time() - began, 1)
    told = os.path.join(t.guest_dir, "films.json")
    for _ in range(80):
        if os.path.exists(told):
            break
        time.sleep(.5)
    t.shot("browser-films")
    said = json.load(open(told, encoding="utf-8")) if os.path.exists(told) else {}
    films_ = {k: v for k, v in said.items() if k != "agent"}
    t.check(w and films_ and all(isinstance(v, list) and v[0] > 1 and v[1] > 10 for v in films_.values()), "Firefox plays films in a page: H.264, VP9, AV1, HEVC", films_ or "no answer")
    t.key("ctrl-l", .6)
    t.type("https://fedoraproject.org\n", 9)
    t.shot("browser-internet")
    title = next((c["title"] for c in t.clients() if "irefox" in c["class"]), "")
    t.check("Fedora" in title, "and shows a page from the internet", title)
    seen(t, "Firefox", said.get("agent"))


def everyday(t):
    """Files itself, with the mouse and the keyboard."""
    t.close_all()
    t.guest("rm -rf ~/Desk; mkdir -p ~/Desk; cp ~/Real/notes.txt ~/Real/photo.jpg ~/Real/box.zip ~/Real/box.7z ~/Real/box.tar.xz ~/Desk; systemd-run --user --collect --quiet nautilus --new-window ~/Desk")
    w = t.wait_window(set(), 30)
    time.sleep(3)

    def spot(name):
        at = t.guest(f"python3 /tmp/a11y.py where nautilus {shlex.quote(name)}", 40).split()
        win = next(c for c in t.clients() if "Nautilus" in c["class"])
        return win["at"][0] + int(at[0]), win["at"][1] + int(at[1])

    before = {c["address"] for c in t.clients()}
    t.click(*spot("photo.jpg"), .05)
    for down in (True, False):
        t.button(down)
    w = t.wait_window(before, 25)
    t.check(w and "Loupe" in w["class"], "Files: a real double click opens a photo", w and w["class"])
    t.guest("pkill -f loupe; sleep 1")
    t.key("ctrl-shift-n", 1.5)
    t.type("Holiday\n", 1.5)
    t.click(*spot("notes.txt"), .6)
    t.key("ctrl-c", .5)
    t.key("ctrl-v", 2)
    t.click(*spot("photo.jpg"), .6)
    t.key("f2", 1)
    t.key("ctrl-a", .2)
    t.type("sea.jpg\n", 1.5)
    t.click(*spot("notes.txt"), .6)
    t.key("delete", 2)
    now = t.guest("ls ~/Desk | tr '\\n' '|'; ls ~/.local/share/Trash/files | tr '\\n' '|'")
    t.check(all(x in now.lower() for x in ("holiday|", "sea.jpg|", "copy", "notes.txt|")) and "photo.jpg" not in now, "Files: new folder, copy, new name, bin", now)
    t.shot("files-after")
    bad = {}
    for box in ("box.zip", "box.7z", "box.tar.xz"):
        w, _took = opened(t, "../Desk/" + box, 30)
        time.sleep(2.5)
        for _ in range(10):
            w = next((c for c in t.clients() if "FileRoller" in c["class"]), None)
            if w and box in w["title"]:
                break
            time.sleep(1)
        else:
            bad[box] = w and (w["class"], w["title"])
            t.shot("archive-" + box)
    t.check(not bad, "archives open: zip, 7z, tar.xz", bad)
    for name, want in (("notes.txt", "TextEditor"), ("code.py", "TextEditor"), ("party.ics", "alendar")):
        w, _took = opened(t, name, 40)
        time.sleep(1.5)
        t.check(w and want in w["class"], f"{name} opens in the right app", w and (w["class"], w["title"]))


def package(t):
    """Somebody has downloaded an app from its maker's page, as an .rpm."""
    t.guest("cd ~/Real; timeout 85 dnf -q download --disablerepo=fedora-cisco-openh264 sl; mv sl-*.x86_64.rpm steam-train.rpm; rm -f sl-*; ls -la steam-train.rpm", 95)
    w, took = opened(t, "steam-train.rpm", 60)
    t.check(w and "Software" in w["class"], "a downloaded .rpm opens in Software", w and (w["class"], w["title"]))
    if not w:
        return
    said = ""
    for _ in range(12):
        time.sleep(4)
        said = words(t, "gnome-software")
        if "button | Install" in said:
            break
    t.shot("package")
    t.check("button | Install" in said, "which offers to install it", " ".join(said.split())[:300])
    print(t.guest("python3 /tmp/a11y.py press gnome-software Install", 60), flush=True)
    for _ in range(15):
        time.sleep(4)
        if "not installed" not in t.guest("rpm -q sl"):
            break
    t.shot("package-installed")
    t.check("not installed" not in t.guest("rpm -q sl"), "and does", t.guest("rpm -q sl"))


UNKNOWN = ("application/epub+zip", "image/vnd.djvu", "application/x-mobipocket-ebook", "application/vnd.rar", "application/x-iso9660-image", "application/x-rpm", "application/vnd.flatpak.ref", "font/ttf",
           "application/x-bittorrent", "text/vcard", "application/x-subrip", "image/x-canon-cr2", "image/jxl", "application/x-cd-image", "text/markdown", "application/json", "application/x-shellscript",
           "image/heif", "video/x-matroska", "audio/midi", "model/stl", "application/vnd.android.package-archive", "message/rfc822", "x-scheme-handler/mailto", "x-scheme-handler/tel", "image/vnd.adobe.photoshop")


def rest(t):
    who = json.loads(t.guest("python3 - <<'PY'\nimport json, gi\ngi.require_version('Gio', '2.0')\nfrom gi.repository import Gio\nprint(json.dumps({m: (lambda a: a and a.get_id())(Gio.AppInfo.get_default_for_type(m, False)) for m in "
                             + repr(UNKNOWN) + "}))\nPY"))
    seen(t, "kinds of file that no app opens", [m for m, a in who.items() if not a])
    seen(t, "and who opens the rarer ones", {m: a for m, a in who.items() if a})
    seen(t, "seconds until the window is there, the first time", t.times)
    # Every kind of file this system knows by name: which of them are text, and yet nobody opens them?
    t.guest("cat > /tmp/kinds.py <<'PY'\nimport json, gi\ngi.require_version('Gio', '2.0')\nfrom gi.repository import Gio\nkinds = [k for k in open('/usr/share/mime/types').read().split() if not k.startswith(('x-content', 'inode', 'x-epoc', 'multipart'))]\n"
            "none = [k for k in kinds if not Gio.AppInfo.get_default_for_type(k, False)]\nprint(json.dumps({'known': len(kinds), 'text without an app': [k for k in none if Gio.content_type_is_a(k, 'text/plain')], "
            "'others': [k for k in none if not Gio.content_type_is_a(k, 'text/plain')]}))\nPY")
    kinds = json.loads(t.guest("python3 /tmp/kinds.py"))
    odd = {"text/jscript.encode", "text/x-devicetree-binary", "text/x-gcode-gx"}         # they only say that they are text
    left = [k for k in kinds["text without an app"] if k not in odd]
    t.check(not left, f"of {kinds['known']} kinds of file every one that is text has an app", left)
    seen(t, "all kinds without an app", " ".join(kinds["others"]))
    shutil.copy(os.path.join(HERE, "..", "..", "..", "scripts", "gen-mimeapps.py"), t.serve)
    made = t.guest(f"curl -s -o /tmp/gen.py {t.share}/gen-mimeapps.py; python3 /tmp/gen.py 2>/dev/null > /tmp/mimeapps.list; diff /tmp/mimeapps.list /etc/xdg/mimeapps.list | grep '^[<>]'")
    with open(os.path.join(t.guest_dir, "mimeapps.list"), "w", encoding="utf-8") as fh:
        fh.write(t.guest("cat /tmp/mimeapps.list") + "\n")
    t.check(not made, "the list of default apps is the one that follows from the apps on the ISO (< would be, > is)", made)
    down = t.guest("coredumpctl list --no-legend --no-pager 2>/dev/null | awk '{print $(NF-1)}' | sort | uniq -c")
    t.check(not down, "no app has crashed", down)


def scene(t):
    part(t, "Before", prepare)
    t.step("Films", "Sixteen formats, each opened as Files does it", lambda: part(t, "Films", films), fast=8)
    part(t, "Music", music)
    t.step("Pictures", "Also those of phones", lambda: part(t, "Pictures", pictures), fast=4)
    t.step("Office", "Word, Excel, PowerPoint, OpenDocument, PDF; and one is changed and saved", lambda: part(t, "Office", office), fast=6)
    t.step("The browser", "Films in a page, and a page from the internet", lambda: part(t, "Browser", browser), fast=3)
    t.step("Files", "Double click, new folder, copy, new name, bin, archives", lambda: part(t, "Files", everyday), fast=3)
    t.step("A downloaded app", "An .rpm opens in Software, which installs it", lambda: part(t, "A downloaded app", package), fast=4)
    part(t, "The rest", rest)
