#!/usr/bin/python3
"""A pretend scanner in the network: it speaks eSCL ("AirScan", what printers with a scanner have spoken since about 2012) and says by
mDNS that it is there. Document Scanner skips SANE's own test scanner ("virtual device"), so this is the way to see a page arrive.

    escl_scanner.py [PORT]      runs until it is stopped; writes what it is asked to /tmp/scanner.log
"""
import http.server
import re
import sys

import cairo
import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
NAME, UUID = "Mochi Scanner", "4d6f6368-6900-4000-8000-000000000001"
SPACES = 'xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm"'
DOTS = "".join(f"<scan:DiscreteResolution><scan:XResolution>{r}</scan:XResolution><scan:YResolution>{r}</scan:YResolution></scan:DiscreteResolution>" for r in (75, 150, 300))
CAN = f"""<?xml version="1.0" encoding="UTF-8"?>
<scan:ScannerCapabilities {SPACES}><pwg:Version>2.0</pwg:Version><pwg:MakeAndModel>{NAME}</pwg:MakeAndModel><pwg:SerialNumber>1</pwg:SerialNumber><scan:UUID>{UUID}</scan:UUID>
<scan:Platen><scan:PlatenInputCaps><scan:MinWidth>16</scan:MinWidth><scan:MaxWidth>2480</scan:MaxWidth><scan:MinHeight>16</scan:MinHeight><scan:MaxHeight>3508</scan:MaxHeight>
<scan:MaxScanRegions>1</scan:MaxScanRegions><scan:SettingProfiles><scan:SettingProfile>
<scan:ColorModes><scan:ColorMode>RGB24</scan:ColorMode><scan:ColorMode>Grayscale8</scan:ColorMode></scan:ColorModes>
<scan:DocumentFormats><pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat><scan:DocumentFormatExt>image/jpeg</scan:DocumentFormatExt></scan:DocumentFormats>
<scan:SupportedResolutions><scan:DiscreteResolutions>{DOTS}</scan:DiscreteResolutions></scan:SupportedResolutions>
</scan:SettingProfile></scan:SettingProfiles><scan:MaxOpticalXResolution>300</scan:MaxOpticalXResolution><scan:MaxOpticalYResolution>300</scan:MaxOpticalYResolution>
</scan:PlatenInputCaps></scan:Platen></scan:ScannerCapabilities>"""
IDLE = f'<?xml version="1.0" encoding="UTF-8"?>\n<scan:ScannerStatus {SPACES}><pwg:Version>2.0</pwg:Version><pwg:State>Idle</pwg:State></scan:ScannerStatus>'


def page(wide, high):
    """What lies on the glass, as a JPEG of that many dots."""
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, wide, high)
    c = cairo.Context(surface)
    c.scale(wide / 210, high / 297)                                  # millimetres of an A4 page
    c.set_source_rgb(.98, .97, .94), c.paint()
    c.set_source_rgb(.1, .1, .12)
    c.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(12.5), c.move_to(24, 48), c.show_text("A page from the scanner")
    for i in range(16):
        c.rectangle(24, 66 + i * 11, 160 - (i * 37 % 60), 2.2)
    c.fill()
    surface.write_to_png("/tmp/scanner-page.png")
    GdkPixbuf.Pixbuf.new_from_file("/tmp/scanner-page.png").savev("/tmp/scanner-page.jpg", "jpeg", ["quality"], ["85"])
    with open("/tmp/scanner-page.jpg", "rb") as f:
        return f.read()


class Scanner(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    waiting = {}                                                     # job: its page, until it was fetched
    jobs = 0

    def answer(self, code, body=b"", kind="text/xml", **headers):
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        job = re.fullmatch(r"/eSCL/ScanJobs/(\d+)/NextDocument", self.path)
        if self.path == "/eSCL/ScannerCapabilities":
            self.answer(200, CAN.encode())
        elif self.path == "/eSCL/ScannerStatus":
            self.answer(200, IDLE.encode())
        elif job and Scanner.waiting.get(job[1]):
            self.answer(200, Scanner.waiting.pop(job[1]), "image/jpeg")
        else:
            self.answer(404)

    def do_POST(self):
        wish = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        def number(name, otherwise):
            found = re.search(rf"<[a-z]+:{name}>(\d+)<", wish)
            return int(found[1]) if found else otherwise
        dots = number("XResolution", 300)                             # the size comes in 300ths of an inch
        Scanner.jobs += 1
        Scanner.waiting[str(Scanner.jobs)] = page(number("Width", 2480) * dots // 300, number("Height", 3508) * dots // 300)
        self.answer(201, Location=f"/eSCL/ScanJobs/{Scanner.jobs}")

    def do_DELETE(self):
        self.answer(200)

    def log_message(self, words, *args):
        with open("/tmp/scanner.log", "a", encoding="utf-8") as f:
            f.write(words % args + "\n")


def announce():
    """avahi tells the network: a scanner, here."""
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    def ask(path, face, what, args, back):
        return bus.call_sync("org.freedesktop.Avahi", path, "org.freedesktop.Avahi." + face, what, args, GLib.VariantType(back), 0, 5000, None).unpack()
    group, = ask("/", "Server", "EntryGroupNew", None, "(o)")
    text = [f"{k}={v}".encode() for k, v in {"txtvers": 1, "ty": NAME, "rs": "eSCL", "vers": "2.0", "pdl": "image/jpeg", "cs": "color,grayscale", "is": "platen", "UUID": UUID}.items()]
    ask(group, "EntryGroup", "AddService", GLib.Variant("(iiussssqaay)", (-1, -1, 0, NAME, "_uscan._tcp", "", "", PORT, text)), "()")
    ask(group, "EntryGroup", "Commit", None, "()")
    return bus                                                       # it is gone when this connection closes


if __name__ == "__main__":
    keep = announce()
    http.server.ThreadingHTTPServer(("", PORT), Scanner).serve_forever()
