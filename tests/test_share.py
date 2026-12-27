#!/usr/bin/python3
"""Mochi Share: the server, spoken to the way a browser does it, and what must not work.

Real files, real connections, no window."""

import contextlib
import hashlib
import http.client
import io
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOTFS = os.path.join(HERE, "../rootfs")
sys.path.insert(0, os.path.join(ROOTFS, "usr/share/mochi/python"))
os.environ["MOCHI_SHARE_PAGES"] = os.path.join(ROOTFS, "usr/share/mochi/share")
import mochi_share as ms  # noqa: E402

PHONE = "Mozilla/5.0 (Linux; Android 16; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"


class ShareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.told = 0
        self.share = ms.Share("Mochi <PC>", os.path.join(self.tmp.name, "in"), {"paper": "#010203"}, self.hear)
        with mock.patch.object(ms, "PORTS", (0,)):
            self.share.start()
        self.addCleanup(self.share.stop)

    def hear(self):
        self.told += 1

    def file(self, name, data=b"hello"):
        path = os.path.join(self.tmp.name, "out", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def ask(self, way, path, body=None, key=True, agent=PHONE, **headers):
        """(number, headers, body)"""
        link = http.client.HTTPConnection("127.0.0.1", self.share.port, timeout=10)
        with contextlib.closing(link):
            link.request(way, (f"/{self.share.key}/" if key else "/") + path, body, {"User-Agent": agent, **{k.replace("_", "-"): v for k, v in headers.items()}})
            said = link.getresponse()
            return said.status, said.headers, said.read()

    def json(self, way, path, data=None, **more):
        code, _head, body = self.ask(way, path, json.dumps(data) if isinstance(data, dict) else data, **more)
        return code, json.loads(body)

    def send(self, name, data, **more):
        code, said = self.json("POST", "in", {"name": name, "size": len(data), "when": 1700000000000})
        self.assertEqual(code, 200)
        return self.json("PUT", f"in/{said['id']}?at=0", data, **more) if data else (200, said)

    # ---- out
    def test_a_file_arrives_as_it_is(self):
        data = os.urandom(9_000_001)
        item = self.share.add(self.file("Größe 🍡.bin", data))
        code, head, body = self.ask("GET", f"get/{item.key}/x")
        self.assertEqual((code, hashlib.sha256(body).digest()), (200, hashlib.sha256(data).digest()))
        self.assertIn("filename*=UTF-8''Gr%C3%B6%C3%9Fe%20%F0%9F%8D%A1.bin", head["Content-Disposition"])
        time.sleep(.1)
        self.assertEqual((item.got, [m.state for m in self.share.moves()[1]]), (1, ["done"]))
        self.assertEqual(self.ask("HEAD", f"get/{item.key}")[1]["Content-Length"], str(len(data)))

    def test_any_part_of_it(self):
        """Phones go on where they were, and films start in the middle."""
        item = self.share.add(self.file("a.mp4", bytes(range(200))))
        for wish, code, body, where in (("bytes=10-19", 206, bytes(range(10, 20)), "bytes 10-19/200"), ("bytes=190-", 206, bytes(range(190, 200)), "bytes 190-199/200"),
                                        ("bytes=-5", 206, bytes(range(195, 200)), "bytes 195-199/200"), ("bytes=0-999", 206, bytes(range(200)), "bytes 0-199/200"),
                                        ("bytes=200-", 416, b"", "bytes */200"), ("bytes=5-1", 416, b"", "bytes */200"), ("lines=1-2", 200, bytes(range(200)), None), ("bytes=-", 200, bytes(range(200)), None)):
            got, head, data = self.ask("GET", f"get/{item.key}/a.mp4", Range=wish)
            self.assertEqual((got, data, head["Content-Range"]), (code, body, where), wish)
        tag = self.ask("HEAD", f"get/{item.key}")[1]["ETag"]
        self.file("a.mp4", b"another film")
        self.assertEqual(self.ask("GET", f"get/{item.key}", Range="bytes=3-5", If_Range=tag)[::2], (200, b"another film"), "it has changed: from the start")

    def test_only_harmless_kinds_are_shown_in_the_browser(self):
        for name, shown in (("a.jpg", True), ("a.mp4", True), ("a.txt", True), ("a.pdf", True), ("a.html", False), ("a.svg", False), ("a.js", False), ("a.xhtml", False)):
            item = self.share.add(self.file(name))
            _code, head, _body = self.ask("GET", f"get/{item.key}/{name}?see")
            self.assertEqual(head["Content-Disposition"].startswith("inline"), shown, name)
            self.assertEqual((head["X-Content-Type-Options"], head["Content-Security-Policy"]), ("nosniff", "sandbox"))
            self.assertNotIn("html", self.ask("GET", f"get/{item.key}")[1]["Content-Type"])

    def test_a_folder_comes_as_zip(self):
        self.file("Trip/a.txt", b"one" * 1000)
        self.file("Trip/deep/ü.jpg", os.urandom(300_000))
        self.file("secret", b"not in there")
        os.symlink(os.path.join(self.tmp.name, "out/secret"), os.path.join(self.tmp.name, "out/Trip/link"))
        os.symlink("/etc", os.path.join(self.tmp.name, "out/Trip/etc"))
        trip = self.share.add(os.path.join(self.tmp.name, "out/Trip"))
        self.assertEqual((trip.weigh(), trip.folder), (303_000, True))
        code, head, body = self.ask("GET", f"get/{trip.key}/Trip")
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            self.assertEqual((code, z.testzip(), z.namelist()), (200, None, ["Trip/a.txt", "Trip/deep/ü.jpg"]), "no links: they lead out of it")
        self.assertIn('filename="Trip.zip"', head["Content-Disposition"])
        self.share.add(self.file("other/a.txt", b"1")), self.share.add(self.file("a.txt", b"2"))
        with zipfile.ZipFile(io.BytesIO(self.ask("GET", "all.zip")[2])) as z:
            self.assertEqual(z.namelist(), ["Trip/a.txt", "Trip/deep/ü.jpg", "a.txt", "a_.txt"], "two files with one name")

    def test_what_is_taken_back_is_gone(self):
        item = self.share.add(self.file("a.txt"))
        self.assertIs(self.share.add(item.path), item, "the same one twice is one")
        self.share.remove(item.key)
        self.assertEqual(self.json("GET", f"get/{item.key}")[0], 410)
        item = self.share.add(self.file("b.txt"))
        os.unlink(item.path)
        self.assertEqual(self.json("GET", f"get/{item.key}")[0], 410)
        for nothing in ("/nowhere", os.path.join(self.tmp.name, "pipe")):
            if nothing.endswith("pipe"):
                os.mkfifo(nothing)
            with self.assertRaises(OSError):
                self.share.add(nothing)

    # ---- in
    def test_a_file_from_a_phone(self):
        data = os.urandom(3_000_000)
        self.assertEqual(self.send("IMG 1.jpg", data), (200, {"at": len(data), "done": True}))
        path = os.path.join(self.share.folder, "IMG 1.jpg")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertEqual((int(os.path.getmtime(path)), stat.S_IMODE(os.stat(path).st_mode) & 0o111), (1700000000, 0), "its own date; never a program")
        self.send("IMG 1.jpg", b"another one"), self.send("empty.txt", b"")
        self.assertEqual(sorted(os.listdir(self.share.folder)), ["IMG 1 (2).jpg", "IMG 1.jpg", "empty.txt"], "nothing is written over, nothing is left over")
        self.assertGreater(self.told, 3)

    def test_names_lead_nowhere(self):
        for name, there in (("../../../.bashrc", "bashrc"), ("/etc/passwd", "etc/passwd"), ("..", "File"), ("", "File"), ("a\0b\nc", "a_b_c"), ("Trip/a.jpg", "Trip/a.jpg"), ("C:\\x\\y.txt", "C_/x/y.txt"),
                            ("‮gpj.exe", "_gpj.exe"), (".hidden", "hidden"), ("x" * 300 + ".jpeg", "x" * 195 + ".jpeg"), ("ü" * 200, "ü" * 100), ("a/./b", "a/b"), ("گزارش.pdf", "گزارش.pdf")):
            self.assertEqual(ms.clean(name), there, name)
        self.send("../../x.txt", b"1")
        self.assertEqual(os.listdir(self.share.folder), ["x.txt"])

    def test_on_after_a_broken_connection(self):
        data = os.urandom(2_000_000)
        key = self.json("POST", "in", {"name": "film.mp4", "size": len(data)})[1]["id"]
        raw = socket.create_connection(("127.0.0.1", self.share.port))
        raw.sendall(f"PUT /{self.share.key}/in/{key}?at=0 HTTP/1.1\r\nHost: x\r\nContent-Length: {len(data)}\r\n\r\n".encode() + data[:900_000])
        time.sleep(.3)                                            # the PC doesn't know yet that nobody is there any more
        at = self.json("GET", f"in/{key}")[1]["at"]
        self.assertTrue(500_000 < at <= 900_000, at)
        self.assertEqual(self.json("PUT", f"in/{key}?at=0", data)[1], {"at": at, "error": "elsewhere"}, "not from the start")
        self.assertEqual(self.json("PUT", f"in/{key}?at={at}", data[at:]), (200, {"at": len(data), "done": True}))
        with contextlib.suppress(OSError):                        # the old one wakes up: too late
            raw.sendall(data[900_000:])
        raw.close()
        time.sleep(.2)
        with open(os.path.join(self.share.folder, "film.mp4"), "rb") as f:
            self.assertEqual(f.read(), data)

    def test_never_mind(self):
        key = self.json("POST", "in", {"name": "a", "size": 10})[1]["id"]
        self.json("PUT", f"in/{key}?at=0", b"12345")
        self.assertEqual(self.json("DELETE", f"in/{key}")[0], 200)
        self.assertEqual((os.listdir(self.share.folder), self.json("PUT", f"in/{key}?at=5", b"67890")[0]), ([], 410))
        key = self.json("POST", "in", {"name": "b", "size": 10})[1]["id"]
        self.share.stop()
        self.assertEqual(os.listdir(self.share.folder), [], "half a file isn't kept when the window closes")

    def test_no_room(self):
        with mock.patch.object(ms.shutil, "disk_usage", return_value=mock.Mock(free=ms.SPARE + 1000)):
            self.assertEqual(self.json("POST", "in", {"name": "a", "size": 1001}), (507, {"error": "full"}))
            self.assertEqual(self.json("POST", "in", {"name": "a", "size": 700})[0], 200)
            self.assertEqual(self.json("POST", "in", {"name": "b", "size": 700})[0], 507, "what is on its way counts")

    def test_nonsense(self):
        for body in (b"{", b"[]", b'{"name": 1, "size": 1}', b'{"name": "a", "size": -1}', b'{"name": "a", "size": "1"}', b'{"name": "a", "size": true, "x": 1e999}', b"\xff\xfe"):
            self.assertIn(self.ask("POST", "in", body)[0], (200, 400), body)
        key = self.json("POST", "in", {"name": "a", "size": 3})[1]["id"]
        for path, code in ((f"in/{key}?at=0", 413), (f"in/{key}", 400), (f"in/{key}?at=-1", 400), ("in/nobody?at=0", 410)):
            self.assertEqual(self.ask("PUT", path, b"too much")[0], code, path)
        for way, path in (("GET", "nothing"), ("GET", "get"), ("GET", "get/1/2/3"), ("POST", "now"), ("PUT", ""), ("GET", "small/1/2")):
            self.assertEqual(self.ask(way, path)[0], 404, path)
        self.assertEqual(self.ask("PUT", f"in/{key}?at=0", b"", Transfer_Encoding="chunked")[0], 413)

    # ---- who gets in
    def test_without_the_key_there_is_only_the_question(self):
        item = self.share.add(self.file("private.txt", b"private"))
        for path in ("", "wrong", "wrong/", f"wrong/get/{item.key}", "wrong/now", "get/" + item.key, "../etc/passwd", "favicon.ico"):
            code, _head, body = self.ask("GET", path, key=False)
            self.assertFalse(b"private" in body or self.share.key.encode() in body or self.share.code.encode() in body, path)
            self.assertIn(code, (200, 403, 404))
        self.assertEqual(self.ask("POST", "wrong/in", b"{}", key=False)[0], 403)
        self.assertEqual(self.share.here(), [], "somebody at the door isn't in")

    def test_six_digits(self):
        self.assertRegex(self.share.code, r"^\d{6}$")
        code, head, _body = self.ask("POST", "", f"code={self.share.code[:3]}+{self.share.code[3:]}", key=False)
        self.assertEqual((code, head["Location"]), (303, f"/{self.share.key}/"))
        wrong = "code=" + ("000001" if self.share.code != "000001" else "000002")
        self.assertEqual([self.ask("POST", "", wrong, key=False)[0] for _n in range(ms.TRIES + 2)], [403] * ms.TRIES + [429] * 2)
        self.assertEqual(self.ask("POST", "", f"code={self.share.code}", key=False)[0], 429, "who guesses waits, even with the right one")
        self.assertEqual(self.ask("GET", "")[0], 200, "who is in stays in")
        old = self.share.code
        for n in range(60):
            with contextlib.suppress(ms.Refuse):
                self.share.tries(f"10.0.0.{n}", "x")
        self.assertNotEqual(self.share.code, old, "many guess: other digits")

    def test_a_new_key(self):
        old = self.share.key
        self.assertEqual(self.ask("GET", "now")[0], 200)
        self.share.new_key()
        self.assertEqual((self.ask("GET", old + "/now", key=False)[0], self.share.here()), (403, []))
        self.assertGreaterEqual(len(old), 12)

    # ---- the page
    def test_the_page_knows_the_look_and_the_name(self):
        code, head, body = self.ask("GET", "")
        text = body.decode()
        self.assertEqual((code, "#010203" in text, "Mochi &lt;PC&gt;" in text, "<PC>" in text, "currentColor" in text), (200, True, True, False, True))
        self.assertIn("default-src 'none'", head["Content-Security-Policy"])
        self.assertEqual((head["Cache-Control"], head["Referrer-Policy"], head["X-Frame-Options"]), ("no-store", "no-referrer", "DENY"))
        self.assertEqual(self.ask("GET", self.share.key, key=False)[1]["Location"], f"/{self.share.key}/")
        self.assertNotRegex(self.ask("GET", "", key=False)[2].decode(), r"https?://(?!www\.w3\.org/2000/svg)", "nothing comes from elsewhere")

    def test_what_the_page_hears(self):
        item = self.share.add(self.file("a.png"))
        self.share.say("a text")
        now = self.json("GET", "now")[1]
        self.assertEqual((now["pc"], [i["name"] for i in now["items"]], [t["text"] for t in now["texts"]], now["all"]), ("Mochi <PC>", ["a.png"], ["a text"], False))
        self.assertEqual(self.json("GET", f"now?v={now['v']}")[1], {"v": now["v"]}, "nothing new: nothing to say")
        self.assertEqual([g["name"] for g in self.share.here()], ["Android phone"])
        self.share.remove(item.key)
        self.assertGreater(self.json("GET", f"now?v={now['v']}")[1]["v"], now["v"])

    def test_texts_and_the_common_table(self):
        self.assertEqual(self.json("POST", "say", {"text": " https://a.example \n"})[0], 200)
        self.assertEqual([(t["text"], t["from"]) for t in self.share.texts], [("https://a.example", "Android phone")])
        self.assertEqual(self.json("POST", "say", {"text": "  "})[0], 400)
        self.send("a.jpg", b"1")
        self.assertEqual((self.json("GET", "now")[1]["texts"], self.share.items), ([], {}), "what one sends is only for the PC")
        self.share.everybody = True
        self.send("b.jpg", b"2")
        self.assertEqual(self.json("GET", "now")[1]["items"], [], "not offered to the one it came from")
        self.assertEqual([i["name"] for i in self.share.told("iPhone")["items"]], ["b.jpg"])
        self.assertEqual([t["text"] for t in self.share.told("iPhone")["texts"]], ["https://a.example"])

    def test_who_is_it(self):
        for agent, name in ((PHONE, "Android phone"), ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X)", "iPhone"), ("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Windows PC"),
                            ("Mozilla/5.0 (Linux; Android 11; SM-T505 Build/RP1A) Safari", "Samsung tablet"),
                            ("Mozilla/5.0 (Linux; Android 8.0.0; SM-G965U Build/R16NW) Mobile", "Samsung phone"), ("Mozilla/5.0 (Linux; Android 12; Redmi Note 9 Pro) Mobile", "Redmi Note 9 Pro"),
                            ("Mozilla/5.0 (Web0S; Linux/SmartTV)", "TV"), ("Mozilla/5.0 (PlayStation 4 11.00)", "PlayStation"),
                            ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "Mac"), ("Mozilla/5.0 (X11; Linux x86_64)", "Linux PC"), ("Mozilla/5.0 (Linux; Android 13; K) Safari", "Android tablet"), ("", "Device")):
            self.assertEqual(ms.who(agent), name)
        self.share.seen("192.168.1.5", PHONE), self.share.seen("192.168.1.6", PHONE)
        self.assertEqual([g["name"] for g in self.share.here()], ["Android phone", "Android phone 2"])

    def test_two_phones_behind_one_address(self):
        """A repeater or a second router hides them behind one address. Each browser has its ticket."""
        iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) Version/18.6 Mobile Safari"
        one, two = self.ask("GET", "")[1]["Set-Cookie"], self.ask("GET", "", agent=iphone)[1]["Set-Cookie"]
        self.assertRegex(one, r"^mochi=[\w-]+; Path=/; HttpOnly; SameSite=Lax$")
        self.assertNotEqual(one, two)
        one, two = one.split(";")[0], two.split(";")[0]
        self.share.everybody = True
        code, said = self.json("POST", "in", {"name": "a.jpg", "size": 1, "when": 1700000000000}, Cookie=one)
        self.json("PUT", f"in/{said['id']}?at=0", b"1", Cookie=one)
        self.assertEqual([i["name"] for i in self.json("GET", "now", agent=iphone, Cookie=two)[1]["items"]], ["a.jpg"])
        self.assertEqual(self.json("GET", "now", Cookie=one)[1]["items"], [])
        self.assertEqual([g["name"] for g in self.share.here()], ["Android phone", "iPhone"])
        # the phone's own player asks without a ticket: that is nobody new
        self.json("GET", "now", agent="AppleCoreMedia/1.0.0.22G86 (iPhone; U; CPU OS 18_6 like Mac OS X; en_us)")
        self.assertEqual(len(self.share.here()), 2)
        # the same browser again, and one that keeps no cookies
        self.ask("GET", "", agent=iphone, Cookie=two), self.ask("GET", "", agent=iphone)
        self.assertEqual(len(self.share.here()), 2)
        self.share.new_key()                                 # an old ticket is worth nothing with a new key
        self.assertEqual(self.ask("GET", "", Cookie=one)[0], 200)
        self.assertNotIn(one.split("=")[1], self.share.guests)

    def test_twenty_at_once(self):
        item = self.share.add(self.file("big.bin", os.urandom(2_000_000)))
        good = []

        def one(n):
            good.append(len(self.ask("GET", f"get/{item.key}")[2]) == 2_000_000 and self.send(f"{n}.bin", bytes([n]) * 500_000)[1]["done"])
        threads = [threading.Thread(target=one, args=(n,)) for n in range(20)]
        [t.start() for t in threads], [t.join(30) for t in threads]
        self.assertEqual(good, [True] * 20)
        for n in range(20):
            with open(os.path.join(self.share.folder, f"{n}.bin"), "rb") as f:
                self.assertEqual(set(f.read()), {n})


