"""Voice match: teach Jarvis to wake for YOUR "Hey Jarvis" only (not the TV, not other people, not itself).

About 5 minutes. Run it in Terminal:   ./train_voice.sh
  1. Say "Hey Jarvis" 15 times after each beep (normal, softer, faster, from across the room...).
  2. Read 10 short sentences, so it learns what the rest of your voice sounds like.
  3. Jarvis makes its own "not you" examples: other built-in voices (and its own) saying "Hey Jarvis".
  4. It trains a small verifier (openWakeWord custom verifier) and saves models/hey_jarvis_verifier.pkl.
Turn it off with VOICE_MATCH = False in config.py. Re-run any time (new mic, new room, a cold...).
Your recordings stay in voice/ on this Mac (in .gitignore).
"""
from __future__ import annotations

import random
import sys
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

HERE = Path(__file__).resolve().parent
VOICE = HERE / "voice"
POS, NEG, OTHER = VOICE / "hey_jarvis", VOICE / "other_speech", VOICE / "other_voices"
OUT = HERE / "models" / "hey_jarvis_verifier.pkl"
SR = 16000
TAKES = 15
HOLD_OUT = 3   # last takes are only used to check the result

STYLES = ["your normal voice", "your normal voice", "a bit softer", "a bit faster", "like you're busy",
          "a bit louder", "your normal voice", "turned slightly away from the mic", "slower",
          "your normal voice", "like you just woke up", "your normal voice", "a bit softer",
          "your normal voice", "a bit faster"]
SENTENCES = [
    "Can you check whether the build passed on the main branch?",
    "I need to call the bank before five o'clock today.",
    "What's the weather looking like for the weekend?",
    "Remind me to pick up groceries on the way home.",
    "Let's go over the numbers from last month one more time.",
    "Open the website and tell me if the header looks right.",
    "I think we should push the meeting to Thursday afternoon.",
    "Send a quick note saying I'll be about ten minutes late.",
    "How many orders came in since yesterday morning?",
    "Turn the music down a little, I'm on a call.",
]


def beep(freq: float = 880, dur: float = 0.15) -> None:
    t = np.linspace(0, dur, int(SR * dur), False)
    sd.play((0.25 * np.sin(2 * np.pi * freq * t)).astype(np.float32), SR)
    sd.wait()


def record(seconds: float) -> np.ndarray:
    a = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="int16")
    sd.wait()
    return a[:, 0]


def save(path: Path, audio: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.astype(np.int16).tobytes())


