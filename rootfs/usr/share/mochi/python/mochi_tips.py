"""Command tips: everyday terminal commands explained in plain words.

Used by the Mochi Commands app, the launcher (type "update", "ip"...) and
the one-line tip a new terminal shows. Each tip says whether it needs an
administrator password (sudo) and whether it only looks (safe to try) or
changes something.
"""

import random

# (topic, title, command, what it does, admin, changes_something, keywords)
TIPS = [
    ("Updates", "Update everything", "sudo dnf upgrade --refresh",
     "Downloads and installs updates for all installed programs and the system.", True, True,
     "update upgrade patch latest"),
    ("Updates", "A new version of Mochi?", "mochi-update",
     "Which one is here, is there a newer one, and what is new in it.", False, False,
     "mochi version update new"),
    ("Updates", "Bring in the new Mochi", "mochi-update install",
     "A few megabytes. Your settings stay, and the system is remembered before it.", False, True,
     "mochi update upgrade install"),
    ("Updates", "Repair Mochi's own files", "mochi-update repair",
     "Puts every file of Mochi back as it came. Your settings stay.", False, True,
     "mochi repair broken files reinstall"),
    ("Updates", "Check for updates without installing", "dnf check-upgrade",
     "Lists the updates that are waiting, changes nothing.", False, False, "update check list"),
    ("Updates", "Update Flatpak apps", "flatpak update",
     "Updates apps installed from Flathub.", False, True, "update flatpak flathub"),
    ("Updates", "Firmware updates", "fwupdmgr get-updates",
     "Shows firmware updates for your PC's parts (where the maker supports Linux).", False, False,
     "firmware bios update fwupd"),

    ("Install apps", "Install a program", "sudo dnf install NAME",
     "Installs a program from Fedora's repositories. Replace NAME, e.g. sudo dnf install vlc.", True, True,
     "install add program package app"),
    ("Install apps", "Search for a program", "dnf search WORD",
     "Finds packages whose name or description contains WORD.", False, False, "search find package app"),
    ("Install apps", "Remove a program", "sudo dnf remove NAME",
     "Uninstalls a program. dnf shows what will be removed and asks first.", True, True,
     "remove uninstall delete package"),
    ("Install apps", "Is it installed?", "rpm -q NAME",
     "Says whether a package is installed and which version.", False, False, "installed version package"),
    ("Install apps", "Install from Flathub", "flatpak install flathub APP.ID",
     "Installs an app from Flathub (turn Flathub on in Software first).", False, True,
     "flatpak flathub install app"),
    ("Install apps", "List installed Flatpak apps", "flatpak list --app",
     "Shows apps installed from Flathub.", False, False, "flatpak list apps"),

    ("Network", "Show my IP addresses", "ip -brief address",
     "One line per network adapter with its IP address.", False, False, "ip address network lan local"),
    ("Network", "Show my public IP", "curl -s https://ifconfig.me; echo",
     "Asks a website which address your internet connection has.", False, False,
     "ip public internet external address"),
    ("Network", "Wi-Fi networks around", "nmcli device wifi list",
     "Lists Wi-Fi networks in range with signal strength.", False, False, "wifi wireless networks scan"),
    ("Network", "Connection status", "nmcli general status",
     "Shows whether you're online and which connection is used.", False, False, "network status online"),
    ("Network", "Is the internet reachable?", "ping -c 4 fedoraproject.org",
     "Sends 4 test messages to a server and shows how long they take.", False, False,
     "ping internet test connection latency"),
    ("Network", "DNS servers in use", "resolvectl status",
     "Shows which DNS servers turn names into addresses.", False, False, "dns resolve name server"),
    ("Network", "Open ports and listeners", "ss -tulpn",
     "Lists programs waiting for network connections on this PC.", False, False, "ports listen open sockets"),

    ("System", "System summary", "hostnamectl",
     "PC name, operating system and kernel version.", False, False, "system info version kernel os"),
    ("System", "Memory use", "free -h",
     "How much memory (RAM) and swap is used and free.", False, False, "memory ram swap usage"),
    ("System", "Disk space", "df -h",
     "How full each disk and partition is.", False, False, "disk space storage free full"),
    ("System", "What uses the processor", "top",
     "Live list of programs by processor use. Press q to quit.", False, False,
     "cpu processes top usage task manager"),
    ("System", "Processor details", "lscpu",
     "Processor model, cores and speed.", False, False, "cpu processor cores model"),
    ("System", "Graphics card", "lspci -k | grep -A3 -E 'VGA|3D'",
     "Your graphics card and the driver it uses.", False, False, "gpu graphics video card driver"),
    ("System", "USB devices", "lsusb",
     "Everything plugged in over USB.", False, False, "usb devices plugged"),
    ("System", "Battery health", "upower -i $(upower -e | grep BAT)",
     "Battery charge, health and time left (laptops).", False, False, "battery health charge laptop"),
    ("System", "How long since boot", "uptime -p",
     "How long the PC has been running.", False, False, "uptime boot running"),

    ("Problems", "Recent errors", "journalctl -p err -b",
     "Error messages since this boot. Press q to quit.", False, False, "errors log journal problems"),
    ("Problems", "Failed services", "systemctl --failed",
     "Background services that didn't start.", False, False, "failed services systemd broken"),
    ("Problems", "Restart the network", "sudo systemctl restart NetworkManager",
     "Restarts the network service when Wi-Fi or cable stops working.", True, True,
     "restart network wifi fix"),
    ("Problems", "Kernel messages", "sudo dmesg --level=err,warn",
     "Hardware and driver warnings from the kernel.", True, False, "dmesg kernel hardware driver"),
    ("Problems", "Graphics drivers advice", "mochi-drivers",
     "Mochi's driver check: what your graphics card needs.", False, False, "drivers nvidia amd graphics"),

    ("Files", "Where am I?", "pwd", "Prints the folder you're in.", False, False, "folder directory where"),
    ("Files", "List files", "ls -lh", "Lists files here with sizes.", False, False, "list files folder ls"),
    ("Files", "Go to a folder", "cd ~/Downloads", "Moves into Downloads (cd .. goes up one).", False, False,
     "change folder directory cd"),
    ("Files", "Find a file by name", "find ~ -iname '*NAME*'",
     "Searches your home folder for files with NAME in their name.", False, False, "find search file name"),
    ("Files", "Biggest folders", "du -sh ~/* | sort -h",
     "Sizes of the folders in your home, biggest last.", False, False, "size big folders space du"),
    ("Files", "Copy a file", "cp FILE DESTINATION", "Copies a file (cp -r for folders).", False, True,
     "copy cp duplicate"),

    ("Mochi", "AI Boost on/off", "mochi-lowram toggle",
     "Frees memory by pausing background services (Super + Shift + R).", False, True,
     "ai boost low ram memory"),
    ("Mochi", "Network in the terminal", "mochi-net",
     "Mochi's network status: adapters, Wi-Fi, connection.", False, False, "network wifi mochi"),
    ("Mochi", "Sound in the terminal", "mochi-sound",
     "Mochi's sound status: outputs, inputs, volume.", False, False, "sound audio volume mochi"),
    ("Mochi", "Bluetooth in the terminal", "mochi-bt",
     "Mochi's Bluetooth status and devices.", False, False, "bluetooth mochi devices"),
]

