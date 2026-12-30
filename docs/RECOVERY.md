# When something goes wrong

Begin at the top and stop as soon as it works. **None of this touches your own files**, except the very last step, which says so.

A few words first. The *boot menu* is the list that appears for some seconds after the PC was switched on. The *Terminal* opens with
**Super + Enter** (Super is the key with the Windows sign). When a command begins with `sudo`, it asks for your password; nothing is to be seen while you type it.

## Something small is wrong

| What you see | What helps |
|---|---|
| A program hangs | **Ctrl + Shift + Esc** opens the Task Manager. Click the program, then "End task" |
| Bar and dock are gone | They come back by themselves after three seconds. If not: Terminal, `systemctl --user restart mochi-shell` |
| The look is a mess after trying things out | "Restore defaults" at the end of that page in Settings |
| Parts of Mochi are missing or behave strangely (a file is broken) | Terminal, `mochi-update repair`. It fetches Mochi's own files anew and leaves your settings alone |
| A message says that Mochi started without your own `hyprland.lua` | There is a typo in that file. The message names the line |
| Rings, shadows or round corners are drawn wrongly | **Settings > Display > Graphics**: "Picture test" shows which way of drawing is right, and one click chooses it |
| The desktop is slow | On the same page: "Speed and effects", then *Balanced* or *Low resource* |

## It worked before an update, and now it doesn't

Mochi remembers the whole system before every installation and update.

1. **Settings > System > Updates > Earlier states of the system.**
2. Choose the state from before the trouble, "Go back…", and restart.

The present state is kept, too, so you can come back.

## No desktop comes

Mochi tries to help itself first: it starts Hyprland again, and if that fails three times, the simple *safe session* comes (the same bar and dock,
without glass and movement). It says why, and has a button to the updates. From there, go back as above.

If nothing comes at all:

1. **After NVIDIA's driver was installed:** switch the PC off and on. In the boot menu press the **End** key, which leads to the last line,
   "Mochi OS with the open graphics driver", then Enter. Then **Settings > Display > Graphics > Back to the open driver…**
2. **The screen is black or garbled:** switch off and on. In the boot menu press `e`, go to the end of the line that begins with `linux`, type
   a space and `nomodeset` (on an old PC with BIOS `nomodeset vga=792`), and press F10. That counts for this one start: the safe session.
3. **Go back without a desktop.** Press **Ctrl + Alt + F3**. A black screen with text asks for your name ("login"), then for your password. Then type

   ```sh
   sudo mochi-earlier list
   ```

   Each line begins with the name of a state, the newest at the top. Type one of those names instead of NAME:

   ```sh
   sudo mochi-earlier back NAME
   sudo systemctl reboot
   ```

4. **An older kernel:** the boot menu has the last few. Choose the second line.

## Not even that: save your files with the USB stick

1. Start the PC from the USB stick with Mochi, and choose **Start Mochi OS**. Nothing on the PC changes by that.
2. Open **Files**. The PC's disk is on the left; the one of an installed Mochi is called `mo`. In it, open `home`, then the folder with your name.
3. Copy what you need to another disk or stick, or send it to your phone with Mochi Share.
4. Only when your files are safe: **Install Mochi OS**, which **erases the disk that you choose**.

## Before it happens

* **More Features > Backup** copies your files to another disk, every week if you like. Earlier states are on the same disk as everything
  else: when the disk dies, they die with it.
* Keep the USB stick.
* **Settings > System > Updates > Remember it**, before you try something out.

Still stuck? [Tell us](https://github.com/puberty-ux/mochi-os/issues), with a photo of the screen and what this says: `cat ~/.local/state/mochi/session.log`
