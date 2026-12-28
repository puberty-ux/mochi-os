# Real-hardware checklist

Things a code sandbox can't prove. Tick them off on a real PC booted from the
USB stick. A phone photo of the screen is fine as proof.

## Only ten minutes? These ten

Starting from the USB stick changes nothing on the PC.

- [ ] **It starts**: boot menu, white hand on black, then mountains and the welcome
      guide. Write down roughly how long it took.
- [ ] **Which desktop is it?** Press Super (the Windows key) + S. Blurred glass: the
      full one. Solid panels: safe graphics; the welcome guide says why.
- [ ] **Is it smooth?** Move the pointer along the dock, press Super + Space, then
      Super + Tab. Fluid, a bit jerky, or slow?
- [ ] **Is everything the right size?** If not: Settings > Display, scale.
- [ ] **Wi-Fi**: the network icon at the top lists your networks; connect.
- [ ] **Sound**: play a video in Firefox; try the volume keys.
- [ ] **Laptop**: battery and brightness are right in Quick Settings; the touchpad
      scrolls and clicks; three fingers sideways change the workspace.
- [ ] **Two screens**, if you have them: each gets its own bar and dock.
- [ ] **Sleep**: Super + Shift + E, Sleep; wake it up again. Does everything still work?
- [ ] **Shut down** from the same menu: the PC really switches off.

## After the audit (0.5-test9): what no virtual PC can say

The [audit](repair/AUDIT-REPORT.md) tried everything else. These numbers are used there. **Bold numbers fit the owner's PC** (GTX 1050 Ti, i7-2700K, HDMI screen).

| | On a real PC | Where |
|---|---|---|
| **HW-1** | The USB stick starts with this PC's own firmware: BIOS, or UEFI with Secure Boot on. The menu can be read | live USB |
| **HW-2** | The menu's second line, "safe graphics": bar and dock, in a picture of 1280x720 (UEFI; a firmware that doesn't know this size takes 1024x768) or 1024x768 (BIOS). If a text screen says "Undefined video mode number": Space, and tell us | live USB |
| **HW-3** | Sleep and wake up: is the picture whole? | live USB |
| **HW-4** | The open driver (nouveau): smooth, and quiet when nothing moves? | live USB |
| **HW-5** | NVIDIA's driver 580xx: does it draw, are the colours right, does a film play, does sleep work, does "Back to the open driver…" lead back? | installed |
| HW-6 | Secure Boot on: the blue screen of this PC's firmware takes the number, and `lsmod` shows `nvidia` afterwards | installed, UEFI |
| **HW-7** | Mochi AI on the card: `mochi-lowram status` shows how much of its memory a model takes, and that all of it is free again after "Free it" and after switching the engine off | installed, with NVIDIA's driver |
| HW-8 | AMD, and Intel since Broadwell: a film in Firefox runs on the card (`vainfo` lists H264). **Older Intel** (the i7-2700K has such a chip, if the BIOS leaves it on): Settings > Display > Graphics offers `libva-intel-driver` | installed |
| HW-9 | A laptop's switch or key for Wi-Fi: `mochi-net wifi on` says that the switch holds it off. Two Bluetooth adapters: "off" switches both off | live USB |
| **HW-10** | Real memory pressure: many tabs and a game or a model. Low-RAM mode goes on by itself, and later off again | installed |
| **HW-11** | Beside a real Windows, with a backup: the installer makes room, both start | installed |

## Repair plan, Phase 1: pointer, rings, shadows (0.5-test1)

Above all on an older NVIDIA card with the open driver (GTX 750 to GTX 10). From the USB stick.

- [ ] **Pointer**: right-click on the desktop, open menus and panels, move slowly while a video plays. It never
      disappears.
- [ ] **Settings > Graphics** says "Drawn by the desktop: this graphics driver (nouveau) would make its own pointer
      flicker" and "Drawn with OpenGL".
- [ ] **Rings**: Settings > Appearance, the ring around the chosen colour is whole. So are shadows and round corners
      of the dock.
