"""Phase 6, second half: Mochi Share. Files to other devices and from them, and nothing installed there.

  The browser   a phone outside the virtual PC: the real Chrome behaving like a Galaxy and an iPhone (Playwright), through the real firewall
  Own network   the PC makes a Wi-Fi network; a phone (one more radio in a network of its own) joins it through the pretend air,
                gets its address from NetworkManager, fetches and sends
  Bluetooth     a phone (phone.py, on Google's Bumble) and BlueZ's obexd send each other files
  Files         "Share with Mochi Share" in the menu of Files"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../laptop"))
from host import RUN, SUDO, buds, hand_over, laptop  # noqa: E402
from phase0 import part, say, seen  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402

LAPTOP = True
FILM = "Holiday film.mp4"
SHA = "cd {} && sha256sum * | awk '{{h=$1; $1=\"\"; print h, substr($0, 2)}}'"


def talk(t, command):
    """A command for the window (tests/drive_share.py), and what it says."""
    told = shlex.quote(f"[<{json.dumps(command, ensure_ascii=False)}>]")
    said = t.guest(f"rm -f /tmp/share-answer.json; gdbus call --session --dest org.mochi.Share --object-path /org/mochi/Share --method org.gtk.Actions.Activate test {told} '{{}}' 2>&1; "
                   "for i in $(seq 40); do [ -s /tmp/share-answer.json ] && break; sleep .1; done; cat /tmp/share-answer.json")
    if "{" not in said:
        raise RuntimeError(f"Mochi Share doesn't answer to '{command}': {said}")
    return json.loads(said[said.index("{"):])


def click(t, name, wait=1.0):
    """With the mouse, wherever the control is."""
    talk(t, "where:" + name)
    time.sleep(.4)
    said = talk(t, "where:" + name)
    if not said["spot"]:
        raise RuntimeError(f"Mochi Share has no '{name}': {said['error']}")
    win = next(c for c in t.clients() if c["class"] == "org.mochi.Share")
    t.click(win["at"][0] + said["spot"][0], win["at"][1] + said["spot"][1], wait)


def wait_for(t, true, seconds=20):
    end = time.time() + seconds
    while True:
        said = talk(t, "look:")
        if true(said) or time.time() > end:
            return said
        time.sleep(.5)


def begin(t, *files):
    """The window, with its remote control."""
    shutil.copy(os.path.join(HERE, "../../drive_share.py"), t.serve)
    before = {c["address"] for c in t.clients()}
    t.guest(f"curl -s -o /tmp/drive_share.py {t.share}/drive_share.py; rm -f /tmp/share-answer.json; "
            f"systemd-run --user --collect --quiet --unit=share-test python3 /tmp/drive_share.py /tmp/share-answer.json {' '.join(shlex.quote(f) for f in files)}")
    if not t.wait_window(before, 40):
        raise RuntimeError("no window: " + t.guest("journalctl --user -u share-test --no-pager | tail -20"))
    return wait_for(t, lambda s: s["door"] and s["port"], 25)


def end(t):
    for c in t.clients():
        if c["class"] == "org.mochi.Share":
            t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")
    time.sleep(2)


def camera(t, name):
    """What a phone's camera reads from the screen: the picture of it, smaller and slanted, given to a real reader of such codes (ZXing)."""
    tools = os.path.join(tempfile.gettempdir(), "camera")
    if not os.path.isdir(tools):
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", tools, "zxing-cpp", "pillow"], check=True)
    script = ("import sys, zxingcpp; from PIL import Image; im = Image.open(sys.argv[1]).convert('RGB'); w, h = im.size; "
              "im = im.transform((w // 2, h // 2), Image.QUAD, (0, 0, w // 9, h, w, h - h // 10, w - w // 8, h // 11), Image.BICUBIC); "
              "print(*sorted({r.text for r in zxingcpp.read_barcodes(im)}), sep='\\n')")
    return subprocess.run([sys.executable, "-c", script, os.path.join(t.steps, name + ".png")], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=tools), check=True).stdout.split("\n")[:-1]


