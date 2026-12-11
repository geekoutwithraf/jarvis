"""Reminders and recurring tasks, spoken by voice. Saved in schedule.json so they survive restarts.

  "remind me at 3 to call Sam"            one-off, spoken at 3 PM
  "remind me in 20 minutes to check the oven"
  "every morning at 8 brief me"           recurring: runs "brief me" as if you'd said it
  "every weekday at 9 check my pull requests"
  "what reminders do I have" / "what's scheduled"
  "cancel the reminder about Sam" / "stop the morning briefing" / "cancel all reminders"
  "move my briefing to 7"

Parsing is plain regex, no model: Jarvis says back the exact time it understood.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
from pathlib import Path

import plat as P

FILE = Path(__file__).resolve().parent / "schedule.json"
TASK_GRACE = dt.timedelta(hours=2)   # Mac asleep at 8, awake at 9:30: still run; later than 2 h: skip today
DEFAULT = [{"id": 1, "kind": "task", "text": "brief me", "time": "08:00", "days": [0, 1, 2, 3, 4, 5, 6]}]

DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
       "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
       "thirty": 30, "forty": 40, "forty-five": 45, "forty five": 45, "fifty": 50, "ninety": 90}
_lock = threading.Lock()
_orig = ""


# ---------------------------------------------------------------- storage
def load() -> list[dict]:
    try:
        return json.loads(FILE.read_text())
    except FileNotFoundError:
        save(DEFAULT)
        return [dict(x) for x in DEFAULT]
    except Exception:
        return []


def save(items: list[dict]) -> None:
    FILE.write_text(json.dumps(items, indent=1))


def _add(item: dict) -> dict:
    with _lock:
        items = load()
        item["id"] = max((x["id"] for x in items), default=0) + 1
        items.append(item)
        save(items)
    return item


# ---------------------------------------------------------------- time words
def _norm(text: str) -> str:
    t = text.lower()
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", t)          # "3 p.m." -> "3 pm"
    t = re.sub(r"\b(\d{1,2})([ap]m)\b", r"\1 \2", t)       # "3pm" -> "3 pm"
    t = re.sub(r"\bo'?clock\b", "", t)
    for w in sorted(NUM, key=len, reverse=True):
        if w in ("a", "an"):
            continue
        t = re.sub(rf"\b{w}\b", str(NUM[w]), t)
    return re.sub(r"\s+", " ", t).strip()


_IN = re.compile(r"\bin (?:(a|an|\d+)(?: and a half)? |half an? )?(minutes?|mins?|hours?|hrs?)\b|\bin half an hour\b")
_AT = re.compile(r"\b(?:at (\d{1,2})(?::(\d{2}))?(?: (am|pm))?|(\d{1,2})(?::(\d{2}))? (am|pm)|at (noon|midnight))\b")


def _hour(h: int, ampm: str | None, hint: str) -> int:
    if ampm == "am":
        return 0 if h == 12 else h
    if ampm == "pm":
        return h if h == 12 else h + 12
    if h > 12:
        return h
    if hint == "am":
        return 0 if h == 12 else h
    if hint == "pm":
        return h if h == 12 else h + 12
    return h if 7 <= h <= 12 else h + 12 if h < 7 else h   # 1-6 -> afternoon, 7-11 -> morning, 12 noon


def _hint(t: str) -> str:
    if re.search(r"\b(morning|breakfast)\b", t):
        return "am"
    if re.search(r"\b(afternoon|evening|tonight|night|dinner)\b", t):
        return "pm"
    return ""


def _at(t: str) -> tuple[int, int, re.Match] | None:
    m = _AT.search(t)
    if not m:
        return None
    if m.group(7):
        return (12 if m.group(7) == "noon" else 0), 0, m
    h, mi, ap = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
    h, mi = int(h), int(mi or 0)
    if h > 23 or mi > 59:
        return None
    return _hour(h, ap, _hint(t)), mi, m


def _strip(t: str, *spans: tuple[int, int]) -> str:
    for a, b in sorted(spans, reverse=True):
        t = t[:a] + " " + t[b:]
    return t


def _clean_task(t: str, swap: bool = True) -> str:
    t = re.sub(r"\b(please|jarvis|tomorrow|today|tonight|this (morning|afternoon|evening))\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" ,.:;")
    while (u := re.sub(r"^(to|that|about|of|i (need|have) to|i should|i must)\b ?", "", t).strip(" ,.")) != t:
        t = u
    if not swap:   # recurring tasks are re-run as commands: keep "brief me", "check my PRs"
        return t
    t = re.sub(r"\b(my|me|i|i'm|i am)\b", lambda m: {"my": "your", "me": "you", "i": "you",
                                                       "i'm": "you're", "i am": "you are"}[m.group(1)], t)
    return t


def _recase(task: str, original: str) -> str:
    """Parsing lowercases everything; give names their capitals back (names, project names)."""
    orig = {w.lower(): w for w in re.findall(r"[A-Za-z][A-Za-z']*", original) if not w.isupper() or len(w) > 1}
    return re.sub(r"[a-z][a-z']*", lambda m: orig.get(m.group(0), m.group(0))
                  if m.group(0) not in ("i", "my", "me") else m.group(0), task)


def say_time(d: dt.datetime) -> str:
    now = dt.datetime.now()
    day = "" if d.date() == now.date() else "tomorrow at " if d.date() == now.date() + dt.timedelta(days=1) \
        else d.strftime("%A at ")
    return day + P.ftime(d, "%-I:%M %p").replace(":00 ", " ")


def _hm(s: str) -> str:
    h, m = map(int, s.split(":"))
    return P.ftime(dt.time(h, m), "%-I:%M %p").replace(":00 ", " ")


def _days_said(days: list[int]) -> str:
    if len(days) == 7:
        return "every day"
    if days == [0, 1, 2, 3, 4]:
        return "every weekday"
    if days == [5, 6]:
        return "every weekend day"
    return "every " + " and ".join(DAY_NAMES[d].title() for d in days)


def describe(x: dict) -> str:
    if x["kind"] == "reminder":
        return f"{say_time(dt.datetime.fromtimestamp(x['at']))}: {x['text']}"
    what = "your briefing" if re.search(r"\bbrief", x["text"]) else \
        "remind you to " + x["text"][5:] if x["text"].startswith("say: ") else x["text"]
    return f"{_days_said(x['days'])} at {_hm(x['time'])}: {what}"


# ---------------------------------------------------------------- voice commands
REMIND = re.compile(r"\b(remind me|set (a|an) (reminder|alarm)|reminder (to|at|in))\b", re.I)
EVERY = re.compile(r"\b(?:every|each) (day|morning|afternoon|evening|night|weekday|weekend|"
                   r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:s)?(?:(?:,? and|,) "
                   r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?)*)\b|\bdaily\b|\bweekdays\b", re.I)
LIST = re.compile(r"\b(what|which|list|read|any|tell me)\b.*\b(reminders?|scheduled|routines?|recurring)\b|"
                  r"\bwhat'?s scheduled\b", re.I)
CANCEL = re.compile(r"\b(cancel|delete|remove|stop|clear|turn off|get rid of|drop)\b", re.I)
MOVE = re.compile(r"\b(move|change|push|reschedule|switch)\b.*\bto\b", re.I)
TARGET = re.compile(r"\b(reminders?|scheduled|routines?|recurring|every|briefing|daily|alarm)\b", re.I)


def handle(text: str) -> str | None:
    """Returns what to say, or None if this isn't a scheduling command."""
    global _orig
    _orig = text
    t = _norm(text)
    t = re.sub(r"^(hey )?jarvis,? ", "", t)

    if LIST.search(t) and len(t.split()) <= 12 and not CANCEL.search(t):
        items = load()
        if not items:
            return "Nothing scheduled, sir."
        rem = [describe(x) for x in sorted(items, key=lambda x: x.get("at", 0)) if x["kind"] == "reminder"]
        task = [describe(x) for x in items if x["kind"] == "task"]
        parts = []
        if rem:
            parts.append(f"{len(rem)} reminder{'s' if len(rem) > 1 else ''}. " + ". ".join(rem))
        if task:
            parts.append(f"{len(task)} recurring. " + ". ".join(task))
        return ". ".join(parts) + "."

    if CANCEL.search(t) and TARGET.search(t) and not REMIND.search(t) and len(t.split()) <= 14:
        return _cancel(t)

    if MOVE.search(t) and TARGET.search(t):
        t2 = re.sub(r"\bto (\d)", r"at \1", t)
        if a := _at(t2):
            return _move(t2, a[0], a[1])

    if EVERY.search(t) and (a := _at(t)):
        return _recurring(t, a)

    if REMIND.search(t):
        return _reminder(t)
    return None


