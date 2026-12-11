"""Jarvis tray icon for Windows: the Mac menu bar icon's twin, and the thing that keeps Jarvis running.

It is the login item (install.ps1 puts a shortcut in the Startup folder). It starts jarvis.py with no
console window, starts it again if it crashes (not after "Hey Jarvis, shut down"), and stays in the tray
while Jarvis is stopped so you can start it again. Reminders pop up as Windows notifications from here.

    ring colour: cyan = standing by, white = listening or working, amber = private mode, grey = stopped
Run by hand:  .venv\\Scripts\\pythonw.exe tray_win.py      Stop everything: stop.bat
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

import plat as P

HERE = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8765"
LOGS = HERE / "logs"
RESTART_AFTER_SEC = 20          # like launchd's ThrottleInterval: no tight crash loops

COLORS = {"stopped": "#6b7280", "idle": "#22d3ee", "busy": "#e0fbff", "private": "#f59e0b"}


def ring(kind: str) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = COLORS[kind]
    d.ellipse((6, 6, 58, 58), outline=c, width=7)
    if kind in ("busy", "private"):
        d.ellipse((24, 24, 40, 40), fill=c)
    return img


ICONS = {k: ring(k) for k in COLORS}


def get_state() -> dict | None:
    try:
        with urllib.request.urlopen(f"{BASE}/state", timeout=1) as r:
            return json.loads(r.read())
    except Exception:
        return None


def post(path: str, body: str) -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(f"{BASE}{path}", data=body.encode(), method="POST"), timeout=2)
    except Exception:
        pass


class Keeper:
    """Starts jarvis.py, restarts it after a crash, stops it (with its HUD) on request."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.wanted = True
        self.started = 0.0
        self.lock = threading.Lock()

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        with self.lock:
            self.wanted = True
            if self.running():
                return
            LOGS.mkdir(exist_ok=True)
            log = open(LOGS / "console.log", "a", encoding="utf-8")
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("ELECTRON_RUN_AS_NODE", None)
            py = str(P.PYW if P.PYW.exists() else sys.executable)
            self.proc = subprocess.Popen([py, "-X", "utf8", str(HERE / "jarvis.py")], cwd=str(HERE), env=env,
                                         stdout=log, stderr=subprocess.STDOUT, creationflags=P.NO_WINDOW)
            self.started = time.time()

    def stop(self) -> None:
        with self.lock:
            self.wanted = False
            if self.proc is not None:
                import psutil
                try:
                    kids = psutil.Process(self.proc.pid).children(recursive=True)
                except psutil.Error:
                    kids = []
                for p in kids:
                    try:
                        p.kill()
                    except psutil.Error:
                        pass
                self.proc.kill()
                self.proc.wait(timeout=10)
                self.proc = None
            P.kill_script("hud_win.py")

    def restart(self) -> None:
        self.stop()
        self.start()

    def watch(self) -> None:
        while True:
            time.sleep(2)
            with self.lock:
                p, wanted = self.proc, self.wanted
            if not wanted or p is None or p.poll() is None:
                continue
            if p.returncode == 0:              # "Hey Jarvis, shut down": stay off until asked
                self.wanted = False
                continue
            if time.time() - self.started >= RESTART_AFTER_SEC:
                self.start()


keeper = Keeper()
_s: dict = {}                                   # last state from Jarvis (empty while it isn't answering)
_seen_notice = time.time()


def _status() -> str:
    if not keeper.running():
        return "Jarvis is stopped"
    if not _s:
        return "Starting…"
    st = _s.get("state", "idle")
    nice = {"idle": "Standing by", "listening": "Listening", "followup": "Listening for a follow-up",
            "thinking": "Thinking", "speaking": "Speaking", "confirm": "Waiting for your yes"}.get(st, st)
    return f"{nice} · {_s.get('project', '')}"


def _usage(n: int) -> str:
    u = _s.get("usage") or {}
    if not u:
        return " "
    if n == 1:
        return f"Last 5 hours: {u.get('pct_5h', 0)}% of ${u.get('budget_5h', 0):.0f} budget"
    return f"Today: {u.get('claude_today', 0)} Claude · {u.get('local_today', 0)} local · ${u.get('cost_today', 0):.2f}"


def _open_log(*_) -> None:
    P.open_log(LOGS / f"{dt.date.today()}.log")


def _quit(icon, _item) -> None:
    keeper.stop()
    icon.stop()


def _stop(icon, _item) -> None:
    keeper.stop()


up = lambda _i: keeper.running()            # noqa: E731
down = lambda _i: not keeper.running()      # noqa: E731

MENU = pystray.Menu(
    pystray.MenuItem(lambda _i: _status(), None, enabled=False),
    pystray.MenuItem(lambda _i: "Private mode: local only" if _s.get("private")
                     else "Claude for work · local model for quick questions", None, enabled=False),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem(lambda _i: _usage(1), None, enabled=False),
    pystray.MenuItem(lambda _i: _usage(2), None, enabled=False),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Show HUD", lambda *_: post("/cmd", "hud_hide" if _s.get("hud_visible") else "hud_show"),
                     checked=lambda _i: bool(_s.get("hud_visible")), default=True, enabled=up),
    pystray.MenuItem("Full dashboard", lambda *_: post("/mode", "small" if _s.get("hud_mode") == "big" else "big"),
                     checked=lambda _i: _s.get("hud_mode") == "big", enabled=up),
    pystray.MenuItem("Private mode", lambda *_: post("/cmd", "private_off" if _s.get("private") else "private_on"),
                     checked=lambda _i: bool(_s.get("private")), enabled=up),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Open today's log", _open_log),
    pystray.MenuItem("Start Jarvis", lambda *_: keeper.start(), enabled=down),
    pystray.MenuItem("Restart Jarvis", lambda *_: threading.Thread(target=keeper.restart, daemon=True).start(),
                     enabled=up),
    pystray.MenuItem("Stop Jarvis", _stop, enabled=up),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Quit (stop Jarvis and remove this icon)", _quit),
)


def refresh(icon: pystray.Icon) -> None:
    global _s, _seen_notice
    icon.visible = True
    last = None
    while True:
        s = get_state() if keeper.running() else None
        _s = s or {}
        if not keeper.running():
            kind = "stopped"
        elif _s.get("private"):
            kind = "private"
        elif _s.get("state", "idle") in ("listening", "followup", "thinking", "speaking", "confirm"):
            kind = "busy"
        else:
            kind = "idle"
        sig = (kind, _status(), _usage(1), _usage(2), _s.get("hud_visible"), _s.get("hud_mode"))
        if sig != last:
            last = sig
            icon.icon = ICONS[kind]
            icon.title = f"Jarvis: {_status()}"[:120]
            icon.update_menu()
        note = _s.get("notice")
        if note and note[0] > _seen_notice:     # a reminder: pop a Windows notification
            _seen_notice = note[0]
            try:
                icon.notify(str(note[1])[:250], "Jarvis")
            except Exception:
                pass
        time.sleep(1.5)


def main() -> None:
    for name in ("tray_win.py", "jarvis.py", "hud_win.py"):   # one tray, one Jarvis
        P.kill_script(name)
    keeper.start()
    threading.Thread(target=keeper.watch, daemon=True).start()
    icon = pystray.Icon("Jarvis", ICONS["idle"], "Jarvis: starting", MENU)
    icon.run(setup=refresh)


if __name__ == "__main__":
    main()