# ---------------------------------------------------------------- the browser of a phone
class Phones:
    """Chrome on the PC that runs the virtual one. QEMU leads its port 5050 to the virtual PC."""

    def __init__(self, t):
        self.folder, self.out = tempfile.mkdtemp(prefix="phone-"), os.path.join(os.path.dirname(t.steps), "phone")
        os.makedirs(self.out, exist_ok=True)
        tools = os.path.join(self.folder, "tools")
        env = dict(os.environ, PYTHONPATH=tools)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", tools, "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "ffmpeg"], check=True, env=env)
        sys.path.insert(0, tools)
        from playwright.sync_api import sync_playwright
        t.vm.q.cmd("human-monitor-command", **{"command-line": "hostfwd_add tcp:127.0.0.1:5050-:5050"})
        self.play = sync_playwright().start()
        self.chrome = self.play.chromium.launch(channel="chrome")
        self.clips, self.open = {}, []

    def one(self, device, name=None, lang="en-US"):
        """A new phone. With a name it is filmed."""
        more = {"record_video_dir": self.folder, "record_video_size": self.play.devices[device]["viewport"]} if name else {}
        c = self.chrome.new_context(**self.play.devices[device], locale=lang, accept_downloads=True, bypass_csp=True, **more)
        page = c.new_page()
        page.wrong = []
        page.on("pageerror", lambda e: page.wrong.append(str(e)))
        if name:
            self.clips[name] = {"began": time.time(), "page": page}
        self.open.append(c)
        return page

    def done(self):
        for c in self.open:
            c.close()
        for name, clip in self.clips.items():
            shutil.copy(clip["page"].video.path(), os.path.join(self.out, name + ".webm"))
        with open(os.path.join(self.out, "phone.json"), "w") as fh:
            json.dump({name: clip["began"] for name, clip in self.clips.items()}, fh)
        self.chrome.close()
        self.play.stop()


