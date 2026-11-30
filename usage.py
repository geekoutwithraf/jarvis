"""Track how much Claude Jarvis uses (from claude -p's own result numbers).

Stored in logs/usage.json (not in git). Cost is the API-equivalent dollar figure Claude Code
reports; the plan doesn't bill per call, but it's the best available gauge of how fast Jarvis
eats into the 5-hour limit window.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path

import config as C

FILE = Path(__file__).resolve().parent / "logs" / "usage.json"
WINDOW = 5 * 3600
_lock = threading.Lock()


def _load() -> dict:
    try:
        return json.loads(FILE.read_text())
    except Exception:
        return {"calls": []}


def _save(d: dict) -> None:
    cutoff = time.time() - 8 * 86400
    d["calls"] = [c for c in d["calls"] if c["t"] > cutoff]
    FILE.write_text(json.dumps(d))


def record(kind: str, result: dict | None = None) -> None:
    """kind: 'claude' or 'local'."""
    entry = {"t": time.time(), "k": kind}
    if result:
        u = result.get("usage") or {}
        entry["cost"] = float(result.get("total_cost_usd") or 0)
        entry["tok"] = int(u.get("input_tokens", 0) + u.get("output_tokens", 0)
                           + u.get("cache_creation_input_tokens", 0))
    with _lock:
        d = _load()
        d["calls"].append(entry)
        _save(d)


def summary() -> dict:
    with _lock:
        calls = _load()["calls"]
    now = time.time()
    midnight = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
    today = [c for c in calls if c["t"] >= midnight]
    win = [c for c in calls if c["t"] >= now - WINDOW and c["k"] == "claude"]
    win_cost = sum(c.get("cost", 0) for c in win)
    return {
        "claude_today": sum(c["k"] == "claude" for c in today),
        "local_today": sum(c["k"] == "local" for c in today),
        "cost_today": round(sum(c.get("cost", 0) for c in today), 2),
        "cost_5h": round(win_cost, 2),
        "budget_5h": C.CLAUDE_5H_BUDGET_USD,
        "pct_5h": min(100, round(100 * win_cost / C.CLAUDE_5H_BUDGET_USD)) if C.CLAUDE_5H_BUDGET_USD else 0,
    }


def spoken() -> str:
    s = summary()
    return (f"Today I've asked Claude {s['claude_today']} times, about {s['cost_today']:.2f} dollars of usage, "
            f"and answered {s['local_today']} locally for free. In the last five hours I've used about "
            f"{s['pct_5h']} percent of my budget.")