class DoorTests(unittest.TestCase):
    """mochi-share-door with a pretend firewall-cmd."""

    def door(self, *args, zones="public\n  interfaces: eth0\nnm-shared\n  interfaces: wlan0\n", state=0):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            with open(os.path.join(d, "firewall-cmd"), "w") as f:
                f.write(f"#!/bin/sh\necho \"$@\" >> {log}\ncase \"$*\" in *--state*) exit {state};; *active-zones*) printf '{zones}';; *default-zone*) echo public;; esac\n".replace("\n  ", "\\n  ").replace("eth0\nnm", "eth0\\nnm").replace("wlan0\n'", "wlan0\\n'"))
            os.chmod(os.path.join(d, "firewall-cmd"), 0o755)
            with open(os.path.join(ROOTFS, "usr/libexec/mochi/mochi-share-door"), encoding="utf-8") as f:
                code = f.read().replace('"/usr/sbin:/usr/bin"', repr(d + ":/usr/bin:/bin"))
            res = subprocess.run([sys.executable, "-", *args], input=code, capture_output=True, text=True, env=dict(os.environ, PATH=d + ":/usr/bin:/bin"))
            said = open(log, encoding="utf-8").read().splitlines() if os.path.exists(log) else []
            return res.returncode, [line for line in said if "port" in line]

    def test_opens_its_own_port_for_a_while(self):
        code, did = self.door("open", "5050")
        self.assertEqual((code, [d.replace("--quiet ", "") for d in did]), (0, [f"--zone={z} --{what}" for z in ("nm-shared", "public") for what in ("remove-port=5050/tcp", "add-port=5050/tcp --timeout=900")]))
        self.assertEqual(len(self.door("close", "5051")[1]), 2)

    def test_nothing_else(self):
        for args in (("open", "22"), ("open", "5050/udp"), ("open",), ("open", "5050", "x"), ("reload", "5050"), ()):
            self.assertEqual(self.door(*args), (2, []), args)
        self.assertEqual(self.door("open", "5050", state=252), (0, []), "no firewall: nothing to open")


if __name__ == "__main__":
    unittest.main()