- [ ] **Picture test**: Settings > Graphics, "Draw it". Take a photo of the three pictures and what is written below.
- [ ] If OpenGL isn't right either: "Use this" under "The processor", then "Switch now". Better?
- [ ] `mochi-graphics` in the terminal (Super + Enter): take a photo.

## Repair plan, Phase 2: glass (0.5-test2)

- [ ] **No bright strip**: open a white window (e.g. a text), then Settings > Glass, "Top bar", Opacity to 0%. The bar's foot
      is as dark as its middle. The same with "Lens".
- [ ] **No seeing through**: "Everything", Opacity to 0%, then click the hand. The words of the menu are easy to read,
      the desktop's icons behind them aren't.
- [ ] **GTX 750 to GTX 10 with the open driver**: Settings > Glass says "Blur, whole desktop 8 px" and why.
- [ ] **Speed**: open the launcher, move along the dock. Then set the blur to 30 px and do it again. Is it slower? Is it
      prettier? Which one do you keep?
- [ ] Rest the mouse on the bell until its hint appears, then click: the hint goes away.

## Repair plan, Phase 3: speed (0.5-test3)

- [ ] **Settings > Graphics**, "Speed and effects": Automatic says "Balanced on this PC", with the reason (GTX 750 to GTX 10
      with the open driver), or "Premium on this PC".
- [ ] Click **Premium**, **Balanced**, **Low resource** and **Solid**. After each one: Super + Space, Super + Tab, the
      pointer along the dock. Which is the prettiest one that still feels smooth?
- [ ] **Letters**: Super + S, the arrow next to the volume, then Escape. The words aren't squashed while the panel shrinks.
- [ ] **A second screen**, plugged in while everything runs: the first one keeps its wallpaper, bar and dock.
- [ ] **After a day**: Task Manager (Ctrl + Shift + Esc), "mochi-shell". Write down its memory three times: after the start, after every
      panel was open once, and in the evening. The last two should be about the same.

## Repair plan, Phase 4: windows (0.5-test4)

- [ ] **Super + M** puts the window in front into the dock: it gets smaller, flies into its icon and is gone there. Smooth, a
      bit jerky, or slow? Does anything flash?
- [ ] A **click on its icon** brings it back, to exactly the same place. Try it with three windows side by side, the one in the middle.
- [ ] Minimise a window on workspace 1, go to workspace 2 (Super + 2), click its icon: the screen goes back to 1, and there it is.
- [ ] The **mouse pointer** stays on the dock when a click there brings a window. (It used to jump into the window.) A double click on an
      icon opens the app once, not twice.
- [ ] **Quick hands**: Super + M three times in a row, then click all three icons. Minimise one and click its icon while it still flies.
- [ ] **Settings > Motion > Minimise > Genie**, then Super + M. Smooth? Which one do you keep, Fly or Genie?
- [ ] **Super + F twice** with a window next to another one: no gap and no notch at its corners while it shrinks.
- [ ] Two screens: a window minimised on the second one comes back there.

## Repair plan, Phase 5: icons and switches (0.5-test5)

- [ ] **Super + S**, then click every switch, on and off. Its picture moves: the airplane takes off, the moon rises, the bell is
      crossed out, the rocket starts. Smooth, a bit jerky, or slow? Is it too much, or too little?
- [ ] **Night Light**: the whole screen gets warmer, and as before when it goes off. (On a GTX 750 to GTX 10 with the open driver it
      said "On" and did nothing.) A screenshot (Print) keeps the real colours.
- [ ] **Dark style** on and off: all colours glide together, and the names go along. (Before, they were gone for up to half a second.)
- [ ] **Bluetooth headphones**: click them in the list (the arrow on the Bluetooth switch). The sign sends something out until they are
      connected, then it has two dots, and the switch says their name.
- [ ] **Airplane mode** on, then off: what was off before stays off.
- [ ] **Wi-Fi**: join a network in the list. In the top bar the arcs go round until it is done. While the mouse is in the list, no
      network changes its place.
- [ ] **AI Boost**: click its switch on, wait five seconds, click it off, and move the mouse all the time. Then open Mochi Settings. Does
      the desktop stand still, and for how long? (Before Phase 5: 4 to more than 10 seconds in a virtual PC.) It stays off afterwards.
