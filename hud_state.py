"""Live state for the HUD: jarvis.py writes it, a tiny local web server serves it.

GET /        -> hud/hud.html
GET /state   -> {"state", "level", "brain", "project", "private", "heard", "reply", "question"}
Only listens on 127.0.0.1.
"""

from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import place
import plat as P

PORT = 8765
HUD_DIR = Path(__file__).resolve().parent / "hud"
HTML = HUD_DIR / "hud.html"
BIG = HUD_DIR / "big.html"
try:
    import personal as _me
except ImportError:
    import personal_example as _me
_W = _me.WEATHER
city_missing = False   # True when the city in personal.py could not be found


def _weather_url() -> str | None:
    global city_missing
    w = place.resolve(_W)
    city_missing = w is None
    if not w:
        return None
    return (f"https://api.open-meteo.com/v1/forecast?latitude={w['lat']}&longitude={w['lon']}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"
            f"&temperature_unit={w['units']}&wind_speed_unit=mph"
            f"&timezone={urllib.parse.quote(w['timezone'], safe='')}&forecast_days=7")


# Launch buttons on the big dashboard (personal.py LAUNCHERS). Fixed list: the page can only ask for these by name.
LAUNCH = {key: [str(Path(a).expanduser()) if a.startswith("~") else a for a in cmd]
          for row in _me.LAUNCHERS for key, _label, cmd in row}


def _big_page() -> bytes:
    """hud/big.html with your launch buttons, city and label filled in."""
    import html
    rows = ["".join(f"<a onclick=\"go('{k}')\">{html.escape(label)}</a>" for k, label, _ in row)
            for row in _me.LAUNCHERS] + ["", ""]
    page = BIG.read_text()
    for key, val in {"{{LAUNCH_1}}": rows[0], "{{LAUNCH_2}}": rows[1], "{{CITY}}": html.escape(_W["city"]),
                     "{{DASH_LABEL}}": html.escape(_me.DASH_LABEL)}.items():
        page = page.replace(key, val)
    return page.encode()

_lock = threading.Lock()
commands: "queue.Queue[str]" = queue.Queue()  # from the menu bar icon
_state = {"state": "idle", "level": 0.0, "brain": "", "project": "projects", "private": False,
          "heard": "", "reply": "", "question": "", "hud_mode": "small"}
history: list[dict] = []   # last few exchanges for the big dashboard


def set(**kw) -> None:  # noqa: A001 - hud_state.set(state="thinking")
    with _lock:
        for k in ("heard", "reply"):
            if kw.get(k) and kw[k] != _state.get(k):
                history.append({"who": "you" if k == "heard" else "jarvis", "text": kw[k],
                                "t": P.now_str("%-I:%M")})
                del history[:-8]
        _state.update(kw)


# ---------------------------------------------------------------- system + weather for the big view
_net = {"t": 0.0, "sent": 0, "recv": 0, "up": 0.0, "down": 0.0}
_weather = {"t": 0.0, "data": None}


def system() -> dict:
    import psutil
    now = time.time()
    nics = psutil.net_io_counters(pernic=True)
    class io:  # noqa: N801 - real interfaces only (loopback counts every byte twice)
        bytes_sent = sum(v.bytes_sent for k, v in nics.items() if not k.startswith(("lo", "utun", "awdl", "llw", "bridge", "gif", "stf", "anpi", "ap")))
        bytes_recv = sum(v.bytes_recv for k, v in nics.items() if not k.startswith(("lo", "utun", "awdl", "llw", "bridge", "gif", "stf", "anpi", "ap")))
    if _net["t"]:
        dt = max(0.1, now - _net["t"])
        _net["up"], _net["down"] = (io.bytes_sent - _net["sent"]) / dt, (io.bytes_recv - _net["recv"]) / dt
    _net.update(t=now, sent=io.bytes_sent, recv=io.bytes_recv)
    vm, sw, disk = psutil.virtual_memory(), psutil.swap_memory(), psutil.disk_usage(Path.home().anchor or "/")
    bat = psutil.sensors_battery()
    return {
        "cpu": psutil.cpu_percent(None), "cores": psutil.cpu_count(),
        "ram": vm.percent, "ram_used": vm.used / 2**30, "ram_total": vm.total / 2**30,
        "swap": sw.percent, "disk": disk.percent, "disk_free": disk.free / 2**30, "disk_total": disk.total / 2**30,
        "battery": bat.percent if bat else None, "plugged": bat.power_plugged if bat else True,
        "uptime": now - psutil.boot_time(), "up": _net["up"], "down": _net["down"],
        "procs": len(psutil.pids()),
    }


