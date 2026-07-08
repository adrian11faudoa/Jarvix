# Assets

Place a Windows `.ico` file here named `jarvix.ico` to brand the built
executable's taskbar/file icon (see `scripts/build_exe.py`, which checks
`assets/jarvix.ico` and falls back to no icon if absent — so this is
optional, not required for the build to succeed).

Recommended: a 256x256 multi-resolution `.ico` (16/32/48/256px layers)
matching the HUD blue/cyan theme used in `frontend/index.html`.

Free conversion tools: https://icoconvert.com or ImageMagick:

```bash
magick convert jarvix-logo.png -define icon:auto-resize=256,128,64,48,32,16 assets/jarvix.ico
```
