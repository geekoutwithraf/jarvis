"""Step 3: the free local model (Ollama) and the router that decides who answers.

local  = Ollama on this Mac. Free, private, ~1-2 s. Talks; cannot touch files.
claude = headless Claude Code. Uses the plan; does real work in projects.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import time
import urllib.request

import config as C
import plat as P
from pathlib import Path

PROFILE_FILE = Path(__file__).resolve().parent / "profile.md"
FACTS_FILE = Path(__file__).resolve().parent / "facts.json"  # old store, merged into the profile once


def _sections() -> list[tuple[str, str]]:
    try:
        text = PROFILE_FILE.read_text()
    except FileNotFoundError:
        return []
    out = []
    for chunk in text.split("\n## ")[1:]:
        head, _, body = chunk.partition("\n")
        out.append((head.strip(), body.strip()))
    return out


def profile_for_claude() -> str:
    """Whole profile (minus the editing comment) for Claude's system prompt."""
    secs = _sections()
    if not secs:
        return ""
    return ("\n\nWHAT YOU KNOW ABOUT " + C.OWNER.upper() + " (from " + str(PROFILE_FILE) + "; he can say 'remember that ...' "
            "to add to it, or 'open your profile' to edit it):\n"
            + "\n".join(f"## {h.replace(' (LOCAL)', '')}\n{b}" for h, b in secs))


def memory_for_claude() -> str:
    """Claude Code's memory index (MEMORY.md), read fresh each request so new memories show up."""
    try:
        idx = (C.MEMORY_DIR / "MEMORY.md").read_text().strip()
    except OSError:
        return ""
    return ("\n\nHIS PROJECT MEMORY: notes his main Claude Code sessions keep about his projects, clients and "
            "preferences. Index below; each (file.md) lives in " + str(C.MEMORY_DIR) + ". When a request touches "
            "a project, person or rule listed here, Read that note before answering or acting. Notes are dated "
            "snapshots: if a note and the repo disagree, trust the repo. The profile above wins over a note.\n" + idx)


def profile_for_local() -> str:
    """Only the short (LOCAL) sections, for the small model."""
    return "\n".join(f"{h.replace(' (LOCAL)', '')}:\n{b}" for h, b in _sections() if "(LOCAL)" in h)


def add_fact(fact: str) -> None:
    """Append a line under '## Remembered' in the profile (both brains read it)."""
    text = PROFILE_FILE.read_text()
    line = f"- {fact.strip()}"
    if "\n## Remembered" not in text:
        text = text.rstrip() + "\n\n## Remembered (LOCAL)\n"
    head, _, rest = text.partition("\n## Remembered")
    title, _, body = rest.partition("\n")
    nxt = body.find("\n## ")
    sec, tail = (body, "") if nxt < 0 else (body[:nxt], body[nxt:])
    sec = sec.rstrip() + "\n" + line + "\n"
    PROFILE_FILE.write_text(head + "\n## Remembered" + title + "\n" + sec + tail)


def _merge_old_facts() -> None:
    try:
        facts = json.loads(FACTS_FILE.read_text())
    except Exception:
        return
    have = PROFILE_FILE.read_text() if PROFILE_FILE.exists() else ""
    for f in facts:
        if f.strip() and f.strip() not in have:
            add_fact(f)
    FACTS_FILE.rename(FACTS_FILE.with_suffix(".json.merged"))


_merge_old_facts()

# ---------------------------------------------------------------- ollama


def ollama_up() -> bool:
    try:
        urllib.request.urlopen(f"{C.OLLAMA_URL}/api/version", timeout=2)
        return True
    except Exception:
        return False


def ensure_ollama() -> bool:
    if ollama_up():
        return True
    if not P.ollama_start():   # not installed: go straight to Claude instead of waiting for it
        return False
    for _ in range(30):
        time.sleep(1)
        if ollama_up():
            return True
    return False


def ask_local(text: str, history: list[dict]) -> str:
    """One chat turn. history is mutated (kept short)."""
    history.append({"role": "user", "content": text})
    del history[:-C.LOCAL_HISTORY_MESSAGES]
    body = json.dumps({
        "model": C.LOCAL_MODEL,
        "messages": [{"role": "system", "content": local_system_prompt()}, *history],
        "stream": False,
        "think": False,          # gemma4/qwen3 "think" first; that's slow and leaves content empty
        "keep_alive": "60m",
        "options": {"num_predict": 220, "temperature": 0.4},
    }).encode()
    req = urllib.request.Request(f"{C.OLLAMA_URL}/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        reply = json.loads(r.read())["message"]["content"].strip()
    history.append({"role": "assistant", "content": reply})
    return reply


def warm_local() -> None:
    try:
        if ensure_ollama():
            ask_local("Say ready.", [])
    except Exception:
        pass


def local_system_prompt() -> str:
    now = P.now_str("%A, %B %-d, %Y, %-I:%M %p")
    prof = profile_for_local()
    block = ("What you know about " + C.OWNER + " and things he told you. These are true and override your training:\n"
             + prof + "\n") if prof else ""
    return C.LOCAL_SYSTEM_PROMPT.format(now=now, facts=block)


# ---------------------------------------------------------------- routing

_PROJECT_WORDS = sorted({w for n, c in C.PROJECTS.items() for w in [n, *c["aliases"]]}, key=len, reverse=True)
WORK = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in C.WORK_WORDS + _PROJECT_WORDS) + r")\b", re.I)
QUESTION = re.compile(
    r"^(what|what's|whats|who|who's|when|where|why|how|is|are|was|were|can|could|does|do|did|should|"
    r"tell me|explain|define|describe|give me|convert|calculate|translate|spell|how's|which)\b", re.I)
