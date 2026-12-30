# The audit after Phase 7

28 December 2026. Test version `0.5-test9`, built from commit `cebeafe`; branch `repair`, from commit `6e311fb` (the end of Phase 7) on. `main` is untouched. This is not a phase of
the [plan](README.md): the owner asked for it before the release, with five areas to go through in order.

**In one sentence:** the ground is solid (rights, Secure Boot, the installer, the AI engine), but the audit found 23 mistakes that no test had looked for, all of them are repaired, and
the worst one was in the boot menu since the first ISO: on an old PC the line "safe graphics", which is there for people without a picture, led to no picture.

`[PASS]` was right already, and is proven. `[FIXED]` was wrong, is repaired, and is proven. `[MANUAL-HW-NEEDED]` can't be proven without a real PC; the numbers (HW-1 …) are those of
[the checklist](../HARDWARE-CHECKLIST.md#the-eleven-that-count-most-what-no-virtual-pc-can-say).

## 1. Rights and owners

| | What | Proof |
|---|---|---|
| `[PASS]` | Everything from `rootfs/` belongs to root on the finished system. The mistake that `10fc5d0` repaired can't come back | The kickstart packs the files with `--owner=root:0 --group=root:0`. On the finished ISO every file and every folder was looked at |
| `[FIXED]` B91 | The rights depended on the PC that builds: with a strict umask (077) nobody but root could have read a single file of Mochi's | `--mode='u=rwX,go=rX'`: folders and programs 0755, everything else 0644. Tried with three umasks |
| `[FIXED]` B92 | `restorecon` in the kickstart did nothing: GitHub's kernel has no SELinux, and then it says "all is well" and leaves. The labels were right only because lorax writes them once more at the very end, and that step only warns when it fails | `setfiles` instead, which writes them there too, as the very last step, with a look afterwards: one wrong label ends the build. On the running system: 0 wrong labels, SELinux is enforcing |
| `[PASS]` | No setuid, nothing that everybody may write, no path of somebody's home folder in `rootfs/` | A check of its own now (`tests/run-checks.sh`) |
| new | `scripts/check-iso.sh` opens the finished ISO and compares every file of `rootfs/`: content, owner, rights, label; and both boot menus. A wrong ISO isn't handed over | "509 files of Mochi are on the ISO: unchanged, root's, 0644 or 0755; every SELinux label is right" |

## 2. Starting, USB stick, installer

| | What | Proof |
|---|---|---|
| `[PASS]` | UEFI with Secure Boot on, and BIOS: the first line of the menu leads to the desktop | Boot tests at every build, now with Secure Boot, too. Fedora's own signed boot loader and kernel |
| `[FIXED]` B108 | **On an old PC (BIOS) the menu's line "safe graphics" led to no desktop at all**, on every ISO until now. Fedora's boot loader for BIOS goes back to text mode before it starts the kernel, whatever `gfxpayload` says; with `nomodeset` nothing was left to draw on | The kernel's own word `vga=792`: 1024x768 in true colour. (1280x720 has no number in the VESA standard, so an old PC can't have it here.) Under Troubleshooting: the same with fewer colours, Fedora's own choice. [Before](audit/old-pc-before.png), [after](audit/old-pc-after.png) |
| `[FIXED]` B109 | On UEFI the line "safe graphics, 1024x768" under Troubleshooting really had 1280x720 | The menu itself changes the mode now; the kernel takes it over |
| `[FIXED]` B110 | In QEMU with its plain screen and UEFI, safe graphics showed confetti: GRUB has a driver of its own for that one virtual card and doesn't tell the firmware what it does | `bochs.modeset=1`. No real PC has that card |
| `[FIXED]` B111 | From a USB stick on an old PC, "Boot first drive" is the stick again | "Boot second drive" is back, as in Fedora's menu: it starts the PC's own disk |
| `[FIXED]` B112 | Where nobody can draw, people stood before a bare "Username:", and on the stick nobody knows one | A [text](audit/nobody-draws.png) says why, which line of the menu or which words help, and where the report is |
| `[PASS]` | `mochi.session=safe` and `mochi.session=hyprland` are understood, alone and together; `nomodeset` wins over both | Typed into the menu of the finished ISO; 77 cases in `tests/test_session.sh` |
| `[PASS]` | After the installation nothing of the live session is left: no `liveuser`, no login without a password, no rule for the installer, no live fstab line, root has no password. Mochi's files are all there, unchanged | An installed system with Secure Boot on, looked through as root |
| `[MANUAL-HW-NEEDED]` | A real firmware; a real Windows beside it | HW-1, HW-2, HW-11 |

