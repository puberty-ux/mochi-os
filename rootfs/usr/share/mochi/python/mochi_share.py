"""Mochi Share: hands files to the devices around and takes files from them, through nothing but their browser.

A small web server that runs only while Mochi Share is open. Whoever scans the code in its window gets an address with a key in it
that nobody can guess. Without a camera it goes with six digits. Nothing has to be installed on the other side.

    GET    /                    asks for the six digits;  POST: code=123456
    GET    /KEY/                the page (share/page.html)
    GET    /KEY/now             what there is, as JSON. The page asks every two seconds: so the PC knows, too, who is there
    GET    /KEY/get/ID/NAME     a file, or any part of it (Range); a folder comes as ZIP.  ?see: to look at, not to keep
    GET    /KEY/small/ID        a small picture of a picture
    GET    /KEY/all.zip         everything in one file
    POST   /KEY/in              {"name", "size", "when"}: a file is coming. Answers {"id", "at"}
    PUT    /KEY/in/ID?at=N      its next piece. Answers {"at"}: so many bytes are here now
    GET    /KEY/in/ID           the same question after a broken connection
    DELETE /KEY/in/ID           never mind
    POST   /KEY/say             {"text"}: a text or a link

It speaks plain HTTP. A certificate that the other device doesn't know would only bring a page full of warnings. So it is as private as
the network: in Mochi's own one (mochi_net.own_network) everything goes through the air encrypted.
"""

import collections
import contextlib
import errno
import html
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import threading
import time
import unicodedata
import urllib.parse
import zipfile

PORTS = (5050, 5051, 5052)              # the only ones that mochi-share-door opens
PAGES = os.environ.get("MOCHI_SHARE_PAGES", "/usr/share/mochi/share")
LOGO = os.path.join(PAGES, "../logo/mochi-white.svg")
PIECE = 4 << 20                         # sent at once, before the progress is told
MOST = 64 << 20                         # taken in one request; the page sends 8 MB at a time
SPARE = 200 << 20                       # room that stays free on the disk
HERE = 12                               # seconds: a page that asked so recently is still open
TRIES, PAUSE = 6, 60                    # wrong digits from one device, and how long it has to wait then
SAFE_TO_SEE = re.compile(r"image/(jpeg|png|gif|webp|avif|heic|heif|bmp)|(audio|video)/[\w.+-]+|application/pdf|text/plain")
RUNS = re.compile(r"html|xml$|script")   # what a browser could take for a page of ours
PACKED = re.compile(r"(image/(?!bmp|svg)|audio/(?!x-wav)|video/|application/(zip|gzip|x-xz|x-7z|vnd\.rar|x-bzip|epub|vnd\.openxml|vnd\.android))")


class Refuse(Exception):
    """An answer that isn't what was asked for: its number, and words for people."""

    def __init__(self, code, words, **more):
        super().__init__(words)
        self.code, self.more = code, more


def clean(name):
    """The name that a file gets here. It comes from somewhere else, so it may not lead anywhere: no way up, nothing hidden, nothing that
    a file system can't write. "Trip/a.jpg" keeps its folder."""
    parts = []
    for part in unicodedata.normalize("NFC", str(name)).replace("\\", "/").split("/")[-12:]:
        part = "".join("_" if unicodedata.category(c)[0] == "C" or c in '<>:"|?*' else c for c in part).strip(" .")
        while len(part.encode()) > 200:
            stem, ext = os.path.splitext(part)
            part = stem[:-1] + ext if len(ext.encode()) < 30 and len(stem) > 1 else part[:-1]
        if part:
            parts.append(part)
    return "/".join(parts) or "File"


