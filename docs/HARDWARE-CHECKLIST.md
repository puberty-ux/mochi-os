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
- [ ] `mochi-lowram on` then `mochi-lowram off` work without errors.
- [ ] **Super + L** shows the Mochi lock screen (blurred wallpaper, clock,
      password field); on the live USB, Enter unlocks (no password).
- [ ] A notification (e.g. Super + Shift + R) disappears by itself after ~5 s.
- [ ] Open a file dialog (e.g. Firefox → Save Page As): it appears (this needs
      the desktop portal, fixed after Step 2).
- [ ] **Install Mochi OS** opens the installer (a Firefox window, takes ~10 s
      the first time; it still says "Fedora Linux 45" until branding lands in
      Step 5); installing to a spare disk or a VM boots into the Mochi login
      screen afterwards.
