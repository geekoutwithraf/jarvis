"""Live wallpaper: the dashboard + an animated circuit background, pinned to the desktop of every screen.

Each screen gets a borderless window at desktop level (behind icons and every app window), ignoring the
mouse, on all Spaces. Content = http://127.0.0.1:8765/big laid out like the still wallpapers
(wallpapers/dashboard_wallpaper.py: same layouts, fixed date/clock/stats) plus hud/live/live.js.

Needs Jarvis running (hud_state server). Started by jarvis.py when config.LIVE_WALLPAPER is True.
Run by hand:  .venv/bin/python live_wallpaper.py      Stop: pkill -f live_wallpaper.py
Rebuild the background art:  /opt/homebrew/bin/python3.13 wallpapers/live_assets.py
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import webview

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "wallpapers"))
import dashboard_wallpaper as DW  # noqa: E402

BASE = "http://127.0.0.1:8765"


def _wait_for_server(limit: float = 60) -> None:
    end = time.time() + limit
    while time.time() < end:
        try:
            urllib.request.urlopen(f"{BASE}/state", timeout=1)
            return
        except Exception:
            time.sleep(0.5)


def _prelude() -> str:
    """Freeze the date, pin the chosen stats, and keep these windows out of the HUD's heartbeat."""
    return f"""(() => {{
  const FIX = new Date({json.dumps(DW.DATE)}).getTime(), RD = Date;
  if ({json.dumps(bool(DW.DATE))}) {{
    window.Date = class extends RD {{ constructor(...a) {{ a.length ? super(...a) : super(FIX); }} static now() {{ return FIX; }} }};
  }}
  // the CSS drop-shadow glow on every canvas is the expensive part; a lighter one-pass glow looks the same here
  const st = document.createElement('style');
  st.textContent = 'canvas{{filter:saturate(1.6) brightness(1.25) drop-shadow(0 0 6px #00d6ff) !important}}';
  document.head.append(st);
  // wallpaper doesn't need 60 fps: cap every animation at ~20 fps to save CPU/GPU
  const raf = window.requestAnimationFrame.bind(window); let lastF = 0;
  window.requestAnimationFrame = (cb) => raf(function tick(t) {{ if (t - lastF < 66) return raf(tick); lastF = t; cb(t); }});
  const STATS = {json.dumps(DW.STATS or {})}, of = window.fetch.bind(window);
  window.fetch = async (u, o) => {{
    const url = String(u);
    if (url.startsWith('/beat')) return new Response('{{}}');
    const r = await of(u, o);
    if (url.startsWith('/sys')) {{ const d = await r.json(); Object.assign(d, STATS); return new Response(JSON.stringify(d)); }}
    return r;
  }};
}})();"""


def _inject(win, name: str) -> None:
    L = DW.LAYOUTS[name]
    sk = lambda d: {str(k): v for k, v in d.items()}  # noqa: E731
    w, h, _ = DW.SCREENS[name]
    vh = 1 - DW.RESERVE_BOTTOM.get(name, 0)
    args = [L["stage"][0], L["stage"][1], sk(L["pos"]), sk(L["sizes"]), sk(L.get("scale", {})),
            L.get("hide", []), DW.LOG, DW.CLOCK, True, vh, DW.HIDE_LAUNCHERS]
    dow = ""
    if DW.DOW:
        dow = (f"{{const el=document.getElementById('dow'); el.id='dow-wall'; el.textContent={json.dumps(DW.DOW)};"
               "const d=document.createElement('div'); d.id='dow'; d.hidden=true; document.body.append(d);}")
    live_js = (HERE / "hud" / "live" / "live.js").read_text()
    win.evaluate_js(_prelude())
    win.evaluate_js(f"({DW.JS})({json.dumps(args)}); {dow}")
    win.evaluate_js(live_js + f"\nwindow.__liveOK = false; startLive({json.dumps(name)});")


