"""Voice match: teach Jarvis to wake for YOUR "Hey Jarvis" only (not the TV, not other people, not itself).

About 8 minutes. Run it in Terminal:   ./train_voice.sh      (Windows: train_voice.bat)
  1. Say "Hey Jarvis" 15 times after each beep (normal, softer, faster, from across the room...).
  2. Read 10 short sentences, so it learns what the rest of your voice sounds like.
  3. Jarvis makes its own "not you" examples: other built-in voices (and its own) saying "Hey Jarvis".
  4. It plays those voices out of your speakers and records them with your mic (about 2 minutes, stay quiet),
     because a voice in the room sounds different from a clean file.
  5. It trains a small verifier (openWakeWord custom verifier) and saves models/hey_jarvis_verifier.pkl.
     The old verifier and recordings are kept in voice/backup-<date>.
Then run ./test_voice.sh (Windows: test_voice.bat): it plays voices the training never heard and counts how often Jarvis would wake.
Turn it off with VOICE_MATCH = False in config.py. Re-run any time (new mic, new room, a cold...).
Your recordings stay in voice/ on this computer (in .gitignore).
"""
from __future__ import annotations

import random
import sys
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

import plat

HERE = Path(__file__).resolve().parent
VOICE = HERE / "voice"
POS, NEG, OTHER = VOICE / "hey_jarvis", VOICE / "other_speech", VOICE / "other_voices"
ROOM = VOICE / "room_voices"   # the other voices, played by the speakers and heard by the mic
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
    p = VOICE / f"beep_{int(freq)}.wav"
    if not p.exists():
        t = np.linspace(0, dur, int(SR * dur), False)
        save(p, 0.25 * 32767 * np.sin(2 * np.pi * freq * t))
    plat.play_wav(p)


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
    plat.stop_jarvis()


def start_jarvis() -> None:
    plat.start_jarvis()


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


def play_and_record(clip: Path) -> np.ndarray:
    """Play a clip on the speakers and return what the mic heard."""
    with wave.open(str(clip)) as w:
        secs = w.getnframes() / w.getframerate()
    a = sd.rec(int((secs + 1.0) * SR), samplerate=SR, channels=1, dtype="int16")
    plat.play_wav(clip)
    sd.wait()
    return a[:, 0]


def backup() -> Path:
    import shutil
    b = VOICE / time.strftime("backup-%Y-%m-%d-%H%M%S")
    b.mkdir(parents=True)
    for d in (POS, NEG, OTHER, ROOM):
        if d.exists():
            shutil.copytree(d, b / d.name)
    if OUT.exists():
        shutil.copy2(OUT, b / OUT.name)
    return b


def main() -> None:
    from openwakeword.model import Model
    from openwakeword.custom_verifier_model import train_custom_verifier

    if plat.IS_WIN:
        import os
        os.system("")   # turn on bold text in the classic Windows console
    print(__doc__.split("\n\n")[0])
    try:
        print(f"\nMicrophone: {sd.query_devices(kind='input')['name']}  ({plat.MIC_SETTINGS})")
    except Exception:  # noqa: BLE001
        print("\nNo microphone found. Plug one in and try again.")
        sys.exit(1)
    input("Jarvis will stop while you record and start again at the end. Press Enter to begin... ")
    sd._terminate()
    sd._initialize()   # look at the mics again: they may have changed while this window was waiting
    print(f"Microphone: {sd.query_devices(kind='input')['name']}")
    print(f"Your current voice match is saved in {backup()}")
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
        say("Done talking. Thank you. Please stay quiet for about 2 more minutes.")

    # 3. other voices
    say("Making 'not you' examples from other voices...")
    others = other_voices()

    # 3b. the same voices through the speakers and the mic
    say("Playing the other voices out loud and recording them. Stay quiet...")
    ROOM.mkdir(parents=True, exist_ok=True)
    for old in ROOM.glob("*.wav"):
        old.unlink()   # already in the backup
    room = []
    for i, p in enumerate(others, 1):
        a = play_and_record(p)
        s = wake_score(base, a)
        print(f"  {i}/{len(others)} {p.stem} ({s:.2f})", flush=True)
        save(ROOM / p.name, a)
        room.append(ROOM / p.name)
    heard = sum(wake_score(base, np.frombuffer(wave.open(str(p)).readframes(10**9), dtype=np.int16)) >= 0.5 for p in room)
    if heard < len(room) // 2:
        print(f"  Only {heard} of {len(room)} were heard clearly. Turn the speakers up and run this again.")
        start_jarvis()
        sys.exit(1)

    # 4. train (hold the last takes back to check it)
    takes = sorted(POS.glob("take_*.wav"))
    train_pos, test_pos = takes[:-HOLD_OUT], takes[-HOLD_OUT:]
    names = sorted({p.stem.rsplit("_", 1)[0] for p in others})
    held = set(names[::5])   # whole voices held back, not just single clips
    test_other = [p for p in room if p.stem.rsplit("_", 1)[0] in held]
    train_neg = sorted(NEG.glob("*.wav")) + [p for p in others + room if p.stem.rsplit("_", 1)[0] not in held]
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
    import config as C
    th = C.VOICE_MATCH_THRESHOLD
    print(f"\n  You (new takes):     {', '.join(f'{s:.2f}' for s in you)}   (want {th} or more)")
    print(f"  Other voices:        {', '.join(f'{s:.2f}' for s in them)}   (want below {th})")
    ok_you = sum(s >= th for s in you)
    ok_them = sum(s < th for s in them)
    print(f"\n  Woke for you {ok_you} of {len(you)}; ignored other voices {ok_them} of {len(them)}.")
    if ok_you < len(you):
        print("  It missed you sometimes. Re-run in a")
        print("  quieter room, or set VOICE_MATCH = False to go back to waking for anyone.")
    start_jarvis()
    say('Voice match is on. Jarvis is starting again. Say "Hey Jarvis" to try it.')


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Starting Jarvis again.")
        start_jarvis()
    except Exception:
        print("\nSomething went wrong (details below). Starting Jarvis again.")
        start_jarvis()
        raise
