#!/usr/bin/env python3
"""Draw every version of the hand logo from its one line (docs/DESIGN.md).

  pip install skia-pathops; artwork/icons/build-logo.py

The logo is a stroke. Programs that paint symbolic icons only fill shapes, so
the stroke is turned into an outline here, once per thickness."""

import math
import os

import pathops

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "../../rootfs/usr/share")
FINGERS = [((43, 55), (43, 22)), ((56, 55), (56, 17.5)), ((69, 54), (69, 27))]
PALM = [(30, 35), ("L", (30, 60)), ("C", (30, 79), (39, 89), (53, 89)), ("C", (67, 89), (74.5, 79), (79, 66)),
        ("C", (81, 60), (84, 55), (88.5, 49))]
TURN = math.radians(13)


def turned(p):
    """The whole hand leans 13 degrees around (50, 52)."""
    x, y = p[0] - 50, p[1] - 52
    return (50 + x * math.cos(TURN) - y * math.sin(TURN), 52 + x * math.sin(TURN) + y * math.cos(TURN))


def outline(width, scale=1.0, dx=0.0, dy=0.0):
    path = pathops.Path()
    pen = path.getPen()

    def pt(p):
        x, y = turned(p)
        return (x * scale + dx, y * scale + dy)
    for a, b in FINGERS:
        pen.moveTo(pt(a))
        pen.lineTo(pt(b))
        pen.endPath()
    pen.moveTo(pt(PALM[0]))
    for kind, *pts in PALM[1:]:
        if kind == "L":
            pen.lineTo(pt(pts[0]))
        else:
            pen.curveTo(*(pt(p) for p in pts))
    pen.endPath()
    path.stroke(width * scale, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
    path.convertConicsToQuads(0.02)
    path.simplify(fix_winding=True)
    out = []
    names = {pathops.PathVerb.MOVE: "M", pathops.PathVerb.LINE: "L", pathops.PathVerb.QUAD: "Q",
             pathops.PathVerb.CUBIC: "C", pathops.PathVerb.CLOSE: "Z"}
    for verb, pts in path:
        out.append(names[verb] + " ".join(f"{x:.2f},{y:.2f}" for x, y in pts))
    return "".join(out)


def write(name, text):
    path = os.path.normpath(os.path.join(ROOT, name))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(os.path.relpath(path, ROOT), len(text))


SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="{s}" height="{s}" viewBox="0 0 {v} {v}">{body}</svg>'


def tile(top, bottom, glyph, shine):
    """The app icon: a rounded tile with the hand on it."""
    return SVG.format(s=128, v=128, body=(
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
        f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
        '<rect x="8" y="8" width="112" height="112" rx="30" fill="url(#g)"/>'
        f'<rect x="8.5" y="8.5" width="111" height="111" rx="29.5" fill="none" stroke="#fff" stroke-opacity="{shine}"/>'
        f'<path fill="{glyph}" d="{outline(8, .72, 27.2, 27.4)}"/>'))


def main():
    # Small sizes need a thicker line.
    write("mochi/icons/hicolor/scalable/actions/mochi-hand-symbolic.svg",
          SVG.format(s=16, v=100, body=f'<path fill="#2e3436" d="{outline(10)}"/>'))
    write("mochi/icons/hicolor/scalable/actions/mochi-hand-large-symbolic.svg",
          SVG.format(s=16, v=100, body=f'<path fill="#2e3436" d="{outline(8)}"/>'))
    for name, colour in (("white", "#ffffff"), ("black", "#101113"), ("silver", "#c6c9ce")):
        write(f"mochi/logo/mochi-{name}.svg", SVG.format(s=512, v=100, body=f'<path fill="{colour}" d="{outline(8)}"/>'))
    write("icons/hicolor/scalable/apps/org.mochi.Logo.svg", tile("#45474d", "#101113", "#ffffff", ".22"))
    write("mochi/logo/mochi-app-light.svg", tile("#fdfdfe", "#c6c9ce", "#17181a", ".9"))
    write("mochi/logo/mochi-app-dark.svg", tile("#45474d", "#101113", "#ffffff", ".22"))


if __name__ == "__main__":
    main()
