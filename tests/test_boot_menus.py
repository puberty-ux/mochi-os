#!/usr/bin/env python3
"""The boot menus keep their word: a line that promises "safe graphics, 1024x768" has to lead to a picture of 1024 x 768, on that kind of PC.

What leads there was measured with Fedora 45's own boot loader and kernel (docs/repair/AUDIT-REPORT.md):
  BIOS   only the kernel's word "vga=" counts. The boot loader goes back to text mode, whatever "gfxpayload" says; with "nomodeset" nobody could draw then.
  UEFI   the kernel keeps the mode that the menu has at that moment (gfxmode). "gfxpayload" does nothing here either."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIOS, UEFI = "boot/lorax/grub2-bios.cfg", "boot/lorax/grub2-efi.cfg"
VESA = {"791": "1024x768, fewer colours", "792": "1024x768"}       # numbers of the VESA standard (0x317: 16 bits, 0x318: true colour)


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
        return handle.read()


def lines(name):
    """[(title, what it does), ...] in the order of the menu; the submenu's come after its own title."""
    return re.findall(r"menuentry '([^']*)'[^\n]*\{\n(.*?)\n\s*\}", read(name), re.DOTALL)


def words(entry):
    return re.search(r"^\s*linux (.*)$", entry, re.MULTILINE)[1].split()


class Menus(unittest.TestCase):
    def safe(self, name):
        found = [(re.search(r"\(safe graphics, (\d+x\d+[^)]*)\)", title), entry) for title, entry in lines(name)]
        found = [(title[1], entry) for title, entry in found if title]
        self.assertEqual(len(found), 2, "one in the first menu, another one under Troubleshooting")
        self.assertIn("safe graphics", lines(name)[1][0], "it is the second line: mochi-session tells people so")
        self.assertIn("submenu 'Troubleshooting", read(name))
        for _size, entry in found:
            self.assertIn("nomodeset", words(entry))
            self.assertIn("mochi.safegfx=1", words(entry))
        return found

    def test_bios(self):
        for size, entry in self.safe(BIOS):
            mode = [w[4:] for w in words(entry) if w.startswith("vga=")]
            self.assertEqual([VESA.get(m) for m in mode], [size], "without vga= there is no picture at all")
        for title, entry in lines(BIOS):
            if "linux " in entry and "safe graphics" not in title:
                self.assertNotIn("nomodeset", words(entry), title)

    def test_uefi(self):
        first = re.search(r"^set gfxmode=(\d+x\d+)", read(UEFI), re.MULTILINE)[1]
        for size, entry in self.safe(UEFI):
            own = re.search(r"terminal_output console\n\s*set gfxmode=(\d+x\d+),auto\n\s*terminal_output gfxterm\n", entry)
            self.assertEqual(own[1] if own else first, size)
            self.assertFalse([w for w in words(entry) if w.startswith("vga=")], "UEFI's boot loader doesn't know it")
            self.assertIn("bochs.modeset=1", words(entry), "QEMU's plain screen shows confetti without it")

    def test_no_word_that_does_nothing(self):
        for name in (BIOS, UEFI, "rootfs/etc/grub.d/01_mochi_gfx"):
            self.assertNotRegex(read(name), r"(?m)^\s*set gfxpayload", name)

    def test_the_stick_is_the_first_drive(self):
        """Started from a USB stick in an old PC: "Boot first drive" is the stick again, the PC's own disk is the second."""
        self.assertEqual([re.search(r"\((hd\d)\)", entry)[1] for title, entry in lines(BIOS) if title.startswith("Boot ")], ["hd0", "hd1"])

    def test_what_mochi_session_tells_people(self):
        """A person who has no picture reads which line helps: it has to exist, there."""
        told = re.findall(r"Start Mochi OS \(safe graphics, (\d+x\d+[^)]*)\)", read("rootfs/usr/bin/mochi-session"))
        under = read(BIOS).split("submenu 'Troubleshooting")[1]
        self.assertEqual(told, ["1024x768, fewer colours"])
        self.assertIn(f"'Start Mochi OS (safe graphics, {told[0]})'", under)


if __name__ == "__main__":
    unittest.main()
