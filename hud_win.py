"""The Jarvis HUD window on Windows: frameless, always on top, draggable, resizable from any edge.

Same pages as on the Mac (hud/hud.html and hud/big.html, served by hud_state.py on :8765); only the
window handling differs. Windows can't show a see-through window, so the dashboard draws its own
background (config HUD_BG "clear" becomes "depth" here, see hud_state._bg).

Frames are in Windows screen pixels, [x, top, width, height], remembered in logs/hud_pos_win.json.
personal.py HUD_HOME uses the same units on Windows.
"""
import ctypes
import json
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

import webview

BASE = "http://127.0.0.1:8765"
W, H = 300, 490                 # first-run compact size (logical pixels)
BIG_W, BIG_H = 1280, 720        # first-run dashboard size
BIG_AT = 640                    # wider than this (logical pixels) shows the dashboard
MIN_W, MIN_H = 240, 380
LOGS = Path(__file__).resolve().parent / "logs"
POS_FILE = LOGS / "hud_pos_win.json"
HOME_FILE = LOGS / "hud_home_win.json"

user32 = ctypes.windll.user32
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE
SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010

try:
    from personal import HUD_HOME as HOME
except ImportError:
    HOME = None
try:                                   # a size set by dragging an edge beats personal.py
    _h = json.loads(HOME_FILE.read_text())
    HOME = (_h[0], [int(v) for v in _h[1]])
except Exception:
    pass

_hwnd = 0
_drag: dict = {}


# ---------------------------------------------------------------- Win32 helpers (screen pixels)
def _rect() -> list:
    r = wintypes.RECT()
    user32.GetWindowRect(_hwnd, ctypes.byref(r))
    return [r.left, r.top, r.right - r.left, r.bottom - r.top]


def _set(fr: list) -> None:
    x, y, w, h = (int(v) for v in fr)
    user32.SetWindowPos(_hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE)


def _cursor() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _mouse_down() -> bool:
    return bool(user32.GetAsyncKeyState(0x01) & 0x8000)


def _scale() -> float:
    try:
        return (user32.GetDpiForWindow(_hwnd) or 96) / 96
    except Exception:
        return 1.0


def _work_area() -> list:
    r = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)   # SPI_GETWORKAREA, main screen
    return [r.left, r.top, r.right - r.left, r.bottom - r.top]


def _on_screen(fr: list) -> bool:
    return bool(user32.MonitorFromPoint(wintypes.POINT(int(fr[0]) + 20, int(fr[1]) + 20), 0))  # 0 = NULL if off


# ---------------------------------------------------------------- remembered frames
def _frames() -> dict:
    try:
        return json.loads(POS_FILE.read_text())
    except Exception:
        return {}


def _save(mode: str, fr: list) -> None:
    d = _frames()
    d[mode] = fr
    d["last"] = mode
    LOGS.mkdir(exist_ok=True)
    POS_FILE.write_text(json.dumps(d))


def _keep_home(fr: list) -> None:
    global HOME
    HOME = (HOME[0] if HOME else "big", fr)
    try:
        HOME_FILE.write_text(json.dumps(list(HOME)))
    except OSError:
        pass


def _target(mode: str) -> list:
    fr = _frames().get(mode)
    if fr and _on_screen(fr):
        return fr
    x, y, w, h = _work_area()
    s = _scale()
    if mode == "big":
        bw, bh = min(BIG_W * s, w), min(BIG_H * s, h)
        return [x + (w - bw) / 2, y + (h - bh) / 2, bw, bh]
    return [x + w - W * s - 24, y + 24, W * s, H * s]


def _post_mode(mode: str) -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(f"{BASE}/mode", data=mode.encode(), method="POST"), timeout=2)
    except Exception:
        pass


