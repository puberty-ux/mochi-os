# Real-hardware checklist

Things a code sandbox can't prove. Tick them off on a real PC booted from the
USB stick. A phone photo of the screen is fine as proof.

## Step 2: live USB, display, RAM

- [ ] USB boots on **UEFI** (most PCs since ~2012) and shows the Mochi boot menu.
- [ ] USB boots on **legacy BIOS** / CSM, if your PC has that option.
- [ ] **Secure Boot on**: the USB still boots (Fedora's signed shim + kernel).
- [ ] Boot menu text is readable (1280×720), not tiny and not cut off.
- [ ] **Start Mochi OS** reaches the desktop with the pastel wallpaper and the
      welcome window.
- [ ] **Safe graphics (1280x720)** reaches the desktop too, with the "Safe
      graphics" note in the welcome window.
- [ ] NVIDIA PC without drivers: no black screen; Mochi falls back to safe
      graphics automatically.
- [ ] Keyboard, mouse/touchpad, Wi-Fi list and sound work in the live session.
- [ ] `mochi-lowram status` (in the terminal, Super + Enter) shows RAM, zram and
      your GPU. Write down the RAM "used" number right after boot (idle RAM).
- [ ] `mochi-lowram on` then `mochi-lowram off` work without errors, and "on"
      says how much memory it freed.
- [ ] **Super + L** shows the Mochi lock screen (blurred wallpaper, clock,
      password field); on the live USB, Enter unlocks (no password).
- [ ] A notification (e.g. Super + Shift + R) disappears by itself after ~5 s.
- [ ] Open a file dialog (e.g. Firefox → Save Page As): it appears (this needs
      the desktop portal, fixed after Step 2).
- [ ] **Install Mochi OS** opens the installer (a Firefox window, takes ~10 s
      the first time; it still says "Fedora Linux 45" until branding lands in
      Step 5); installing to a spare disk or a VM boots into the Mochi login
      screen afterwards.

## Step 3: graphics drivers, AI engine, AI Boost

On an **installed** Mochi (drivers can't be kept on the USB stick):

- [ ] **Super + A** opens Mochi AI. The "Graphics drivers" card names your card.
- [ ] **NVIDIA GTX 16 / RTX 20 or newer**: "Install drivers" → restart → the
      card shows "NVIDIA driver installed and running (current NVIDIA driver)";
      Hyprland starts (not safe graphics).
- [ ] **NVIDIA GTX 750 – GTX 10 series**: same, with "580xx legacy driver".
- [ ] **Secure Boot on + NVIDIA**: a blue "MOK management" screen appears at the
      restart; Enroll MOK → Continue → Yes → the code Mochi showed → Reboot.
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
