"""Full-screen Jarvis for the iPad (or any tablet or phone on the home Wi-Fi).

https://<mac>.local:8767/#k=<contents of .remote_token>

The tablet records you and plays the answer; this computer does everything else. Browsers only allow the
microphone on a secure page, so this makes its own certificate (the browser warns once; accept it).

GET  /            the page (no private data in it)
Everything below needs the header X-Jarvis-Key:
GET  /big                     the big dashboard (hud/big.html), shown see-through inside the page
GET  /state /sys /weather     what the dashboard shows
POST /note        what the page's microphone is doing, for the log
POST /launch      a dashboard button: opens that app or site on this computer
POST /talk        raw 16 kHz mono int16 audio -> {"id"}
POST /quick       the same as /talk, sent at your first short pause -> {"id"} if it is already a whole question with a ready answer, else {}
POST /hear        the same kind of audio, sent all the time while waiting -> {"wake": true} after "Hey Jarvis"
POST /say         plain text (the Yes / No buttons) -> {"id"}
GET  /job?id=     {"stage": hearing|thinking|voicing|done, "heard", "reply", "voice", "question"}
GET  /voice?id=   the answer as a WAV in Jarvis's voice

Answers come back by asking for the job again and again, so a long Claude task never times out.
"""

from __future__ import annotations

import hmac
import html
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

import numpy as np

import hud_state as H
import plat as P
import remote as R

PORT = 8767
HERE = Path(__file__).resolve().parent
PAGE = HERE / "hud" / "ipad.html"
CERT, KEY = HERE / ".ipad_cert.pem", HERE / ".ipad_key.pem"
MAX_AUDIO = 16000 * 2 * 60   # one minute
JOB_KEEP_SEC = 600
_last_seen = 0.0


def on_screen() -> bool:
    """True while the page is open in front on a tablet (it asks for /state every 0.7 s, and stops when hidden)."""
    return time.time() - _last_seen < 5


def _stay_awake() -> None:
    """A Mac that falls asleep takes the tablet's Jarvis with it, so hold it awake while the page is open."""
    held = None
    while True:
        if on_screen():
            if held is None or held.poll() is not None:
                held = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])   # ends with Jarvis
                print("iPad screen open: keeping this Mac awake", flush=True)
        elif held is not None and time.time() - _last_seen > 60:   # a minute's grace for a page reload
            held.terminate()
            held.wait()
            held = None
            print("iPad screen closed: this Mac may sleep again", flush=True)
        time.sleep(5)


def host() -> str:
    try:
        name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip()
    except OSError:          # not a Mac
        name = ""
    return f"{name or socket.gethostname().split('.')[0]}.local"


def _certificate() -> None:
    """A certificate for this computer's name, remade when the name changes or it is about to expire."""
    ssl_bin = shutil.which("openssl")
    if not ssl_bin:
        raise RuntimeError("openssl not found")
    if CERT.exists() and KEY.exists():
        ok = subprocess.run([ssl_bin, "x509", "-in", str(CERT), "-noout", "-checkend", "604800"],
                            capture_output=True).returncode == 0
        subject = subprocess.run([ssl_bin, "x509", "-in", str(CERT), "-noout", "-subject"],
                                 capture_output=True, text=True).stdout
        if ok and host() in subject:
            return
    KEY.touch(mode=0o600)
    subprocess.run([ssl_bin, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "390",
                    "-keyout", str(KEY), "-out", str(CERT), "-subj", f"/CN={host()}",
                    "-addext", f"subjectAltName=DNS:{host()}",
                    "-addext", "extendedKeyUsage=serverAuth"], check=True, capture_output=True)
    KEY.chmod(0o600)


def version() -> str:
    """Changes when the page or the dashboard changes, so an open tablet knows to load the new one."""
    return str(int(max(PAGE.stat().st_mtime, H.BIG.stat().st_mtime)))


def _dashboard() -> bytes:
    """The Mac's big dashboard, fitted to a tablet: its data comes through the page (which has the key), the rings
    are the talk button, upright screens get the square layout, and your town, sun times and top 3 aren't shown (people film this)."""
    page = H._big_page().decode()
    for old, new in {
        "<head>": "<head><script>window.fetch = (u, o) => parent.hudFetch(u, o);</script>",
        "innerWidth / innerHeight < 1.35": "innerHeight > innerWidth",
        f'<div class="lbl">{html.escape(H._W["city"])}</div>': '<div class="lbl">Weather</div>',
        f'">{html.escape(H._me.DASH_LABEL)}</div>': f'">{html.escape(getattr(H._me, "IPAD_LABEL", H._me.DASH_LABEL))}</div>',
        "<br>Sunrise ${t(d.sunrise[0])} · Sunset ${t(d.sunset[0])}": "",   # sun times hint at where you live
        "translate(${-w / 2}px, ${-h / 2}px)": "translate(${-w / 2}px, 12px)",   # sits at the top, logo below
        "</head>": "<style>#stage { top: env(safe-area-inset-top, 0px) } .grip, #p-hint, .btn, #top3 { display: none !important } #p-core { cursor: pointer }"
                   " * { -webkit-tap-highlight-color: transparent; touch-action: manipulation }</style></head>",
        "</body>": "<script>document.getElementById('p-core').onclick = () => parent.tap();"
                   "addEventListener('pointerup', () => parent.wakeUp());</script></body>",
    }.items():
        if old not in page:
            print(f"iPad dashboard: {old[:40]!r} not found in big.html", flush=True)
        page = page.replace(old, new, 1)
    return page.encode()