def wake_score(model, audio: np.ndarray) -> float:
    model.reset()
    pad = np.zeros(SR // 2, dtype=np.int16)
    best = 0.0
    a = np.concatenate([pad, audio, pad])
    for i in range(0, len(a) - 1280, 1280):
        best = max(best, model.predict(a[i:i + 1280])["hey_jarvis"])
    return best


def say(text: str) -> None:
    print(f"\n\033[1m{text}\033[0m")


def _wake_model_path() -> str:
    import openwakeword
    return str(next((Path(openwakeword.__file__).parent / "resources" / "models").glob("hey_jarvis*.onnx")))


def stop_jarvis() -> None:
    import subprocess
    subprocess.run([str(HERE / "stop.sh")], capture_output=True)


def start_jarvis() -> None:
    import subprocess
    subprocess.run([str(HERE / "restart.sh")], capture_output=True)


def other_voices() -> list[Path]:
    """Built-in voices (and Jarvis's own) saying the wake word: examples of 'not you'."""
    from kokoro_onnx import Kokoro
    k = Kokoro(str(HERE / "models/kokoro-v1.0.onnx"), str(HERE / "models/voices-v1.0.bin"))
    voices = [v for v in k.get_voices() if v[:2] in ("af", "am", "bf", "bm")]
    random.Random(7).shuffle(voices)
    voices = sorted(set(voices[:16]) | {v for v in voices if v.startswith("bm_")})
    out = []
    for n, v in enumerate(voices):
        for j, phrase in enumerate(["Hey Jarvis.", "Hey, Jarvis!"]):
            a, sr = k.create(phrase, voice=v, speed=0.9 + 0.1 * j)
            x = np.interp(np.linspace(0, len(a), int(len(a) * SR / sr), False), np.arange(len(a)), a)
            x = np.concatenate([np.zeros(SR // 3), x, np.zeros(SR // 3)])
            p = OTHER / f"{v}_{j}.wav"
            save(p, np.clip(x * 32767, -32768, 32767))
            out.append(p)
    return out


def main() -> None:
    from openwakeword.model import Model
    from openwakeword.custom_verifier_model import train_custom_verifier

    print(__doc__.split("\n\n")[0])
    try:
        print(f"\nMicrophone: {sd.query_devices(kind='input')['name']}  (change it in System Settings > Sound > Input)")
    except Exception:  # noqa: BLE001
        print("\nNo microphone found. Plug one in and try again.")
        sys.exit(1)
    input("Jarvis will stop while you record and start again at the end. Press Enter to begin... ")
    stop_jarvis()
    base = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")

    if True:
        # 1. you saying the wake word
        say(f'Part 1 of 2: say "Hey Jarvis" after each beep ({TAKES} times).')
        n = 1
        while n <= TAKES:
            print(f"  Take {n} of {TAKES}, {STYLES[(n - 1) % len(STYLES)]}...", end=" ", flush=True)
            time.sleep(0.6)
            beep()
            a = record(2.5)
            s = wake_score(base, a)
            if np.abs(a).max() < 800:
                print("too quiet, I heard nothing. Again.")
                continue
            if s < 0.5:
                print(f"didn't sound like 'Hey Jarvis' to the model ({s:.2f}). Again, a little clearer.")
                continue
            save(POS / f"take_{n:02d}.wav", a)
            print(f"got it ({s:.2f})")
            n += 1

        # 2. the rest of your voice
        say("Part 2 of 2: read each sentence out loud after the beep. Don't say Jarvis.")
        for i, line in enumerate(SENTENCES, 1):
            print(f'  {i}/{len(SENTENCES)}: "{line}"', flush=True)
            time.sleep(1.2)
            beep(660)
            save(NEG / f"sentence_{i:02d}.wav", record(4.5))
        beep(990)
        say("Done recording. Thank you.")

    # 3. other voices
    say("Making 'not you' examples from other voices...")
    others = other_voices()

    # 4. train (hold the last takes back to check it)
    takes = sorted(POS.glob("take_*.wav"))
    train_pos, test_pos = takes[:-HOLD_OUT], takes[-HOLD_OUT:]
    test_other = others[::5]
    train_neg = sorted(NEG.glob("*.wav")) + [p for p in others if p not in test_other]
    say("Training the voice match...")
    OUT.parent.mkdir(exist_ok=True)
    train_custom_verifier(positive_reference_clips=[str(p) for p in train_pos],
                          negative_reference_clips=[str(p) for p in train_neg],
                          output_path=str(OUT), model_name=_wake_model_path(), inference_framework="onnx")

    # 5. check it on clips it didn't train on
    vm = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx",
               custom_verifier_models={"hey_jarvis": str(OUT)}, custom_verifier_threshold=0.3)

    def score(p: Path) -> float:
        with wave.open(str(p)) as w:
            return wake_score(vm, np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16))
    you = [score(p) for p in test_pos]
    them = [score(p) for p in test_other]
    print(f"\n  You (new takes):     {', '.join(f'{s:.2f}' for s in you)}   (want above 0.65)")
    print(f"  Other voices:        {', '.join(f'{s:.2f}' for s in them)}   (want below 0.65)")
    ok_you = sum(s >= 0.65 for s in you)
    ok_them = sum(s < 0.65 for s in them)
    print(f"\n  Woke for you {ok_you} of {len(you)}; ignored other voices {ok_them} of {len(them)}.")
    if ok_you < len(you):
        print("  It missed you sometimes. Lower VOICE_MATCH_THRESHOLD in config.py (0.65 -> 0.5), re-run in a")
        print("  quieter room, or set VOICE_MATCH = False to go back to waking for anyone.")
    start_jarvis()
    say('Voice match is on. Jarvis is starting again. Say "Hey Jarvis" to try it.')


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Starting Jarvis again.")
        start_jarvis()