- [ ] **Volume**: hold the round knob for two seconds, then drag it slowly while music plays. You hear it all the way, and the knob stays under the mouse.
- [ ] **A message**: open the terminal (Super + Enter), type `notify-send Hello`, Enter. The bell swings once.
- [ ] **Settings > Motion > Icons**: off, and the pictures change at once. On again.
- [ ] Laptop: the brightness keys. The screen changes, and in Quick Settings the sun's rays get longer and shorter with it.

## Repair plan, Phase 7: everything once more (0.5-test8)

What a virtual PC can't know. On the live USB (nothing is changed on the PC):

- [ ] **Sleep**: Super + Shift + E, Sleep. Wake it up. Is the picture whole, are Wi-Fi, sound and the mouse there? (Without a password: the live USB has none.)
- [ ] **Your graphics card at rest**: let the mouse lie on the dock for a minute. Do the PC's fans get quieter than before?
- [ ] **A film in full screen** for ten minutes.
- [ ] **A downloaded app**: for example Chrome's .rpm from google.com/chrome. A double click opens Software, which offers to install it.

On an installed Mochi only:

- [ ] **Sleep**: after waking up it asks for your password, and nothing of your desktop is to be seen before. The same when a laptop's lid was closed.
- [ ] **Settings > System > Power, "When nobody is at the PC"**: screen off after 1 minute. Does the screen really go dark (its light too)? Does a film keep it on?
- [ ] **Everything stays**: wallpaper, glass, dock, bar, Do Not Disturb, Bluetooth off. Restart, and look.
- [ ] **Beside Windows**: only with a backup of your files. The installer keeps Windows if you don't say otherwise ("Share disk with other operating
      systems"), and asks how much smaller it shall become. In Windows, first: switch "Fast startup" off, and BitLocker, if it is on.

## Repair plan, Phase 6, second half: Mochi Share, Windows programs, NVIDIA, first start, earlier states (0.5-test7)

On the live USB (nothing is changed on the PC):

- [ ] **Mochi Share, same Wi-Fi**: open it, point the phone's camera at the code, tap the link. Send a photo to the PC, and a big film to the phone.
      Does an **iPhone** do it, too?
- [ ] **Mochi Share, own network**: does the phone join it with the first code? (Some phones ask "no internet, stay connected?": yes.) Is the PC back in
      your Wi-Fi after "End the network"?
- [ ] **Mochi Share, Bluetooth**: on the phone "Share > Bluetooth", then the name of the PC. And the other way round.
- [ ] **A phone on a cable**: is it on Settings > Bluetooth & Devices, and do its files open? Then switch on USB tethering on the phone.
- [ ] **Your own language** in the welcome guide, and the tour at its end.
- [ ] **Settings > Display > Graphics**: does it name your card, and offer the right driver?

On an installed Mochi only (Mochi warns first; **these change the system**):

- [ ] **NVIDIA's driver** (GTX 750 or newer): install it, restart. Is the picture fast now, are the colours right, does a film play, does sleep work?
      If the screen stays black: switch off and on, and choose "Mochi OS with the open graphics driver" at the end of the boot menu.
- [ ] **"Back to the open driver…"** afterwards: is all as before?
- [ ] **A Windows program** you know: double click on it.
- [ ] **Settings > System > Updates > Earlier states**: remember it, install something, go back. Is it gone, and are your own files still there?

## Repair plan, Phase 6, first half: Settings, sound, Bluetooth, More Features (0.5-test6)

- [ ] **Settings**: eleven names on the left instead of 24. Do you find what you look for? Type `firewall` in its search.
- [ ] **A volume for each app**: play music and a video, open Quick Settings (Super + S) and the arrow beside the volume. Make only the
      video quieter. Click its picture: only the video is silent.
- [ ] **AirPods, or any new Bluetooth device**: Quick Settings, the arrow on Bluetooth, "Pair a new device". For AirPods hold the button
      on the case until its light is white. Is there sound afterwards?
