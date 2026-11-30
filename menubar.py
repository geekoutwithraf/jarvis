"""Jarvis menu bar icon. Runs as its own login item (<LAUNCH_LABEL>.menubar) so it stays up
while Jarvis is stopped and can start him again; talks to it over 127.0.0.1:8765.

  ◎  idle      ◉  listening / working      ◎ P  private mode      ◌  Jarvis not running
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request

import rumps

BASE = "http://127.0.0.1:8765"
try:
    from personal import LAUNCH_LABEL as LABEL
except ImportError:
    from personal_example import LAUNCH_LABEL as LABEL
UID = os.getuid()
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def get_state() -> dict | None:
    try:
        with urllib.request.urlopen(f"{BASE}/state", timeout=1) as r:
            return json.loads(r.read())
    except Exception:
        return None


def send(cmd: str) -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(f"{BASE}/cmd", data=cmd.encode(), method="POST"), timeout=2)
    except Exception:
        pass


class JarvisBar(rumps.App):
    def __init__(self) -> None:
        super().__init__("Jarvis", title="◎", quit_button=None)
        self.status = rumps.MenuItem("Starting…")
        self.brain = rumps.MenuItem("")
        self.use1 = rumps.MenuItem("")
        self.use2 = rumps.MenuItem("")
        self.hud = rumps.MenuItem("Show HUD", callback=self.toggle_hud)
        self.private = rumps.MenuItem("Private mode", callback=self.toggle_private)
        self.big = rumps.MenuItem("Full dashboard", callback=self.toggle_big)
        self.start_item = rumps.MenuItem("Start Jarvis", callback=self.start)
        self.restart_item = rumps.MenuItem("Restart Jarvis", callback=self.restart)
        self.stop_item = rumps.MenuItem("Stop Jarvis (until login)", callback=self.stop)
        self.menu = [
            self.status, self.brain, None,
            self.use1, self.use2, None,
            self.hud, self.big, self.private, None,
            rumps.MenuItem("Open today's log", callback=lambda _: send("open_log")),
            self.start_item, self.restart_item, self.stop_item,
        ]
        rumps.Timer(self.refresh, 1.5).start()

    def refresh(self, _=None) -> None:
        _keep_out_of_dock()
        s = get_state()
        if not s:
            self.title = "◌"
            self.status.title = "Jarvis is stopped"
            self._running(False)
            return
        self._running(True)
        st = s.get("state", "idle")
        busy = st in ("listening", "followup", "thinking", "speaking", "confirm")
        self.title = ("◉" if busy else "◎") + (" P" if s.get("private") else "")
        nice = {"idle": "Standing by", "listening": "Listening", "followup": "Listening for a follow-up",
                "thinking": "Thinking", "speaking": "Speaking", "confirm": "Waiting for your yes"}.get(st, st)
        self.status.title = f"{nice} · {s.get('project', '')}"
        self.brain.title = "Private mode: local only" if s.get("private") else "Claude for work · Gemma for quick questions"
        u = s.get("usage") or {}
        if u:
            self.use1.title = f"Last 5 hours: {u.get('pct_5h', 0)}% of ${u.get('budget_5h', 0):.0f} budget"
            self.use2.title = (f"Today: {u.get('claude_today', 0)} Claude · {u.get('local_today', 0)} local · "
                               f"${u.get('cost_today', 0):.2f}")
        self.private.state = 1 if s.get("private") else 0
        self.hud.state = 1 if s.get("hud_visible") else 0
        self.big.state = 1 if s.get("hud_mode") == "big" else 0

    def toggle_hud(self, item) -> None:
        send("hud_hide" if item.state else "hud_show")

    def toggle_big(self, item) -> None:
        try:
            urllib.request.urlopen(urllib.request.Request(f"{BASE}/mode", data=(b"small" if item.state else b"big"),
                                                          method="POST"), timeout=2)
        except Exception:
            pass

    def toggle_private(self, item) -> None:
        send("private_off" if item.state else "private_on")

    def _running(self, on: bool) -> None:
        self.start_item.set_callback(None if on else self.start)
        self.restart_item.set_callback(self.restart if on else None)
        self.stop_item.set_callback(self.stop if on else None)

    def start(self, _) -> None:
        self.status.title = "Starting…"
        subprocess.run(["launchctl", "bootstrap", f"gui/{UID}", PLIST], capture_output=True)  # if it was stopped
        subprocess.Popen(["launchctl", "kickstart", f"gui/{UID}/{LABEL}"])

    def restart(self, _) -> None:
        subprocess.Popen(["launchctl", "kickstart", "-k", f"gui/{UID}/{LABEL}"])

    def stop(self, _) -> None:
        if rumps.alert("Stop Jarvis?", "It stays off until you log in again or run restart.sh.",
                       ok="Stop", cancel="Cancel"):
            subprocess.Popen(["launchctl", "bootout", f"gui/{UID}/{LABEL}"])



def _keep_out_of_dock() -> None:
    """macOS can reset the policy after launch; re-apply it whenever the menu refreshes."""
    try:
        from AppKit import NSApplication
        app = NSApplication.sharedApplication()
        if app.activationPolicy() != 1:
            app.setActivationPolicy_(1)
    except Exception:
        pass


def _hide_dock_icon() -> None:
    """Run as a background helper: no Python icon in the Dock or Cmd-Tab."""
    try:
        from AppKit import NSApplication, NSBundle
        info = NSBundle.mainBundle().infoDictionary()
        if info is not None:
            info["LSUIElement"] = "1"
        NSApplication.sharedApplication().setActivationPolicy_(1)  # 1 = accessory
    except Exception:
        pass


if __name__ == "__main__":
    _hide_dock_icon()
    JarvisBar().run()