## 3. Graphics

| | What | Proof |
|---|---|---|
| `[PASS]` / `[FIXED]` | No 3D driver: from the menu to labwc with the same bar and dock. 1280x720 (UEFI), 1024x768 (BIOS, after B108) | Every line of both menus on the finished ISO, with a look at the picture itself; an installed old PC, too |
| `[FIXED]` B95 | **A later Hyprland that doesn't get along with Mochi's setup, or that hangs, left a black screen for ever** | Mochi asks it before every start (0.03 s), and ends one that shows no desktop after a minute. Then the safe session comes, says why, and has a button to the updates |
| `[FIXED]` B96 | Whoever has a `hyprland.lua` entirely of their own landed in the safe session after logging out (a mistake of Phase 7) | Their way is their way now |
| `[FIXED]` B99 | **NVIDIA's driver, built while Secure Boot was off, was refused after switching it on** | It is always signed. Built, refused, repaired and accepted with the real driver 580.196.07 in a PC with Secure Boot |
| `[FIXED]` B100 | Asked twice for the number of the blue screen, only one of the two was right, and nobody said which; a failed build left its request behind | Always one number, the last one. Typed into the real blue screen (MOK manager) |
| `[FIXED]` B101 | Where only `nomodeset` gives a picture, the line "open driver" in the boot menu had lost that word: a black screen as the way back | The word stays there, and comes back when the driver goes |
| `[FIXED]` B102 | With two AMD chips in one PC (one built in, one card) Mochi could take one for the other when it told the AI engine what the card is | Matched by the chip's own number |
| `[FIXED]` B103 | Intel chips older than Broadwell (2014; the i7-2700K has one) were offered a driver for films that doesn't know them | `libva-intel-driver` for those |
| `[PASS]` | Which NVIDIA driver a card gets | 1178 chips compared with NVIDIA's own two lists; GTX 1050 Ti: 580xx |
| `[MANUAL-HW-NEEDED]` | What a real card draws, how fast, with which driver, after sleeping | HW-3, HW-4, HW-5, HW-6, HW-8 |

## 4. Memory, networks, AI

| | What | Proof |
|---|---|---|
| `[PASS]` | zram: zstd, swappiness 180, page-cluster 0 | Asked from the running kernel |
| `[FIXED]` B97 | Low-RAM mode switched on twice forgot what it had stopped the first time: those services stayed off after "off" | It remembers all of them, also when the list was changed in between. After a restart nothing of it is left |
| `[FIXED]` B98 | Any change in Settings brought the effects back while AI Boost was on | Hyprland's setup asks whether it is on |
| `[PASS]` | The AI engine only listens on 127.0.0.1:11434. (Fedora does that by itself; now Mochi says it, too, and a check refuses 0.0.0.0) | `ss` on the running system |
| `[PASS]` | It gives its memory back: 12 MB after the start, 414 MB with a small model, 31 MB after "Free it", 0 when switched off | Measured on the running system. Memory of a real graphics card: HW-7 |
| `[FIXED]` B104 | `mochi-net wifi` showed the list of the last look around, not of now; `wifi on` said "on" also when a switch on the laptop holds it off | It waits for a look around that ends after the question (some seconds), and says what really is. A pretend router that NetworkManager didn't know yet is in the list |
| `[FIXED]` B105 | With two Bluetooth adapters "off" (and airplane mode) switched only one off | All of them |
| `[PASS]` | `mochi-sound` always asks WirePlumber | A change with `wpctl` is there at once |
| `[MANUAL-HW-NEEDED]` | Real memory pressure, a laptop's own switch, two real adapters, the card's memory | HW-7, HW-9, HW-10 |