def _reminder(t: str) -> str:
    now = dt.datetime.now()
    body = t[REMIND.search(t).end():]
    when, span = None, None
    if m := _IN.search(body):
        n = m.group(1)
        if "half" in m.group(0) and not n:
            mins = 30
        else:
            mins = int(NUM.get(n, n) if n else 1) * (60 if m.group(2) and m.group(2).startswith("h") else 1)
            if "and a half" in m.group(0):
                mins += 30 if m.group(2).startswith("h") else 0
        when, span = now + dt.timedelta(minutes=mins), m.span()
    elif a := _at(body):
        h, mi, m = a
        day = now.date() + dt.timedelta(days=1) if re.search(r"\btomorrow\b", body) else now.date()
        when = dt.datetime.combine(day, dt.time(h, mi))
        if when <= now and not re.search(r"\btomorrow\b", body):
            ampm_said = re.search(r"\b(am|pm|noon|midnight)\b", m.group(0)) or _hint(body)
            if not ampm_said and h < 12 and dt.datetime.combine(day, dt.time(h + 12, mi)) > now:
                when = dt.datetime.combine(day, dt.time(h + 12, mi))   # "at 3" said at 1 PM = 3 PM
            else:
                when += dt.timedelta(days=1)
        span = m.span()
    if when is None:
        return "When should I remind you, sir? For example: remind me at three to call Sam."
    what = _recase(_clean_task(_strip(body, span)), _orig) or "this"
    _add({"kind": "reminder", "text": what, "at": when.timestamp()})
    return f"I'll remind you {say_time(when) if when.date() != now.date() else 'at ' + say_time(when)} to {what}." \
        if not what.startswith("this") else f"I'll remind you at {say_time(when)}."