def after_name(text: str) -> str:
    """Only what was said to Jarvis: drops other talk that was caught before the last "Hey Jarvis"."""
    rest = re.split(r"\b(?:hey|hi|okay|ok)[\s,]+jarvis\b\W*", text, flags=re.I)[-1].strip()
    return rest or text


class Ear:
    """Listens for "Hey Jarvis" in the sound the tablet sends. Has its own wake model: the model remembers
    the last seconds, so it can't be shared with this computer's microphone."""

    FRAME = 1280          # 80 ms, what openWakeWord expects
    KEEP = 16000 * 22 // 10

    def __init__(self, model, threshold: float, said_hey: Callable[[np.ndarray], tuple[bool, str]]) -> None:
        self.model, self.threshold, self.said_hey = model, threshold, said_hey
        self.lock = threading.Lock()
        self.rest = np.zeros(0, np.int16)
        self.recent = np.zeros(0, np.int16)
        self.last = self.told = 0.0
        self.peak, self.best = 0, 0.0

    def _reset(self) -> None:
        self.model.reset()
        self.rest = self.recent = np.zeros(0, np.int16)

    def hear(self, audio: np.ndarray) -> bool:
        with self.lock:
            if time.time() - self.last > 2:   # it was busy talking or closed: start fresh
                self._reset()
            # when this computer is busy, seconds of sound arrive at once: keep all of it, or the name is cut off
            self.recent = np.concatenate([self.recent[-self.KEEP:], audio])
            audio = np.concatenate([self.rest, audio])
            n = len(audio) // self.FRAME * self.FRAME
            self.rest = audio[n:]
            best = max((self.model.predict(audio[i:i + self.FRAME])["hey_jarvis"] for i in range(0, n, self.FRAME)),
                       default=0.0)
            woke = False
            self.peak, self.best = max(self.peak, int(np.abs(self.recent).max(initial=0))), max(self.best, float(best))
            if time.time() - self.told > 15:   # one line now and then: is the tablet's microphone getting through?
                print(f"iPad mic: loudest {self.peak / 327.68:.0f}%, best wake score {self.best:.2f}", flush=True)
                self.told, self.peak, self.best = time.time(), 0, 0.0
            if best >= self.threshold:
                woke, said = self.said_hey(self.recent.astype(np.float32) / 32768)
                print(f"iPad wake {best:.2f} {'yes' if woke else 'ignored'}: {said}", flush=True)
                self._reset()
            self.last = time.time()
            return woke


