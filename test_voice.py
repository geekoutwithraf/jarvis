"""How often would a stranger wake Jarvis? Plays voices the training never heard, out loud, and counts.

  ./test_voice.sh        each voice 3 times (about 3 minutes, stay quiet)
  ./test_voice.sh 5      each voice 5 times      (Windows: test_voice.bat, test_voice.bat 5)
Extra clips: put .wav files of other people saying "Hey Jarvis" in voice/test_extra.
Jarvis is stopped while it runs and started again at the end. Nothing is trained or changed.
"""
from __future__ import annotations

import random
import sys

import numpy as np

import config as C
import train_voice as T


def unseen_voices() -> list:
    """The built-in voices train_voice.other_voices() does not use."""
    from kokoro_onnx import Kokoro
    k = Kokoro(str(T.HERE / "models/kokoro-v1.0.onnx"), str(T.HERE / "models/voices-v1.0.bin"))
    voices = [v for v in k.get_voices() if v[:2] in ("af", "am", "bf", "bm")]
    random.Random(7).shuffle(voices)
    out = []
    for v in sorted(v for v in voices[16:] if not v.startswith("bm_")):
        a, sr = k.create("Hey Jarvis.", voice=v, speed=1.0)
        x = np.interp(np.linspace(0, len(a), int(len(a) * T.SR / sr), False), np.arange(len(a)), a)
        p = T.VOICE / "test_voices" / f"{v}.wav"
        T.save(p, np.clip(np.concatenate([np.zeros(T.SR // 3), x, np.zeros(T.SR // 3)]) * 32767, -32768, 32767))
        out.append(p)
    return out


def main() -> None:
    from openwakeword.model import Model
    times = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    clips = unseen_voices() + sorted((T.VOICE / "test_extra").glob("*.wav"))
    base = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    match = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx",
                  custom_verifier_models={"hey_jarvis": str(T.OUT)}, custom_verifier_threshold=0.3)
    T.stop_jarvis()
    woke = heard = total = 0
    try:
        for p in clips:
            row = []
            for _ in range(times):
                a = T.play_and_record(p)
                b, m = T.wake_score(base, a), T.wake_score(match, a)
                total += 1; heard += b >= 0.5; woke += m >= C.VOICE_MATCH_THRESHOLD
                row.append(f"{m:.2f}{' WOKE' if m >= C.VOICE_MATCH_THRESHOLD else ''}")
            print(f"  {p.stem:14} {', '.join(row)}", flush=True)
    finally:
        T.start_jarvis()
    print(f"\nWould have woken {woke} of {total} times (limit {C.VOICE_MATCH_THRESHOLD}). "
          f"The mic heard a clear 'Hey Jarvis' {heard} of {total} times.")
    if heard < total / 2:
        print("The mic barely heard the speakers, so this test proves little. Turn the speakers up and run it again.")


if __name__ == "__main__":
    main()