def _recurring(t: str, a: tuple) -> str:
    h, mi, m = a
    ev = EVERY.search(t)
    word = ev.group(1) or ("weekday" if "weekdays" in ev.group(0) else "day")
    if word in ("day", "morning", "afternoon", "evening", "night"):
        days = list(range(7))
    elif word == "weekday":
        days = [0, 1, 2, 3, 4]
    elif word == "weekend":
        days = [5, 6]
    else:
        days = sorted({i for i, d in enumerate(DAY_NAMES) if d in word})
    raw = re.sub(r"^\W*(at|on)?\s*", "", _strip(t, ev.span(), m.span()).strip())
    if r := REMIND.search(raw):   # "every day at 7 remind me to take vitamins": just say it
        task = "say: " + _recase(_clean_task(raw[r.end():]), _orig)
    else:
        task = _recase(_clean_task(raw, swap=False), _orig)
    if task in ("", "say: "):
        return "Every day at that time, do what, sir?"
    with _lock:
        items = load()
        same = [x for x in items if x["kind"] == "task" and x["text"].lower() == task.lower()]
        if same:   # already scheduled: update its time and days instead of doubling it
            item = same[0]
            item.update(time=f"{h:02d}:{mi:02d}", days=days)
            item.pop("last_run", None)
            save(items)
    if not same:
        item = _add({"kind": "task", "text": task, "time": f"{h:02d}:{mi:02d}", "days": days})
    return f"Done. {describe(item)[0].upper() + describe(item)[1:]}."


