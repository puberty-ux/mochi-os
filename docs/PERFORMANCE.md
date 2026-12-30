# How fast it is, 0.4 against 0.5

Both ISOs as they are, each on two of GitHub's machines (the mean of both), with the same program ([`phase3_speed.py`](../tests/vm/repair/phase3_speed.py), [`at_rest.py`](../tests/vm/repair/at_rest.py)).
The virtual PC has no graphics card: its processor draws everything. **So only the comparison counts. No real graphics card was measured.**

## Movement

Pictures a second, and in brackets how long the slowest twentieth of them took. The measuring program asks for 75 a second: 75 (14 ms) is perfect here.

| | 0.4, as delivered | 0.5, Premium | 0.4, Lens, light | 0.5, Balanced, Lens, 8 px |
|---|---|---|---|---|
| The launcher opens and closes | 37 (80 ms) | **52** (50 ms) | 38 (84 ms) | **52** (60 ms) |
| The mouse along the dock | 41 (38 ms) | **75** (14 ms) | 40 (41 ms) | **75** (14 ms) |
| From one workspace to another | 47 (72 ms) | **75** (14 ms) | 45 (76 ms) | **75** (14 ms) |
| The overview opens and closes | 41 (80 ms) | **58** (56 ms) | 45 (96 ms) | **64** (27 ms) |
| Quick Settings, into a page and back | 37 (60 ms) | **50** (40 ms) | 39 (64 ms) | **53** (39 ms) |
| Something small blinks: Hyprland's work, percent of a core | 160 | **26** | 106 | **26** |

The left half is what somebody gets who changes nothing. The right half is what a GTX 750 to GTX 10 with the open driver gets, like the owner's: the lighter glass, in the style *Lens*.

The two light modes were smooth before. They still are, and *Low resource* has real glass now, where 0.4 had none:

| | 0.4, low resource | 0.5, Low resource | 0.4, solid | 0.5, Solid |
|---|---|---|---|---|
| The launcher opens and closes | 66 (27 ms) | **68** (26 ms) | 64 (27 ms) | **66** (27 ms) |
| The mouse along the dock | 75 (14 ms) | **75** (14 ms) | 75 (14 ms) | **75** (14 ms) |
| From one workspace to another | 74 (16 ms) | **75** (14 ms) | 73 (20 ms) | **74** (14 ms) |
| The overview opens and closes | 70 (21 ms) | **73** (14 ms) | 68 (26 ms) | **70** (24 ms) |
| Quick Settings, into a page and back | 72 (20 ms) | **74** (14 ms) | 71 (22 ms) | **73** (14 ms) |
| Something small blinks: Hyprland's work, percent of a core | 26 | **20** | 27 | **21** |

Where it comes from: bar and dock are softened once instead of with every picture; the wallpaper isn't softened anew while workspaces slide; three modes no longer soften the whole
screen behind the overview ([Phase 2](repair/PHASE2-REPORT.md#7-what-it-costs), [Phase 3](repair/PHASE3-REPORT.md#4-how-smooth-it-is)).

## At rest

| | 0.4 | 0.5 |
|---|---|---|
| Memory of the whole system, a minute after the start (MiB) | 982 and 992 | 965 and 994 |
| of that the desktop's own program | 67 | 65 |
| of that Hyprland (it draws with the processor here) | 201 and 202 | 194 and 202 |
| Pictures a second while the mouse lies on the dock's lower edge | 75 | 0 |
| ... on Task Manager | 7 to 10 | 1.2 |
| ... on Mochi AI | 11 | 0.2 |

(The last three: [Phase 7](repair/PHASE7-REPORT.md#5-numbers).) 0.5 can do a good deal more than 0.4 and needs no more memory for it, because everything new is only started when somebody uses it.

## After a long day

The desktop's own program, in MiB: every panel, menu, look, wallpaper and message, dozens of times.

| | 0.4 | 0.5 |
|---|---|---|
| At the start | 64 | 64 |
| After all of it | **246** | **80** |
| After all of it once more | not measured here; it grew every day ([Phase 3](repair/PHASE3-REPORT.md#1-the-desktop-grew-all-day-b20)) | 84 |

## Starting and opening

| | 0.4 | 0.5 |
|---|---|---|
| From the key until the panel is there: launcher, Quick Settings, notifications, calendar | about the same | 105, 52, 45, 44 ms ([Phase 7](repair/PHASE7-REPORT.md#5-numbers)) |
| What Python needs to read the desktop's modules, and those of Settings | 148 and 122 ms | 42 and 39 ms: they come in a prepared form |
| ISO | 2,487.2 MB | 2,484.3 MB |
| An update of Mochi itself | a new ISO, a new installation | 3.2 MB, less than 20 seconds in the virtual PC |

Measured on 30 December 2026: 0.4 in the runs 52707346523 and 52707313879, 0.5 (commit `04542b3`) in the runs 52736133631 and 52736163063.
