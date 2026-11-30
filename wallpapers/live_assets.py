"""Build the live wallpaper backgrounds: hud/live/<screen>.png + <screen>.json (circuit paths for the pulses).

Run with Homebrew Python (needs Pillow):  /opt/homebrew/bin/python3.13 wallpapers/live_assets.py
"""
import json
import os
import sys
import time

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from busy_layer import TRACES, make  # noqa: E402
from dashboard_wallpaper import SCREENS  # noqa: E402

OUT = os.path.join(HERE, "..", "hud", "live")
DIM = 0.0   # 0 = full-strength circuit, same as behind the see-through Jarvis window  # darken the art a little so the dashboard on top stays readable

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    v = int(time.time())
    for name, (w, h, dpr) in SCREENS.items():
        img = make(w * dpr, h * dpr, seed=f"live-{name}", scale=dpr, style="circuit")
        img = Image.blend(img, Image.new("RGB", img.size, (0, 6, 12)), DIM)
        img.save(os.path.join(OUT, f"{name}.png"), optimize=True)
        with open(os.path.join(OUT, f"{name}.json"), "w") as f:
            json.dump({"w": w * dpr, "h": h * dpr, "s": dpr, "v": v, "traces": TRACES}, f)
        print(name, len(TRACES), "traces")