# ---------------------------------------------------------------- page -> Python
class Api:
    def command(self, cmd: str) -> None:
        if cmd == "hide":
            win.minimize()
        elif cmd in ("big", "small"):
            _post_mode(cmd)

    # edge / corner resizing (the page's grips call these while the mouse is down)
    def edge_start(self, edge: str) -> None:
        x, y, w, h = _rect()
        mx, my = _cursor()
        _drag.update(edge=edge, x=x, y=y, w=w, h=h, mx=mx, my=my)

    def edge_move(self) -> bool:
        if not _drag:
            return False
        if not _mouse_down():                       # released, even outside the window
            _drag.clear()
            _keep_home(_rect())
            return False
        mx, my = _cursor()
        dx, dy = mx - _drag["mx"], my - _drag["my"]
        e, x, y, w, h = _drag["edge"], _drag["x"], _drag["y"], _drag["w"], _drag["h"]
        s = _scale()
        if "e" in e:
            w = max(MIN_W * s, _drag["w"] + dx)
        if "w" in e:
            w = max(MIN_W * s, _drag["w"] - dx)
            x = _drag["x"] + _drag["w"] - w
        if "s" in e:                                # Windows y grows downward
            h = max(MIN_H * s, _drag["h"] + dy)
        if "n" in e:
            h = max(MIN_H * s, _drag["h"] - dy)
            y = _drag["y"] + _drag["h"] - h
        _set([x, y, w, h])
        return True

    def edge_end(self) -> None:
        _drag.clear()


def _alive(timeout: float = 3.0) -> bool:
    import threading
    out = []
    t = threading.Thread(target=lambda: out.append(win.evaluate_js("1+1")), daemon=True)
    t.start()
    t.join(timeout)
    return bool(out) and out[0] == 2


def _wait_for_server(limit: float = 20) -> None:
    end = time.time() + limit
    while time.time() < end:
        try:
            urllib.request.urlopen(f"{BASE}/state", timeout=1)
            return
        except Exception:
            time.sleep(0.3)


# ---------------------------------------------------------------- placement loop
def place() -> None:
    global _hwnd
    try:
        win.events.shown.wait(15)
        _hwnd = win.native.Handle.ToInt32()
        start = HOME[0] if HOME else _frames().get("last", "small")
        if start not in ("small", "big"):
            start = "small"
        if HOME and _on_screen(HOME[1]):
            _save(start, HOME[1])
        _set(_target(start))
        page = "big" if _target(start)[2] / _scale() >= BIG_AT else "small"
        win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")
        _post_mode(start)

        mode, last, tick, reloaded = start, None, 0, 0
        while True:
            time.sleep(0.25)
            tick += 1
            try:
                with urllib.request.urlopen(f"{BASE}/state", timeout=1) as r:
                    st = json.loads(r.read())
            except Exception:
                continue
            want = st.get("hud_mode", "small")
            if want != mode and not _drag:           # maximize / minimize asked for
                mode = want
                _set(_target(mode))
                time.sleep(0.35)
            cur = _rect()
            layout = "big" if cur[2] / _scale() >= BIG_AT else "small"
            if layout != page:
                page = layout
                win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")
                if layout != mode:
                    mode = layout
                    _post_mode(mode)
            if tick > 40 and time.time() - st.get("hud_beat", 0) > 7 and tick - reloaded > 40:
                reloaded = tick
                if not _alive():
                    print(time.strftime("[%H:%M:%S]"), "HUD page dead; reloading", flush=True)
                    win.load_url(f"{BASE}/big" if page == "big" else f"{BASE}/")
            if cur != last and not _drag and tick % 4 == 0:
                if last is not None:
                    _save(mode, cur)
                last = cur
    except Exception as e:  # noqa: BLE001
        print("HUD place failed:", e, flush=True)


_wait_for_server()
win = webview.create_window(
    "Jarvis", f"{BASE}/", width=W, height=H, frameless=True, easy_drag=True, on_top=True,
    background_color="#02080f", js_api=Api(), min_size=(MIN_W, MIN_H),
)
webview.start(place)