def browser(t):
    t.guest(f"mkdir -p ~/Videos ~/Pictures/Lake; cp /usr/share/mochi/wallpapers/*.jpg ~/Pictures/Lake/ 2>/dev/null; cd ~/Pictures/Lake && ls | tail -n +4 | xargs -r rm; head -c 60M /dev/urandom > ~/Videos/{shlex.quote(FILM)}")
    first = t.guest("ls -d ~/Pictures/Lake/* | head -1")
    phones = Phones(t)
    try:
        clock = {}

        def go(name):
            clock[name] = time.time()
        # 1. files for the phone: chosen in the real window for files
        s = begin(t, f"/home/liveuser/Videos/{FILM}")
        t.check(s["door"] > 0 and "5050/tcp" in t.guest("firewall-cmd --zone=$(firewall-cmd --get-default-zone) --list-ports"), "the firewall has a door for it now, without a password", (s["door"], t.guest("firewall-cmd --list-all")))
        t.check(s["code"] == f"http://10.0.2.15:5050/{s['key']}/", "the code leads to this PC", s["code"])

        def choose():
            go("choose")
            click(t, "Add files", 2.5)
            t.type(first[:1], .8)          # the slash opens the line for typing in GTK's window; what comes in that moment gets lost
            t.type(first[1:], .5)
            t.key("ret", 2)
        t.step("Mochi Share: files for the others", "Chosen in the usual window, or dropped here", choose)
        s = wait_for(t, lambda s: len(s["items"]) == 2, 8)
        t.check(s["items"] == [FILM, os.path.basename(first)], "both are on the list", s["items"])
        t.guest("mochi-share ~/Pictures/Lake; sleep 2")
        s = talk(t, "look:")
        t.check(s["items"][-1:] == ["Lake"] and len([c for c in t.clients() if c["class"] == "org.mochi.Share"]) == 1, "started again with a folder: the same window takes it", s["items"])
        t.shot("share")
        read = camera(t, "share")
        t.check(read == [s["code"]], "a camera reads the code from the screen, small and slanted", read)

        # 2. the phone comes, fetches and sends
        phone = phones.one("Galaxy S9+", "galaxy")
        mine = os.path.join(phones.folder, "mine")
        os.makedirs(mine)
        for name, size in (("IMG_2044.jpg", 3_000_000), ("VID_0012.mp4", 40_000_000)):
            with open(os.path.join(mine, name), "wb") as f:
                f.write(os.urandom(size))

        def visit():
            go("visit")
            phone.goto(read[0].replace("10.0.2.15", "127.0.0.1"))        # what it read; QEMU leads it there
            phone.wait_for_selector("#items .row")
            phone.wait_for_timeout(2500)
            with phone.expect_download() as down:
                phone.locator("#items .row", has_text="Holiday").locator("a.go").tap()
            down.value.save_as(os.path.join(phones.folder, "film"))
            phone.wait_for_timeout(1500)
        t.step("A phone scans the code", "Its normal browser opens the page. No app", visit)
        phone.screenshot(path=os.path.join(phones.out, "galaxy.png"))
        with open(os.path.join(phones.folder, "film"), "rb") as f:
            same = hashlib.sha256(f.read()).hexdigest() == t.guest(f"sha256sum ~/Videos/{shlex.quote(FILM)}").split()[0]
        t.check(same, "the film is on the phone, every byte of it")
        now = talk(t, "look:")
        t.check(now["here"] == ["Samsung phone"] and any("Here now: Samsung phone" in w for w in now["says"]), "the window says who is here", now["here"])
        t.check("fetched 1 time" in " ".join(now["says"]), "and that it was fetched", [w for w in now["says"] if "fetched" in w])
        t.check(phone.evaluate("[...document.querySelectorAll('.pic')].some(p => p.style.backgroundImage)"), "pictures are shown small on the phone")

        def send():
            go("send")
            phone.set_input_files("#files", [os.path.join(mine, n) for n in sorted(os.listdir(mine))])
            phone.fill("#words", "https://fedoraproject.org/")
            phone.locator("#t-send").tap()
            phone.wait_for_function("document.querySelectorAll('#mine .row').length == 3 && !document.querySelector('#mine button')", timeout=60000)
            phone.wait_for_timeout(2500)
        t.step("The phone sends", "Two files and a link. They land in Downloads, in Mochi Share", send)
        phone.screenshot(path=os.path.join(phones.out, "galaxy-sent.png"), full_page=True)
        here = dict(reversed(line.split(" ", 1)) for line in t.guest(SHA.format("~/Downloads/'Mochi Share'")).splitlines())
        want = {}
        for n in os.listdir(mine):
            with open(os.path.join(mine, n), "rb") as f:
                want[n] = hashlib.sha256(f.read()).hexdigest()
        t.check(here == want, "both files are on the PC, every byte of them", (here, want))
        now = talk(t, "look:")
        t.check([m[3] for m in now["coming"]] == ["done", "done"] and ["https://fedoraproject.org/", "Samsung phone"] in now["texts"], "the window shows them, and the link", (now["coming"], now["texts"]))
        t.shot("share-arrived")

        # 3. a text from the PC, typed on the keyboard
        def tell():
            go("tell")
            click(t, "A text or a link for the others", .4)
            t.type("See you at eight", .4)
            t.key("ret", 1)
            phone.wait_for_selector("#texts .row", timeout=8000)
            phone.wait_for_timeout(1500)
        t.step("A text for the others", "It appears on the phone by itself", tell)
        t.check("See you at eight" in phone.inner_text("#texts"), "a text from the PC is on the phone", phone.inner_text("#texts"))

        # 4. the connection breaks in the middle, and comes back
        with open(os.path.join(mine, "long.bin"), "wb") as f:
            f.write(os.urandom(90_000_000))
        t.guest("mkdir -p /tmp/slow")
        phone.set_input_files("#files", os.path.join(mine, "long.bin"))
        phone.wait_for_timeout(250)
        phone.context.set_offline(True)
        phone.wait_for_timeout(4000)
        words = phone.inner_text("#mine .row small")
        phone.context.set_offline(False)
        phone.wait_for_function("document.querySelector('#mine .row small').textContent.indexOf('Sent') == 0", timeout=60000)
        with open(os.path.join(mine, "long.bin"), "rb") as f:
            same = hashlib.sha256(f.read()).hexdigest() == t.guest("sha256sum ~/Downloads/'Mochi Share'/long.bin").split()[0]
        t.check(same, "four seconds without a network in the middle of a file: it goes on by itself, and arrives whole", words)
        t.guest("rm -f ~/Downloads/'Mochi Share'/long.bin")

        # 5. a second one, without a camera: six digits; and the common table
        iphone = phones.one("iPhone 15", "iphone", "fa-AF")
        iphone.goto("http://127.0.0.1:5050/")
        iphone.fill("input", "123 456" if s["digits"] != "123456" else "654 321")
        iphone.locator("#go").tap()
        iphone.wait_for_function("document.querySelector('#trouble').innerText != ''", timeout=6000)
        t.check(iphone.locator("#trouble").inner_text() != "" and s["key"] not in iphone.url, "wrong digits: no way in", iphone.locator("#trouble").inner_text())
        iphone.fill("input", s["digits"])
        iphone.locator("#go").tap()
        iphone.wait_for_selector("#items .row")
        t.check(s["key"] in iphone.url and "Android" not in iphone.inner_text("#items"), "the right ones open it. What the other phone sent isn't there")

        def table():
            go("table")
            click(t, "Everybody gets what one of them sends", 1)
            iphone.wait_for_function("document.querySelector('#items').textContent.indexOf('IMG_2044') > 0", timeout=9000)
            iphone.wait_for_timeout(1500)
        t.step("A common table", "One switch: what one phone sends, all the others can get", table)
        iphone.screenshot(path=os.path.join(phones.out, "iphone.png"), full_page=True)
        t.check("IMG_2044.jpg" in iphone.inner_text("#items") and "IMG_2044.jpg" not in phone.inner_text("#items"), "now it is, but not for the one it came from", iphone.inner_text("#items")[:300])
        t.check(not phone.wrong and not iphone.wrong, "no fault in the pages", phone.wrong + iphone.wrong)

        # 6. everybody out
        click(t, "New code: nobody gets in with the old one", 1)
        phone.wait_for_timeout(7000)
        t.check(phone.locator("#lost").is_visible(), "a new code: whoever was in is out", phone.locator("#lost").inner_text())
        end(t)
        ports = until(t, "firewall-cmd --zone=$(firewall-cmd --get-default-zone) --list-ports; ss -ltn | grep -c ':5050 '", lambda w: w.split() == ["0"], 12)
        t.check(ports.split() == ["0"], "closed: the door in the firewall is shut and nobody listens", ports)
        t.check("5050" not in t.guest("firewall-cmd --permanent --list-all"), "and nothing of it is saved")
        with open(os.path.join(phones.out, "steps.json"), "w") as fh:
            json.dump(clock, fh)
    finally:
        phones.done()