def place(folder, name):
    """A free place for it: "name", else "name (2)". The file is there afterwards, empty, so nobody else takes it."""
    path = os.path.join(folder, *clean(name).split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stem, ext = os.path.splitext(path)
    for n in range(1, 10000):
        there = path if n == 1 else f"{stem} ({n}){ext}"
        with contextlib.suppress(FileExistsError):
            os.close(os.open(there, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            return there
    raise OSError("no free name")


def kind_of(name):
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def who(agent):
    """What the device is, from what its browser says about itself."""
    for word, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("PlayStation", "PlayStation"), ("Xbox", "Xbox"), ("Web0S", "TV"), ("Tizen", "TV"), ("NetCast", "TV"),
                       ("SMART-TV", "TV"), ("Android", ""), ("CrOS", "Chromebook"), ("Windows", "Windows PC"), ("Macintosh", "Mac"), ("Linux", "Linux PC")):
        if word in agent and name:
            return name
        if word in agent:
            model = re.search(r"Android [\d.]+; (?:[a-z]{2}[-_][A-Za-z]{2}; )?([^;)]+?)(?: Build[^;)]*)?[;)]", agent)
            known = model and model[1].strip() not in ("K", "Mobile", "Tablet", "wv")
            if known and model[1].startswith("SM-"):             # nobody knows their Samsung by its number; the letter after it says which kind it is
                return "Samsung tablet" if model[1][3:4] in "TXP" else "Samsung phone"
            return model[1].strip()[:30] if known else "Android phone" if "Mobile" in agent else "Android tablet"
    return "Device"


def hand():
    """Mochi's logo, in the colour of the text around it."""
    try:
        with open(LOGO, encoding="utf-8") as f:
            return re.sub(r'fill="#\w+"', 'fill="currentColor"', f.read())
    except OSError:
        return ""


def contents(folder):
    """(path, name in the ZIP) of everything in a folder. No links: they could lead out of it."""
    top = os.path.dirname(os.path.abspath(folder))
    for here, folders, files in os.walk(folder):
        folders[:] = sorted(f for f in folders if not os.path.islink(os.path.join(here, f)))
        for name in sorted(files):
            path = os.path.join(here, name)
            if os.path.isfile(path) and not os.path.islink(path):
                yield path, os.path.relpath(path, top)


class Item:
    """Something that others can get. A folder's size is counted when somebody asks for it."""

    def __init__(self, key, path, giver=None):
        self.key, self.path, self.giver = key, os.path.abspath(path), giver
        self.name = os.path.basename(self.path) or self.path
        self.folder = os.path.isdir(path)
        if not self.folder and not os.path.isfile(path):
            raise FileNotFoundError(path)
        self.kind = "folder" if self.folder else kind_of(self.name)
        self.size = None if self.folder else os.path.getsize(path)
        self.got = 0                                             # how often it was fetched

    def weigh(self):
        if self.size is None:
            self.size = sum(os.path.getsize(p) for p, _n in contents(self.path) if os.path.exists(p))
        return self.size

    def told(self):
        return {"id": self.key, "name": self.name, "size": self.size, "folder": self.folder, "see": bool(SAFE_TO_SEE.fullmatch(self.kind)),
                "picture": self.kind.startswith("image/") and "svg" not in self.kind, "from": self.giver}


class Move:
    """A file on its way, in or out. state: "moving", "done" or "stopped"."""

    def __init__(self, name, size, guest, path=None):
        self.name, self.size, self.guest, self.path = name, size, guest, path
        self.at, self.state, self.began, self.last = 0, "moving", time.time(), time.time()
        self.when, self.turn, self.lock = None, 0, threading.Lock()

    def moved(self, count):
        self.at += count
        self.last = time.time()


class Share:
    """What is offered, who is here and what is on its way. changed() is called from the server's threads after everything that happens."""

    def __init__(self, name, folder, colours=None, changed=lambda: None):
        self.name, self.folder, self.colours, self.changed = name, folder, colours or {}, changed
        self.lock = threading.RLock()
        self.items, self.texts, self.coming, self.going = {}, [], {}, {}
        self.guests, self.wrong = {}, collections.defaultdict(lambda: [0, 0.0])
        self.everybody = False                                   # do the others see what came from one of them?
        self.version, self.last, self.server, self.port = 1, 0, None, None
        self.small = collections.OrderedDict()
        self.new_key()

    # ---- what the window does
    def new_key(self):
        """Nobody who was here before gets in with what they know."""
        with self.lock:
            self.key, self.code = secrets.token_urlsafe(9), f"{secrets.randbelow(10 ** 6):06d}"
            self.guests.clear()
            self.wrong.clear()

    def news(self):
        with self.lock:
            self.version += 1
        self.changed()

    def number(self):
        with self.lock:
            self.last += 1
            return str(self.last)

    def add(self, path, giver=None):
        """Offer a file or a folder. The same one twice stays one."""
        path = os.path.abspath(path)
        with self.lock:
            there = next((i for i in self.items.values() if i.path == path), None)
            if there:
                return there
            item = Item(self.number(), path, giver)              # OSError: it isn't there, or not for us
            self.items[item.key] = item
        self.news()
        return item

    def remove(self, key):
        with self.lock:
            self.items.pop(key, None)
        self.news()

    def say(self, text, giver=None):
        """A text for the others (giver: None), or one that came from one of them."""
        with self.lock:
            self.texts.append({"id": self.number(), "text": text[:100_000], "from": giver, "when": time.time()})
            del self.texts[:-60]
        self.news()

    def forget_text(self, key):
        with self.lock:
            self.texts[:] = [t for t in self.texts if t["id"] != key]
        self.news()

    def here(self):
        """The devices whose page is open now."""
        with self.lock:
            return [g for g in self.guests.values() if time.time() - g["seen"] < HERE]

    def moves(self):
        with self.lock:
            return list(self.coming.values()), list(self.going.values())

    def address(self, ip):
        return f"http://{ip}:{self.port}/{self.key}/"

    def start(self):
        handler = type("Bound", (Handler,), {"share": self})
        for port in PORTS:
            try:
                self.server = Server(("", port), handler)
                break
            except OSError as err:
                trouble = err
        else:
            raise trouble
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .3}, daemon=True).start()
        return self

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        for move in self.moves()[0]:
            self.drop(move)

    def drop(self, move):
        """What didn't arrive completely isn't kept."""
        if move.state == "moving":
            move.state = "stopped"
            with contextlib.suppress(OSError):
                os.unlink(move.path)

    # ---- what the others do
    def seen(self, ip, agent, ticket="", opens=False):
        """Who asks? Every browser gets a ticket together with the page (opens). Whatever comes without one, like a film that the phone's
        player fetches by itself, belongs to whoever has that address. Returns (name, ticket)."""
        with self.lock:
            guest = self.guests.get(ticket)
            if guest is None:
                same = [g for g in self.guests.values() if g["ip"] == ip]
                guest = max([g for g in same if g["agent"] == agent] or ([] if opens else same), key=lambda g: g["seen"], default=None)
            if guest is None:
                name, names, n = who(agent), {g["name"] for g in self.guests.values()}, 2
                while name in names:
                    name, n = f"{who(agent)} {n}", n + 1
                ticket = secrets.token_urlsafe(9)
                guest = self.guests[ticket] = {"ticket": ticket, "ip": ip, "agent": agent, "name": name, "seen": 0.0}
            guest["ip"] = ip                                     # a phone changes it when it comes back
            new, guest["seen"] = time.time() - guest["seen"] > HERE, time.time()
        if new:
            self.changed()
        return guest["name"], guest["ticket"]

    def tries(self, ip, code):
        """Are these the six digits? A device that guesses has to wait, and when many do, the digits change."""
        with self.lock:
            count = self.wrong[ip]
            if count[0] >= TRIES and time.time() - count[1] < PAUSE:
                raise Refuse(429, "wait")
            if secrets.compare_digest(code.encode(), self.code.encode()):
                self.wrong.pop(ip, None)
                return True
            if time.time() - count[1] > PAUSE:
                count[0] = 0
            count[0], count[1] = count[0] + 1, time.time()
            if sum(c[0] for c in self.wrong.values()) > 50:
                self.code = f"{secrets.randbelow(10 ** 6):06d}"
                self.wrong.clear()
        self.changed()
        return False

    def announce(self, guest, name, size, when):
        """A file is coming."""
        os.makedirs(self.folder, exist_ok=True)
        coming = sum(m.size - m.at for m in self.moves()[0] if m.state == "moving")
        if size + coming > shutil.disk_usage(self.folder).free - SPARE:
            raise Refuse(507, "full")
        key = secrets.token_hex(8)
        move = Move(clean(name), size, guest, os.path.join(self.folder, f".mochi-{key}.part"))
        move.when = when
        with open(move.path, "wb"):
            pass
        with self.lock:
            self.coming[key] = move
        if not size:
            self.arrived(move)
        self.changed()
        return key

    def take(self, move, at, length, stream):
        """The next piece of it. What came before a connection broke counts. Somebody who comes back after that takes over: the old
        connection may not have noticed yet that nobody is at the other end."""
        with move.lock:
            if move.state != "moving":
                raise Refuse(410, "gone")
            if at != move.at:
                raise Refuse(409, "elsewhere", at=move.at)
            if length > move.size - at:
                raise Refuse(413, "too much")
            move.turn += 1
            mine, told = move.turn, 0
        with open(move.path, "r+b") as out:
            out.seek(at)
            while length:
                data = stream.read(min(length, 256 << 10))
                if not data:
                    raise ConnectionError("it broke off")
                with move.lock:
                    if move.state != "moving" or move.turn != mine:
                        raise Refuse(410, "gone")
                    out.write(data)
                    out.flush()
                    move.moved(len(data))
                length -= len(data)
                if time.time() - told > .1:
                    told = time.time()
                    self.changed()
        with move.lock:
            if move.at == move.size and move.state == "moving":
                self.arrived(move)
        self.changed()
        return move.at

    def arrived(self, move):
        there = place(self.folder, move.name)
        os.replace(move.path, there)
        if move.when:
            with contextlib.suppress(OSError, OverflowError, ValueError):
                os.utime(there, (move.when, move.when))
        move.path, move.state = there, "done"
        if self.everybody:
            self.add(there, move.guest)

    def leaves(self, guest, item):
        """Somebody fetches it. In several parts it is still one."""
        with self.lock:
            key = (guest, item.key if item else "all")
            move = self.going.get(key)
            if move is None or move.state != "moving":
                move = self.going[key] = Move(item.name if item else "Everything", item.size if item else None, guest)
        self.changed()
        return move

    def picture(self, item):
        """A small JPEG of it. The library for that keeps the reading of foreign pictures in a box of its own."""
        if item.key not in self.small:
            from gi.repository import GdkPixbuf
            pic = GdkPixbuf.Pixbuf.new_from_file_at_scale(item.path, 220, 220, True).apply_embedded_orientation()
            if pic.get_has_alpha():
                pic = pic.composite_color_simple(pic.get_width(), pic.get_height(), GdkPixbuf.InterpType.NEAREST, 255, 8, 0xffffff, 0xffffff)
            self.small[item.key] = pic.save_to_bufferv("jpeg", ["quality"], ["80"])[1]
            while len(self.small) > 300:
                self.small.popitem(last=False)
        return self.small[item.key]

    def told(self, guest):
        """For the page: what is there for this device."""
        with self.lock:
            items = [i.told() for i in self.items.values() if i.giver != guest]
            return {"pc": self.name, "v": self.version, "items": items, "all": len(items) > 1,
                    "texts": [{"id": t["id"], "text": t["text"], "from": t["from"]} for t in self.texts if t["from"] is None or self.everybody and t["from"] != guest]}


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    address_family = socket.AF_INET

    def handle_error(self, _request, _client):                   # a phone that went away isn't worth a page in the log
        pass


