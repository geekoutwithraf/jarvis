"""Windows phase 2 check, run after install.ps1 (with autostart) on the test machine:
the Startup shortcut exists, the tray started Jarvis, Jarvis answers on :8765, a crashed Jarvis is
started again, stop.bat stops everything, restart.bat brings it all back."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psutil  # noqa: E402

import plat  # noqa: E402

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)
    if not ok:
        fails.append(name)


def procs(name: str) -> list[psutil.Process]:
    out = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            if any(name in a for a in (p.info["cmdline"] or [])) and p.pid != os.getpid():
                out.append(p)
        except psutil.Error:
            pass
    return out


def state() -> dict | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/state", timeout=1) as r:
            return json.loads(r.read())
    except Exception:
        return None


def wait(cond, secs: float) -> bool:
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(1)
    return False


startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/Jarvis.lnk"
check("start-at-login shortcut", startup.exists(), str(startup))
check("tray icon running", wait(lambda: procs("tray_win.py"), 30))
check("tray started Jarvis", wait(lambda: procs("jarvis.py"), 30))
check("Jarvis answers (HUD server up)", wait(lambda: state() is not None, 180))
time.sleep(8)
plat.screenshot(ROOT / "logs" / "tray_running.png")

# crash it: the tray must start it again (after its 20 s pause)
before = {p.pid for p in procs("jarvis.py")}
for p in procs("jarvis.py"):
    p.kill()
check("crashed Jarvis comes back", wait(lambda: {p.pid for p in procs("jarvis.py")} - before != set(), 60))

print((ROOT / "logs" / "console.log").read_text(encoding="utf-8", errors="replace")[-1500:]
      if (ROOT / "logs" / "console.log").exists() else "(no console.log)")

subprocess.run(["cmd", "/c", str(ROOT / "stop.bat")], cwd=ROOT)
check("stop.bat stops everything", wait(lambda: not (procs("tray_win.py") or procs("jarvis.py") or procs("hud_win.py")), 20),
      str([p.info["cmdline"] for p in procs("tray_win.py") + procs("jarvis.py")]))
subprocess.run(["cmd", "/c", str(ROOT / "restart.bat")], cwd=ROOT)
check("restart.bat brings it back", wait(lambda: procs("tray_win.py") and procs("jarvis.py"), 40))
subprocess.run(["cmd", "/c", str(ROOT / "stop.bat")], cwd=ROOT)
wait(lambda: not procs("tray_win.py"), 20)

# voice training pieces (no mic here, so only the parts that don't record)
import train_voice  # noqa: E402
try:
    train_voice.beep()
    check("training beep plays", True)
except Exception as e:  # noqa: BLE001
    print(f"info  training beep: {e!r} (no sound card on the test machine is fine)")
check("training makes 'not you' voices", len(train_voice.other_voices()) > 10)

print()
print("ALL PASSED" if not fails else f"FAILED: {', '.join(fails)}")
sys.exit(1 if fails else 0)