def _match(t: str, items: list[dict]) -> list[dict]:
    noise = {"cancel", "delete", "remove", "stop", "clear", "turn", "off", "get", "rid", "of", "drop", "the", "my",
             "reminder", "reminders", "scheduled", "routine", "recurring", "about", "for", "to", "a", "that",
             "move", "change", "push", "reschedule", "switch", "every", "daily", "please", "jarvis", "task", "at",
             "am", "pm", "one", "alarm"}
    words = {w for w in re.findall(r"[a-z']+", t) if w not in noise}
    words |= {"brief"} if "briefing" in words else set()
    scored = []
    for x in items:
        text = x["text"].lower()
        hits = sum(1 for w in words if w in text or (w == "morning" and x.get("time", "99") < "12"))
        if hits:
            scored.append((hits, x))
    if not scored:
        return []
    best = max(s for s, _ in scored)
    return [x for s, x in scored if s == best]


def _cancel(t: str) -> str:
    with _lock:
        items = load()
        if re.search(r"\b(all|everything)\b", t):
            kind = "reminder" if re.search(r"\breminders\b", t) and not re.search(r"\b(routines|recurring|everything)\b", t) else None
            keep = [x for x in items if kind and x["kind"] != kind]
            save(keep)
            n = len(items) - len(keep)
            return f"Cleared {n} item{'s' if n != 1 else ''}." if n else "There was nothing to clear."
        hits = _match(t, items)
        if not hits and len([x for x in items if x["kind"] == "reminder"]) == 1 and "reminder" in t:
            hits = [x for x in items if x["kind"] == "reminder"]
        if len(hits) != 1:
            if not items:
                return "Nothing is scheduled."
            return ("I'm not sure which one. You have: " if hits or items else "") + \
                ". ".join(describe(x) for x in (hits or items)) + "."
        save([x for x in items if x["id"] != hits[0]["id"]])
    return f"Cancelled: {describe(hits[0])}."


def _move(t: str, h: int, mi: int) -> str:
    with _lock:
        items = load()
        hits = _match(_strip(t, _at(t)[2].span()), items)
        if len(hits) != 1:
            return "Which one should I move? " + ". ".join(describe(x) for x in (hits or items)) + "."
        x = hits[0]
        if x["kind"] == "task":
            x["time"] = f"{h:02d}:{mi:02d}"
            x.pop("last_run", None)
        else:
            when = dt.datetime.combine(dt.datetime.fromtimestamp(x["at"]).date(), dt.time(h, mi))
            x["at"] = (when if when > dt.datetime.now() else when + dt.timedelta(days=1)).timestamp()
        save(items)
    return f"Moved. {describe(x)[0].upper() + describe(x)[1:]}."


# ---------------------------------------------------------------- the clock
def due(now: dt.datetime | None = None) -> list[tuple[dict, str]]:
    """Items to fire now: (item, 'on time' | 'late'). Marks them done in the file.

    Reminders: fire once, late ones too (Mac was asleep). Recurring: once per day, within TASK_GRACE.
    """
    now = now or dt.datetime.now()
    fire = []
    with _lock:
        items = load()
        keep, changed = [], False
        for x in items:
            if x["kind"] == "reminder":
                at = dt.datetime.fromtimestamp(x["at"])
                if now >= at:
                    fire.append((x, "late" if now - at > dt.timedelta(minutes=10) else "on time"))
                    changed = True
                    continue
            elif now.weekday() in x["days"] and x.get("last_run") != str(now.date()):
                at = dt.datetime.combine(now.date(), dt.time(*map(int, x["time"].split(":"))))
                if now >= at:
                    x["last_run"] = str(now.date())
                    changed = True
                    if now - at <= TASK_GRACE:
                        fire.append((x, "on time"))
            keep.append(x)
        if changed:
            save(keep)
    return fire


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        print(handle(" ".join(sys.argv[1:])))
    for x in load():
        print("-", describe(x), x)
