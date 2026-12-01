"""Top 3 for today + the accountability loop.

The morning briefing ends with three ranked actions. Jarvis keeps them in actions.json (not committed) and
brings back anything still open: an action that has been on the list for 3 days or more is "overdue" and
goes first in every briefing until it's done or killed.

By voice:
  "what's my top three" / "what should I work on today"   -> reads the open list (no Claude needed)
  "done with number two" / "I finished the Stripe one"     -> marks it done
  "kill number three" / "drop the newsletter one"           -> removes it for good

Run by hand:  .venv/bin/python actions.py   (prints the list)
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
from pathlib import Path

FILE = Path(__file__).resolve().parent / "actions.json"
OVERDUE_DAYS = 3
SHOW_MAX = 8   # open items handed to the briefing

# Claude ends the briefing with:  ACTIONS: first ;; second ;; third
ACTIONS_LINE = re.compile(r"^\W*ACTIONS\W*:\s*(.+?)\s*$", re.M | re.I)

TOP = re.compile(r"\b(top (3|three)( (things|actions|priorities))?|my priorities|(what|which) should i "
                 r"(do|work on|focus on|tackle)|my (action|to ?do) list|what'?s on my list)\b", re.I)
DONE_WORDS = re.compile(r"\b(done( with)?|finished|completed?|did|knocked out|cross(ed)? off|check(ed)? off)\b", re.I)
KILL_WORDS = re.compile(r"\b(kill|drop|scrap|remove|forget( about)?|skip|cancel|delete)\b", re.I)
_NUM = {"one": 1, "first": 1, "1": 1, "two": 2, "second": 2, "2": 2, "three": 3, "third": 3, "3": 3,
        "four": 4, "fourth": 4, "4": 4, "five": 5, "fifth": 5, "5": 5}
NUM_REF = re.compile(r"\b(?:number|item|action|priority|task|the)\s+(one|two|three|four|five|[1-5])\b|"
                     r"\b(first|second|third|fourth|fifth)\b(?:\s+(?:one|item|action|thing|priority))?", re.I)
# a done/kill only counts when it clearly points at the list, so "remove the header" stays a normal request
LIST_REF = re.compile(r"\b(off (my|the) list|from (my|the) list|on (my|the) list|the [\w']+( [\w']+)? one|"
                      r"action( item)?|priority|to ?do)\b", re.I)
DONE_START = re.compile(r"^(i('ve| have)? (just )?(finished|did|completed|knocked out)|done with|finished)\b", re.I)
_STOP = set("the a an my to of and for on in with from that this it is be do get i".split())


def _today() -> str:
    return dt.date.today().isoformat()


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text())
    except (OSError, ValueError):
        data = {}
    data.setdefault("items", [])
    data.setdefault("last_listed", [])
    return data


def _save(data: dict) -> None:
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(FILE)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _words(s: str) -> set[str]:
    return {w for w in _norm(s).split() if w not in _STOP and len(w) > 2}


def _age(item: dict) -> int:
    return (dt.date.today() - dt.date.fromisoformat(item["added"])).days


def open_items() -> list[dict]:
    items = [i for i in _load()["items"] if i["status"] == "open"]
    # overdue first (oldest first), then newest suggestions in their ranked order
    def key(i: dict) -> tuple:
        a = _age(i)
        return (0, -a, i.get("rank", 9)) if a >= OVERDUE_DAYS else (1, a, i.get("rank", 9))
    return sorted(items, key=key)


def record(texts: list[str]) -> list[str]:
    """Save the briefing's top actions. A text that matches an open item counts as raised again, not new."""
    data = _load()
    today = _today()
    opened = [i for i in data["items"] if i["status"] == "open"]
    saved = []
    for rank, text in enumerate(t.strip(" .") for t in texts):
        if not text:
            continue
        best = max(opened, key=lambda i: difflib.SequenceMatcher(None, _norm(i["text"]), _norm(text)).ratio(),
                   default=None)
        if best and difflib.SequenceMatcher(None, _norm(best["text"]), _norm(text)).ratio() >= 0.72:
            if today not in best["raised"]:
                best["raised"].append(today)
            continue
        item = {"id": max([i["id"] for i in data["items"]], default=0) + 1, "text": text, "added": today,
                "raised": [today], "rank": rank + 1, "status": "open", "closed": None}
        data["items"].append(item)
        opened.append(item)
        saved.append(text)
    _save(data)
    return saved


