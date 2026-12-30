#!/usr/bin/env python3
"""Cut the film of a repair phase out of real recordings.

    phase-film.py PLAN.json OUT.mp4

PLAN.json:
    {"stamp": "Phase 0, build 10fc5d0, 23 December 2026",      written on every second of the film
     "parts": [
        {"card": "Title", "lines": ["…"], "seconds": 5},
        {"clip": "recording.mp4", "from": 3.5, "to": 12, "speed": 2, "title": "…", "note": "…"},
                                                          "zoom": 2, "x": 640, "y": 0 enlarges the piece that starts there
        {"pair": [{"clip": "old.mp4", "from": 3.5, "x": 100, "label": "Before"},
                  {"clip": "new.mp4", "from": 7, "x": 100, "label": "After"}],
         "seconds": 8, "speed": 1, "title": "…", "note": "…"},      two halves in real size, cut at x;
                                                          "labels_at": 380 puts the labels in that row,
                                                          "zoom": 2 enlarges the piece that starts at x (and "y"),
                                                          "whole": true shows both whole screens, half as big
        {"clip": "recording.mp4", "from": 3.5, "to": 12, "beside": {"clip": "phone.webm", "from": 2}, …},      the PC and, next to it, a phone at the same time
        {"picture": "screenshot.png", "seconds": 4, "title": "…", "note": "…"}]}

                                                          "filmed": 5 says that the recording itself runs five times as fast already

Recordings of record-tour.py are 1280x880: the screen and 80 rows of caption. The old
caption is replaced, so that the speed written on the film is always the true one.
Prints the chapters as a Markdown table.
"""
import json
import os
import subprocess
import sys
import tempfile

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PLAIN = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
W, H, FOOT = 1280, 800, 80
INK = "0x0b0c0d"


def esc(text):
    """Text for ffmpeg's drawtext, inside single quotes."""
    return text.replace("\\", "\\\\\\\\").replace("'", "\u2019").replace(":", "\\:").replace("%", "\\\\\\%")


def write(text, size, colour, x, y, font=PLAIN):
    return f"drawtext=fontfile={font}:text='{esc(text)}':fontcolor={colour}:fontsize={size}:x={x}:y={y}"


def caption(part, stamp, tag):
    return ",".join([f"pad={W}:{H + FOOT}:0:0:color={INK}",
                     write(part["title"], 26, "white", 24, H + 12, BOLD), write(part.get("note", ""), 18, "0xc6c9ce", 24, H + 47),
                     write(tag, 15, "0xffe278" if not tag.startswith("real speed") else "0xc6c9ce", "w-tw-24", H + 10),
                     write(stamp, 12, "0x8b8f96", "w-tw-24", H + 30)])


def halves(part, stamp, tag):
    """Two recordings next to each other: from each a piece half a screen wide, not made smaller, or both whole."""
    whole = part.get("whole")
    out, half, y, zoom = [], W // 2, part.get("labels_at", H // 4 - 54 if whole else H - 54), part.get("zoom", 1)
    bigger = f"scale={half}:{H}:flags=lanczos," if zoom != 1 else ""
    for n, clip in enumerate(part["pair"]):
        piece = (f"crop={W}:{H}:0:0,scale={half}:{H // 2}:flags=lanczos,pad={half}:{H}:0:{H // 4}:color={INK}," if whole else
                 f"crop={round(half / zoom)}:{round(H / zoom)}:{clip.get('x', 0)}:{clip.get('y', 0)},{bigger}")
        chain = (f"[{n}:v]setpts=(PTS-STARTPTS)/{part.get('speed', 1)},fps=30,{piece}"
                 f"drawbox=0:{y}:{half}:54:{INK}@0.72:fill,"
                 + write(clip["label"], 24, "0xffb3b3" if n == 0 else "0xa8f0c2", 20, y + 14, BOLD))
        out.append(chain + (f",drawbox={half - 2}:0:2:{H}:white:fill" if n == 0 else "") + f"[side{n}]")
    return ";".join(out) + ";[side0][side1]hstack=inputs=2," + caption(part, stamp, tag)


