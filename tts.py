"""Jarvis's voice: Kokoro (free, local, natural) with the system voice as the fallback.

Sentences are generated one ahead while the previous one plays, so the first words
start ~1 s after Jarvis decides what to say. While playing, the real loudness goes to
the HUD so the rings move with the voice.
"""

from __future__ import annotations

import functools
import io
import queue
import re
import threading
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

import config as C
import plat as P
import hud_state as H

MODELS = Path(__file__).resolve().parent / "models"
_kokoro = None
_load_lock = threading.Lock()
stop_flag = threading.Event()


def _engine():
    global _kokoro
    with _load_lock:
        if _kokoro is None:
            from kokoro_onnx import Kokoro
            _kokoro = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
        return _kokoro


def warm() -> None:
    """Load the model and run one tiny clip so the first real reply isn't slow."""
    try:
        _engine().create("Ready.", voice=C.KOKORO_VOICE, speed=C.KOKORO_SPEED, lang="en-gb")
    except Exception:
        pass


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;:])\s+", text.strip())
    # long sentences also break at commas/dashes so the first sound starts sooner
    parts = [q for p in parts for q in (re.split(r"(?<=,)\s+|\s+(?=[—–])", p) if len(p) > 80 else [p])]
    out, buf = [], ""
    for p in parts:  # glue very short bits ("Done.") to the next one
        buf = f"{buf} {p}".strip()
        if len(buf) >= 40:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return out


CAPTURE_FLAG = Path(__file__).resolve().parent / "logs" / "record_voice"   # exists = keep a copy of every line spoken
CAPTURE_DIR = Path(__file__).resolve().parent / "logs" / "voice_capture"


def _capture(audio: np.ndarray, sr: int, started: float) -> None:
    """For screen recordings: the mic doesn't hear the speakers, so save Jarvis's own audio with its start time."""
    try:
        import wave
        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        with wave.open(str(CAPTURE_DIR / f"{started:.3f}_{sr}.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    except Exception:  # noqa: BLE001 - never let a recording helper break speech
        pass


def _play(audio: np.ndarray, sr: int) -> None:
    block = sr // 20  # 50 ms
    if CAPTURE_FLAG.exists():
        import time as _t
        _capture(audio, sr, _t.time())
    with sd.OutputStream(samplerate=sr, channels=1, dtype="float32") as out:
        for i in range(0, len(audio), block):
            if stop_flag.is_set():
                break
            chunk = audio[i:i + block].astype(np.float32)
            H.set(level=float(np.sqrt(np.mean(chunk ** 2))) * 0.6)
            out.write(chunk)
    H.set(level=0.0)


def _respell(text: str) -> str:
    for word, spoken in getattr(C, "SAY_AS", {}).items():  # whole-word respellings, e.g. Siobhan -> Shiv-awn
        text = re.sub(rf"\b{re.escape(word)}\b", spoken, text)
    return text


def _create(k, sentence: str) -> tuple[np.ndarray, int]:
    ph = k.tokenizer.phonemize(sentence, "en-gb")
    for bad, good in getattr(C, "PRONOUNCE", {}).items():
        ph = ph.replace(bad, good)
    return k.create(ph, voice=C.KOKORO_VOICE, speed=C.KOKORO_SPEED, lang="en-gb", is_phonemes=True)


@functools.lru_cache(maxsize=256)   # the same line again is instant
def wav(text: str) -> bytes:
    """The line in Jarvis's voice as a WAV file (for the iPad). Nothing plays on this computer."""
    k = _engine()
    clips = [_create(k, s) for s in _sentences(_respell(text))]
    audio = np.concatenate([a for a, _ in clips])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(clips[0][1])
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def say(text: str) -> None:
    """Speak and block until done (or stop_flag)."""
    stop_flag.clear()
    text = _respell(text)
    if not C.USE_KOKORO:
        P.say_fallback(text, C.VOICE, C.VOICE_RATE)
        return
    try:
        k = _engine()
    except Exception:
        P.say_fallback(text, C.VOICE, C.VOICE_RATE)
        return
    q: "queue.Queue[tuple[np.ndarray, int] | None]" = queue.Queue(maxsize=2)

    def gen():
        try:
            for s in _sentences(text):
                if stop_flag.is_set():
                    break
                q.put(_create(k, s))
        except Exception:
            q.put((None, 0))
        finally:
            q.put(None)

    threading.Thread(target=gen, daemon=True).start()
    while (item := q.get()) is not None:
        if item[0] is None:
            P.say_fallback(text, C.VOICE, C.VOICE_RATE)
            return
        _play(*item)
