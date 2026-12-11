"""Open the HUD (small dial, then the dashboard) and save screenshots: logs/hud_small.png, logs/hud_big.png.
Used on the Windows test machine, which has a screen but no one looking at it."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import hud_state as H  # noqa: E402
import plat  # noqa: E402

H.serve()
H.set(state="idle", heard="What time is it?", reply="It's nine o'clock, sir.", hud_visible=True)
script = ROOT / ("hud_win.py" if plat.IS_WIN else "hud.py")
log = open(ROOT / "logs" / "hud_test.log", "w")
p = subprocess.Popen([sys.executable, "-X", "utf8", str(script)], stdout=log, stderr=log)
ok = True
try:
    time.sleep(20)
    ok &= plat.screenshot(ROOT / "logs" / "hud_small.png")
    H.set(hud_mode="big")
    time.sleep(12)
    ok &= plat.screenshot(ROOT / "logs" / "hud_big.png")
    alive = p.poll() is None
    beat = H.get("hud_beat")
    print(f"HUD process alive: {alive}; page heartbeat: {'yes' if beat else 'no'}")
    ok &= alive and bool(beat)
finally:
    p.kill()
print((ROOT / "logs" / "hud_test.log").read_text()[-2000:])
sys.exit(0 if ok else 1)