TOPICS = []
for _t in TIPS:
    if _t[0] not in TOPICS:
        TOPICS.append(_t[0])


def as_dict(t):
    return {"topic": t[0], "title": t[1], "command": t[2], "about": t[3], "admin": t[4],
            "changes": t[5], "keywords": t[6]}


def all_tips():
    return [as_dict(t) for t in TIPS]


def search(query, limit=None):
    q = (query or "").casefold().strip()
    if not q:
        return all_tips()
    scored = []
    for t in all_tips():
        hay_title = t["title"].casefold()
        words = t["keywords"].split()
        if any(w.startswith(q) for w in words) or hay_title.startswith(q):
            score = 3
        elif q in hay_title or q in t["command"].casefold():
            score = 2
        elif q in t["about"].casefold() or q in t["topic"].casefold():
            score = 1
        else:
            continue
        scored.append((score, t))
    scored.sort(key=lambda s: -s[0])
    out = [t for _, t in scored]
    return out[:limit] if limit else out


def random_tip(seed=None):
    rng = random.Random(seed)
    return as_dict(rng.choice(TIPS))


def needs_editing(command):
    """Commands with a placeholder (NAME, WORD, FILE…) must be edited before running."""
    return any(word.isupper() and len(word) > 2 and word.isalpha()
               for word in command.replace(".", " ").replace("*", " ").replace("'", " ").split())
