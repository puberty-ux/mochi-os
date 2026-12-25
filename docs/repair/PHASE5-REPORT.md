# Phase 5: icons that move, switches that tell the truth

25 December 2026. Approved by the owner. Test version `0.5-test5`, branch `repair`, from commit `5703e05` on. `main` is untouched.
The way back: `15cb093` (before this phase), `checkpoint-before-repair` (0.4 as published).

**In one sentence:** every icon on a switch and in the top bar moves when what it shows changes, and rests as it always was; and what the
icons, switches, marks and messages show is what the system itself says, a moment later, whoever changed it.

"Before" is always the last test version (`0.5-test4`), "after" the new one, the same steps one after the other in the same
virtual PC. This time that PC is a **laptop**: battery, dimmable screen, Wi-Fi with three routers and Bluetooth headphones. They are
pretended below the drivers ([how](../../tests/vm/laptop/laptop.py)); NetworkManager, BlueZ, UPower, PipeWire and the kernel are real.

## 1. What moves

![Every movement, cut out of the film picture by picture](phase5/icons-that-move.jpg)

| Icon | What it does |
|---|---|
| Wi-Fi | Fills up from its foot, as far as the signal reaches. While a network is being joined its arcs go round. Off: a slash is drawn |
| Bluetooth | Switched on, it sends something out. Connected: two dots. While headphones are being connected it goes on sending |
| Night Light | The moon rises and sets |
| Do Not Disturb, and the bell in the top bar | A slash is drawn through the bell; taken away, it rings. A new message: it swings once, 17 degrees, less and less |
| Power mode | Lightning strikes, the leaf turns in, the gauge swings up |
| Airplane mode | It takes off to the top right and lands from the left |
| Dark style | The disc of light and dark turns over once |
| AI Boost | The rocket trembles and starts; off, it only sinks a little |
| VPN | A shield; its check mark is drawn when it is connected |
| Battery | The charge glides, the charger's light comes in from the left. Almost empty: it shakes its head |
| Sound | Its waves spread and shrink with the volume, the cross comes when it is muted |
| Brightness | The sun's rays are as long as the screen is bright, also while you drag |

* Each takes between a sixth of a second and a second, slower or faster with the speed in **Settings > Motion**, where they also have a
  switch of their own, "Icons". With Reduce motion, and in the safe session, pictures change at once.
* **Only a change moves them.** Nothing loops, except while something is really under way (joining a network, connecting headphones).
* Counted from the film, how many different shapes an icon has while its switch is clicked on and off: before 1 to 4, after
  11 (Wi-Fi), 11 (Bluetooth), 53 (Night Light), 24 (Do Not Disturb), 40 (power mode), 43 (airplane), 28 (dark style), 44 (AI Boost) and 8 (VPN).
* **Drawn the way the owner's PC draws it** (OpenGL) the pictures are the same as in software, moving and at rest.

## 2. How: GTK's own animated pictures, or a widget?

The plan asked to look at GTK's support for animated SVG. It exists since GTK 4.22 (`Gtk.Svg`), Mochi has 4.24. Tried next to a small widget of our own
that moves GTK's normal icon pictures, 24 icons, 40 changes each:

