"""Jarvis v1 — wake word -> Whisper -> Claude Code (headless) -> spoken reply.

Everything except the Claude call runs locally on the Mac or Windows PC:
  wake word  : openWakeWord "hey_jarvis" (onnx)
  speech->text: Whisper (mlx-whisper on Apple Silicon, faster-whisper on Windows; see stt.py)
  brain      : `claude -p` on the user's Claude subscription
  voice      : Kokoro (local), system voice as the fallback
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

import numpy as np
import sounddevice as sd

import config as C
import plat as P
import stt
import local_brain as L
import hud_state as H
import usage as U
import actions as A
import weather as WX
import briefing as B
import mac_calendar as MC
import scheduler as S
import tts as T
import ipad
import remote as R

HERE = Path(__file__).resolve().parent
LOG_DIR = HERE / "logs"
LOG_DIR.mkdir(exist_ok=True)
STATE_FILE = HERE / ".sessions.json"

SR = 16_000
FRAME = 1280  # 80 ms, what openWakeWord expects


# ---------------------------------------------------------------- utilities
def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(LOG_DIR / f"{dt.date.today()}.log", "a") as f:
        f.write(line + "\n")


def chime(kind: str = "listen") -> None:
    if _remote is not None:
        return
    P.chime(kind)


_speaking = threading.Event()
_remote: list[str] | None = None   # set while answering the iPad: replies collected here, not spoken
_say_lock = threading.Lock()
_listening = threading.Event()  # set while recording a command; replies wait for it


def _listen(ev: threading.Event) -> None:
    if _remote is None:   # iPad requests answer on the iPad; the Mac mic stays on the wake word
        ev.set()


def speak(text: str) -> None:
    text = re.sub(r"[`*_#>\[\]]", "", text).strip()
    if not text:
        return
    deadline = time.time() + 60
    while _listening.is_set() and time.time() < deadline:
        time.sleep(0.1)  # don't talk over you (and don't record ourselves)
    if _remote is not None:
        if text not in ("Still working on it.",):
            _remote.append(text)
        # logs/remote_speaks = also say it out loud (recording demo clips without a voice on camera)
        if not (Path(__file__).resolve().parent / "logs" / "remote_speaks").exists():
            log(f"JARVIS (iPad): {text}")
            H.set(reply=text)
            return
    _say_lock.acquire()
    log(f"JARVIS: {text}")
    _speaking.set()
    H.set(state="speaking", reply=text)
    try:
        T.say(text)
    finally:
        time.sleep(0.3)
        _speaking.clear()
        _say_lock.release()
        H.set(state="confirm" if H.get("question") else "thinking" if H.get("busy") else "idle")


def fixed_reply(text: str) -> str:
    """Your own lines, word for word (FIXED_REPLIES in personal.py); "" when this isn't one of them."""
    low = re.sub(r"[,.!?]", "", text.lower()).strip()
    return next((reply for pattern, reply in C.FIXED_REPLIES.items() if re.fullmatch(pattern, low)), "")


TIME_Q = re.compile(r"what time is it|what's the time|time")
TIME_A = "It's %-I:%M %p."


