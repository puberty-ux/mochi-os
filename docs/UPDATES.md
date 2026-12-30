# How Mochi gets its updates

Fedora's programs always had updates in Mochi. Mochi's own parts (bar, dock, Settings, looks, boot menu …) didn't: they were copied onto the ISO,
and a better Mochi meant a new installation. Since 0.5 they are a package like any other, `mochi-desktop`, with a source of its own.

## What an installed PC does

| | |
|---|---|
| Looks for a new version | once a day, or at the next login after that. It reads one small page (1 KB) at GitHub. GitHub sees what every website sees: the PC's internet address and the time. Nothing else is sent |
| Says so | once for each version, with a message. A click opens Settings |
| Shows | **Settings > System > Updates > Mochi**: the version, what is new, and a button |
| Installs | with that button, or together with everything else (`sudo dnf upgrade`, Software). A few megabytes. No password is asked, because nothing can be chosen: only the package `mochi-desktop`, only from this source, only with Mochi's signature |
| Afterwards | bar and dock start anew by themselves, windows stay open. Hyprland's part counts from the next login |
| Goes back | the state before every update is remembered: **Earlier states**, on the same page |
| Doesn't look any more | the switch on the same page |

In a terminal: `mochi-update` says what there is, `mochi-update install` installs it, and `mochi-update repair` fetches Mochi's own files once more
when some of them are broken or gone.

The live USB stick can't be updated: it is one finished picture. For that there is the [new ISO](DOWNLOAD.md).

## What the package may do, and what not

* **Your own settings in `/etc` stay.** If you have changed a file there, the new version lies beside it, with the ending `.rpmnew`. What is in your
  home folder is never touched.
* `/etc/greetd/config.toml` (the login) and `/etc/dnf/automatic.conf` belong to other packages. Mochi puts its own in their place only as long as nobody has
  changed them. The very first time it keeps the old one as `.before-mochi`.
* It can't be removed by accident (`/etc/dnf/protected.d/mochi.conf`).
* **Hyprland waits for Mochi.** Every new Hyprland changes something that a desktop is built on. So the package says which one it was tested with
  (0.57), and dnf doesn't take a later one before there is a Mochi that knows it. Everything else, the security updates included, goes on: tried with dnf and with
  PackageKit, which Software uses. dnf then says "Problem: installed package mochi-desktop … conflicts with hyprland" and "Skipping packages with conflicts"; that is meant so.
* **So does the next Fedora.** Mochi 0.5 belongs to Fedora 45. The step to Fedora 46 is refused until there is a Mochi for it.

## An older Mochi (0.5-test9)

Installed from the last test ISO, it has no package yet. Three lines, once, and it is like any other from then on:

```sh
sudo curl -fsSLo /etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os https://raw.githubusercontent.com/puberty-ux/mochi-os/main/rootfs/etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os
sudo curl -fsSLo /etc/yum.repos.d/mochi.repo https://raw.githubusercontent.com/puberty-ux/mochi-os/main/rootfs/etc/yum.repos.d/mochi.repo
sudo dnf install mochi-desktop
```

Then restart. (Anything before 0.5-test9, and 0.4, is too old for that: some of its files in `/etc` would stay as they were. Please install 0.5 anew.)

## How a new version is made

1. Change what is to be changed. Write into [`CHANGES.md`](../CHANGES.md), at the top, what is new, in words for everybody: Settings shows these lines. Put the same
   number into `rootfs/usr/share/mochi/version`, for example `0.5.1`. (With an ending like `-rc1` it is for trying out only, and can't be published.)
2. Push to the branch `test-iso`. GitHub checks everything, makes the package and the ISO with it, and starts that ISO in five virtual PCs.
3. Try it. `tests/vm/repair/phase8_update.py` updates an installed Mochi with a click, `phase8_older.py` does it with an old one.
4. Put three things into [`.github/workflows/publish.yml`](../.github/workflows/publish.yml): `RUN_ID` (the number of that build), `NAME`, `SHA` (what
   `sha256sum` says about the ISO). Push that to `main`. Then the workflow **Release**
   * looks whether every check, the build and all boot tests of it have succeeded,
   * takes the very package that is on that ISO, signs it, looks at it like an installed PC, and puts it into the branch
     [`updates`](https://github.com/puberty-ux/mochi-os/tree/updates), where three versions are kept,
   * keeps the ISO, for the [download page](DOWNLOAD.md). The number of this run belongs into two links there.

   Without the key at GitHub only the ISO goes out, and the run says so in yellow. If there is no update source at all yet, it makes one without a package:
   installed PCs then know that they have the newest version.
5. Push `main` to the branch `check-download`. GitHub fetches the ISO, through every link on the page, and the package like a stranger, without any login, and compares them.

The ISO is kept for 90 days; once a month the workflow keeps it for 90 more (the page's second link finds it by itself, the first one then needs the newer run's number). GitHub stops such monthly work when nothing has happened in the project for 60 days,
and sends the owner an e-mail before; one click there and it goes on.

**Installed PCs look at one address:** the branch `updates` of `puberty-ux/mochi-os`. Rename the project or the account at GitHub, or make the project private, and
none of them finds an update any more.

**The next Hyprland:** try Mochi with it (every Monday GitHub does a part of that), change the two lines in
[`packaging/mochi-desktop.spec`](../packaging/mochi-desktop.spec) (`Requires: hyprland >= …`, `Conflicts: hyprland >= …`), and publish. One click brings in both.

Nobody but the owner can publish. Whoever wants to know what a version consists of: the package is made by
[`scripts/build-rpm.sh`](../scripts/build-rpm.sh) from `rootfs/`, and nothing else is in it.

## The key

Whoever has the secret half of Mochi's key can put programs onto every PC with Mochi. So:

* It lies in two places: at GitHub, as the secret `MOCHI_UPDATE_KEY` (Settings > Secrets and variables > Actions), where even the owner can't read it any more, and in
  a file that the owner keeps to themselves. It has never been in this project, in a log or in a chat's text.
* The public half comes with Mochi: `/etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os`. Its fingerprint: `A44D BB9C 133A 39FE 9653  A809 F0E5 4136 937F 799B`.
* Pushing to the branch `check-key` says whether the secret at GitHub is there and the right one, without showing anything of it.
* **Lost** (the file is gone, and the secret at GitHub was deleted): installed PCs can't get updates of Mochi any more until they trust a new key; that would take the three
  lines above once more, with a new key in the project. So please keep the file.
* **In strange hands**: delete the secret at GitHub, make a new key, and publish *one last version with the old key* that brings the new one. Whoever has the
  old key also needs a way to write into the branch `updates`, so change GitHub's password, too.
* **A new key without any trouble**: publish a version that has both public keys in the file. From the version after that on, sign with the new one.

## For Fedora 46

`packaging/mochi-desktop.spec` (which Fedora and which Hyprland it is for), `kickstart/mochi-live.ks` (its repositories), `scripts/make-update.sh` and
`publish.yml` (the folder `45`). Then everything again on the new system, first of all `tests/run-checks.sh` and the five boot tests.