def weather() -> dict | None:
    if time.time() - _weather["t"] > 900 or not _weather["data"]:
        try:
            url = _weather_url()
            if not url:
                raise LookupError("city not found")
            with urllib.request.urlopen(url, timeout=6) as r:
                _weather["data"] = json.loads(r.read())
            _weather["t"] = time.time()
        except Exception:
            _weather["t"] = time.time() - 840   # retry in a minute
    return _weather["data"]


def _bg() -> str:
    """config.HUD_BG, re-read each time so changing it takes effect without a restart."""
    try:
        import re
        m = re.search(r"^HUD_BG\s*=\s*[\"'](\w+)", (Path(__file__).parent / "config.py").read_text(), re.M)
        bg = m.group(1) if m else "dark"
        # Windows windows can't be see-through, and the live wallpaper is Mac only: use the depth tunnel.
        return "depth" if P.IS_WIN and bg in ("clear", "live") else bg
    except Exception:
        return "dark"


def get(key: str):
    with _lock:
        return _state.get(key)


class _H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/state"):
            with _lock:
                body = json.dumps({**_state, "history": history, "bg": _bg()}).encode()
            ctype = "application/json"
        elif self.path.startswith("/beat"):      # the HUD page says "I'm drawing" every 2 s
            set(hud_beat=time.time())
            body, ctype = b"{}", "application/json"
        elif self.path.startswith("/sys"):
            body, ctype = json.dumps(system()).encode(), "application/json"
        elif self.path.startswith("/weather"):
            body, ctype = json.dumps(weather()).encode(), "application/json"
        elif self.path in ("/", "/index.html"):
            body, ctype = HTML.read_bytes(), "text/html; charset=utf-8"
        elif self.path.startswith("/live/"):           # live wallpaper assets (hud/live/*)
            f = (HUD_DIR / "live" / Path(self.path.split("?")[0]).name)
            if not f.is_file():
                self.send_error(404)
                return
            ctype = {".png": "image/png", ".json": "application/json", ".js": "text/javascript"}.get(f.suffix, "application/octet-stream")
            body = f.read_bytes()
        elif self.path.startswith("/circuit.png"):
            body, ctype = (HUD_DIR / "circuit.png").read_bytes(), "image/png"
        elif self.path.startswith("/depth.png") and (HUD_DIR / "depth.png").exists():
            body, ctype = (HUD_DIR / "depth.png").read_bytes(), "image/png"
        elif self.path.startswith("/big"):
            body, ctype = _big_page(), "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):   # page reloaded mid-request; harmless
            pass

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        if self.path.startswith("/mode"):          # "big" / "small" (hud.py follows it)
            mode = self.rfile.read(n).decode().strip()
            if mode in ("big", "small"):
                set(hud_mode=mode)
            self.send_response(204)
            self.end_headers()
            return
        if self.path.startswith("/launch"):
            cmd = LAUNCH.get(self.rfile.read(n).decode().strip())
            if cmd:
                P.launch(cmd)
            self.send_response(204 if cmd else 404)
            self.end_headers()
            return
        if self.path.startswith("/cmd"):
            commands.put(self.rfile.read(n).decode()[:40])
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)

    def log_message(self, *_):
        pass


def serve() -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