# ---------------------------------------------------------------- a network of its own
def pocket(t, script, seconds=60):
    """On the phone in the pretend air."""
    return t.guest(f"{SUDO} ip netns exec pocket sh -c {shlex.quote(script)} 2>&1", seconds).replace("[sudo] password for liveuser: ", "").strip()


def own(t):
    say(t, "a way for the phone to get an address", f"{SUDO} dnf5 -y install busybox 2>&1 | tail -1", 200)
    laptop(t, "wifi", "/tmp/laptop/mac80211_hwsim.ko.xz")
    until(t, "nmcli -t -f SSID device wifi list | sort -u", lambda w: "HomeNet" in w, 30)
    t.guest("nmcli device wifi connect HomeNet password 'correct horse'", 60)
    wifi = t.guest("nmcli -t -f DEVICE,TYPE,CONNECTION device | grep ':wifi:'")
    t.check("HomeNet" in wifi, "the PC is in HomeNet", wifi)
    name = wifi.split(":")[0]
    s = begin(t, "/usr/share/mochi/logo/mochi-black.svg", "/usr/share/mochi/tips.txt")

    def make():
        click(t, "Own network", 2)
        t.shot("own-before")
        click(t, "Make the network", 1)
        wait_for(t, lambda s: s["own"] and s["own"][2] or not s["own"], 40)
        t.pause(1.5)
    t.step("No Wi-Fi around: the PC makes a network", "The phone scans the first code to join", make)
    s = talk(t, "look:")
    t.shot("own-join")
    t.check(s["own"] and s["own"][2], "it is there", (s["own"], s["side"], t.guest("journalctl -b -u NetworkManager --no-pager | tail -15")))
    ssid, password, address = s["own"]
    t.check(s["code"] == f"WIFI:T:WPA;S:{ssid};P:{password};;" and camera(t, "own-join") == [s["code"]], "the first code joins it, and a camera can read it", (s["code"], camera(t, "own-join")))
    seen(t, "what the adapter does", t.guest(f"iw dev {name} info"))
    laptop(t, "guest", shlex.quote(ssid), shlex.quote(password))
    got = pocket(t, "ip -4 -br address | grep -v ^lo; cat /etc/resolv.conf")
    t.check(address.rsplit(".", 1)[0] in got, "a phone joins with that password and gets an address", got)
    s = wait_for(t, lambda s: s["step"] == 2, 12)
    t.check(s["step"] == 2 and s["code"] == f"http://{address}:5050/{s['key']}/", "the window goes on to the second code by itself", (s["step"], s["code"]))
    t.shot("own-open")
    t.check(camera(t, "own-open") == [s["code"]], "a camera reads that one, too", camera(t, "own-open"))
    page = pocket(t, f"curl -s -m 8 {s['code']} | head -c 300; echo; curl -s {s['code']}now")
    t.check("Mochi Share" in page and "tips.txt" in page, "the phone sees the page, through the firewall", page)
    there = pocket(t, f"""cd /tmp; head -c 5000000 /dev/urandom > from-phone.bin; curl -s -o got.txt {s['code']}get/2/tips.txt; cmp got.txt /usr/share/mochi/tips.txt && echo fetched
id=$(curl -s -d '{{"name": "from phone.bin", "size": 5000000}}' {s['code']}in | grep -oE '[0-9a-f]{{16}}'); curl -s -X PUT --data-binary @from-phone.bin "{s['code']}in/$id?at=0"; echo; sha256sum < from-phone.bin""")
    t.check("fetched" in there and '"done": true' in there and there.split()[-2] == t.guest("sha256sum < ~/Downloads/'Mochi Share'/'from phone.bin'").split()[0], "a file in each direction through the air", there)
    seen(t, "how fast", pocket(t, f"curl -s -o /dev/null -w '%{{speed_download}}' {s['code']}get/2/x"))
    out = pocket(t, "curl -s -m 12 http://fedoraproject.org/static/hotspot.txt", 30)
    t.check(out == "OK", "this PC has the internet by cable: the phone gets it, too", out)

    def stop():
        click(t, "End the network", 3)
    t.step("Afterwards", "The network ends, and the PC goes back to HomeNet by itself", stop)
    back = until(t, "nmcli -t -f DEVICE,TYPE,CONNECTION device | grep ':wifi:'", lambda w: "HomeNet" in w, 40)
    t.check("HomeNet" in back, "back in HomeNet by itself", back)
    t.check(ssid not in t.guest("nmcli -t -f NAME connection"), "nothing of it is saved", t.guest("nmcli -t -f NAME connection"))

    # 5 GHz, where the law of the country allows it; and a program that dies takes its network along
    t.guest(f"{SUDO} iw reg set US; sleep 2")
    click(t, "Make the network", 1)
    s = wait_for(t, lambda s: s["own"] and s["own"][2] or not s["own"], 40)
    info = t.guest(f"iw dev {name} info; iw phy | grep -m1 -A3 '5180'")
    t.check(s["own"] and "channel 36 (5180" in info, "in a country that allows it: 5 GHz, which is faster", info)
    t.check(s["own"] and s["own"][1] == password, "with the same name and password as before", s["own"])
    t.guest("systemctl --user kill -s KILL share-test; sleep 4")
    gone = t.guest("nmcli -t -f NAME connection show --active")
    t.check(ssid not in gone, "Mochi Share is shot dead: its network is gone, too", gone)
    laptop(t, "guest", "off")
    t.guest(f"{SUDO} iw reg set 00")