FOLLOW_UP = re.compile(r"^(and|also|now|then|what about|how about|ok(ay)?|so|but|same|that|it|those|them|this|"
                       r"i said|i meant|i mean|no,? i said|sorry|what i (said|meant)|i asked|again|repeat)\b", re.I)
CORRECTION = re.compile(r"^(actually|no,|nope,|that's wrong|that is wrong|that's not right|wrong|"
                        r"not quite|incorrect)\b[,.]?\s*", re.I)
REMEMBER = re.compile(r"^(remember( that)?|note( that)?|for the record)\b[,:]?\s*", re.I)
FORCE_CLAUDE = re.compile(r"^(ask claude|claude|use claude|ask claude anyway|try claude)\b[,:]?\s*", re.I)
# family / personal questions: the profile's (LOCAL) part has the answer, so skip Claude (~1.5 s vs ~4 s)
PERSONAL = re.compile(
    r"^(who|what|when|where|how many|how old|tell me|do you know|name)\b.*\bmy\b.*\b(wife|husband|kids?|children|"
    r"sons?|daughters?|grand ?kids?|grandchildren|grandsons?|granddaughters?|family|grandma|grandmother|"
    r"mom|mother|dad|father|brothers?|sisters?|birthday|anniversary)\b", re.I)
# "think hard about X" / "X, think hard" -> Claude on the stronger model, for that one request
THINK_HARD = re.compile(
    r"^(think (really |extra |very )?hard(er)?|use opus|ask opus|deep think|think deeply)\b[,:]?\s*((about|on)\s+)?"
    r"|[,.]?\s*(think (really |extra |very )?hard(er)?( about (it|this|that))?|use opus)[.?!]?$", re.I)
# "brief me" / "daily briefing" / "catch me up"
DEBRIEF = re.compile(r"\b(de-?brief( me)?|(evening|daily|end of (the )?day|nightly) (debrief|recap|wrap[- ]?up)|wrap up (the|my) day|what did (i|we) (get done|accomplish|do) today)\b", re.I)
BRIEFING = re.compile(r"\b(brief me|(daily|morning|evening|my) briefing|briefing|catch me up|what did i miss)\b", re.I)
FORCE_LOCAL = re.compile(r"^(quick question|locally|ask locally|privately|off the record)\b[,:]?\s*", re.I)


def route(text: str, last: tuple[str, float] | None) -> tuple[str, str, str]:
    """-> (who, text-with-override-removed, reason). who is 'local' or 'claude'."""
    if m := FORCE_CLAUDE.match(text):
        return "claude", text[m.end():] or text, "you asked for Claude"
    if m := FORCE_LOCAL.match(text):
        return "local", text[m.end():] or text, "you asked for local"
    if m := REMEMBER.match(text):
        return "fact", text[m.end():], "remember"
    if last and last[0] == "local" and time.time() - last[1] < C.FOLLOW_UP_SEC and CORRECTION.match(text):
        return "fact", text[CORRECTION.match(text).end():] or text, "correction"
    if PERSONAL.search(text) and len(text.split()) <= C.LOCAL_MAX_WORDS:
        return "local", text, "family question"
    if WORK.search(text):  # work words always win, even mid-conversation
        return "claude", text, "work request"
    if last and time.time() - last[1] < C.FOLLOW_UP_SEC and FOLLOW_UP.match(text):
        return last[0], text, "follow-up"
    if last and last[0] == "claude" and time.time() - last[1] < C.FOLLOW_UP_SEC:
        return "claude", text, "continuing Claude conversation"
    if last and last[0] == "local" and time.time() - last[1] < C.FOLLOW_UP_SEC \
            and len(text.split()) <= C.LOCAL_MAX_WORDS:
        return "local", text, "continuing local chat"
    if QUESTION.match(text) and len(text.split()) <= C.LOCAL_MAX_WORDS:
        return "local", text, "general question"
    return "claude", text, "default"


# ---------------------------------------------------------------- Claude limit

LIMIT = re.compile(
    r"(usage limit|rate limit|limit (reached|hit|exceeded)|hit your limit|out of (extra )?usage|"
    r"quota|too many requests|overloaded|credit balance)", re.I)


def limit_reset(text: str) -> float:
    """Best guess at when the limit resets, as epoch seconds."""
    if m := re.search(r"\|(\d{10})\b", text):
        return float(m.group(1))
    if m := re.search(r"resets?\s*(?:at\s*)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)", text, re.I):
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        t = dt.datetime.now().replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
        if t < dt.datetime.now():
            t += dt.timedelta(days=1)
        return t.timestamp()
    return time.time() + C.LIMIT_FALLBACK_MIN * 60


def say_time(epoch: float) -> str:
    return P.ftime(dt.datetime.fromtimestamp(epoch), "%-I:%M %p")
