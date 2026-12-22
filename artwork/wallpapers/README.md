# Mochi's wallpapers

All ten were made for Mochi OS. Nothing here is a photo or someone else's work.

| Wallpaper | Made by |
|---|---|
| First Light, First Light dusk | `terrain.py` (mountain shapes), `mountain.py` (Blender render), `comp.py mono` and `comp.py dusk` (sky, mist, lake, trees) |
| Silver Forms, Colour Forms, Drift, Drift silver, Descent | `scenes.py` with Blender's Python module: `python scenes.py -- silver 2560 1440 48 out.png` (`silver`, `colour`, `waves`, `waves-mono`, `stairs`) |
| Eclipse | `eclipse.py` (numpy only) |
| Mochi Hills, day and night | `mochi-light.svg`, `mochi-dark.svg` |

Needs `bpy`, `numpy`, `scipy`, `Pillow` and `OpenEXR` from PyPI. Shipped as 2560 × 1440 JPEG,
about 2 MB together, in `rootfs/usr/share/mochi/wallpapers` with `gallery.json`.