## 5. Updates and automatic checks

| | What | Proof |
|---|---|---|
| `[PASS]` | `tests/run-checks.sh` runs before the ISO is built: the ISO waits for it (`needs: checks`) | Every run |
| `[FIXED]` B107 | An ISO could be published although it had failed its boot test | `publish.yml` now wants to see the checks, the build and all five boot tests succeed |
| `[FIXED]` B113 | **The boot test itself was half asleep:** "not a blank screen" was enough, so a text login counted as a desktop. That is why nobody noticed B108 | It knows a desktop from a text screen, a logo and a garbled picture, and tries the safe lines as well |
| `[FIXED]` B93 | **The key of the repository that Hyprland comes from was missing on every ISO** (the build can't reach the internet at that point, and swallowed the error). At the first update of Hyprland, dnf or Software would have asked whether to trust a key that nobody knows | The key comes with Mochi. A build with a package that nobody signed whom the system trusts ends with an error |
| `[FIXED]` B94 | That repository may bring more than Hyprland: it also has kitty, waybar and fonts, and its versions could have replaced Fedora's | `includepkgs`: Hyprland and what belongs to it, nothing else |
| `[PASS]` | Half an update of Hyprland (new library, old Hyprland) is left out by dnf until the rest is there | Tried with the packages of 23 December, when it really happened |
| `[FIXED]` B95 | A whole update that breaks Mochi's setup: see graphics, above. Every Monday GitHub tries the newest one (from the day `build.yml` is on `main`) | A Hyprland that refuses the setup, and one that hangs, on the finished ISO |
| `[FIXED]` B106 | An update of fuzzel would have overwritten Mochi's look of it | Its file is Mochi's own now, with a link in fuzzel's place |

## Which files

| | File | For |
|---|---|---|
| Build | `kickstart/mochi-live.ks` | B91, B92, B93, B94 |
| | `scripts/build-iso.sh`, `scripts/check-iso.sh` (new) | B91, B92, the look into the finished ISO |
| | `boot/lorax/grub2-bios.cfg` | B108, B111 |
| | `boot/lorax/grub2-efi.cfg` | B109, B110 |
| Repositories | `rootfs/etc/yum.repos.d/_copr_sdegler-hyprland.repo`, `rootfs/etc/pki/rpm-gpg/RPM-GPG-KEY-copr-sdegler-hyprland` (new) | B93, B94 |
| Start of the desktop | `rootfs/usr/bin/mochi-session` | B95, B96, B112 |
| | `rootfs/usr/libexec/mochi/mochi-hyprland`, `rootfs/usr/share/mochi/hypr/mochi.lua`, `rootfs/usr/bin/mochi-welcome` | B95, B98 |
| | `rootfs/etc/grub.d/01_mochi_gfx` | B108: says what the kernel really gets |
| Drivers | `rootfs/usr/bin/mochi-drivers`, `rootfs/usr/share/mochi/python/mochi_drivers.py`, `rootfs/usr/share/mochi/python/mochisettings/drivers.py`, `rootfs/usr/bin/mochi-ai-panel` | B99 to B103 |
| Memory | `rootfs/usr/bin/mochi-lowram`, `rootfs/usr/libexec/mochi/mochi-lowram-helper` | B97 |
| Networks | `rootfs/usr/bin/mochi-net`, `rootfs/usr/share/mochi/python/mochi_net.py` | B104 |
| | `rootfs/usr/share/mochi/python/mochi_bt.py` | B105 |
| AI | `rootfs/etc/systemd/system/ollama.service.d/10-mochi.conf` | the address, said once more |
| Look | `rootfs/usr/share/mochi/fuzzel.ini` (moved), `rootfs/usr/lib/tmpfiles.d/mochi.conf`, `scripts/update-skel.py` | B106 |
| Automatic checks | `.github/workflows/build.yml`, `.github/workflows/publish.yml` | B107, B113, Secure Boot, the weekly look |
| | `scripts/boot-test.sh`, `scripts/ppm2png.py` | B113 |
| | `tests/run-checks.sh`, `tests/test_boot_menus.py` (new), `tests/test_hypr_setup.sh` (new), `tests/test_session.sh`, `tests/test_drivers.py`, `tests/test_lowram.py`, `tests/test_net.py`, `tests/test_bt.py` | the new tests fail on the old files |
| | `tests/vm/repair/audit_*.py` (7 new scenes), `scripts/record-*.py`, `scripts/preview-vm.py`, `scripts/install-test.py` | the same on a finished ISO |
| Documents | `docs/SYSTEM.md`, `docs/HARDWARE-CHECKLIST.md`, `README.md` | |

## What is left, and what it means

1. **Mochi itself has no updates.** An installed PC gets Fedora's, RPM Fusion's and Hyprland's, but none of the repairs on this page: those come with a new ISO. That is the biggest gap
   between Mochi and a finished system. It needs a decision, not a repair (a small repository for one package, `mochi-desktop`, would do).
2. **Hyprland comes from one person's repository.** A version that breaks Mochi no longer leaves a black screen, but the full desktop is gone until Mochi is adapted, or "Earlier states"
   is used. It could be held at 0.57 and only move with Mochi; also a decision.
3. Whoever installs from safe graphics has safe graphics on the disk. That is right for most of them; the way out is one command ([SYSTEM.md](../SYSTEM.md#safe-graphics-a-picture-without-a-driver)).
4. The installer's packages (32 MB) stay on the disk. Fedora does the same.
5. The ISO's checksum isn't signed, and GitHub's building blocks (`actions/checkout@v4` …) are named by version, not by checksum.
6. The key of Hyprland's repository ends on 23 November 2030.
7. On the USB stick SELinux refuses one harmless step of Fedora's `systemd-hostnamed`.

## Only a real PC can say

HW-1 to HW-11 in [the checklist](../HARDWARE-CHECKLIST.md#the-eleven-that-count-most-what-no-virtual-pc-can-say); the bold ones fit the owner's PC.

## How it was tested

* **123 automatic checks** at every change, here and at GitHub, all passed. The new ones fail on the old files. The owner's own check script: 9 of 9, unchanged.
* **Five boot tests on the finished ISO:** BIOS, UEFI, UEFI with Secure Boot, and safe graphics on both. All passed.
* **43 tests in virtual PCs** (36 from the phases before, 7 new): **1,095 checks, all passed.** The tour through the whole desktop: 58 more. ([The reports](audit/logs))
  * 37 of the 43, and the tour, ran on the ISO before the last one. The last one has the same 1,641 packages and differs in a single file of Mochi's, `mochi_net.py`; the six tests that
    have to do with it, or had something open, ran again on the last one.
* **What failed on the way** (the reports with `first-` in their name), and why:
  * `mochi-net wifi` took a list that was three seconds old for a new one. A real mistake: repaired, and that is why there is a last ISO.
  * Two tests from phases 5 and 6 didn't start: the tool that starts them stumbled over a name. Repaired in the tool; 136 and 47 checks, all passed.
  * "Nothing had to be built" read the installation's lines in the driver's log. Repaired in the test.
  * "Flights leave nothing behind": between two measurements the desktop had taken 32 MiB more, not fewer than 25. The end was the same as ever (191 MiB; 179 to 194 in earlier phases).
    So the long version ran, too: 161 MiB after 24 flights into the dock and back, 154 after 192. Nothing stays behind.
  * The test with the new router asked twice before that pretend router was on the air. Repaired in the test.
* Speed and memory are as in Phase 7: 66 MiB for the desktop's own program, 0.03% of a processor core at rest, 74 pictures a second from workspace to workspace.

Again: `bash tests/run-checks.sh` in a Fedora 45 container; the scenes in [`tests/vm/repair/`](../../tests/vm/repair) that begin with `audit_`, each on a finished ISO.
