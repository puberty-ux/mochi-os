"""The pages of Mochi Settings: used by its sidebar, its search and the launcher.

PAGES: (key, title, symbol, words people might type). GROUPS is what the sidebar shows: a few names, and the pages in each
of them as tabs. Every page keeps its own key, so search, links and `mochi-settings --page dock` go straight to it."""

PAGES = [
    ("home", "Home", "house", "settings overview start"),
    ("network", "Network", "wifi-high", "wifi wi-fi internet ethernet cable vpn wireguard openvpn phone tethering shared folder windows smb network disk"),
    ("bluetooth", "Bluetooth", "bluetooth", "headphones mouse keyboard pair device phone android iphone samsung cable photos files share tethering camera"),
    ("sound", "Sound", "speaker-high", "volume audio microphone speaker headphones"),
    ("display", "Display", "monitor", "screen resolution scale refresh night light brightness monitor"),
    ("graphics", "Graphics", "graphics-card", "driver nvidia amd intel gpu mouse pointer flicker rings shadows vulkan opengl "
     "drawing picture test performance speed slow smooth effects premium balanced low resource solid"),
    ("appearance", "Appearance", "palette", "look theme dark light mode automatic night accent colour color monochrome "
     "silver graphite purple blue green"),
    ("glass", "Glass", "drop-half", "transparency opacity blur frosted lens border shadow corner radius reflection "
     "highlight"),
    ("wallpaper", "Wallpaper", "image", "background picture photo desktop lock screen rotation daily slideshow"),
    ("icons", "Icons", "squares-four", "icon theme symbol app picture"),
    ("topbar", "Top bar", "app-window", "panel menu bar clock date workspaces modules status"),
    ("dock", "Dock", "tray", "taskbar pinned apps hide size magnification position"),
    ("motion", "Motion", "play", "animation animations speed effects transitions reduce minimise genie"),
    ("notifications", "Notifications", "bell", "do not disturb quiet popups alerts"),
    ("access", "Accessibility", "person-arms-spread", "text size big contrast magnifier zoom screen reader pointer "
     "cursor low resource"),
    ("language", "Language", "translate", "language locale translation persian dari farsi pashto uzbek arabic english spelling فارسی دری پښتو"),
    ("keyboard", "Keyboard", "keyboard", "layout language typing persian pashto arabic shortcuts keys"),
    ("datetime", "Date and time", "clock", "clock time zone 12 24 hour"),
    ("users", "Users", "users", "account password login picture online accounts"),
    ("privacy", "Privacy", "shield-check", "firewall security crash reports logs hotel cafe sign-in portal"),
    ("apps", "Apps", "package", "default apps software install remove browser"),
    ("storage", "Storage", "hard-drives", "disk space usb free"),
    ("features", "More Features", "puzzle-piece", "install optional printer printing scanner scanning backup deja dup windows wine exe bottles extras add remove"),
    ("power", "Power", "battery-high", "battery sleep suspend performance saver brightness"),
    ("updates", "Updates", "arrow-clockwise", "update upgrade automatic new version firmware bios security software "
     "earlier state go back restore point rollback snapshot undo broken backup my files"),
    ("ai", "Mochi AI", "sparkle", "assistant model ollama chat engine"),
    ("aiboost", "AI Boost", "rocket-launch", "memory ram low"),
    ("about", "About", "info", "version system memory processor computer name logs"),
]
GROUPS = [
    ("home", "Home", "house", ("home",)),
    ("net", "Wi-Fi & Network", "wifi-high", ("network",)),
    ("devices", "Bluetooth & Devices", "bluetooth", ("bluetooth",)),
    ("sounds", "Sound", "speaker-high", ("sound",)),
    ("screen", "Display", "monitor", ("display", "graphics")),
    ("look", "Appearance", "palette", ("appearance", "glass", "wallpaper", "icons")),
    ("desk", "Desktop", "app-window", ("topbar", "dock", "motion", "notifications")),
    ("ease", "Accessibility", "person-arms-spread", ("access",)),
    ("typing", "Keyboard & Language", "keyboard", ("language", "keyboard", "datetime")),
    ("people", "Users & Privacy", "users", ("users", "privacy")),
    ("store", "Apps & Storage", "package", ("apps", "storage", "features")),
    ("system", "System", "gear-fine", ("power", "updates", "ai", "aiboost", "about")),
]
TABS = {"appearance": "Look", "display": "Screen"}     # where a page has the same name as its group
KEYS = [p[0] for p in PAGES]
TITLES = {p[0]: p[1] for p in PAGES}
GROUP_OF = {page: group for group in GROUPS for page in group[3]}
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
