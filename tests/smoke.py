"""End-to-end check without a microphone: Jarvis's own voice says "Hey Jarvis, what time is it?",
then that audio goes through the wake word and speech to text, exactly like mic frames would.

    python -X utf8 tests/smoke.py            (from the jarvis folder, after install)
Exits non-zero on any failure. Used by .github/workflows/windows.yml on a Windows runner.
"""
from __future__ import annotations

import datetime as dt
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

import plat  # noqa: E402

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)
    if not ok:
        fails.append(name)


print(f"platform: {sys.platform}, python {sys.version.split()[0]}")

# 1. every module imports
import importlib  # noqa: E402
for mod in ("config", "stt", "tts", "hud_state", "local_brain", "scheduler", "briefing", "mac_calendar",
            "actions", "place", "weather", "usage", "remote", "ipad", "jarvis"):
    try:
        importlib.import_module(mod)
        check(f"import {mod}", True)
    except Exception as e:  # noqa: BLE001
        check(f"import {mod}", False, repr(e))

import config as C  # noqa: E402

# 2. small platform helpers
check("time format", plat.ftime(dt.datetime(2026, 1, 5, 9, 7), "%-I:%M %p, %B %-d") == "9:07 AM, January 5")
check("claude prompt has the right open command",
      ("open_tool.py" in C.VOICE_SYSTEM_PROMPT) == plat.IS_WIN and "\\" not in C.PY)
import mac_calendar as MC  # noqa: E402
check("calendar degrades gracefully", isinstance(MC.briefing_text(), str))
shot = ROOT / "logs" / "smoke_screen.png"
shot.parent.mkdir(exist_ok=True)
check("screenshot", plat.screenshot(shot), str(shot))
try:
    plat.chime("done")
    check("chime", True)
except Exception as e:  # noqa: BLE001
    check("chime", False, repr(e))

# 3. Kokoro speaks the test sentence
import tts  # noqa: E402
k = tts._engine()
audio24, sr = k.create("Hey Jarvis! ... What time is it?", voice=C.KOKORO_VOICE, speed=0.9, lang="en-gb")
check("kokoro voice", len(audio24) > sr, f"{len(audio24) / sr:.1f}s at {sr} Hz")
t = np.arange(0, len(audio24) / sr, 1 / 16000)
audio16 = np.interp(t, np.arange(len(audio24)) / sr, audio24).astype(np.float32)
audio16 = np.concatenate([np.zeros(16000, np.float32), audio16 / max(1e-6, np.abs(audio16).max()) * 0.6,
                          np.zeros(16000, np.float32)])

# 4. wake word on 80 ms int16 frames, like the mic
from openwakeword.model import Model  # noqa: E402
import openwakeword.utils as owu  # noqa: E402
owu.download_models(["hey_jarvis"])
wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
pcm = (audio16 * 32767).astype(np.int16)
best = max(wake.predict(pcm[i:i + 1280])["hey_jarvis"] for i in range(0, len(pcm) - 1280, 1280))
check("wake word hears 'Hey Jarvis'", best > 0.3, f"score {best:.2f}")

# 5. speech to text, through Jarvis's own transcribe() (same filters as live)
import jarvis  # noqa: E402
for label, model in (("fast", C.FAST_STT_MODEL), ("accurate", C.WHISPER_MODEL)):
    t0 = time.time()
    r = __import__("stt").transcribe(audio16, model, C.WHISPER_VOCAB)
    text = r["text"].strip()
    check(f"speech to text ({label}: {model})", "time" in text.lower(), f"{text!r} in {time.time() - t0:.1f}s")
heard = jarvis.transcribe(audio16)
check("jarvis.transcribe drops the wake phrase", "time" in heard.lower() and "jarvis" not in heard.lower(), repr(heard))
ok, said = jarvis.said_hey(audio16[: int(16000 * 2.6)])
print(f"info  'hey' check on the first 2.6 s: {ok} ({said!r})")

print()
print("ALL PASSED" if not fails else f"FAILED: {', '.join(fails)}")
sys.exit(1 if fails else 0)