# ---------------------------------------------------------------- Bluetooth
def bluetooth(t):
    buds(t, phone=True)
    until(t, "bluetoothctl show | grep Powered", lambda w: "yes" in w, 20)
    t.guest("printf 'Hello from the PC\\n' > '/tmp/Hello PC.txt'")
    begin(t, "/tmp/Hello PC.txt")
    click(t, "Bluetooth", 1.5)
    t.shot("bluetooth")
    log = "journalctl -b -u mochi-buds --no-pager -o cat | grep -vE 'Unsupported|HCI|^ ' | tail -12"
    t.guest(f"{SUDO} systemd-run --quiet --collect --unit=btmon btmon -w /tmp/btmon.snoop")
    codes = []

    def pair(picture):
        """Both show the same number: that is the whole point of it."""
        s = wait_for(t, lambda s: any("Pair with" in w for w in s["dialog"]), 25)
        t.shot(picture)
        mine = "".join(c for w in s["dialog"] for c in w if c.isdigit())
        its = t.guest("journalctl -b -u mochi-buds --no-pager -o cat | grep -o 'code [0-9]*' | tail -1").split()[-1:]
        codes.append((mine, *its))
        t.check(mine and [mine] == its, "a stranger: the PC and the phone show the same code", codes[-1])
        t.pause(1)
        click(t, "Yes, pair", 1)

    def take():
        click(t, "Receive over Bluetooth", 2.5)
        t.guest("head -c 60000 /dev/urandom > '/tmp/laptop/Phone photo.jpg'; echo '/tmp/laptop/Phone photo.jpg' > /tmp/phone-send; " + f"{SUDO} mv /tmp/phone-send /tmp/laptop/phone-send")
        pair("bluetooth-pair")
        s = wait_for(t, lambda s: any("wants to send" in w for w in s["dialog"]), 25)
        t.shot("bluetooth-asks")
        t.check(any("Mochi Phone wants to send" in w for w in s["dialog"]) and any("Phone photo.jpg" in w for w in s["dialog"]), "the PC asks before it takes anything", s["dialog"])
        click(t, "Take it", 4)
    t.step("Bluetooth: the phone sends", "The two pair once. Then the PC asks before it takes anything", take)
    s = wait_for(t, lambda s: s["coming"] and s["coming"][-1][3] == "done", 25)
    same = t.guest("cmp '/tmp/laptop/Phone photo.jpg' ~/Downloads/'Mochi Share'/'Phone photo.jpg' && echo same")
    t.check(s["coming"] and s["coming"][-1][3] == "done" and same == "same", "a file over Bluetooth is on the PC, every byte", (s["coming"], same, t.guest(log)))
    t.check("yes" in t.guest("bluetoothctl show | grep Discoverable:"), "others can find this PC meanwhile")

    def give():
        click(t, "Send to Mochi Phone", 5)
    s = wait_for(t, lambda s: "Mochi Phone" in s["side"], 5)
    t.check("Paired" in s["side"], "a phone that is paired is on the list at once", s["side"])
    t.step("Bluetooth: the PC sends", "", give)
    got = until(t, f"{SUDO} cat '/tmp/laptop/phone/Hello PC.txt'", lambda w: "Hello" in w, 20)
    t.check("Hello from the PC" in got and len(codes) == 1, "a file from the PC is on the phone, without a question this time", (got, t.guest(log), talk(t, "look:")["side"]))
    t.shot("bluetooth-sent")

    # and a phone that was never here: the PC looks around, finds it, and sends while it doesn't receive
    click(t, "Receive over Bluetooth", 1.5)
    t.check("no" in t.guest("bluetoothctl show | grep Discoverable:"), "receiving is off: nobody finds this PC")
    t.guest(f"bluetoothctl remove C0:98:E5:00:00:05; {SUDO} rm -f '/tmp/laptop/phone/Hello PC.txt'")
    time.sleep(1)

    def around():
        click(t, "Look around", 1)
        wait_for(t, lambda s: "Mochi Phone" in s["side"], 20)
        t.pause(1)
        t.shot("bluetooth-around")
        click(t, "Send to Mochi Phone", 1)
        pair("bluetooth-pair-pc")
        t.pause(3)
    t.step("Somebody new", "Look around, send, and compare the code once", around)
    got = until(t, f"{SUDO} cat '/tmp/laptop/phone/Hello PC.txt'", lambda w: "Hello" in w, 20)
    t.check("Hello from the PC" in got, "found by looking around, paired, and the file is there", (got, t.guest(log)))
    with open(os.path.join(os.path.dirname(t.steps), "radio.txt"), "w") as fh:       # what the adapter and the kernel said to each other
        fh.write(t.guest(f"{SUDO} systemctl stop btmon; {SUDO} btmon -T -r /tmp/btmon.snoop | cut -c1-150 | tail -900; echo =====; grep -v 'LE_\\|Advertising' /tmp/laptop/radio.log | cut -c1-260 | tail -900; echo =====; journalctl -b --no-pager -o short-monotonic -u bluetooth -u mochi-buds | tail -80; journalctl --user -b --no-pager -o short-monotonic -u obex | tail -30"))
    seen(t, "what Mochi Share said", t.guest("journalctl --user -b -u share-test --no-pager -o cat | tail -20"))
    end(t)
    t.check("no" in t.guest("bluetoothctl show | grep Discoverable:"), "closed: nobody finds this PC any more")


