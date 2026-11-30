# Jarvis HUD wallpapers

Original holographic HUD wallpapers (helmet-display style) for a 3-screen desk (each also works on its own).

- `span/` — one continuous design across a MacBook (left) | a portrait 1080x1920 screen (middle) | a 3840x1080 ultrawide (right). Themes: `arc-cyan`, `mark-gold`, `stealth-red`. `preview_*.png` shows the full span.
- `single/` — standalone versions sized per screen.

## Apply
```bash
./set_wallpapers.sh            # arc-cyan
./set_wallpapers.sh mark-gold
```
Uses the NSWorkspace API. `System Events` "set picture of desktop" no longer takes effect on current macOS.
Only applies to the current Space.

## Regenerate
```bash
/opt/homebrew/bin/python3.13 generate_span.py   # writes to ~/Pictures/HUD-Wallpapers/span
/opt/homebrew/bin/python3.13 hud_art.py         # single-screen set
```
Screen positions come from `NSScreen` frames; update `SCREENS` in `generate_span.py` if the display arrangement changes.

## Dashboard wallpapers (live Jarvis dashboard as the background)

`dashboard_wallpaper.py` screenshots the real dashboard (`hud/big.html`, served by Jarvis at
http://127.0.0.1:8765) laid out for each screen: the MacBook gets the big JARVIS core, the ultrawide
the full dashboard spread wide, the portrait screen a stacked version. Jarvis must be running.

    /opt/homebrew/bin/python3.13 wallpapers/dashboard_wallpaper.py --set

Images land in ~/Pictures/HUD-Wallpapers/dashboard/ (new names each run; older renders are removed).
The values (clock, CPU, weather, conversation) are a snapshot from the moment you run it.