def take_from_reply(reply: str) -> tuple[str, list[str]]:
    """Strip the ACTIONS line from Claude's answer (never read aloud) and save its actions."""
    m = ACTIONS_LINE.search(reply)
    if not m:
        return reply, []
    texts = [t for t in re.split(r"\s*;;\s*|\s*\|\|\|\s*", m.group(1)) if t.strip()][:5]
    record(texts)
    return ACTIONS_LINE.sub("", reply).strip(), texts


def briefing_text() -> str:
    """The open list, for Claude to rank against when it picks today's top 3."""
    items = open_items()[:SHOW_MAX]
    if not items:
        return "Open actions from earlier briefings: none."
    lines = ["Open actions from earlier briefings (not done yet):"]
    for i in items:
        age = _age(i)
        when = "suggested today" if age == 0 else f"suggested {age} day{'s' if age > 1 else ''} ago"
        flag = " — OVERDUE: still not done or killed" if age >= OVERDUE_DAYS else ""
        lines.append(f"- {i['text']} ({when}, raised in {len(i['raised'])} briefing"
                     f"{'s' if len(i['raised']) > 1 else ''}){flag}")
    return "\n".join(lines)


def _say_list(items: list[dict]) -> str:
    words = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"]
    return " ".join(f"{words[n]}, {i['text'].rstrip('.')}." for n, i in enumerate(items))


def spoken_top() -> str:
    items = open_items()
    if not items:
        return "Your list is clear, sir. Say brief me and I'll pick today's top three."
    data = _load()
    shown = items[:3]
    data["last_listed"] = [i["id"] for i in shown]
    _save(data)
    overdue = [i for i in shown if _age(i) >= OVERDUE_DAYS]
    head = "Your top three." if len(shown) == 3 else f"You have {len(shown)} open."
    out = f"{head} {_say_list(shown)}"
    if overdue:
        o = overdue[0]
        out += f" Number one has been waiting {_age(o)} days. Do it today, or say kill number one."
    if len(items) > 3:
        out += f" {len(items) - 3} more after that."
    return out


def _find(text: str, items: list[dict], last: list[int]) -> dict | None:
    m = NUM_REF.search(text)
    if m:
        n = _NUM[(m.group(1) or m.group(2)).lower()]
        ids = last or [i["id"] for i in items[:5]]
        if n <= len(ids):
            return next((i for i in items if i["id"] == ids[n - 1]), None)
        return None
    said = _words(text)
    best, score = None, 0.0
    for i in items:
        w = _words(i["text"])
        s = len(said & w) / max(1, min(len(w), 4))
        if s > score:
            best, score = i, s
    return best if score >= 0.5 else None


def handle(text: str) -> str | None:
    """Voice commands for the list. Returns what to say, or None if this isn't about the list."""
    low = text.lower().strip(" .?!")
    if len(low.split()) > 14:
        return None
    if TOP.search(low) and not DONE_WORDS.search(low) and not KILL_WORDS.search(low):
        return spoken_top()
    done, kill = DONE_WORDS.search(low), KILL_WORDS.search(low)
    if not (done or kill):
        return None
    pointed = NUM_REF.search(low) or LIST_REF.search(low) or (done and DONE_START.search(low))
    if not pointed:
        return None
    data = _load()
    items = open_items()
    if not items:
        return None
    hit = _find(low, items, data.get("last_listed", []))
    if not hit:
        return None if not NUM_REF.search(low) else "I couldn't tell which one. Say what's my top three, then the number."
    for i in data["items"]:
        if i["id"] == hit["id"]:
            i["status"] = "killed" if kill and not done else "done"
            i["closed"] = _today()
    _save(data)
    left = len(items) - 1
    rest = f" {left} left on the list." if left else " That clears the list."
    if kill and not done:
        return f"Killed: {hit['text'].rstrip('.')}.{rest}"
    return f"Nicely done. Crossed off {hit['text'].rstrip('.')}.{rest}"


def hud_lines() -> list[str]:
    return [i["text"] for i in open_items()[:3]]


if __name__ == "__main__":
    print(briefing_text())
