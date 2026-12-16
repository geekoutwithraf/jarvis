"""Ask Jarvis from the iPad (or any device on the home Wi-Fi).

POST http://<mac>.local:8766/ask
  header  X-Jarvis-Key: <contents of .remote_token>
  body    the request as plain text (or JSON {"text": "..."})
-> 200, plain-text reply (what Jarvis would have said out loud)
POST /ask.wav is the same, but the reply is a WAV in Jarvis's own voice (errors too, so you hear them).

The reply is NOT spoken on the Mac; the iPad shortcut plays it.
Same rules as voice: risky things come back as a question; send "yes" as the next request.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

PORT = 8766
TOKEN_FILE = Path(__file__).resolve().parent / ".remote_token"
MAX_BODY = 4000
busy = threading.Lock()   # one iPad request at a time (shared with ipad.py)


def token() -> str:
    if not TOKEN_FILE.exists():
        TOKEN_FILE.write_text(secrets.token_hex(12) + "\n")
        TOKEN_FILE.chmod(0o600)
    return TOKEN_FILE.read_text().strip()


def serve(ask: Callable[[str], str], wav: Callable[[str], bytes]) -> None:
    key = token()

    class _H(BaseHTTPRequestHandler):
        def _send(self, code: int, text: str) -> None:
            body, kind = text.encode(), "text/plain; charset=utf-8"
            if self.path.startswith("/ask.wav") and code != 401:
                try:
                    body, kind = wav(text), "audio/wav"
                except Exception as e:  # noqa: BLE001 - no voice: send the words instead
                    print(f"iPad voice failed: {e}", flush=True)
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):  # noqa: N802 - quick "is it up?" check from Safari
            self._send(200 if self.path.startswith("/ping") else 404, "Jarvis is here.")

        def do_POST(self):  # noqa: N802
            if not self.path.startswith("/ask"):
                return self._send(404, "Not found.")
            if not hmac.compare_digest(self.headers.get("X-Jarvis-Key", ""), key):
                return self._send(401, "Wrong key.")
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(400, "Say something first.")
            raw = self.rfile.read(n).decode("utf-8", "replace").strip()
            try:
                text = str(json.loads(raw).get("text", "")).strip()
            except (ValueError, AttributeError):
                text = raw
            if not text:
                return self._send(400, "Say something first.")
            if not busy.acquire(timeout=5):
                return self._send(429, "I'm still working on the last one.")
            try:
                self._send(200, ask(text) or "Done.")
            finally:
                busy.release()

        def log_message(self, *_):
            pass

    srv = ThreadingHTTPServer(("0.0.0.0", PORT), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