- [ ] **Your phone in the same list** (Bluetooth on, its settings open): both show the same number.
- [ ] **A screenshot** (Print), then "Draw on it" in the message.
- [ ] **More Features > Printing**, if you have a printer: does it show up by itself in an app's print window?
- [ ] **Settings > Wi-Fi & Network > Open a shared folder**, if another PC shares one.
- [ ] A **café's or hotel's Wi-Fi**: does the message with "Open the page" come?
- [ ] **Settings > System > Updates**: what does it say about firmware?

## Step 2: live USB, display, RAM

- [ ] USB boots on **UEFI** (most PCs since ~2012) and shows the Mochi boot menu.
- [ ] USB boots on **legacy BIOS** / CSM, if your PC has that option.
- [ ] **Secure Boot on**: the USB still boots (Fedora's signed shim + kernel).
- [ ] Boot menu text is readable (1280×720), not tiny and not cut off.
- [ ] **Start Mochi OS** reaches the desktop with the mountains and the welcome guide.
- [ ] **Safe graphics** (the second line; 1280x720, on an old PC with BIOS
      1024x768) reaches the desktop too, with the "Safe graphics" note in the
      welcome window.
- [ ] NVIDIA PC without drivers: no black screen; Mochi falls back to safe
      graphics automatically.
- [ ] Keyboard, mouse/touchpad, Wi-Fi list and sound work in the live session.
- [ ] `mochi-lowram status` (in the terminal, Super + Enter) shows RAM, zram and
      your GPU. Write down the RAM "used" number right after boot (idle RAM).
- [ ] `mochi-lowram on` then `mochi-lowram off` work without errors, and "on"
      says how much memory it freed.
- [ ] **Super + L** shows the lock screen on an installed Mochi (blurred wallpaper,
      clock, password field). On the live USB it refuses and says why (no password).
- [ ] A notification (e.g. Super + Shift + R) disappears by itself after ~5 s.
- [ ] Open a file dialog (e.g. Firefox → Save Page As): it appears (this needs
      the desktop portal, fixed after Step 2).
- [ ] **Install Mochi OS** opens the installer ("Mochi OS 0.4 installation", takes
      ~10 s the first time). **It erases the disk you choose.** Installing to a spare
      disk starts to a plain text login (name, then password), then the desktop.

## Step 3: graphics drivers, AI engine, AI Boost

On an **installed** Mochi (drivers can't be kept on the USB stick):

- [ ] **Super + Shift + A** opens the Mochi AI app. The "Graphics drivers" card names
      your card.
- [ ] **NVIDIA GTX 16 / RTX 20 or newer**: "Install drivers" → restart → the
      card shows "NVIDIA driver installed and running (current NVIDIA driver)";
      Hyprland starts (not safe graphics).
- [ ] **NVIDIA GTX 750 – GTX 10 series**: same, with "580xx legacy driver".
- [ ] **Secure Boot on + NVIDIA**: a blue "MOK management" screen appears at the
      restart; a key within ten seconds, Enroll MOK → Continue → Yes → the code
      Mochi showed (nothing is shown while you type) → Reboot.
      Afterwards `mokutil --list-enrolled | grep -i akmods` finds the key and
      the driver loads (`lsmod | grep nvidia`).
- [ ] **AMD**: "Install drivers" adds full video decoding; a YouTube video in
      Firefox plays smoothly. On an RX 6000 / 7000 / 9000 card, ticking ROCm
      makes `mochi-ai status` show the model "graphics card" after a chat.
- [ ] **Intel**: "Install drivers" adds full video decoding.
- [ ] Turn the AI engine on (switch at the top right). Download **qwen3:1.7b**,
      ask it something in Quick chat. Write down where it ran (the "In memory
      now" line: graphics card / processor) and how long the first answer took.
- [ ] The fit badge before downloading matched where it really ran.
- [ ] AI Boost switch: turning it on shows "Freed … MB" in a notification.
- [ ] Open many browser tabs until the PC gets slow: AI Boost switches itself
      on with "(memory was running low)", and off again a few minutes after
      closing them.

## Phase 1: connections, sound, clipboard, screenshots, drives

Open **Mochi Connections** from the app launcher (Super + Space, type
"Connections"). Every switch must match reality: if you flip something in
another place (a hardware Wi-Fi switch, `nmcli`, unplugging a cable), the window
catches up within ~3 seconds.

**Wi-Fi and Ethernet**
- [ ] The Wi-Fi list shows nearby networks with signal bars and a lock for
      protected ones. Connect to your home Wi-Fi with its password.
- [ ] A wrong password says so plainly and doesn't leave a broken saved network.
- [ ] Disconnect, then Forget the network: it asks for the password again next time.
- [ ] Turning Wi-Fi off in the window really turns it off (`nmcli radio wifi` says disabled).
- [ ] Plug in an Ethernet cable: "Wired" shows connected with an address.
      Unplug it: shows "cable unplugged".
- [ ] A WPA3 network (if you have one) connects too.
- [ ] Company/school Wi-Fi (WPA-Enterprise) shows "Not supported yet" instead of
      a Connect button that can't work.

**USB Wi-Fi dongle** (see the driver table in docs/NETWORKING.md)
- [ ] Write down the dongle's name and `lsusb` ID. Plug it in: does it appear
      in Mochi Connections, and which driver does `mochi-net status` show?
- [ ] If it doesn't appear: the window says the adapter isn't ready and names
      the driver (or none). Note what it said.

**Phone tethering**
- [ ] Android: USB cable, then "USB tethering" on the phone. Connections shows
      "Android phone (USB tethering)" connected and websites load.
- [ ] iPhone: USB cable, tap "Trust", turn on Personal Hotspot. Connections
      shows "iPhone (USB tethering)" connected and websites load.
- [ ] Mobile broadband stick / built-in modem (if you have one): `mmcli -L`
      lists it and `nmcli device` shows it.
- [ ] With phone tethering or a modem in use, AI Boost (Super + Shift + R)
      doesn't cut the connection.

**Bluetooth**
- [ ] The Bluetooth switch matches reality; turning it off really powers the adapter off.
- [ ] Search finds your headphones / phone / mouse.
- [ ] Pairing a phone shows a 6-digit code that matches the phone; pairing
      headphones connects without a code.
- [ ] Bluetooth headphones appear in the Sound section as an output and play sound.
- [ ] Disconnect and Forget work; a forgotten device needs pairing again.

**Sound**
- [ ] Speakers/headphone jack play sound (e.g. a YouTube video in Firefox).
- [ ] The volume slider and the keyboard volume keys move together.
- [ ] Mute in the window really mutes.
- [ ] With two outputs (speakers + HDMI, or + Bluetooth), switching moves the
      sound to the chosen one.
- [ ] The microphone shows as an input; its volume and mute work.

**Clipboard and screenshots** (try in both the normal session and safe graphics)
- [ ] Copy three different texts, press **Super + Shift + V**: all three are
      listed; picking an older one pastes it.
- [ ] After a restart (installed system), the history is still there.
- [ ] **Print** (or Super + Shift + S): drag an area; a notification says where
      it was saved; Ctrl + V into a chat pastes the picture.
- [ ] **Shift + Print** saves the whole screen (every monitor).
- [ ] Esc while picking an area cancels without saving anything.

**Password prompts**
- [ ] Normal session: something needing admin rights (e.g. `pkexec true` in the
      terminal) shows a password box.
- [ ] **Safe graphics**: the same command shows a password box too.

**USB drives and phones in Files**
- [ ] Plug in a USB stick: it shows in the Files sidebar (Super + Space,
      "Files"); clicking it opens it; copying a file onto it works.
- [ ] The eject button unmounts it; a notification-free unplug afterwards is safe.
- [ ] A stick formatted as exFAT and one as NTFS both open.
- [ ] Android phone set to "File transfer": it appears in Files and shows photos.
- [ ] iPhone (after "Trust"): it appears in Files and shows its documents.

**Screen sharing / file dialogs (portals)**
- [ ] Firefox → Save Page As opens a file dialog.
- [ ] A video call in Firefox (e.g. meet.jit.si) can share the screen: a
      picker appears and the shared screen shows up.
