"""The Jarvis HUD window: frameless, always on top, draggable, resizable from any edge.

Started automatically by jarvis.py. Shows http://127.0.0.1:8765 (served by hud_state.py).
Narrow window = the compact dial (hud.html). Drag it wider than BIG_AT = the dashboard (big.html).
"Maximize" / "minimize" (voice, double-click, Esc, menu) jump between the last big and small frames.
Frames are remembered in logs/hud_pos.json.
"""

import json
import time
import urllib.request
from pathlib import Path

import webview

BASE = "http://127.0.0.1:8765"
W, H = 300, 490                 # first-run compact size
BIG_W, BIG_H = 1280, 720        # first-run dashboard size
# Your chosen spot, from personal.py HUD_HOME: ("big" | "small", [x, top, width, height]) in AppKit points.
# Every start opens there while that screen is plugged in. None = open where it was last left.
try:
    from personal import HUD_HOME as HOME
except ImportError:
    HOME = None
BIG_AT = 640                    # wider than this shows the dashboard
MIN_W, MIN_H = 240, 380
POS_FILE = Path(__file__).resolve().parent / "logs" / "hud_pos.json"

_drag: dict = {}


def _frames() -> dict:
    try:
        d = json.loads(POS_FILE.read_text())
        if isinstance(d, list):                  # old format: small top-left only
            d = {"small": [d[0], d[1], W, H]}
        return d
    except Exception:
        return {}


def _save(mode: str, fr: list) -> None:
    d = _frames()
    d[mode] = fr
    d["last"] = mode                         # reopen in whatever mode he left it
    POS_FILE.parent.mkdir(exist_ok=True)
    POS_FILE.write_text(json.dumps(d))


def _post_mode(mode: str) -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(f"{BASE}/mode", data=mode.encode(), method="POST"), timeout=2)
    except Exception:
        pass


class Api:
    def command(self, cmd: str) -> None:
        if cmd == "hide":
            win.minimize()
        elif cmd in ("big", "small"):
            _post_mode(cmd)

    # ---- edge / corner resizing (the page's grips call these while the mouse is down)
    def edge_start(self, edge: str) -> None:
        from AppKit import NSEvent
        f = win.native.frame()
        m = NSEvent.mouseLocation()
        _drag.update(edge=edge, x=f.origin.x, y=f.origin.y, w=f.size.width, h=f.size.height, mx=m.x, my=m.y)

    def edge_move(self) -> bool:
        from AppKit import NSEvent, NSMakeRect
        from PyObjCTools import AppHelper
        if not _drag:
            return False
        if NSEvent.pressedMouseButtons() == 0:   # released (even outside the window)
            _drag.clear()
            return False
        m = NSEvent.mouseLocation()
        dx, dy = m.x - _drag["mx"], m.y - _drag["my"]
        e, x, y, w, h = _drag["edge"], _drag["x"], _drag["y"], _drag["w"], _drag["h"]
        if "e" in e:
            w = max(MIN_W, _drag["w"] + dx)
        if "w" in e:
            w = max(MIN_W, _drag["w"] - dx)
            x = _drag["x"] + _drag["w"] - w
        if "n" in e:                              # AppKit y grows upward: top edge = y + h
            h = max(MIN_H, _drag["h"] + dy)
        if "s" in e:
            h = max(MIN_H, _drag["h"] - dy)
            y = _drag["y"] + _drag["h"] - h
        AppHelper.callAfter(lambda: win.native.setFrame_display_(NSMakeRect(x, y, w, h), True))
        return True

    def edge_end(self) -> None:
        _drag.clear()


def _alive(timeout: float = 3.0) -> bool:
    """Does the page still answer? (A throttled page skips heartbeats but is fine.)"""
    import threading
    out = []
    t = threading.Thread(target=lambda: out.append(win.evaluate_js("1+1")), daemon=True)
    t.start()
    t.join(timeout)
    return bool(out) and out[0] == 2


def _no_nap() -> None:
    """Keep macOS from napping/throttling this process (the HUD must keep drawing)."""
    try:
        from Foundation import NSProcessInfo
        global _activity
        _activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            0x00FFFFFF & ~(1 << 20) | 0xFF00000000, "Jarvis HUD is always visible")
    except Exception as e:  # noqa: BLE001
        print("no_nap failed:", e, flush=True)


