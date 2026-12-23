#!/usr/bin/env python3
"""Cut the film of a repair phase out of real recordings.

    phase-film.py PLAN.json OUT.mp4

PLAN.json:
    {"stamp": "Phase 0, build 10fc5d0, 23 December 2026",      written on every second of the film
     "parts": [
        {"card": "Title", "lines": ["…"], "seconds": 5},
        {"clip": "recording.mp4", "from": 3.5, "to": 12, "speed": 2, "title": "…", "note": "…"},
        {"picture": "screenshot.png", "seconds": 4, "title": "…", "note": "…"}]}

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
                     write(tag, 15, "0xffe278" if tag != "real speed" else "0xc6c9ce", "w-tw-24", H + 10),
                     write(stamp, 12, "0x8b8f96", "w-tw-24", H + 30)])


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
            if "card" in part:
                source, seconds = ["-f", "lavfi", "-i", f"color=c={INK}:s={W}x{H + FOOT}:r=30"], part["seconds"]
                vf, name = card(part, plan["stamp"]), part["card"]
            elif "picture" in part:
                source, seconds = ["-loop", "1", "-framerate", "30", "-i", part["picture"]], part["seconds"]
                vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={INK},"
                      + caption(part, plan["stamp"], "screenshot"))
                name = part["title"]
            else:
                source, seconds = ["-ss", str(part["from"]), "-i", part["clip"]], (part["to"] - part["from"]) / speed
                vf = (f"setpts=(PTS-STARTPTS)/{speed},crop={W}:{H}:0:0,"
                      + caption(part, plan["stamp"], f"{speed:g}x speed" if speed != 1 else "real speed"))
                name = part["title"]
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *source, "-t", f"{seconds:.3f}", "-an",
                            "-vf", vf + ",fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "22", piece], check=True)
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