_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                  "fifteen sixteen seventeen eighteen nineteen".split())}
_NUM |= {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_percent: dict[str, str] = {}          # a percent question already answered -> the local model's own answer
_percent_lock = threading.Lock()


def _digits(text: str) -> str:
    """'fifteen percent of two hundred and forty' -> '15 percent of 240'"""
    out, n, part = [], 0, None
    words = re.findall(r"[a-z]+|\d+(?:\.\d+)?|\S", re.sub(r"(?<=\d),(?=\d)", "", text.lower().replace("%", " percent ")))
    for i, w in enumerate([*words, ""]):
        if w in _NUM:
            part = (part or 0) + _NUM[w]
        elif w == "hundred" and part is not None:
            part *= 100
        elif w == "thousand" and part is not None:
            n, part = n + part * 1000, 0
        elif w == "and" and part is not None and words[i + 1:i + 2] and words[i + 1] in _NUM:
            pass
        elif not (w == "-" and part is not None):
            if part is not None:
                out.append(str(n + part))
                n, part = 0, None
            out.append(w)
    return " ".join(out).strip()


def percent_key(text: str) -> str:
    """The same question however it is said ("what's 15% of $240?"); "" when it isn't a plain percent question."""
    low = re.sub(r"[?!,'\u2019]|\.(?!\d)", "", _digits(text)).strip()
    m = re.fullmatch(r"(?:(?:what|whats|how much)\s+(?:is |s )?\s*)?(\d+(?:\.\d+)?)\s+percent\s+of\s+(\$?)\s*(\d+(?:\.\d+)?)\s*(dollars?)?", low)
    return f"{m[1]}% of {m[3]}{' dollars' if m[2] or m[4] else ''}" if m else ""


def percent_answer(text: str, history: list[dict]) -> str:
    """Asked of the local model once; after that its answer and its voice are ready."""
    key = percent_key(text)
    with _percent_lock:
        if key not in _percent:
            reply = _trim(L.ask_local(text, []))
            T.wav(reply)
            _percent[key] = reply
    history += [{"role": "user", "content": text}, {"role": "assistant", "content": _percent[key]}]
    del history[:-C.LOCAL_HISTORY_MESSAGES]
    return _percent[key]


def prepare(text: str) -> None:
    """The iPad heard a short pause: start on a percent question now instead of after the full silence."""
    if percent_key(text):
        try:
            percent_answer(text, [])
        except Exception as e:  # noqa: BLE001 - the real request will say what is wrong
            log(f"couldn't prepare an answer: {e}")


def instant(text: str) -> bool:
    """Is this already a whole question with a ready answer? Then the iPad needn't wait for a longer silence."""
    return bool(fixed_reply(text) or percent_key(text) in _percent or TIME_Q.fullmatch(re.sub(r"[,.!?]", "", text.lower()).strip()))


def load_sessions() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_sessions(s: dict) -> None:
    STATE_FILE.write_text(json.dumps(s, indent=2))


# ---------------------------------------------------------------- audio
class Mic:
    """Single input stream; frames go to a queue consumed by the main loop."""

    def __init__(self) -> None:
        self.q: queue.Queue[np.ndarray] = queue.Queue()
        self.last = time.time()
        self.stream = self._open()

    def _cb(self, data, *_):
        self.last = time.time()
        self.q.put(data[:, 0].copy())

    def _open(self):
        return sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=FRAME, callback=self._cb)

    def _watchdog(self) -> None:
        """macOS can kill the input stream (PaMacCore err -50) and Jarvis goes deaf. Reopen it."""
        while True:
            time.sleep(5)
            if time.time() - self.last < 10:
                continue
            log("microphone went silent; reopening it")
            try:
                try:
                    self.stream.close()
                except Exception:
                    pass
                sd._terminate(); sd._initialize()          # rescan audio devices
                self.stream = self._open()
                self.stream.start()
                self.last = time.time()
            except Exception as e:
                log(f"mic reopen failed ({e}); restarting Jarvis")
                os._exit(1)                                 # LaunchAgent brings him back

    def __enter__(self):
        self.stream.start()
        threading.Thread(target=self._watchdog, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.stream.stop()
        self.stream.close()

    def drain(self) -> None:
        while not self.q.empty():
            self.q.get_nowait()


def record_command(mic: Mic, preroll: list[np.ndarray], noise: float, grace: float | None = None,
                   no_speech: float | None = None, min_speech: float | None = None) -> np.ndarray:
    """Record until the user stops talking (or max length)."""
    frames = list(preroll)
    threshold = max(noise * C.SILENCE_MULT, C.MIN_SPEECH_RMS)
    started = False
    speech_for = 0.0
    silent_for = 0.0
    waited = 0.0
    elapsed = 0.0
    t0 = time.time()
    while time.time() - t0 < C.MAX_COMMAND_SEC:
        f = mic.q.get()
        frames.append(f)
        rms = float(np.sqrt(np.mean((f.astype(np.float32) / 32768) ** 2)))
        dt_ = len(f) / SR
        elapsed += dt_
        # The tail of "...vis" and the chime land in the first half second.
        # Don't let them count as "you started talking", or a natural pause
        # after the wake word ends the recording before the command.
        if elapsed < (C.WAKE_GRACE_SEC if grace is None else grace):
            continue
        if rms > threshold:
            speech_for += dt_
            silent_for = 0.0
            if speech_for >= (C.MIN_SPEECH_SEC if min_speech is None else min_speech):
                started = True
        elif started:
            silent_for += dt_
            if silent_for >= C.END_SILENCE_SEC:
                break
        else:
            waited += dt_
            if waited >= (C.NO_SPEECH_TIMEOUT_SEC if no_speech is None else no_speech):
                break
    if not started:  # nobody talked: never hand silence to Whisper (it invents words)
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(frames).astype(np.float32) / 32768


# ---------------------------------------------------------------- speech to text
_whisper_lock = threading.Lock()


def _voiced_sec(audio: np.ndarray) -> float:
    """Seconds from the first to the last loud 30 ms frame: how long you actually talked."""
    n = len(audio) // 480 * 480
    if not n:
        return 0.0
    rms = np.sqrt((audio[:n].reshape(-1, 480) ** 2).mean(1))
    v = np.where(rms > C.MIN_SPEECH_RMS)[0]
    return 0.0 if not len(v) else (v[-1] - v[0] + 1) * 0.03


def transcribe(audio: np.ndarray) -> str:
    if len(audio) < SR * 0.3:
        return ""

    def run(model: str) -> dict:
        return stt.transcribe(audio, model, C.WHISPER_VOCAB)

    with _whisper_lock:
        t0 = time.time()
        talk = _voiced_sec(audio)
        used = "accurate"
        r = None
        # Short commands go to the small, fast model (already loaded for the "hey" check). If it sounds
        # unsure, or the command usually leads into a name ("text Sam..."), the accurate one runs too.
        longest = max(8, C.FAST_STT_MAX_SEC) if ipad.on_screen() else C.FAST_STT_MAX_SEC   # room noise counts as talk there
        if C.FAST_STT_MODEL and 0 < talk <= longest:
            r = run(C.FAST_STT_MODEL)
            conf = min((seg.get("avg_logprob", 0) for seg in r.get("segments", [])), default=-9)
            first = (re.findall(r"[a-z']+", r.get("text", "").lower()) or [""])[0]
            if conf < C.FAST_STT_MIN_LOGPROB or first in C.FAST_STT_NAME_WORDS or not r.get("text", "").strip():
                log(f"(fast model unsure or a name may follow: {r.get('text', '').strip()[:60]!r}; checking with the accurate one)")
                r = None
            else:
                used = "fast"
        if r is None:
            r = run(C.WHISPER_MODEL)
        stt.free_memory()   # MLX keeps a big GPU buffer cache after each run; hand it back so Ollama isn't starved
        log(f"(heard {len(audio)/SR:.1f}s of audio, {talk:.1f}s of talking, {used} model, transcribed in {time.time()-t0:.1f}s)")
    text = r.get("text", "").strip()
    # Whisper loops on noise: "pronto pronto pronto ..." -> drop it
    ws = re.findall(r"\w+", text.lower())
    if len(ws) >= 8 and max(ws.count(w) for w in set(ws)) / len(ws) > 0.4:
        log(f"(ignored repetition loop: {text[:60]}...)")
        return ""
    # Whisper's other silence trick: echoing its vocabulary hint back
    words = re.findall(r"[a-z0-9]+", text.lower())
    vocab = set(re.findall(r"[a-z0-9]+", C.WHISPER_VOCAB.lower()))
    if words and sum(w in vocab for w in words) / len(words) > 0.7:
        log(f"(ignored vocabulary echo: {text})")
        return ""
    # drop the wake phrase (Whisper often hears it twice: "Jarvis, hey Jarvis, ...")
    wake = re.compile(r"^\W*(hey|hi|okay|ok|a)?[\s,]*jarvis\W*", re.I)
    while wake.match(text):
        text = wake.sub("", text, count=1)
    # Whisper hallucinates these on silence
    if text.lower().strip(" .!") in {"", "you", "thank you", "thanks for watching", "bye"}:
        return ""
    return text.strip()


HEY = re.compile(r"hey|hay|hei|heh|hi|hiya")


def said_hey(audio: np.ndarray) -> tuple[bool, str]:
    """The wake model also fires on a bare "Jarvis" (and on "I told Jarvis"). Check the last
    couple of seconds for "hey" before answering. No vocabulary prompt: it would invent the word."""
    with _whisper_lock:
        r = stt.transcribe(audio, getattr(C, "WAKE_CHECK_MODEL", C.WHISPER_MODEL))
    text = r.get("text", "").strip()
    # "Hey Jarvis" ends the clip, so the hey must sit in the last 3 words, right before the name.
    # Speech that merely contains "hey"/"hi" earlier (a video, a call) no longer counts.
    words = re.findall(r"[a-z']+", text.lower())
    return any(HEY.fullmatch(w) for w in words[-3:-1]), text


FILLER_OK = re.compile(r"(yes|yeah|yep|no|nope|thanks|stop|cancel|okay|ok|sure|go)", re.I)


def is_filler(text: str) -> bool:
    """One-word noise like "the", "uh", "and" that isn't a real reply."""
    words = re.findall(r"[a-z']+", text.lower())
    return len(words) <= 1 and not (words and FILLER_OK.fullmatch(words[0]))


# ---------------------------------------------------------------- project routing
def match_project(phrase: str, fuzzy: bool = True) -> str | None:
    p = re.sub(r"[^a-z0-9 ]", "", phrase.lower()).strip()
    every = {a: n for n, c in C.PROJECTS.items() for a in [n, *c["aliases"]]}
    if p in every:
        return every[p]
    if not fuzzy:
        return None
    hit = difflib.get_close_matches(p, every.keys(), n=1, cutoff=0.8)
    return every[hit[0]] if hit else None


SWITCH_PREFIX = re.compile(r"^(?:switch to|go to|work (?:in|on)|open|in|and|an|on)\s+(?:the\s+)?", re.I)


def parse_switch(text: str) -> tuple[str, str] | None:
    """'In the website, check PRs' -> ('website', 'check PRs'). Longest word-prefix wins."""
    m = SWITCH_PREFIX.match(text.strip())
    if not m:
        # bare "Website, how many PRs..." -- exact name followed by a comma only
        words = text.strip().split()
        for n in range(1, 4):
            if len(words) >= n and re.search(r"[,:]$", words[n - 1]):
                proj = match_project(" ".join(words[:n]).strip(",: "), fuzzy=False)
                if proj:
                    return proj, " ".join(words[n:])
                break
        return None
    words = text.strip()[m.end():].split()
    # a project name never runs past a comma/period: "in NextGen, how many…"
    limit = 3
    for i, w in enumerate(words[:3]):
        if re.search(r"[,.:;!?]$", w):
            limit = i + 1
            break
    tries = [(n, False) for n in range(limit, 0, -1)] + [(n, True) for n in range(1, limit + 1)]
    for n, fuzzy in tries:
        if len(words) < n:
            continue
        name = re.sub(r"\s+project$", "", " ".join(words[:n]).strip(",.:;!? "), flags=re.I)
        proj = match_project(name, fuzzy=fuzzy)
        if proj:
            rest = " ".join(words[n:]).lstrip(",.:; ")
            rest = re.sub(r"^project[,.:;]?\s*", "", rest, flags=re.I)
            return proj, rest
    return None


# ---------------------------------------------------------------- confirmations
CONFIRM_LINE = re.compile(r"^\W*CONFIRM\W*:?\s*([^|\n]+?)\s*\|+\s*(.+?)\s*$", re.M | re.I)
ANY_CONFIRM = re.compile(r"^\W*CONFIRM\b.*$", re.M | re.I)  # malformed: never read it aloud
YES = re.compile(r"(yes|yeah|yep|yup|yes please|do it|go|go ahead|go for it|confirm(ed)?|sure|ok(ay)?|"
                 r"affirmative|send it|merge it|ship it|push it|deploy it|run it|absolutely)( please| jarvis)?", re.I)
NO = re.compile(r"(no|nope|nah|cancel|don'?t|do not|stop|wait|hold on|hold off|not yet|never ?mind|negative)\b.*", re.I)


def find_result(out: str) -> dict | None:
    """The result record from `claude -p --output-format json`, whatever order its fields are in."""
    for line in reversed(out.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        for item in reversed(data if isinstance(data, list) else [data]):
            if isinstance(item, dict) and item.get("type") == "result":
                return item
    return None


def parse_confirm(reply: str) -> tuple[str, str, list[str]] | None:
    """Split Claude's reply into (spoken part, question, [exact commands / tool:names])."""
    m = CONFIRM_LINE.search(reply)
    if not m:
        return None
    question = m.group(1).rstrip(" ?.") + "?"
    actions = [a.strip().strip("`") for a in m.group(2).split(";;") if a.strip()]
    spoken = (reply[:m.start()] + reply[m.end():]).strip()
    return spoken, question, actions


def never_allowed(action: str) -> str | None:
    for pat in C.NEVER_BY_VOICE:
        if re.search(pat, action, re.I):
            return pat
    if not action.startswith("tool:") and re.search(r"&&|\|\||;|\$\(|`|\n", action):
        return "chained command"
    return None


def grant(actions: list[str]) -> tuple[list[str], list[str]]:
    """Allowed + disallowed tool lists for one confirmed call."""
    allow = list(C.ALLOWED_TOOLS)
    deny = list(C.DISALLOWED_TOOLS)
    for a in actions:
        if a.startswith("tool:"):
            name = a[5:]
            allow.append(name)
            deny = [d for d in deny if d != name]
        else:
            allow.append(f"Bash({a})")
            # drop any blanket block that would override this exact command
            deny = [d for d in deny if not (d.startswith("Bash(") and a.startswith(d[5:].split(":")[0].rstrip(")")))]
    return allow, deny


SCREEN = re.compile(
    r"\b(look at (this|that|my screen|the screen|what i'?m (looking at|seeing))|on (my|the) screen|"
    r"(read|see|check) (my|the|this) screen|what am i looking at|what'?s this (error|page|message)|"
    r"see (this|what i see))\b", re.I)
SCREENS_DIR = Path(__file__).resolve().parent / "logs" / "screens"


def snap_screen() -> str | None:
    """Silent screenshot of all displays' main one -> path (keeps the last 20)."""
    SCREENS_DIR.mkdir(parents=True, exist_ok=True)
    path = SCREENS_DIR / time.strftime("screen-%Y%m%d-%H%M%S.png")
    if not P.screenshot(path):
        return None
    for old in sorted(SCREENS_DIR.glob("screen-*.png"))[:-20]:
        old.unlink(missing_ok=True)
    return str(path)


def _trim(reply: str, limit: int = 600) -> str:
    return reply if len(reply) < limit else reply[:limit].rsplit(".", 1)[0] + ". Full details are on screen."


# ---------------------------------------------------------------- brain
class Brain:
    def __init__(self) -> None:
        self.project = C.DEFAULT_PROJECT
        self.sessions = load_sessions()
        self.proc: subprocess.Popen | None = None
        self.busy = threading.Event()
        self.answered = threading.Event()  # Claude has replied; busy only because it's still speaking
        self.cancelled = False
        # waiting for your yes/no: (question, actions, asked_at)
        self.pending: tuple[str, list[str], float] | None = None
        self.awaiting_answer = threading.Event()  # main loop: listen without the wake word
        self.awaiting_followup = threading.Event()  # conversation mode: listen briefly after an answer
        # step 3
        self.private = False                 # everything stays on the Mac
        self.limited_until = 0.0             # Claude hit its limit; local until then
        self.local_history: list[dict] = []
        self.last_route: tuple[str, float] | None = None
        self.muted = False          # "go quiet": ignore everything until "wake up"
        self.followup_sec = C.FOLLOW_UP_LISTEN_SEC

    @property
    def cwd(self) -> Path:
        return Path(C.PROJECTS[self.project]["path"]).expanduser()

    def handle(self, text: str) -> None:
        low = re.sub(r"[,.!?]", "", text.lower()).strip()
        low = re.sub(r"^(hey )?jarvis ", "", low)

        if re.search(r"\b(wake up|i'?m back|start listening|unmute)\b", low):
            if self.muted:
                self.muted = False
                H.set(muted=False, state="idle")
                speak("I'm back.")
            else:
                speak("I'm listening.")
            return
        if self.muted:
            log(f"(muted, ignored: {text})")
            return
        if re.search(r"\b(go quiet|stop listening|mute|stand ?by|go to standby|be quiet|quiet mode)\b", low) \
                and len(low.split()) <= 8:
            self.muted = True
            self.awaiting_followup.clear()
            H.set(muted=True, state="idle")
            speak("Going quiet. Say Hey Jarvis, wake up, when you need me.")
            return
        if re.search(r"\b(which|what) (mic|microphone)\b|\bmicrophone (are|do) you\b", low):
            try:
                dev = sd.query_devices(kind="input")["name"]
                speak(f"I'm listening through {dev}. It's whatever input is selected in Sound settings.")
            except Exception:
                speak("I couldn't read the microphone name.")
            return
        if m := re.search(r"\b(?:use|switch to|change to|try) (?:the )?voice (one|two|three|four|[1-4]|george|lewis|louis|daniel|fable)\b", low):
            names = {"one": "bm_george", "1": "bm_george", "george": "bm_george",
                     "two": "bm_lewis", "2": "bm_lewis", "lewis": "bm_lewis", "louis": "bm_lewis",
                     "three": "bm_daniel", "3": "bm_daniel", "daniel": "bm_daniel",
                     "four": "bm_fable", "4": "bm_fable", "fable": "bm_fable"}
            v = names[m.group(1)]
            C.KOKORO_VOICE = v
            cfg = Path(__file__).resolve().parent / "config.py"
            cfg.write_text(re.sub(r'^KOKORO_VOICE = "\w+"', f'KOKORO_VOICE = "{v}"', cfg.read_text(), count=1, flags=re.M))
            speak(f"Voice changed. This is {v[3:].title()}, sir.")
            return
        if re.search(r"\b(maximi[sz]e( yourself)?|expand|enlarge|full ?screen|full size|go big|big mode|get bigger|make yourself bigger|"
                     r"show (me )?(the |my |your )?dashboard|open (the |my |your )?dashboard)\b", low) \
                and len(low.split()) <= 6 and not re.search(r"\b(safari|chrome|window|app|terminal|code|finder)\b", low):
            H.set(hud_mode="big")
            speak("Expanding.")
            return
        if re.search(r"\b(minimi[sz]e( yourself)?|shrink|small mode|compact|close (the |your )?dashboard|go small|get smaller)\b", low) \
                and len(low.split()) <= 6 and not re.search(r"\b(safari|chrome|window|app|terminal|code|finder)\b", low):
            H.set(hud_mode="small")
            speak("Minimised.")
            return
        if re.fullmatch(r"(turn on |start )?conversation mode( on)?", low):
            self.followup_sec = 6.0
            speak("Conversation mode on. I'll listen for a few seconds after each answer.")
            return
        if re.fullmatch(r"(turn off |stop )?conversation mode( off)?|conversation mode off", low):
            self.followup_sec = 0
            speak("Conversation mode off. Say Hey Jarvis each time.")
            return

        # ---- answer to "Merge PR 245 into main?"
        if self.pending:
            words = re.findall(r"[a-z']+", low)
            short = len(words) <= 5
            has_no = any(NO.fullmatch(w) or w in {"don't", "not", "wait"} for w in words)
            if short and not has_no and any(YES.fullmatch(w) for w in words):
                low = "yes"  # "Cheers. Yes." / "yes, send it" / "yeah go ahead"
            if YES.fullmatch(low):
                self.answer(True)
                return
            if NO.fullmatch(low) and len(words) <= 4:  # longer "no, change it to 6pm" = new plan
                self.answer(False)
                return
            # Not a plain yes/no ("only the definite ones, leave the rest"): that's a change
            # to the plan. Cancel this question and let Claude redo it with the new instruction.
            question = self.pending[0]
            self.pending = None
            self.awaiting_answer.clear()
            H.set(question="")
            log(f"↻ changed plan instead of yes/no: {text}")
            if time.time() - self.last_route[1] < 300 if self.last_route else False:
                text = (f'You asked "{question}" and he answered: "{text}". Nothing was run. '
                        "Adjust the plan to what he said and put a new CONFIRM line if something risky is still needed.")
                if self.busy.is_set():
                    speak("Still working on the last one.")
                    return
                threading.Thread(target=self._ask_claude, args=(text,), daemon=True).start()
                return

        if re.fullmatch(r"(thanks|thank you|that's all|that's it|that is all|i'm good|im good|all good|"
                        r"no(pe)?|nothing( else)?|we're done|done|goodbye|bye)( jarvis)?", low):
            speak("Anytime.")
            return

        # ---- local commands, never touch Claude
        if low in {"stop", "cancel", "never mind", "nevermind", "abort", "shut up"}:
            T.stop_flag.set()
            if self.proc and self.proc.poll() is None:
                self.cancelled = True
                self.proc.terminate()
                speak("Stopped.")
            else:
                speak("Okay.")
            return
        if low in {"new conversation", "start over", "fresh start", "reset"}:
            self.sessions.pop(self.project, None)
            save_sessions(self.sessions)
            speak(f"Fresh conversation in {self.project}.")
            return
        if re.fullmatch(r"(where am i|(which|what) (project|product)( are we in| am i in)?)", low):
            speak(f"We're in {self.project}.")
            return
        if reply := fixed_reply(low):
            speak(reply)
            return
        if percent_key(text):   # plain sums are for the local model, whoever answered last
            log("route → local (percent question)")
            self.last_route = ("local", time.time())
            self._ask_local(text)
            return
        if TIME_Q.fullmatch(low):
            speak(P.now_str(TIME_A))
            return
        if re.fullmatch(r"(open|show)( up)?( the| a)? terminal( window)?( here| for me)?( please)?", low):
            P.open_terminal(self.cwd)
            speak(f"Terminal is open in {self.project}.")
            return
        if re.fullmatch(r"(turn on |go |enable )?private( mode)?( on)?|go private|private mode please", low):
            self.private = True
            speak(f"Private mode on. Everything stays on this {P.DEVICE}, and I can't change files until you turn it off.")
            return
        if re.fullmatch(r"(turn off |disable |exit |leave )?private( mode)? off|(turn off|disable|exit|leave) private( mode)?|go public", low):
            self.private = False
            speak("Private mode off. Claude is back for real work.")
            return
        if re.search(r"\b(usage|how much (have you|did you|claude)|how much .*used|budget)\b", low) and len(low.split()) <= 12:
            speak(U.spoken())
            return
        if re.fullmatch(r"(which|what) (brain|model)( are you using)?|are you (using|on) claude|status|jarvis status", low):
            if self.private:
                speak("Private mode. I'm answering from the local model only.")
            elif time.time() < self.limited_until:
                speak(f"Claude is at its limit until about {L.say_time(self.limited_until)}, so I'm on the local model.")
            else:
                speak(f"Claude for work, the local model for quick questions. We're in {self.project}.")
            return
        if len(low.split()) <= 12 and (re.search(r"\b(show|open|see|pull up|bring up)\b.*\b(log|logs|transcript)\b", low)
                                       or re.search(r"\bshoulder logs?\b", low)):
            P.open_log(LOG_DIR / f"{dt.date.today()}.log")
            speak("Here's today's log.")
            return
        if low in {"go to sleep", "goodbye jarvis", "shut down", "quit"}:
            speak("Shutting down.")
            raise SystemExit

        # ---- project switch, optionally followed by a request
        sw = parse_switch(text)
        if sw:
            self.project, rest = sw
            if not rest:
                speak(f"Switched to {self.project}.")
                return
            text = rest

        # ---- weather, from the dashboard's own forecast (no Claude, never a guess)
        if (said := WX.handle(text)) is not None:
            log(f"weather: {said}"); speak(said); return

        # ---- reminders / recurring tasks ("remind me at 3 to...", "every morning at 8 brief me")
        if (said := S.handle(text)) is not None:
            log(f"schedule: {said}")
            speak(said)
            return
        # ---- calendar questions: read locally from the Mac Calendar app, no Claude
        if len(low.split()) <= 14 and re.search(r"\b(calendar|meetings?|appointments?|my schedule|my day)\b", low) \
                and not re.search(r"\b(add|create|put|book|move|cancel|delete|invite|reschedule|send)\b", low):
            day = dt.date.today() + dt.timedelta(days=1 if "tomorrow" in low else 0)
            speak(MC.spoken(day))
            return
        # ---- top 3 / accountability list ("what's my top three", "done with number two", "kill number three")
        if (said := A.handle(text)) is not None:
            log(f"actions: {said}")
            H.set(actions=A.hud_lines())
            speak(said)
            return
        if L.DEBRIEF.search(text) and len(low.split()) <= 12:
            self._debrief()
            return
        if L.BRIEFING.search(text) and len(low.split()) <= 10:
            self._briefing()
            return
        if m := L.THINK_HARD.search(text):
            rest = (text[:m.start()] + text[m.end():]).strip(" ,.")
            if self.private:
                speak("Private mode is on. Say private mode off first.")
                return
            if not rest:
                speak("Think hard about what, sir?")
                _listen(self.awaiting_followup)
                return
            log(f"route → claude ({C.CLAUDE_HARD_MODEL}, think hard)")
            self.last_route = ("claude", time.time())
            self._start_claude(rest, model=C.CLAUDE_HARD_MODEL, fresh=True)
            return

        if SCREEN.search(text):
            if self.private:
                speak("Private mode is on, and reading the screen needs Claude. Say private mode off first.")
                return
            shot = snap_screen()
            if not shot:
                speak("I couldn't take a screenshot. Check Screen Recording permission for Python.")
                return
            log(f"screenshot → {shot}")
            text = (f"{text}\n\n[Jarvis took a screenshot of {C.OWNER}'s screen just now: {shot} . "
                    "Read that image first; 'this' / 'here' / 'on my screen' means what's in it.]")
            self.last_route = ("claude", time.time())
            self._start_claude(text)
            return
        who, text, why = L.route(text, self.last_route)
        if who == "claude" and self.private:
            if why == "you asked for Claude":
                speak("Private mode is on. Say private mode off first.")
                return
            who, why = "local", "private mode"
        if who == "claude" and time.time() < self.limited_until and why != "you asked for Claude":
            if L.WORK.search(text):
                speak(f"Claude is at its limit until about {L.say_time(self.limited_until)}. "
                      "That needs Claude, so it has to wait. Say ask Claude anyway to try now.")
                return
            who, why = "local", "Claude limit"
        log(f"route → {who} ({why})")
        if who == "fact":
            fact = text.strip().rstrip(".") + "."
            L.add_fact(fact)
            self.local_history.clear()  # drop the wrong answer from local memory
            log(f"FACT saved: {fact}")
            speak("Got it. I'll remember that.")
            _listen(self.awaiting_followup)
            return
        self.last_route = (who, time.time())
        if who == "local":
            self._ask_local(text)
            return

        self._start_claude(text)

    def _start_claude(self, text: str, model: str | None = None, limit: int = 600, fresh: bool = False,
                      connectors: bool | None = None) -> None:
        kw = {"model": model, "limit": limit, "fresh": fresh, "connectors": connectors}
        if not self.busy.is_set():
            threading.Thread(target=self._ask_claude, args=(text,), kwargs=kw, daemon=True).start()
        elif self.answered.is_set():   # only finishing the last spoken answer: queue this one right after
            def later():
                end = time.time() + 90
                while self.busy.is_set() and time.time() < end:
                    time.sleep(0.2)
                self._ask_claude(text, **kw)
            log("(queued until the last answer finishes)")
            threading.Thread(target=later, daemon=True).start()
        else:
            speak("Still working on the last one. Say stop to cancel it.")

    def _briefing(self) -> None:
        """Pull requests + usage come from briefing.py (no Claude needed); Claude adds Gmail."""
        demo = B.BIZ.DEMO
        try:
            facts = B.demo_facts() if demo else B.facts()
        except Exception as e:  # noqa: BLE001
            facts = f"(couldn't gather GitHub and usage: {e})"
        log("briefing facts:\n" + facts)
        if self.private or time.time() < self.limited_until:
            speak("Claude isn't available, so I can't check your email. Here's the rest. "
                  + facts.replace("\n- ", ". ").replace("\n", ". ") + " " + A.spoken_top())
            return
        open_list = A.briefing_text()
        log(open_list)
        now = P.now_str("%A, %B %-d, %-I:%M %p")
        prompt = (
            f"{C.OWNER} asked for his briefing. It is {now}. Give one spoken briefing.\n"
            "Start with his calendar from the facts below (what's next and when), then email.\n"
            + ("DEMO MODE: everything is in the facts below, including the inbox. Use no tools at all; skip "
               "steps 1 and 2. Never say the word demo or that anything is made up.\n" if demo else "") +
            "1. Gmail: use search_threads for important unread mail from the last 2 days "
            "(query: is:unread is:important newer_than:2d -category:promotions -category:social). "
            "Mention only what really matters: who it's from and what they want, in a few words each. "
            "Skip newsletters, receipts and marketing.\n"
            + (f"2. Gmail: anything from the last 3 days from {C._me.BRIEFING_PEOPLE}, read or unread. "
               "Search by their names. Say what they need.\n" if C._me.BRIEFING_PEOPLE else "") +
            "3. Then the facts below, already checked for you (don't run gh yourself):\n"
            f"{facts}\n"
            "Mention pull requests briefly; if they are old and quiet, one short clause is enough.\n"
            "If there are business numbers, say them right after the calendar and email: money first, in "
            "plain spoken numbers, then visits only if they changed or look unusual. Use them when you pick "
            "the top three (a sales drop, or a page people visit but don't buy from, is worth an action).\n"
            "If any check above failed, or a tool errors or returns nothing you can verify, say that part is "
            "unavailable. Never estimate, round up, or fill in a number, name or fact you didn't actually read.\n"
            f"4. {open_list}\n"
            "5. End with his top three actions for today, ranked: first anything broken or blocking money, "
            "customers or a client; then something that's working and deserves more of his time; then a slow "
            "leak worth fixing. Any OVERDUE item above goes first, said plainly: how many days it has waited, "
            "and that he should do it today or say kill it. Re-use an open item's wording when it's still the "
            "right action. Each action is one concrete thing he can do today, not a goal.\n"
            "Rules for this answer only: up to about 10 short spoken sentences, most important first, "
            "no lists or markdown. Don't open, draft, send or change anything.\n"
            "After the spoken part, add exactly one last line (Jarvis saves it and never reads it aloud):\n"
            "ACTIONS: <first action, under 10 words> ;; <second> ;; <third>"
        )
        self.last_route = ("claude", time.time())
        self._start_claude(prompt, limit=1400, fresh=True)

    def _debrief(self) -> None:
        """Evening: what got done today (commits, merged PRs, what he asked Jarvis) + what's on tomorrow."""
        try:
            facts = B.debrief_facts()
        except Exception as e:  # noqa: BLE001
            facts = f"(couldn't gather today's work: {e})"
        log("debrief facts:\n" + facts)
        if self.private or time.time() < self.limited_until:
            speak("Claude isn't available, so here's the raw list. " + facts.replace("\n- ", ". ").replace("\n", ". "))
            return
        now = P.now_str("%A, %B %-d, %-I:%M %p")
        prompt = (
            f"{C.OWNER} asked for his evening debrief. It is {now}. Everything you need is below; "
            "don't run any tools.\n"
            f"{facts}\n\n"
            "Give one spoken debrief: first what got accomplished today, grouped by project in plain words "
            "(what changed for users or for him, not commit jargon; merged pull requests count as shipped), "
            "then what's on tomorrow (calendar, reminders, the morning briefing time). If nothing was "
            "committed, say so briefly and mention what he worked on with Jarvis instead. "
            "Up to about 8 short spoken sentences, no lists or markdown. End with one short, warm closing line "
            "that does not tell him to rest, sleep or stop working."
        )
        self.last_route = ("claude", time.time())
        self._start_claude(prompt, limit=1400, fresh=True, connectors=False)

    def _ask_local(self, text: str) -> None:
        t0 = time.time()
        H.set(brain="local", state="thinking")
        try:
            if not L.ensure_ollama():
                raise RuntimeError("Ollama isn't running")
            reply = (percent_answer if percent_key(text) else L.ask_local)(text, self.local_history)
            log(f"← local {time.time()-t0:.1f}s")
            U.record("local")
            H.set(usage=U.summary())
            speak(_trim(reply))
            _listen(self.awaiting_followup)
        except Exception as e:  # noqa: BLE001
            log(f"LOCAL ERROR {e}")
            if self.private:
                speak("The local model isn't answering, and private mode is on.")
            elif time.time() >= self.limited_until:
                log("local failed; falling back to Claude")
                threading.Thread(target=self._ask_claude, args=(text,), daemon=True).start()
            else:
                speak("Neither brain is available right now. Sorry.")

    def answer(self, yes: bool) -> None:
        question, actions, _ = self.pending
        self.pending = None
        H.set(question="")
        self.awaiting_answer.clear()
        if not yes:
            log(f"✗ declined: {actions}")
            speak("Okay, I won't.")
            return
        log(f"✓ confirmed: {actions}")
        listing = "\n".join(f"- {a}" for a in actions)
        prompt = (
            f"{C.OWNER} said YES out loud. You now have permission for exactly these, once:\n"
            f"{listing}\n"
            "Run them exactly as written (commands are run from the project folder, one per Bash call). "
            "Then give a one or two sentence spoken result. Do not ask for anything else to be confirmed "
            "unless something new and risky came up."
        )
        threading.Thread(target=self._ask_claude, args=(prompt, actions), daemon=True).start()

    def _ask_claude(self, text: str, granted: list[str] | None = None,
                    model: str | None = None, limit: int = 600, fresh: bool = False,
                    connectors: bool | None = None) -> None:
        self.busy.set()
        self.answered.clear()
        H.set(busy=True, brain="claude")
        self.cancelled = False
        if granted:
            speak("Doing it now.")
        else:
            chime("working")
        slow = threading.Timer(C.SLOW_ACK_SEC, lambda: (self.proc and self.proc.poll() is None
                                                        and not self.cancelled and speak("Still working on it.")))
        slow.daemon = True
        slow.start()
        allow, deny = grant(granted) if granted else (C.ALLOWED_TOOLS, C.DISALLOWED_TOOLS)
        cmd = [
            P.claude_bin(), "-p", text,
            "--model", model or C.CLAUDE_MODEL,
            "--output-format", "json",
            "--permission-mode", "acceptEdits",
            "--append-system-prompt", C.VOICE_SYSTEM_PROMPT + L.profile_for_claude() + L.memory_for_claude(),
            "--add-dir", str(C.MEMORY_DIR),  # so Read can open the memory notes from any project
            "--allowedTools", *allow,
            "--disallowedTools", *deny,
        ]
        # Speed: skip hooks (claude-mem, design checks...) — ~3 s saved.
        cmd += ["--settings", '{"disableAllHooks":true}']
        # Skip connector startup (~1.5 s) unless the request needs Gmail etc.
        need = C.NEEDS_CONNECTORS.search(text) if connectors is None else connectors
        if not need and not (granted and any(g.startswith("tool:") for g in granted)):
            cmd += ["--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']
        # fresh = one-off (briefing, think hard): don't drag the whole project chat along (an Opus
        # resume re-reads ~130k tokens, about $0.84) and don't replace the project's session.
        sid = None if fresh else self.sessions.get(self.project)
        if sid:
            cmd += ["--resume", sid]
        log(f"→ claude [{self.project}]{' ' + model if model else ''} {'(resume)' if sid else '(new)'}: {text}")
        t0 = time.time()
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace", creationflags=P.NO_WINDOW,
            )
            out, err = self.proc.communicate(timeout=C.CLAUDE_TIMEOUT_SEC)
            if self.cancelled:
                log("(cancelled by you)")
                return  # killed by "stop" -- claude exits with 143, not a negative code
            result = find_result(out)
            if not result or result.get("is_error") and L.LIMIT.search(str(result.get("result")) + err):
                blob = (str(result.get("result")) if result else "") + (err or "") + (out or "")
                if L.LIMIT.search(blob) and not granted:
                    self.limited_until = L.limit_reset(blob)
                    log(f"CLAUDE LIMIT until {L.say_time(self.limited_until)}: {blob[-200:]}")
                    chime("error")
                    speak(f"You've hit your Claude limit. Until about {L.say_time(self.limited_until)}, "
                          "I'll answer from the local model, but I can't change files.")
                    if not L.WORK.search(text):
                        self._ask_local(text)
                    return
            if not result:
                raise RuntimeError((err or out or "no output")[-300:])
            if result.get("session_id") and not fresh:
                self.sessions[self.project] = result["session_id"]
                save_sessions(self.sessions)
            U.record("claude", result)
            H.set(usage=U.summary())
            reply = result.get("result") or "Done."
            reply, top = A.take_from_reply(reply)
            if top:
                log(f"actions saved: {top}")
                H.set(actions=A.hud_lines())
            self.answered.set()
            log(f"← claude {time.time()-t0:.0f}s, {result.get('num_turns')} turns")
            print("\n" + "─" * 60 + f"\n{reply}\n" + "─" * 60 + "\n", flush=True)
            chime("done")
            conf = parse_confirm(reply)
            if conf:
                spoken, question, actions = conf
                if spoken:
                    speak(_trim(spoken))
                bad = [a for a in actions if never_allowed(a)]
                if bad:
                    log(f"refused by voice: {bad}")
                    speak("That one needs your hands on the keyboard, not my voice. The command is on screen.")
                    return
                self.pending = (question, actions, time.time())
                H.set(question=question)
                log(f"? {question}  {actions}")
                speak(f"{question} Say yes or no.")
                _listen(self.awaiting_answer)
            else:
                pct = U.summary()["pct_5h"]
                if pct >= 80 and time.time() - getattr(self, "_warned_at", 0) > 3600:
                    self._warned_at = time.time()
                    reply += f" Heads up: I've used about {pct} percent of my five hour budget."
                if ANY_CONFIRM.search(reply):
                    log("malformed CONFIRM line; not reading it aloud")
                    reply = ANY_CONFIRM.sub("", reply).strip() + " I couldn't read the exact command, so it's on screen."
                speak(_trim(reply, limit))
                _listen(self.awaiting_followup)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            chime("error")
            speak("That took too long, so I stopped it.")
        except Exception as e:  # noqa: BLE001
            log(f"ERROR {e}")
            chime("error")
            speak("Something went wrong talking to Claude. Details are on screen.")
        finally:
            slow.cancel()
            self.proc = None
            self.busy.clear()
            H.set(busy=False)
            if not _speaking.is_set():
                H.set(state="confirm" if H.get("question") else "idle")


# ---------------------------------------------------------------- main loop
def main() -> None:
    from openwakeword.model import Model

    log("Loading models…")
    H.set(actions=A.hud_lines())
    verifier = Path(__file__).resolve().parent / "models" / "hey_jarvis_verifier.pkl"
    if C.VOICE_MATCH and verifier.exists():
        wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx",
                     custom_verifier_models={"hey_jarvis": str(verifier)}, custom_verifier_threshold=0.3)
        wake_threshold = C.VOICE_MATCH_THRESHOLD
        log("voice match: on (wakes for your voice only)")
    else:
        wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        wake_threshold = C.WAKE_THRESHOLD
    transcribe(np.zeros(SR, dtype=np.float32))  # warm Whisper
    if getattr(C, "REQUIRE_HEY", True):
        said_hey(np.zeros(SR, dtype=np.float32))  # load the small "hey" checker too
    brain = Brain()
    H.serve()
    H.set(usage=U.summary())

    def ask_remote(text: str) -> str:
        global _remote
        log(f"YOU (iPad): {text}")
        H.set(heard=text)
        _remote = []
        try:
            brain.handle(text)
            end = time.time() + C.CLAUDE_TIMEOUT_SEC + 30
            # only Claude answers on its own thread ("later" = queued behind another one); the rest is done by now
            while time.time() < end and (brain.busy.is_set() or any(
                    t.name.endswith(("(_ask_claude)", "(later)")) for t in threading.enumerate())):
                time.sleep(0.05)
            reply = " ".join(_remote).strip()
        except SystemExit:
            reply = "I can't shut down from the iPad."
        finally:
            _remote = None
            H.set(state="confirm" if H.get("question") else "idle")
        return reply or "Done."

    R.serve(ask_remote, T.wav)
    try:
        # no voice match here: it was trained on this computer's microphone, the tablet's sounds different
        ear = ipad.Ear(Model(wakeword_models=["hey_jarvis"], inference_framework="onnx"), C.WAKE_THRESHOLD, said_hey)
        ipad.serve(ask_remote, transcribe, T.wav, ear, instant, prepare)
    except Exception as e:  # noqa: BLE001 - no openssl, port taken: Jarvis still works without the iPad screen
        log(f"iPad screen is off: {e}")
    hud_proc = None
    hud_script = HERE / ("hud_win.py" if P.IS_WIN else "hud.py")
    P.kill_script(str(hud_script) if P.IS_MAC else hud_script.name)  # never two HUDs
    if P.IS_MAC and not (Path.home() / f"Library/LaunchAgents/{C._me.LAUNCH_LABEL}.menubar.plist").exists():
        subprocess.run(["pkill", "-f", str(HERE / "menubar.py")])  # old setup: icon was a child of Jarvis

    def start_hud():
        H.set(hud_visible=True, hud_started=time.time())
        hud_log = open(HERE / "logs" / "hud.log", "a")
        return subprocess.Popen([sys.executable, str(hud_script)], stdout=hud_log, stderr=hud_log)

    if C.SHOW_HUD:
        hud_proc = start_hud()
    else:
        H.set(hud_visible=False)
    if P.IS_MAC:
        subprocess.run(["pkill", "-f", "live_wallpaper.py"])  # catches copies started with a relative path too
    if P.IS_MAC and getattr(C, "LIVE_WALLPAPER", False):     # Mac only: desktop-level windows
        wall_log = open(HERE / "logs" / "live_wallpaper.log", "a")
        subprocess.Popen([sys.executable, str(HERE / "live_wallpaper.py")], stdout=wall_log, stderr=wall_log)
    menubar_agent = Path.home() / f"Library/LaunchAgents/{C._me.LAUNCH_LABEL}.menubar.plist"
    if P.IS_MAC and C.SHOW_MENUBAR and not menubar_agent.exists():   # Windows tray icon: coming   # the icon normally runs on its own (survives Stop)
        subprocess.Popen([sys.executable, str(HERE / "menubar.py")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def run_menu_command(cmd: str):
        nonlocal hud_proc
        log(f"menu: {cmd}")
        if cmd == "hud_hide" and hud_proc:
            hud_proc.terminate()
            hud_proc = None
            H.set(hud_visible=False)
        elif cmd == "hud_show" and (hud_proc is None or hud_proc.poll() is not None):
            hud_proc = start_hud()
        elif cmd in ("private_on", "private_off"):
            brain.private = cmd == "private_on"
            H.set(private=brain.private)
        elif cmd == "hud_restart":  # window came up blank and the page reload didn't fix it
            if hud_proc:
                hud_proc.terminate()
                hud_proc.wait(timeout=5)
            hud_proc = start_hud()
        elif cmd == "open_log":
            P.open_log(LOG_DIR / f"{dt.date.today()}.log")
    def hud_watchdog():
        """The page pings /beat every 2 s while it draws. Silent for 20 s = blank window: restart the HUD."""
        while True:
            time.sleep(5)
            if not H.get("hud_visible") or hud_proc is None or hud_proc.poll() is not None:
                continue
            now = time.time()
            if now - (H.get("hud_started") or now) > 30 and now - (H.get("hud_beat") or 0) > 20:
                log("HUD window blank; restarting it")
                H.commands.put("hud_restart")
                time.sleep(30)

    threading.Thread(target=hud_watchdog, daemon=True).start()

    def keep_local_warm():
        """Tiny local-model call every 3 min so macOS doesn't page the model out (was 11 s cold vs 2 s warm)."""
        while True:
            time.sleep(180)
            if H.get("state") == "idle":
                try:
                    # Ollama's MLX runner creeps from ~9 GB to 15+ GB over hours and the Mac starts swapping
                    # (answers went 2 s -> 20 s). Reload it fresh when it gets fat.
                    with urllib.request.urlopen(f"{C.OLLAMA_URL}/api/ps", timeout=5) as r:
                        size = max((m["size"] for m in json.loads(r.read())["models"]
                                    if m["name"] == C.LOCAL_MODEL), default=0)
                    if size > 11 * 2**30:
                        log(f"local model at {size / 2**30:.1f} GB; reloading it")
                        unload = json.dumps({"model": C.LOCAL_MODEL, "keep_alive": 0}).encode()
                        urllib.request.urlopen(urllib.request.Request(f"{C.OLLAMA_URL}/api/generate", unload,
                                               {"Content-Type": "application/json"}), timeout=30).read()
                        time.sleep(3)
                    L.ask_local("Say ok.", [])  # same system prompt as real questions, so it stays cached
                except Exception:
                    pass

    threading.Thread(target=keep_local_warm, daemon=True).start()

    def calendar_access():
        ok = MC.ensure_access()   # first run: macOS shows the Allow prompt for Calendars
        log(f"calendar access: {'yes' if ok else 'NO (System Settings > Privacy & Security > Calendars)'}")

    if P.IS_MAC:   # Windows: no calendar source yet
        threading.Thread(target=calendar_access, daemon=True).start()

    def notify(msg: str) -> None:
        P.notify(msg)
        H.set(notice=[time.time(), msg])   # the Windows tray icon shows it as a notification

    def run_scheduled(item: dict, how: str) -> None:
        text = item["text"]
        if item["kind"] == "reminder" or text.startswith("say: "):
            what = text[5:] if text.startswith("say: ") else text
            log(f"⏰ reminder ({how}): {what}")
            notify(f"Reminder: {what}")
            chime("followup")
            if how == "late":
                at = S.say_time(dt.datetime.fromtimestamp(item["at"]))
                speak(f"A reminder from {at}, while the {P.DEVICE} was asleep: {what}.")
            else:
                speak(f"Reminder, sir. {what[0].upper() + what[1:]}.")
            return
        # recurring task: wait until Jarvis is free (not talking, listening, working or asking you something)
        end = time.time() + S.TASK_GRACE.total_seconds()
        while time.time() < end and (brain.busy.is_set() or _listening.is_set() or _speaking.is_set()
                                     or brain.pending or brain.muted or _remote is not None):
            time.sleep(5)
        if time.time() >= end:
            log(f"⏰ skipped (never free): {text}")
            return
        log(f"⏰ scheduled task: {text}")
        H.set(heard=f"(scheduled) {text}")
        if not (L.BRIEFING.search(text) or L.DEBRIEF.search(text)):
            speak(f"Your scheduled task: {text}.")
        try:
            brain.handle(text)
        except SystemExit:
            pass

    def ready_time():   # while the iPad is open: the voice for this minute's time is made before you ask
        said = ""
        while True:
            now = P.now_str(TIME_A)
            if ipad.on_screen() and now != said and not brain.busy.is_set():
                try:
                    T.wav(now)
                except Exception:  # noqa: BLE001
                    pass
                said = now
            time.sleep(1)

    threading.Thread(target=ready_time, daemon=True).start()

    def clock():
        while True:
            time.sleep(15)
            try:
                for item, how in S.due():
                    threading.Thread(target=run_scheduled, args=(item, how), daemon=True).start()
            except Exception as e:  # noqa: BLE001
                log(f"scheduler error: {e}")

    threading.Thread(target=clock, daemon=True).start()
    def warm_local():
        L.warm_local()
        for line in C.REHEARSE:
            prepare(line)

    threading.Thread(target=warm_local, daemon=True).start()
    T.warm()  # load the voice before the first words
    for line in C.FIXED_REPLIES.values():   # made once now, so the iPad can play them at once
        try:
            T.wav(line)
        except Exception as e:  # noqa: BLE001
            log(f"couldn't prepare a fixed reply: {e}")

    preroll: deque[np.ndarray] = deque(maxlen=int(0.4 * SR / FRAME))
    wake_ring: deque[np.ndarray] = deque(maxlen=int(2.2 * SR / FRAME))  # to check for the "hey"
    noise_hist: deque[float] = deque(maxlen=150)  # ~12 s rolling noise floor
    cooldown_until = 0.0
    last_warm = time.time()
    on_ipad = False

    with Mic() as mic:
        log(f"Ready. Say 'Hey Jarvis'. Project: {brain.project}")
        speak("Jarvis online.")
        mic.drain()
        while True:
            f = mic.q.get()
            if time.time() - last_warm > 180 and H.get("state") == "idle" and not _speaking.is_set() and not on_ipad:   # 3 s: would hold up a question from the iPad
                transcribe(np.zeros(SR, dtype=np.float32))  # keep Whisper in memory (was 5.7 s cold vs 1.2 s)
                said_hey(np.zeros(SR, dtype=np.float32))
                last_warm = time.time()
            while not H.commands.empty():
                run_menu_command(H.commands.get_nowait())
            if _speaking.is_set():  # don't hear ourselves
                wake.reset()
                continue
            if ipad.on_screen() != on_ipad:
                on_ipad = not on_ipad
                log("iPad screen open: this microphone is off" if on_ipad else "iPad screen closed: listening here again")
            if on_ipad:  # one Jarvis at a time: the iPad does the listening
                brain.awaiting_followup.clear()
                brain.awaiting_answer.clear()
                wake.reset()
                preroll.clear()
                wake_ring.clear()
                continue
            if brain.awaiting_followup.is_set() and (brain.followup_sec <= 0 or brain.muted):
                brain.awaiting_followup.clear()
            if brain.awaiting_followup.is_set() and brain.followup_sec > 0:
                brain.awaiting_followup.clear()
                if brain.awaiting_answer.is_set() or brain.busy.is_set():
                    continue
                mic.drain()
                chime("followup")
                H.set(state="followup")
                noise = float(np.percentile(noise_hist, 20)) if noise_hist else 0.005
                _listening.set()
                try:
                    audio = record_command(mic, [], noise, grace=0.2, no_speech=brain.followup_sec,
                                           min_speech=0.35)
                finally:
                    _listening.clear()
                text = transcribe(audio)
                H.set(state="idle")
                if text and is_filler(text):
                    log(f"(ignored filler: {text})")
                    text = ""
                if text:
                    H.set(heard=text)
                    log(f"YOU (follow-up): {text}")
                    try:
                        brain.handle(text)
                    except SystemExit:
                        return
                else:
                    log("(no follow-up; back to wake word)")
                wake.reset()
                preroll.clear()
                mic.drain()
                continue
            if brain.awaiting_answer.is_set():
                brain.awaiting_answer.clear()
                mic.drain()
                chime("listen")
                H.set(state="listening")
                noise = float(np.percentile(noise_hist, 20)) if noise_hist else 0.005
                _listening.set()
                try:
                    audio = record_command(mic, [], noise, grace=0.2, min_speech=0.12)
                finally:
                    _listening.clear()
                text = transcribe(audio)
                log(f"YOU (answer): {text or '(nothing)'}")
                if text:
                    H.set(heard=text)
                if not text:
                    speak("I'll hold that. Say Hey Jarvis, yes, when you're ready.")
                else:
                    try:
                        brain.handle(text)
                    except SystemExit:
                        return
                wake.reset()
                preroll.clear()
                mic.drain()
                continue
            rms = float(np.sqrt(np.mean((f.astype(np.float32) / 32768) ** 2)))
            noise_hist.append(rms)
            H.set(level=rms, project=brain.project, private=brain.private)
            preroll.append(f)
            wake_ring.append(f)
            score = wake.predict(f)["hey_jarvis"]
            if score < wake_threshold or time.time() < cooldown_until:
                continue
            if getattr(C, "REQUIRE_HEY", True):
                ok, said = said_hey(np.concatenate(list(wake_ring)).astype(np.float32) / 32768)
                if not ok:
                    log(f"(wake {score:.2f} ignored, no 'hey': {said or '...'})")
                    wake.reset()
                    preroll.clear()
                    wake_ring.clear()
                    cooldown_until = time.time() + 1.0
                    continue
                log(f"(hey check heard: {said})")
            wake_ring.clear()

            log(f"Wake ({score:.2f})" + (" [muted]" if brain.muted else ""))
            if not brain.muted:
                chime("listen")
            H.set(state="listening", heard="", brain="")
            noise = float(np.percentile(noise_hist, 20)) if noise_hist else 0.005
            _listening.set()
            try:
                audio = record_command(mic, list(preroll), noise)
            finally:
                _listening.clear()
            wake.reset()
            preroll.clear()
            H.set(state="thinking", stt=True)   # HUD nearly pauses so Whisper gets the GPU
            try:
                text = transcribe(audio)
            finally:
                H.set(stt=False)
            cooldown_until = time.time() + 1.0
            if not text:
                log("(heard nothing)")
                H.set(state="idle")
                continue
            H.set(heard=text)
            log(f"YOU: {text}")
            try:
                brain.handle(text)
            except SystemExit:
                return
            mic.drain()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
        sys.exit(0)