class Pieces:
    """A file that zipfile can write to, and that ends up in the answer, piece by piece: its length isn't known before."""

    def __init__(self, out):
        self.out, self.at, self.kept = out, 0, bytearray()

    def write(self, data):
        self.kept += data
        self.at += len(data)
        if len(self.kept) > 256 << 10:
            self.flush()
        return len(data)

    def flush(self):
        if self.kept:
            self.out.write(b"%x\r\n%s\r\n" % (len(self.kept), bytes(self.kept)))
            self.kept.clear()

    def end(self):
        self.flush()
        self.out.write(b"0\r\n\r\n")


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "Mochi", "", 60
    share = None

    def log_message(self, *_args):
        pass

    # ---- in and out
    def serve(self):
        url = urllib.parse.urlsplit(self.path)
        parts = [urllib.parse.unquote(p) for p in url.path.split("/")[1:]]
        self.query = dict(urllib.parse.parse_qsl(url.query, keep_blank_values=True))
        self.left = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else -1
        way, self.begun = "GET" if self.command == "HEAD" else self.command, False
        try:
            if self.left < 0 or self.left > MOST or "chunked" in self.headers.get("Transfer-Encoding", ""):
                raise Refuse(413, "too much")
            if not secrets.compare_digest(parts[0].encode(), self.share.key.encode()):
                return self.outside(way, parts)
            if len(parts) == 1:
                return self.answer(303, b"", Location=f"/{self.share.key}/")
            ticket = re.search(r"\bmochi=([\w-]+)", self.headers.get("Cookie", ""))
            self.guest, self.ticket = self.share.seen(self.client_address[0], self.headers.get("User-Agent", ""), ticket[1] if ticket else "", way == "GET" and parts[1:] == [""])
            run, least, most = {("GET", ""): (self.page, 0, 0), ("GET", "now"): (self.now, 0, 0), ("GET", "get"): (self.get, 1, 2), ("GET", "small"): (self.small, 1, 1),
                                ("GET", "all.zip"): (self.everything, 0, 0), ("POST", "in"): (self.announce, 0, 0), ("PUT", "in"): (self.take, 1, 1),
                                ("GET", "in"): (self.how_far, 1, 1), ("DELETE", "in"): (self.never_mind, 1, 1), ("POST", "say"): (self.say, 0, 0)}.get((way, parts[1]), (None, 0, 0))
            if run is None or not least <= len(parts) - 2 <= most:
                raise Refuse(404, "nothing")
            run(*parts[2:])
        except Refuse as no:
            self.answer(no.code, dict(no.more, error=str(no)))
        except (ConnectionError, TimeoutError, socket.timeout):
            self.close_connection = True
        except OSError as err:
            if self.begun:                                       # in the middle of a file: only an end that is too early says it
                self.close_connection = True
            else:
                self.answer(507 if err.errno == errno.ENOSPC else 500, {"error": "full" if err.errno == errno.ENOSPC else "broken"})
        return None

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = serve

    def body(self, most=1 << 20):
        if self.left > most:
            raise Refuse(413, "too much")
        data, self.left = self.rfile.read(self.left), 0
        return data

    def asked(self):
        """What a page sends as JSON."""
        try:
            data = json.loads(self.body() or b"{}")
        except ValueError as err:
            raise Refuse(400, "what?") from err
        if not isinstance(data, dict):
            raise Refuse(400, "what?")
        return data

    def head(self, code, kind, length=None, **more):
        self.begun = True
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if length is not None:
            self.send_header("Content-Length", str(length))
        for name, value in {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", **more}.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()

    def answer(self, code, data, kind="application/json", **more):
        while self.left > 0:                                     # what nobody wanted has to be out of the way before the next question
            gone = len(self.rfile.read(min(self.left, 1 << 20)))
            if not gone:
                break
            self.left -= gone
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.head(code, kind, len(data), **more)
        if self.command != "HEAD":
            self.wfile.write(data)

    def show(self, name, code=200, ticket="", **words):
        """One of the two pages, in the colours of the PC."""
        ticket = {"Set_Cookie": f"mochi={ticket}; Path=/; HttpOnly; SameSite=Lax"} if ticket else {}
        with open(os.path.join(PAGES, name), encoding="utf-8") as f:
            text = f.read()
        for word, value in {**self.share.colours, "logo": hand(), "pc": html.escape(self.share.name), **words}.items():
            text = text.replace(f"@{word}@", value)
        self.answer(code, text.encode(), "text/html; charset=utf-8", Content_Security_Policy="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; "
                    "script-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'", **ticket)

    # ---- without the key
    def outside(self, way, parts):
        """Only the question for the digits. (Somebody with an old address gets it, too.)"""
        if way == "POST" and parts == [""]:
            code = re.sub(r"\D", "", dict(urllib.parse.parse_qsl(self.body(4096).decode("utf-8", "replace"))).get("code", ""))
            try:
                if self.share.tries(self.client_address[0], code):
                    return self.answer(303, b"", Location=f"/{self.share.key}/")
                return self.show("code.html", 403, trouble="wrong")
            except Refuse:
                return self.show("code.html", 429, trouble="wait")
        if way == "GET" and len(parts) < 3 and parts[-1] in ("", parts[0]) and "." not in parts[0]:
            return self.show("code.html", trouble="old" if parts[0] else "")
        raise Refuse(404 if parts[0] == "favicon.ico" else 403, "who?")

    # ---- with it
    def page(self):
        self.show("page.html", ticket=self.ticket)

    def now(self):
        told = self.share.told(self.guest)
        self.answer(200, {"v": told["v"]} if self.query.get("v") == str(told["v"]) else told)

    def item(self, key):
        item = self.share.items.get(key)
        if item is None or not os.path.exists(item.path):
            raise Refuse(410, "gone")
        return item

    def small(self, key):
        item = self.item(key)
        if not item.told()["picture"]:
            raise Refuse(404, "nothing")
        try:
            data = self.share.picture(item)
        except Exception as err:  # noqa: BLE001 - a picture that can't be read has none
            raise Refuse(404, "nothing") from err
        self.answer(200, data, "image/jpeg", Cache_Control="private, max-age=600")

    def get(self, key, _name=""):
        item = self.item(key)
        if item.folder:
            return self.zipped([item], item)
        with open(item.path, "rb") as f:
            size, when = os.fstat(f.fileno()).st_size, os.fstat(f.fileno()).st_mtime_ns
            tag, first, last, code = f'"{size:x}-{when:x}"', 0, size - 1, 200
            wish = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
            if wish and (wish[1] or wish[2]) and self.headers.get("If-Range", tag) == tag:
                first, last = (int(wish[1]), min(int(wish[2] or last), last)) if wish[1] else (max(size - int(wish[2]), 0), last)
                if first > last:
                    return self.answer(416, b"", Content_Range=f"bytes */{size}")
                code = 206
            see = "see" in self.query and SAFE_TO_SEE.fullmatch(item.kind)
            more = {"Content_Range": f"bytes {first}-{last}/{size}"} if code == 206 else {}
            self.head(code, item.kind if see or not RUNS.search(item.kind) else "application/octet-stream", last - first + 1, Accept_Ranges="bytes", ETag=tag,
                      Content_Disposition=self.called(item.name, "inline" if see else "attachment"), Content_Security_Policy="sandbox", Cache_Control="private, no-cache", **more)
            if self.command == "HEAD":
                return None
            move = None if see else self.share.leaves(self.guest, item)
            try:
                self.wfile.flush()
                while first <= last:
                    sent = self.connection.sendfile(f, first, min(PIECE, last - first + 1))
                    if not sent:
                        raise ConnectionError("it got shorter")
                    first += sent
                    if move:
                        move.moved(sent)
                        self.share.changed()
            finally:
                self.gone(move, item, size)
        return None

    def gone(self, move, item, size):
        """Is it over there completely?"""
        if move is None:
            return
        if move.at >= size:
            move.state = "done"
            for i in [item] if item else []:
                i.got += 1
        elif self.headers.get("Range") is None:
            move.state = "stopped"
        self.share.changed()

    @staticmethod
    def called(name, how):
        plain = re.sub(r'[^\w .()+-]|"', "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()) or "file"
        return f"{how}; filename=\"{plain}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"

    def everything(self):
        with self.share.lock:
            items = [i for i in self.share.items.values() if i.giver != self.guest and os.path.exists(i.path)]
        if not items:
            raise Refuse(410, "gone")
        self.zipped(items)

    def zipped(self, items, one=None):
        """Folders come as a ZIP that is made while it is sent."""
        name = (one.name if one else self.share.name) + ".zip"
        self.head(200, "application/zip", Transfer_Encoding="chunked", Content_Disposition=self.called(name, "attachment"))
        if self.command == "HEAD":
            return
        move, whole, out, used = self.share.leaves(self.guest, one), 0, Pieces(self.wfile), set()
        if one is None:
            move.size = sum(i.weigh() for i in items)
        elif move.size is None:
            move.size = one.weigh()
        try:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                for item in items:
                    for path, inside in contents(item.path) if item.folder else [(item.path, item.name)]:
                        stem, ext = os.path.splitext(inside)
                        while inside in used:                    # two files with one name, from two folders
                            stem += "_"
                            inside = stem + ext
                        used.add(inside)
                        try:
                            source = open(path, "rb")
                        except OSError:
                            continue                             # gone meanwhile, or not for us
                        with source:
                            info = zipfile.ZipInfo.from_file(path, inside, strict_timestamps=False)
                            info.compress_type = zipfile.ZIP_DEFLATED
                            # Photos and films don't get any smaller: only wrapped, which costs nothing.
                            setattr(info, "compress_level" if hasattr(info, "compress_level") else "_compresslevel", 0 if PACKED.match(kind_of(inside)) else 1)
                            with z.open(info, "w", force_zip64=info.file_size > 1 << 31) as into:
                                while data := source.read(1 << 20):
                                    into.write(data)
                                    whole += len(data)
                                    move.moved(len(data))
                                    self.share.changed()
            out.end()
            move.state = "done"
            for item in items:
                item.got += 1
        finally:
            if move.state == "moving":
                move.state, self.close_connection = "stopped", True
            self.share.changed()

    def move(self, key):
        move = self.share.coming.get(key)
        if move is None or move.guest != self.guest:
            raise Refuse(410, "gone")
        return move

    def announce(self):
        data = self.asked()
        size, when = data.get("size"), data.get("when")
        if not isinstance(size, int) or not 0 <= size < 1 << 50 or not isinstance(data.get("name"), str):
            raise Refuse(400, "what?")
        key = self.share.announce(self.guest, data["name"], size, when / 1000 if isinstance(when, (int, float)) and when > 0 else None)
        self.answer(200, {"id": key, "at": 0, "done": not size})

    def take(self, key):
        move, at = self.move(key), self.query.get("at", "")
        if not at.isdigit():
            raise Refuse(400, "what?")

        class Counted:                                           # what is still unread is known when something goes wrong
            @staticmethod
            def read(count):
                data = self.rfile.read(count)
                self.left -= len(data)
                return data
        self.answer(200, {"at": self.share.take(move, int(at), self.left, Counted), "done": move.state == "done"})

    def how_far(self, key):
        move = self.move(key)
        self.answer(200, {"at": move.at, "done": move.state == "done", "gone": move.state == "stopped"})

    def never_mind(self, key):
        self.share.drop(self.move(key))
        self.share.changed()
        self.answer(200, {})

    def say(self):
        text = self.asked().get("text")
        if not isinstance(text, str) or not text.strip():
            raise Refuse(400, "what?")
        self.share.say(text.strip(), self.guest)
        self.answer(200, {})