def place() -> None:
    """Open where it was last left, follow maximize/minimize, switch layouts by width,
    and remember every frame he drags or resizes it to."""
    try:
        from PyObjCTools import AppHelper as _AH
        _AH.callAfter(_hide_dock_icon)
    except Exception:
        pass
    try:
        from AppKit import NSMakeRect, NSScreen, NSWindowCollectionBehaviorCanJoinAllSpaces
        from PyObjCTools import AppHelper

        def _on_screen(fr) -> bool:
            x, top = fr[0], fr[1]
            return any(sc.frame().origin.x <= x < sc.frame().origin.x + sc.frame().size.width and
                       sc.frame().origin.y < top <= sc.frame().origin.y + sc.frame().size.height
                       for sc in NSScreen.screens())

        def _target(mode: str) -> list:
            fr = _frames().get(mode)
            if fr and _on_screen(fr):
                return fr
            main = NSScreen.screens()[0].visibleFrame()    # screens()[0] = menu-bar display
            if mode == "big":
                return [main.origin.x + (main.size.width - BIG_W) / 2,
                        main.origin.y + (main.size.height + BIG_H) / 2, BIG_W, BIG_H]
            return [main.origin.x + main.size.width - W - 24, main.origin.y + main.size.height - 24, W, H]

        def _apply(fr, animate=False):
            x, top, w, h = fr
            win.native.setFrame_display_animate_(NSMakeRect(x, top - h, w, h), True, animate)

        def _current() -> list:
            f = win.native.frame()
            return [round(f.origin.x), round(f.origin.y + f.size.height), round(f.size.width), round(f.size.height)]

        def _first():
            win.native.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
            _apply(_target(start))

        start = HOME[0] if HOME else "small"
        if HOME and _on_screen(HOME[1]):                  # home screen plugged in: always start there
            _save(start, HOME[1])
        else:
            start = _frames().get("last", "small")
            if start not in ("small", "big"):
                start = "small"
        for _ in range(3):           # macOS may re-place a brand-new window once; settle it
            AppHelper.callAfter(_first)
            time.sleep(0.7)
        page = "big" if _target(start)[2] >= BIG_AT else "small"
        win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")   # page loaded before the server was ready stays blank
        _post_mode(start)

        def _sig() -> tuple:
            return tuple(sorted((round(sc.frame().origin.x), round(sc.frame().origin.y)) for sc in NSScreen.screens()))

        mode, last, tick, reloaded = start, None, 0, 0
        screens = _sig()
        ontop = False
        ONTOP_FLAG = Path(__file__).resolve().parent / "logs" / "hud_on_top"   # exists = float above all windows (recordings)
        while True:
            time.sleep(0.25)
            tick += 1
            if tick % 4 == 0 and ONTOP_FLAG.exists() != ontop:
                ontop = not ontop
                AppHelper.callAfter(lambda up=ontop: (win.native.setLevel_(1000 if up else 0),
                                                      win.native.orderFrontRegardless()))
            # monitors woke after login (or were re-plugged): go back home once they're all there
            if tick % 8 == 0 and _sig() != screens:
                time.sleep(2)                     # let macOS finish arranging
                screens = _sig()
                if HOME and _on_screen(HOME[1]):
                    print(time.strftime("[%H:%M:%S]"), "screens changed; moving HUD home", flush=True)
                    _save(HOME[0], HOME[1])
                    mode = HOME[0]
                    AppHelper.callAfter(lambda: _apply(HOME[1]))
                    _post_mode(mode)
                    time.sleep(0.5)
            try:
                with urllib.request.urlopen(f"{BASE}/state", timeout=1) as r:
                    st = json.loads(r.read())
            except Exception:
                continue
            want = st.get("hud_mode", "small")
            if want != mode and not _drag:           # maximize / minimize asked for
                mode = want
                AppHelper.callAfter(lambda m=mode: _apply(_target(m), True))
                time.sleep(0.35)
            cur = _current()
            # layout follows the width (so dragging an edge wide turns it into the dashboard)
            layout = "big" if cur[2] >= BIG_AT else "small"
            if layout != page:
                page = layout
                win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")
                if layout != mode:
                    mode = layout
                    _post_mode(mode)
            # page went quiet (blank window): reload it
            if tick > 40 and time.time() - st.get("hud_beat", 0) > 7 and tick - reloaded > 40:
                reloaded = tick
                if _alive():                      # just throttled by macOS, not dead: a reload would blink
                    continue
                print(time.strftime("[%H:%M:%S]"), "HUD page dead; reloading", flush=True)
                win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")
            if cur != last and not _drag and tick % 4 == 0:
                if last is not None:
                    _save(mode, cur)
                last = cur
    except Exception as e:  # noqa: BLE001
        print("HUD place failed:", e, flush=True)


def _wait_for_server(limit: float = 20) -> None:
    end = time.time() + limit
    while time.time() < end:
        try:
            urllib.request.urlopen(f"{BASE}/state", timeout=1)
            return
        except Exception:
            time.sleep(0.3)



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


_hide_dock_icon()
_wait_for_server()
win = webview.create_window(
    "Jarvis", "http://127.0.0.1:8765/", width=W, height=H, frameless=True, easy_drag=True,
    on_top=True, transparent=True, background_color="#000000", js_api=Api(), resizable=False,
    min_size=(MIN_W, MIN_H),
)
_no_nap()
webview.start(place)