| | Animated SVG | Own widget |
|---|---|---|
| Work for all of it, drawn with OpenGL (the owner's PC) | 2,188 ms | 2,296 ms |
| The same in software (safe graphics) | 1,502 ms | 1,558 ms |
| Memory afterwards, OpenGL / software | 137.5 / 40.1 MB | 135.3 / 40.2 MB |
| Pictures drawn at rest | 0 | 0 |
| Speed and strength from Settings > Motion | no, they are written into the file | yes |
| Follows a slider (brightness) | no, at most 64 fixed states | yes |
| Needs a second drawing of every icon | yes | no: at rest it *is* GTK's icon |

So it is the widget: [`symbol.py`](../../rootfs/usr/share/mochi/python/mochishell/symbol.py). Same cost, but it obeys the settings, and an icon at rest stays the very same picture
as in 0.5-test4 (compared pixel by pixel). No Lottie, no new package.

## 3. Does it tell the truth?

Everything the desktop shows was compared with what the service itself answers when another program asks it (`nmcli`, `busctl`, `wpctl`, `makoctl`,
`hyprctl`, the kernel's files). In the film that answer stands on a black sign. The numbers are from three runs of the old version and seven of the new one.

**Somebody else changes something** (a key, Mochi Settings, a script). Until the desktop shows it, in milliseconds:

| What changes | before | after |
|---|---|---|
| Do Not Disturb, from Mochi Settings or a script | 8,200 to 29,600 | **270 to 300** |
| AI Boost with Super + Shift + R, while Quick Settings are open | not until they are opened again | **110 to 900** |
| Brightness, with a laptop's keys or another program | 400 to 14,100: it looked twice a minute | **50 to 65** |
| Wi-Fi or Bluetooth, off and on | 420 to 540 | 220 to 350 |
| A VPN | 450 to 500 | 180 to 360 |
| Power mode | 340 to 420 | 350 to 420 |
| Volume, sound off and on | 190 to 230 | 180 to 260 |
| Battery and charger | 400 to 1,420 | 390 to 1,440 |

**A click on a switch.** Until it shows how things are now, and what it says in between:

| Click on | before | after |
|---|---|---|
| Wi-Fi | 460 to 510: "Working…", then the *old* state again, then the new one | **50 to 100**, once |
| Bluetooth | 425 to 445, the same | **25 to 80**, once |
| Do Not Disturb | 285 to 300 | **25 to 35** |
| Power mode | 370 to 420, the same | **50 to 100**, once |
| VPN | 470 to 500, the same | on 260 to 580, as long as it takes, with "Connecting…"; off 95 to 150 |
| AI Boost | on 2,150 to 3,050, off 430 to 540, the same | on 1,800 to 2,500, off 300 to 430: making room takes that long, "Working…" says so |

Joining a Wi-Fi network took 2.3 to 5.6 seconds. Before, the top bar said "Not connected" all the time; now it says "Connecting to HomeNet…" while its arcs go round, less than half a second behind
NetworkManager.

## 4. Repaired

* **B16, Night Light did nothing** with the open NVIDIA driver, and said "Warm colours". ![Night Light before and after](phase5/b16-night-light.jpg)
  Colours normally go through the graphics card; nouveau's old display path and virtual PCs drop them without a word. Mochi now asks the card whether it can.
  Where it can't, Hyprland warms the picture while it draws it: red, green and blue at 1.00, 0.85 and 0.73, the same as `hyprsunset` at 4500 K. Screenshots keep the real colours. A
  colour filter of your own stays.
* **B39, airplane mode off switched everything on**, also what was off before. Now it remembers, also over a restart of the desktop.
* **B40, Bluetooth that the kernel holds off** (after an airplane key, or another system on the same PC) couldn't be switched on at all. Now with one click.
* **B42, the brightness keys** on a PC without a screen to dim switched the keyboard's Num Lock light on and off. They only touch screens now.
* **B41, others change something:** see the table. The kernel and mako say when something changes, and AI Boost writes it into a file; Mochi listens now instead of looking twice a minute.
* **B43, a switch fell back** to its old state for up to half a second after a click. Now it waits for the answer and says it once; "Working…" only appears when that takes longer than a quarter of a second.
* **B37, joining a network** said "Not connected", with a cross, until it was over. **B38, with a cable** the Wi-Fi switch showed a picture of a cable.
  ![The Wi-Fi switch while a cable is plugged in](phase5/b38-wifi-and-cable.jpg)
* **B46, most messages had the same bell.** Now they have the app that sent them, the picture they brought, or what they are about.
  ![The same messages before and after](phase5/b46-notifications.jpg)
* **B36, B47, marks in the dock and cards in the overview** for things that are no apps: the open menu of an older (X11) app, LibreOffice's first dialog, the question for your password.
  ![The overview, while an older app has a menu open](phase5/b36-old-programs.jpg)
* **B45, a click between two icons of the dock** did nothing. The icons grow and move apart under the mouse, so that happens. It counts for the one whose name is shown.
* **Sliders**, volume and brightness as well as Mochi Settings:
  * **B53, the knob fell behind the mouse,** in every slider since the first version: dragged from 20 to 80 it ended between 71 and 75, and for 100 one had to pull beyond the end. Now it stays under the pointer,
    half a percent behind at most.
    ![Where the knob ends, before and after](phase5/b53-the-knob.jpg)
  * **B49, volume and brightness changed in jumps:** while a steady hand drags for two seconds, the brightness changed 2 to 8 times and the volume 3 to 32 times; now 22 to 48 times.
  * **B23, held for a second first,** a knob in Mochi Settings followed only a quarter of the way, as if stuck: from 55 to 42 instead of 10. In Mochi's own sliders that needs Shift now.
  * **B51, a quick flick:** the knob could jump back for a moment, in `0.5-test4` as far as to where it began. An older answer can't move it any more.
* **B44, Quick Settings changed their width** with the battery's words, and with an error message they became twice as wide. Now always 336 pixels, as without a battery.
* **B48, headphones that can't be connected:** the panel said for example `br-connection-page-timeout`, for half a second. Now it says "Couldn't reach the device. Is it on and close by?", and goes on saying it.
  And while a device is being connected the list says so.
* **B52, a mistyped Wi-Fi password:** the panel said "Connecting…" for half a minute. Then the network was saved with that password, a click on it said nothing at all any more, and the list
  stayed as it was until the next login. Now the reason is there as soon as NetworkManager gives up, after 2 to 6 seconds, with WPA3 at once, with a field for another password under it, and a password that is wrong isn't saved.
  ![A wrong password, a network saved with an old one, and the right one](phase5/b52-wrong-password.jpg)
* **B56, the list of networks moved under the mouse.** With every change of a signal all its lines were thrown away and made again, sorted by strength. Somebody points at their own network, a stronger one
  comes along, and the click joins a stranger's open Wi-Fi. That happened to my own test, twice. Now a line changes where it stands; while the mouse or the keyboard is in the list none of them moves, new ones come below, and
  one that is gone says "Out of reach". Headphones, VPN, power modes and sound devices keep their lines, too: before, a click could get lost, and the keyboard was on another line.
* **B58, after AI Boost the whole desktop stood still for seconds,** in the icon test for more than ten, as soon as something was needed that wasn't used for a while. AI Boost makes room for a model. But it also threw the programs' own files out of the memory,
  where they count as free memory anyway, and they had to be read from the ISO and unpacked again. (How long that takes on a real PC depends on its stick or disk. It isn't measured.) Now it only squeezes what programs have put into memory. Several virtual PCs,
  AI Boost three or four times on and off, then Mochi Settings:

  | | before | after |
  |---|---|---|
  | The longest silence of the desktop | 2.7 to 4.5 seconds | none |
  | Until Mochi Settings are open | 4 to 17 seconds | 1.3 to 2.0 seconds |
  | Programs waited for memory, all together | 2.7 to 3.5 seconds | 0.01 to 0.02 seconds |
  | The first click on AI Boost freed | 0 to 38 MB | **220 to 238 MB** |
* **B57, AI Boost switched itself on again** after somebody had switched it off, in six virtual PCs, with 77 to 85 percent of the memory free: its watcher took the memory that comes back for a shortage. Now it stays off for half an hour, and never comes
  by itself while more than 60 percent is free. (Both numbers are in `/etc/mochi/lowram.conf`.)
* **B59, dark and light change places,** and for a quarter to half a second nobody could read what is written on the glass: white on white, black on black. Every colour glides to its new value; but a letter takes
  its colour from what it stands on, and with every picture of that glide it began one of its own anew. Now only what has a colour of its own glides, and the names go along.
  Counted from the film, a name can't be read for 230 to 480 ms before, and for 60 to 80 ms now: the moment when both colours pass each other.
  ![Four switches, picture by picture, before and after](phase5/b59-names.jpg)
* **B50, in a long list of messages** the time was cut to "n…". **B55, in the calendar** the dots could be those of another month, when somebody leafed through it quickly.

## 5. The dock

The marks were compared with the real windows: an app started with a key, by a script, twice, on another workspace, killed, closed. They were right before and are now. New is what
**doesn't** get a mark (B36, B47). Then all 33 apps of the launcher were started, one after the other: every window has its mark on its own app's icon.

## 6. Speed and memory

Both versions one after the other in the same virtual PC, where the processor plays the graphics card:

| | before | after |
|---|---|---|
| Quick Settings are open, nothing happens: the desktop's program, percent of a processor core | 0.1 to 0.4 | 0.1 to 0.4 |
| Two switches a second, again and again: pictures a second | 32 to 33 | 31 to 37 |
| The slowest twentieth of them, in milliseconds | 50 to 51 | 29 to 53 |
| Work for that: Hyprland + the desktop's program, percent of a core | 190 to 199 + 12 | 227 to 258 + 16 |
| A network is being joined, as long as that takes: the desktop's program | nothing moves | 5 to 8 percent |
| Memory after 240 changes of an icon | 71 to 72 MB | 63 to 71 MB |
| Night Light on, where Hyprland does it (your card): nothing happens | | nothing more than without |
| The same, while something moves: pictures a second | 44 to 74 without it | 42 to 71, workspaces 58 instead of 73 |
| The desktop's program / the whole system, [a minute after the start](phase5/logs/at-rest.txt) | 63 / 986 MB | 64 / 986 MB |

**Everything else is as fast as before**, in the owner's mode (Balanced, 8 px, Lens), pictures a second and the slowest twentieth in milliseconds:

| | launcher | dock | workspaces | overview | pages of Quick Settings |
|---|---|---|---|---|---|
| before | 45, 68 ms | 74, 14 ms | 70, 26 ms | 62, 28 ms | 44, 41 ms |
| after | 50, 67 ms | 74, 14 ms | 70, 26 ms | 63, 27 ms | 45, 41 ms |

(This machine at GitHub was a slow one: on it 0.5-test4 is slower than in the last report, too. That is why both had to run on the same.)

## 7. The design stays

Shapes, colours, sizes and places are as they were. **Still pictures that differ, on purpose:**

* Do Not Disturb: a plain bell when it is off, crossed out when it is on. Before, it was always crossed out. The small button in the list of notifications, too.
* VPN: the check mark only when it is connected.
* Bluetooth: two dots when something is connected, on the switch as in the bar.
* The sun beside the brightness has shorter rays when the screen is darker.
* On a laptop, the battery's words stand in two short lines, and the panel is as wide as on other PCs.
* Pictures on notifications (B46). A new row "Icons" in Settings > Motion.
* The field for a Wi-Fi password has Mochi's own colours, as it was designed. Before, it was GTK's: white, with a blue frame (B54).
* While the list of networks is open and the mouse is in it, a network that is gone stays there in grey, "Out of reach" (B56).

## 8. Tests

The virtual laptop and the virtual PC ran the finished test ISO as it is, nothing added. The comparison before and after is from the last test ISO, which got the new
files in the middle of the run.

| Where | What | Result |
|---|---|---|
| Virtual laptop | [Does it tell the truth?](phase5/logs/test-truth.txt) Everything of sections 3 to 5: what others change, every switch, airplane mode, a cable, joining, wrong passwords, a router that goes, headphones, sliders, Night Light, the dock, messages, all 33 apps | 144 checks, all passed |
| Virtual laptop | [Do they move?](phase5/logs/test-icons.txt) Every movement counted from the film, with OpenGL and in software, and what it costs | 44 checks, all passed |
| Virtual laptop | Before and after, the same two scenes, and what the old version did ([truth](phase5/logs/before-and-after-truth.txt), [icons](phase5/logs/before-and-after-icons.txt)) | truth: 242 checks, all passed; icons: 60 checks, all passed |
| Virtual PC | [AI Boost, then something new](phase5/logs/test-ai-boost.txt), and [the same with the last version](phase5/logs/ai-boost-before.txt) | 11 checks, all passed |
| Virtual PC | Before and after, [speed of everything else](phase5/logs/before-and-after-speed.txt), and [what Night Light costs](phase5/logs/test-night-light-cost.txt) | 38 checks, all passed; 12 checks, all passed |
| Virtual PC | [Phase 4's test again](phase5/logs/test-windows.txt): windows into the dock and back | 84 checks, all passed |
| Virtual PC | Phase 3's tests again: [speed and memory](phase5/logs/test-speed.txt), [three days with OpenGL](phase5/logs/test-opengl.txt), [movement](phase5/logs/test-motion.txt), [the four modes](phase5/logs/test-modes.txt) | 127 checks, all passed |
| Virtual PC | Phase 2's tests again: [the glass](phase5/logs/test-glass.txt), [every panel at 0%](phase5/logs/test-panels-menus.txt), [the opacity sliders](phase5/logs/test-sliders.txt) | 119 checks, all passed |
| Virtual PC | Phase 1's tests again: [pointer](phase5/logs/test-pointer.txt), [drawing and fallback](phase5/logs/test-drawing.txt), [a message's button pressed ten times](phase5/logs/test-press-often.txt) | 66 checks, all passed |
| Virtual PC | [The big tour through the whole desktop](phase5/logs/tour.txt), 71 pictures compared with the last version's | 57 checks, all passed |
| Virtual PC | Starts from the ISO with BIOS and with UEFI | Both come up |
| Internet | The ISO downloaded from GitHub, which needs a login, checksum compared | The right one, 2,490,400,768 bytes |
| Internet | The same without a login, through nightly.link | Works: at 15:54 UTC, 98 seconds, the right checksum. That service isn't ours; in the night of 24 December it was down for hours |
| Container and GitHub | The whole check suite, 94 checks, twice here and once on GitHub. New in it: the icons with both ways of drawing, airplane mode with pretend radios, a hand that drags a knob, late answers, refused Wi-Fi, and 55 more checks of the interface | All passed, every time |

**On a real PC: nothing yet.**

**Wrong turns**, each found by measuring again:

* The battery jumped for one picture at the start of its glide, and a movement went on when movement was switched off meanwhile. The new icon test found both.
* A switch that says "Working…" for a twentieth of a second flickers. It waits a quarter of a second with that now.
* **Night Light, in one of the runs:** the screen was warm, and the switch said "Off", with an error. Hyprland answers and draws on one thread; its answer came too late, and
  Mochi took silence for a no. Now it asks again, there and for the list of windows, too. (Most likely it was B58 already.)
* **The bell of the icon test didn't move, in two of seven runs.** Hyprland had stopped answering for ten seconds, always at the same step, twenty minutes after the start. The easy answer was: well, a virtual PC. But 38 of them later, with a watch
  over Hyprland beside it, the reason was there: it was reading its own drawing programs from the ISO again. That was B58, and nothing about it is special to a virtual PC.
* **A wrong password for a WPA3 network wasn't told, in one of three runs.** The PC had joined another Wi-Fi by then: B56.
* The volume slider asked how things are after every step, and that takes longer than the step itself. It asks when the hand rests.
* **One check of the desktop's interface failed in two of five full runs:** while headphones are being connected, the list says so. After the first time I took it for a slow PC and made the check more patient.
  That was wrong: it was a real fault. An answer of the Bluetooth service that was on its way when somebody clicked wiped "Connecting…" away. Clicked again and again while the panel still opens: 3 times of 40,
  now 0 of 40. Looking for more of that kind led to B51, B52 and B55, and to the headphones' old state that flashed up for a thirtieth of a second between "Connecting…" and "Connected".
* **The film showed a knob that follows the hand, and I was content with that.** Only a check of where it ends brought B53 to light.
* **B59 is as old as the glass, and it was in every film of this phase.** I saw it when everything else was finished, in the one that was meant for you. So the test ISO was built and examined once more.
* **One check was late once, in a run with both versions one after the other:** a click on the loudspeaker switched the sound on, and 1.2 seconds later the picture still showed the cross. A moment later it was right. It couldn't be repeated,
  60 clicks in a row took 0.6 to 0.8 seconds all in all. The old version's AI Boost had been used in that virtual PC before (B58).
* The first pretend headphones couldn't be paired, and later every connection took 24 seconds. Both were faults of the pretend radio, corrected in the test.

## 9. Result

| | |
|---|---|
| Completed | Moving icons on every switch and in the top bar, tried with both ways of drawing. Icons, switches, the dock's marks and messages compared with the services themselves. B16, B23, B36 to B59 |
| Failed | Nothing left |
| Blocked | Nothing |
| Untested | Every real PC: is it smooth on a GTX 1050 Ti, and does Night Light warm the screen there? Real headphones, a real Wi-Fi card, a laptop's real screen. Wi-Fi below 60 percent of its strength: the pretend routers don't get that weak for NetworkManager while they are in use, so those pictures are tested with pretend numbers only |

**Test ISO** `mochi-os-0.5-test5-x86_64.iso`, 2.49 GB, 100 KB more than `0.5-test4`, commit `34b7834`:
[download without login](https://nightly.link/puberty-ux/mochi-os/actions/runs/51802746892/mochi-os-iso.zip) (a zip, until
8 January 2027), SHA-256 of the ISO `e5a5eef5d3e1d42da56f899fa77a35c40ce84c36d762cfe9e9bfe8609a27e2e3`. The same 1,627 Fedora packages as in `0.5-test4`, none more and none less; 24 of them
are newer through Fedora's own updates: the kernel (7.3.11) and LibreOffice (26.8.4).
From GitHub itself, with a login: open [the build](https://github.com/puberty-ux/mochi-os/actions/runs/51802746892), go down to "Artifacts", `mochi-os-iso`.
The later commits of this phase only touch tests, films and documents.

## 10. Seen on the way, for Phase 6

Nothing of this is new, and nothing of it was changed:

* **The volume and brightness keys show nothing in the middle of the screen**, as other systems do. The icon in the bar and the slider follow, but one has to look there.
* **Hotel Wi-Fi with a sign-in page:** nothing announces it, because Fedora keeps the check for that in a small package that Mochi doesn't have.

## 11. For the owner: five minutes at the PC

1. Copy the ISO onto the Ventoy stick, start it like the last one.
2. **Super + S**, and click every switch once, on and off. Smooth, a bit jerky, or slow? Too much, or too little?
3. **Night Light**: does the whole screen get warmer? (Last time it can't have, on your card.)
4. **AirPods**: the little arrow on the Bluetooth switch, then their name. Does the sign send something out until they are connected?
5. Hold the round knob of the volume for two seconds, then drag it slowly while music plays. Do you hear it all the way?
6. **AI Boost**: on, five seconds later off, and move the mouse all the time. Then Super + I. Does the desktop stand still, and for how long?
7. In the terminal (Super + Enter): `notify-send Hello`. The bell should swing once.
8. Still open from the last phases: is minimising smooth (Super + M), Fly or Genie, and what does Settings > Graphics say under "Automatic"?