def beside(part, stamp, tag):
    """The PC, smaller, and the phone that does something with it at the same moment."""
    speed = part.get("speed", 1)
    return (f"color=c={INK}:s={W}x{H}:r=30[ground];[0:v]setpts=(PTS-STARTPTS)/{speed},fps=30,crop={W}:{H}:0:0,scale=880:550:flags=lanczos[pc];"
            f"[1:v]setpts=(PTS-STARTPTS)/{speed},fps=30,scale=360:760:force_original_aspect_ratio=decrease:flags=lanczos[phone];"
            "[ground][pc]overlay=14:125[both];[both][phone]overlay=x=908+(360-w)/2:y=20+(760-h)/2," + caption(part, stamp, tag))


def card(part, stamp):
    vf, y = [write(part["card"], 44, "white", 90, 250, BOLD)], 340
    for line in part.get("lines", []):
        vf.append(write(line, 24, "0xc6c9ce", 90, y))
        y += 44
    return ",".join(vf + [write(stamp, 15, "0x8b8f96", 90, H + 20)])


def build(plan, out):
    parts, chapters, at = [], [], 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for i, part in enumerate(plan["parts"]):
            piece = os.path.join(tmp, f"{i:03d}.mp4")
            speed = part.get("speed", 1)
            quick = speed * part.get("filmed", 1)
            tag = (f"{quick:g}x speed" if quick != 1 else "real speed") + (f", {part['zoom']:g}x bigger" if part.get("zoom", 1) != 1 else "")
            if "pair" in part:
                source = [arg for clip in part["pair"] for arg in ("-ss", str(clip["from"]), "-t", str(part["seconds"] * speed), "-i", clip["clip"])]
                seconds, vf, name = part["seconds"], halves(part, plan["stamp"], tag), part["title"]
            elif "card" in part:
                source, seconds = ["-f", "lavfi", "-i", f"color=c={INK}:s={W}x{H + FOOT}:r=30"], part["seconds"]
                vf, name = card(part, plan["stamp"]), part["card"]
            elif "picture" in part:
                source, seconds = ["-loop", "1", "-framerate", "30", "-i", part["picture"]], part["seconds"]
                vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={INK},"
                      + caption(part, plan["stamp"], "screenshot"))
                name = part["title"]
            elif "beside" in part:
                seconds, name = (part["to"] - part["from"]) / speed, part["title"]
                source = [arg for clip in (part, part["beside"]) for arg in ("-ss", str(clip["from"]), "-t", str(seconds * speed), "-i", clip["clip"])]
                vf = beside(part, plan["stamp"], tag)
            else:
                source, seconds = ["-ss", str(part["from"]), "-i", part["clip"]], (part["to"] - part["from"]) / speed
                zoom = part.get("zoom", 1)
                cut = (f"crop={round(W / zoom)}:{round(H / zoom)}:{part.get('x', 0)}:{part.get('y', 0)},scale={W}:{H}:flags=lanczos,"
                       if zoom != 1 else f"crop={W}:{H}:0:0,")
                vf = f"setpts=(PTS-STARTPTS)/{speed}," + cut + caption(part, plan["stamp"], tag)
                name = part["title"]
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *source, "-t", f"{seconds:.3f}", "-an",
                            "-filter_complex" if "pair" in part or "beside" in part else "-vf", vf + ",fps=30,format=yuv420p",
                            "-c:v", "libx264", "-preset", "slow", "-crf", "22", piece], check=True)
            if not chapters or chapters[-1][1] != name:
                chapters.append((at, name, part.get("note") or " ".join(part.get("lines", []))))
            at += seconds
            parts.append(piece)
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w") as fh:
            fh.writelines(f"file '{p}'\n" for p in parts)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy",
                        "-movflags", "+faststart", "-metadata", f"title=Mochi OS, {plan['stamp']}", out], check=True)
    return chapters, at


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1]) as fh:
        marks, length = build(json.load(fh), sys.argv[2])
    print("| Time | Chapter | Shows |\n|---|---|---|")
    for when, title, shows in marks:
        print(f"| {int(when) // 60}:{int(when) % 60:02d} | {title} | {shows} |")
    print(f"\n{int(length) // 60}:{int(length) % 60:02d}, {os.path.getsize(sys.argv[2]) / 1e6:.1f} MB", file=sys.stderr)
