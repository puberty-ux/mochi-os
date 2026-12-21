#!/usr/bin/python3
"""Regenerate rootfs/etc/xdg/mimeapps.list (Mochi's default apps).

Run it on a system with the Phase 2 apps installed, e.g. a Fedora 45 container:
    python3 scripts/gen-mimeapps.py > rootfs/etc/xdg/mimeapps.list
Each app's own MimeType list is read, then types are handed out in the
priority order below (first app that can open a type gets it).
"""
import configparser, os, sys
D = "/usr/share/applications"
def mimes(app):
    c = configparser.ConfigParser(interpolation=None, strict=False); c.optionxform = str
    c.read(os.path.join(D, app + ".desktop"))
    return [m for m in c["Desktop Entry"].get("MimeType", "").split(";") if m]
plan = [  # (app, filter) in priority order
    ("org.gnome.Papers", None),
    ("org.gnome.Loupe", lambda m: m.startswith("image/")),
    ("org.gnome.Showtime", lambda m: m.startswith("video/") or m in ("application/ogg", "application/x-matroska")),
    ("org.gnome.Rhythmbox3", lambda m: m.startswith("audio/") or m.startswith("application/x-ogg")),
    # Sound files Rhythmbox doesn't list (WAV, Opus…) still play, in Showtime.
    ("org.gnome.Showtime", lambda m: m.startswith("audio/")),
    ("libreoffice-writer", lambda m: not m.startswith("text/") or m == "text/rtf"),
    ("libreoffice-calc", None), ("libreoffice-impress", None),
    ("org.mozilla.firefox", lambda m: m in ("text/html", "application/xhtml+xml", "x-scheme-handler/http",
                                             "x-scheme-handler/https", "application/x-xpinstall")),
    ("org.gnome.TextEditor", None),
    ("gnome-disk-image-mounter", None),
    ("org.gnome.FileRoller", None),
    ("org.gnome.Nautilus", lambda m: m == "inode/directory"),
    ("org.gnome.Calendar", None), ("org.gnome.Contacts", None),
]
chosen = {}
for app, keep in plan:
    for m in mimes(app):
        if (keep is None or keep(m)) and m not in chosen:
            chosen[m] = app
for m in ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"):
    chosen.setdefault(m, "org.mozilla.firefox")
# Sound files neither music app lists (WAV, Opus, AAC…) but Rhythmbox plays
# through GStreamer: add the association, then make it the default.
EXTRA_AUDIO = ["audio/ogg", "audio/wav", "audio/x-wav", "audio/vnd.wave", "audio/opus", "audio/x-opus+ogg",
               "audio/aac", "audio/x-aac", "audio/webm", "audio/x-m4a", "audio/x-ms-wma"]
added = [m for m in EXTRA_AUDIO if m not in chosen]
for m in added:
    chosen[m] = "org.gnome.Rhythmbox3"
# Apps list old alias names (audio/x-flac); tools such as xdg-mime look up the
# current name (audio/flac): write both.
aliases = {}
try:
    with open("/usr/share/mime/aliases") as fh:
        for line in fh:
            alias, _, canonical = line.strip().partition(" ")
            aliases[alias] = canonical
except OSError:
    pass
for m, a in list(chosen.items()):
    if m in aliases:
        chosen.setdefault(aliases[m], a)
groups = {}
for m, a in chosen.items():
    groups.setdefault(a, []).append(m)
out = ["# Mochi OS default apps: which app opens what (docs/APPS.md).",
       "# Generated from the apps' own MIME lists; users change it in Files",
       "# (Open With) or in \"Default Apps & Permissions\". ~/.config/mimeapps.list wins.",
       "[Default Applications]"]
for app in dict.fromkeys(a for a, _ in plan):
    if app in groups:
        out.append(f"# {app}")
        out += [f"{m}={app}.desktop" for m in sorted(groups[app])]
out += ["", "[Added Associations]", "# Rhythmbox plays these too, though it doesn't list them."]
out += [f"{m}=org.gnome.Rhythmbox3.desktop;" for m in sorted(added)]
print("\n".join(out))
print(f"{len(chosen)} types, " + ", ".join(f"{a.split('.')[-1]} {len(v)}" for a, v in groups.items()), file=sys.stderr)