def serve(ask: Callable[[str], str], transcribe: Callable[[np.ndarray], str], wav: Callable[[str], bytes],
          ear: Ear, instant: Callable[[str], bool] | None = None,
          prepare: Callable[[str], None] | None = None) -> None:
    _certificate()
    if P.IS_MAC:
        threading.Thread(target=_stay_awake, daemon=True).start()
    key = R.token()
    jobs: dict[str, dict] = {}
    jobs_lock = threading.Lock()

    def start(text: str = "", audio: np.ndarray | None = None) -> str:
        jid = secrets.token_hex(6)
        job = {"t": time.time(), "stage": "hearing", "heard": text, "reply": "", "question": "", "wav": b""}
        with jobs_lock:
            for old in [k for k, j in jobs.items() if time.time() - j["t"] > JOB_KEEP_SEC and j["stage"] == "done"]:
                del jobs[old]
            jobs[jid] = job
        threading.Thread(target=run, args=(job, audio), daemon=True).start()
        return jid

    def run(job: dict, audio: np.ndarray | None) -> None:
        try:
            if audio is not None:
                job["heard"] = after_name(transcribe(audio))
            if not job["heard"]:
                return
            job["stage"] = "thinking"
            if R.busy.acquire(timeout=5):
                try:
                    job["reply"] = ask(job["heard"])
                finally:
                    R.busy.release()
            else:
                job["reply"] = "I'm still working on the last one."
            job["question"] = H.get("question") or ""
            job["stage"] = "voicing"
            try:
                job["wav"] = wav(job["reply"])
            except Exception as e:  # noqa: BLE001 - no voice: the page still shows the words
                print(f"iPad voice failed: {e}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"iPad request failed: {e!r}", flush=True)
            job["reply"] = "Something went wrong on my side. Please try again."
        finally:
            job["t"] = time.time()
            job["stage"] = "done"

    seen: set[str] = set()

    class _Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"   # keep the connection: a new secure handshake per request is slow
        timeout = 90

        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            if code >= 400:
                self.send_header("Connection", "close")   # an unread body would corrupt the next request
                self.close_connection = True
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data) -> None:
            self._send(code, json.dumps(data).encode())

        def _note(self) -> None:   # which page version each device runs, and what it asks for (first time only)
            what = f"{self.client_address[0]} page {self.headers.get('X-Jarvis-Page', 'old')} {self.command} {self.path.split('?')[0]}"
            if what not in seen:
                seen.add(what)
                print(f"iPad: {what}", flush=True)

        def _allowed(self) -> bool:
            self._note()
            if hmac.compare_digest(self.headers.get("X-Jarvis-Key", "").encode(), key.encode()):
                return True
            self._json(401, {"error": "Wrong key."})
            return False

        def do_GET(self):  # noqa: N802
            url = urllib.parse.urlsplit(self.path)
            if url.path == "/":
                self._note()
                page = PAGE.read_text(encoding="utf-8").replace("{{VERSION}}", version())
                return self._send(200, page.encode(), "text/html; charset=utf-8")
            if url.path in ("/bg.jpg", "/logo.png"):
                mine = H.HUD_DIR / f"ipad_{url.path[1:]}"   # your own hud/ipad_bg.jpg and hud/ipad_logo.png, if you add them
                if mine.exists():
                    return self._send(200, mine.read_bytes(), "image/png" if url.path.endswith("png") else "image/jpeg")
                if url.path == "/bg.jpg":
                    return self._send(200, (H.HUD_DIR / "circuit.png").read_bytes(), "image/png")
                return self._json(404, {"error": "No logo."})
            if not self._allowed():
                return None
            if url.path == "/state":
                global _last_seen
                _last_seen = time.time()
                return self._json(200, {k: H.get(k) for k in
                                        ("state", "brain", "project", "private", "question", "usage", "actions")}
                                  | {"history": H.history, "page": version()})
            if url.path == "/big":
                return self._send(200, _dashboard(), "text/html; charset=utf-8")
            if url.path == "/sys":
                return self._json(200, H.system())
            if url.path == "/weather":
                return self._json(200, H.weather())
            job = jobs.get(urllib.parse.parse_qs(url.query).get("id", [""])[0])
            if job and url.path == "/job":
                return self._json(200, {**{k: job[k] for k in ("stage", "heard", "reply", "question")},
                                        "voice": bool(job["wav"])})
            if job and job["wav"] and url.path == "/voice":
                return self._send(200, job["wav"], "audio/wav")
            return self._json(404, {"error": "Not found."})

        def do_POST(self):  # noqa: N802
            if not self._allowed():
                return None
            n = int(self.headers.get("Content-Length") or 0)
            if self.path == "/talk" and 0 < n <= MAX_AUDIO and n % 2 == 0:
                audio = np.frombuffer(self.rfile.read(n), dtype="<i2").astype(np.float32) / 32768
                return self._json(202, {"id": start(audio=audio)})
            if self.path == "/quick" and 0 < n <= MAX_AUDIO and n % 2 == 0:   # don't wait for a longer silence
                audio = np.frombuffer(self.rfile.read(n), dtype="<i2").astype(np.float32) / 32768
                text = after_name(transcribe(audio)) if instant else ""
                if text and instant(text):
                    return self._json(200, {"id": start(text=text)})
                if text and prepare:
                    threading.Thread(target=prepare, args=(text,), daemon=True).start()
                return self._json(200, {})
            if self.path == "/hear" and 0 < n <= MAX_AUDIO and n % 2 == 0:
                return self._json(200, {"wake": ear.hear(np.frombuffer(self.rfile.read(n), dtype="<i2"))})
            if self.path == "/note" and 0 < n <= 300:   # the page says what its microphone is doing
                print(f"iPad says ({self.client_address[0]}): {self.rfile.read(n).decode('utf-8', 'replace')!r}", flush=True)
                return self._json(200, {})
            if self.path == "/launch" and 0 < n <= 100:
                cmd = H.LAUNCH.get(self.rfile.read(n).decode("utf-8", "replace").strip())
                if cmd:
                    P.launch(cmd)
                return self._json(200 if cmd else 404, {})
            if self.path == "/say" and 0 < n <= R.MAX_BODY:
                text = self.rfile.read(n).decode("utf-8", "replace").strip()
                if text:
                    return self._json(202, {"id": start(text=text)})
            return self._json(400, {"error": "Bad request."})

        def log_message(self, *_):
            pass

    class _Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):   # refused certificates, closed tabs: harmless
            pass

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)
    srv = _Server(("0.0.0.0", PORT), _Handler)
    # handshake in the request's own thread, so one stuck device can't block the others
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