def files(t):
    """The entry in Files' menu: is it there, and does it work? (The menu itself is drawn by Files.)"""
    t.guest("mkdir -p ~/Documents/Menu; echo one > ~/Documents/Menu/one.txt; systemd-run --user --collect --quiet nautilus --new-window ~/Documents/Menu")
    w = t.wait_window(set(), 30)
    t.pause(4)
    x, y = w["at"][0] + w["size"][0] // 2, w["at"][1] + w["size"][1] // 2
    t.click(x, y, .5)
    t.key("ctrl-a", .6)
    t.key("shift-f10", 1.5)
    t.shot("files-menu")
    seen(t, "memory of Files, MB", t.guest("ps -o rss= -C nautilus | awk '{print $1 / 1024}'"))
    # wsdd, which looks for Windows PCs (gvfsd starts it), stumbles over the IPv6 address of a network that has just come up, and goes on without it. Not Mochi's, not Files'.
    said = t.guest("journalctl --user -b --no-pager -o short | grep -v ' gvfsd\\[' | grep -iE -A16 'mochi-share.py|Traceback' | tail -80")
    if said:
        print("--- trouble\n" + said, flush=True)
    t.check(not said, "Files has no trouble with it", said)
    other = t.guest("journalctl --user -b --no-pager -o short | grep ' gvfsd\\[' | grep -E '^.*(Error|ERROR)' | tail -3")
    if other:
        seen(t, "trouble of another program, wsdd from Fedora", other)
    t.key("esc", .5)


PARTS = (("The browser", browser), ("Own network", own), ("Bluetooth", bluetooth), ("Files", files))


def scene(t):
    t.close_all()
    if "Own network" in [n for n, _f in chosen(PARTS)] or "Bluetooth" in [n for n, _f in chosen(PARTS)]:
        say(t, "handed over", "true " + hand_over(t).replace("\n", " "))
    for name, fn in chosen(PARTS):
        part(t, name, fn)
    seen(t, "what Mochi Share said", t.guest("journalctl --user -b --no-pager -o cat -u share-test | grep -v Glycin | tail -30"))
    print(RUN)
