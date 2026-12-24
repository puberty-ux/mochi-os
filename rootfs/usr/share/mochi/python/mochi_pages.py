"""The pages of Mochi Settings: used by its sidebar, its search and the launcher.

(key, title, symbol, words people might type). Order = order in the sidebar;
the first group is what makes Mochi look and move the way you like."""

PAGES = [
    ("home", "Home", "house", "settings overview start"),
    ("appearance", "Appearance", "palette", "look theme dark light mode automatic night accent colour color monochrome "
     "silver graphite purple blue green"),
    ("glass", "Glass", "drop-half", "transparency opacity blur frosted lens border shadow corner radius reflection "
     "highlight"),
    ("wallpaper", "Wallpaper", "image", "background picture photo desktop lock screen rotation daily slideshow"),
    ("icons", "Icons", "squares-four", "icon theme symbol app picture"),
    ("topbar", "Top bar", "app-window", "panel menu bar clock date workspaces modules status"),
    ("dock", "Dock", "tray", "taskbar pinned apps hide size magnification position"),
    ("motion", "Motion", "play", "animation animations speed effects transitions reduce minimise genie"),
    ("access", "Accessibility", "person-arms-spread", "text size big contrast magnifier zoom screen reader pointer "
     "cursor low resource"),
    ("network", "Network", "wifi-high", "wifi wi-fi internet ethernet cable vpn phone tethering"),
    ("bluetooth", "Bluetooth", "bluetooth", "headphones mouse keyboard pair device"),
    ("sound", "Sound", "speaker-high", "volume audio microphone speaker headphones"),
    ("display", "Display", "monitor", "screen resolution scale refresh night light brightness monitor"),
    ("notifications", "Notifications", "bell", "do not disturb quiet popups alerts"),
    ("power", "Power", "battery-high", "battery sleep suspend performance saver brightness"),
    ("keyboard", "Keyboard", "keyboard", "layout language typing persian pashto arabic shortcuts keys"),
    ("storage", "Storage", "hard-drives", "disk space usb free"),
    ("apps", "Apps", "package", "default apps software install remove browser"),
    ("users", "Users", "users", "account password login picture online accounts"),
    ("datetime", "Date and time", "clock", "clock time zone 12 24 hour"),
    ("ai", "Mochi AI", "sparkle", "assistant model ollama chat engine"),
    ("aiboost", "AI Boost", "rocket-launch", "memory ram low"),
    ("graphics", "Graphics", "graphics-card", "driver nvidia amd intel gpu mouse pointer flicker rings shadows vulkan opengl "
     "drawing picture test performance speed slow smooth effects premium balanced low resource solid"),
    ("about", "About", "info", "version system memory processor computer name"),
]
KEYS = [p[0] for p in PAGES]
# Page names used before Mochi Glass still open the right page.
RENAMED = {"desktop": "dock"}


def find(query):
    """Pages matching what someone typed, best first."""
    words = query.casefold().split()
    if not words:
        return []
    hits = []
    for page in PAGES:
        title, more = page[1].casefold(), page[3]
        score = 0
        for w in words:
            if title.startswith(w):
                score += 3
            elif w in title:
                score += 2
            elif any(k.startswith(w) for k in more.split()):
                score += 1
            else:
                score = 0
                break
        if score:
            hits.append((score, page))
    return [p for _s, p in sorted(hits, key=lambda h: -h[0])]