def _drawn(win) -> bool:
    """True if this window's page loaded and the live layer was injected (blank windows never answer)."""
    import threading
    res = []
    t = threading.Thread(target=lambda: res.append(win.evaluate_js("window.__liveOK === true && !!document.getElementById('live-bg')")), daemon=True)
    t.start()
    t.join(5)
    return bool(res and res[0])


def _watchdog(wins: dict) -> None:
    """After a reboot a window can come up blank (page never draws). Reload any that aren't drawn."""
    time.sleep(30)
    while True:
        for name, win in wins.items():
            if not _drawn(win):
                print(f"[live] {name} wallpaper blank; reloading", flush=True)
                try:
                    win.load_url(f"{BASE}/big")   # 'loaded' fires again and re-injects
                except Exception as e:
                    print(f"[live] reload failed: {e}", flush=True)
        time.sleep(60)


def _screens() -> dict:
    """screen name -> NSScreen, matched by size."""
    from AppKit import NSScreen
    out = {}
    for sc in NSScreen.screens():
        f = sc.frame()
        for name, (w, h, _) in DW.SCREENS.items():
            if abs(f.size.width - w) < 2 and abs(f.size.height - h) < 2:
                out[name] = sc
    return out


def _screen_sig() -> tuple:
    from AppKit import NSScreen
    return tuple(sorted((round(sc.frame().origin.x), round(sc.frame().origin.y),
                         round(sc.frame().size.width), round(sc.frame().size.height)) for sc in NSScreen.screens()))


def _watch_screens() -> None:
    """Monitors can wake after login (or get unplugged). When the set of screens changes,
    restart this process so every screen gets its own wallpaper again."""
    import os
    first = _screen_sig()
    while True:
        time.sleep(5)
        now = _screen_sig()
        if now != first:
            time.sleep(3)                      # let macOS finish arranging
            print(f"[live] screens changed ({len(first)} -> {len(_screen_sig())}); restarting", flush=True)
            os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])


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


def main() -> None:
    _hide_dock_icon()
    _wait_for_server()
    if not (HERE / "hud" / "live" / "portrait.json").exists():
        import subprocess
        subprocess.run(["/opt/homebrew/bin/python3.13", str(HERE / "wallpapers" / "live_assets.py")], check=False)
    screens = _screens()
    wins = {}
    for name in screens:
        win = webview.create_window(f"Jarvis wallpaper {name}", f"{BASE}/big", frameless=True, focus=False,
                                    resizable=False, background_color="#00060c", width=400, height=300)
        win.events.loaded += (lambda w=win, n=name: _inject(w, n))
        wins[name] = win

    def pin():
        from AppKit import NSWindowCollectionBehaviorCanJoinAllSpaces as ALL
        from AppKit import NSWindowCollectionBehaviorIgnoresCycle as NOCYCLE
        from AppKit import NSWindowCollectionBehaviorStationary as STAT
        from PyObjCTools import AppHelper
        from Quartz import CGWindowLevelForKey, kCGDesktopWindowLevelKey

        def apply():
            _hide_dock_icon()
            for name, win in wins.items():
                nw = win.native
                nw.setLevel_(CGWindowLevelForKey(kCGDesktopWindowLevelKey))
                nw.setIgnoresMouseEvents_(True)
                nw.setCollectionBehavior_(ALL | STAT | NOCYCLE)
                nw.setHasShadow_(False)
                nw.setStyleMask_(0)                      # truly borderless: macOS stops nudging it below the menu bar
                nw.setFrame_display_(screens[name].frame(), True)
        import threading
        threading.Thread(target=_watch_screens, daemon=True).start()
        for _ in range(3):  # macOS may re-place new windows once; settle them
            AppHelper.callAfter(apply)
            time.sleep(0.8)
        _watchdog(wins)

    try:
        from Foundation import NSProcessInfo  # keep animating: no App Nap
        global _activity
        _activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            0x00FFFFFF & ~(1 << 20), "Jarvis live wallpaper")
    except Exception:
        pass
    webview.start(pin)


if __name__ == "__main__":
    main()
