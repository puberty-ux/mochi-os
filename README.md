# The update source of Mochi OS

Installed PCs look here for new versions of Mochi's own parts: the package `mochi-desktop`, a few megabytes. Nobody has to fetch
anything by hand. **Settings > System > Updates** does it, and so does `sudo dnf upgrade`.

A machine writes this branch ([Release](https://github.com/puberty-ux/mochi-os/blob/main/.github/workflows/publish.yml)), from a
build that has passed every test. It always has exactly one commit, so please don't build anything on it.

Every package in it is signed with Mochi's key, and Mochi takes nothing else:

    A44D BB9C 133A 39FE 9653  A809 F0E5 4136 937F 799B

How it works, and how a new version is made: [docs/UPDATES.md](https://github.com/puberty-ux/mochi-os/blob/main/docs/UPDATES.md).
