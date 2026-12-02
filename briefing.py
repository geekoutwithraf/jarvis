"""Facts for "Hey Jarvis, brief me" that don't need Claude: calendar, open pull requests, Jarvis usage.

Gmail (important unread, plus the people in personal.py BRIEFING_PEOPLE) is read by Claude in the same request,
using this text as its starting point. Run by hand:  .venv/bin/python briefing.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

import business as BIZ
import mac_calendar as MC
import usage as U

try:
    from personal import BRIEFING_GITHUB
except ImportError:
    BRIEFING_GITHUB = []


def _pr_args(target: str, merged_since: str | None = None) -> list[str]:
    """gh args for one personal.py BRIEFING_GITHUB entry: "owner" = all their repos, "owner/repo" = one repo."""
    if "/" in target:
        state = ["--state", "merged", "--search", f"merged:>={merged_since}"] if merged_since else ["--state", "open"]
        return ["pr", "list", "-R", target, *state, "--json", "number,title,updatedAt", "--limit", "30"]
    state = ["--merged-at", f">={merged_since}"] if merged_since else ["--state", "open"]
    return ["search", "prs", "--owner", target, *state, "--json", "repository,title,number,updatedAt", "--limit", "30"]


def _repo(pr: dict, target: str) -> str:
    return (pr.get("repository") or {}).get("name") or target.split("/")[-1]


def _gh(user: str, args: list[str]) -> list[dict]:
    tok = subprocess.run(["gh", "auth", "token", "--user", user], capture_output=True, text=True, timeout=10)
    if tok.returncode != 0:
        raise RuntimeError(f"no GitHub login for {user}")
    env = {**os.environ, "GH_TOKEN": tok.stdout.strip()}
    out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30, env=env)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-200:])
    return json.loads(out.stdout or "[]")


def _age(iso: str) -> str:
    days = (dt.date.today() - dt.date.fromisoformat(iso[:10])).days
    if days < 1:
        return "updated today"
    if days < 14:
        return f"last updated {days} day{'s' if days > 1 else ''} ago"
    if days < 60:
        return f"last updated {days // 7} weeks ago"
    return f"last updated {days // 30} months ago"


def pull_requests() -> list[str]:
    lines = []
    for user, target in BRIEFING_GITHUB:
        try:
            for pr in _gh(user, _pr_args(target)):
                repo = _repo(pr, target)
                lines.append(f"{repo} #{pr['number']}: {pr['title']} ({_age(pr['updatedAt'])})")
        except Exception as e:  # noqa: BLE001
            lines.append(f"(couldn't check {user}'s pull requests: {e})")
    return lines


def facts() -> str:
    prs = pull_requests()
    return "\n".join([
        MC.briefing_text(),
        "Open pull requests:" if prs else "Open pull requests: none.",
        *[f"- {p}" for p in prs],
        BIZ.facts(),
    ]).strip()


# ---------------------------------------------------------------- demo briefing (for recording videos)
def demo_facts() -> str:
    """Made-up calendar, pull requests and inbox, so a recorded "brief me" never shows real ones.
    On when personal.py BUSINESS_DEMO = True (the business numbers are made up then too)."""
    return "\n".join([
        "Today's calendar:",
        "- 10:00 AM: Call with a new customer about a bulk order (30 minutes)",
        "- 2:30 PM: Dentist",
        "Open pull requests:",
        "- shop-site #42: New product page (last updated 2 days ago)",
        "Inbox (demo, already read for you; do not search Gmail):",
        "- A customer, Dana, asks where her order is; it shipped Friday, no tracking sent yet",
        "- The payment processor says a card payment failed and the account suspends in 3 days",
        "- Two newsletters (skip)",
        BIZ.facts(),
    ]).strip()


# ---------------------------------------------------------------- evening debrief
try:
    from personal import PROJECTS_ROOT as _ROOT
except ImportError:
    _ROOT = "~/Projects"
PROJECTS = Path(_ROOT).expanduser()
LOG_DIR = Path(__file__).resolve().parent / "logs"
def commits_today() -> list[str]:
    """Commits made today in every git repo under ~/Projects (local work, pushed or not)."""
    out = []
    for git in sorted(PROJECTS.glob("**/.git")):
        if "node_modules" in git.parts or len(git.relative_to(PROJECTS).parts) > 4:
            continue
        repo = git.parent
        r = subprocess.run(["git", "-C", str(repo), "log", "--all", "--since=midnight", "--no-merges",
                            "--format=%s"], capture_output=True, text=True, timeout=15)
        msgs = list(dict.fromkeys(m.split("\n")[0][:120] for m in r.stdout.splitlines() if m.strip()))
        if msgs:
            out.append(f"{repo.name} ({len(msgs)} commit{'s' if len(msgs) > 1 else ''}): " + " | ".join(msgs[:8]))
    return out


def merged_today() -> list[str]:
    day = str(dt.date.today())
    lines = []
    for user, target in BRIEFING_GITHUB:
        try:
            for pr in _gh(user, _pr_args(target, day)):
                repo = _repo(pr, target)
                lines.append(f"{repo} #{pr['number']}: {pr['title']}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"(couldn't check {user}'s merged pull requests: {e})")
    return lines


def jarvis_requests_today() -> list[str]:
    f = LOG_DIR / f"{dt.date.today()}.log"
    if not f.exists():
        return []
    asks = []
    for line in f.read_text(errors="ignore").splitlines():
        if "] YOU" in line and ": " in line:
            t = line.split(": ", 1)[1].strip()
            if len(t.split()) >= 3 and not re.search(r"\b(debrief|brief me|briefing)\b", t, re.I):
                asks.append(t[:100])
    return asks[-25:]


def tomorrow_text() -> str:
    import scheduler as S
    tom = dt.date.today() + dt.timedelta(days=1)
    try:
        cal = MC.day_lines(tom)
        parts = ["Tomorrow's calendar:" if cal else "Tomorrow's calendar: nothing scheduled."]
        parts += [f"- {x}" for x in cal]
    except Exception:
        parts = ["Tomorrow's calendar: not available."]
    rem = [S.describe(x) for x in S.load() if x["kind"] == "reminder"
           and dt.datetime.fromtimestamp(x["at"]).date() == tom]
    rec = [S.describe(x) for x in S.load() if x["kind"] == "task" and tom.weekday() in x["days"]]
    if rem:
        parts += ["Reminders set for tomorrow:", *[f"- {x}" for x in rem]]
    if rec:
        parts += ["Recurring tasks tomorrow:", *[f"- {x}" for x in rec]]
    return "\n".join(parts)


def debrief_facts() -> str:
    c, m, j = commits_today(), merged_today(), jarvis_requests_today()
    return "\n".join([
        "Work committed today:" if c else "Work committed today: none.", *[f"- {x}" for x in c],
        "Pull requests merged today:" if m else "Pull requests merged today: none.", *[f"- {x}" for x in m],
        "Things he asked Jarvis today:" if j else "Things he asked Jarvis today: none.", *[f"- {x}" for x in j],
        tomorrow_text(),
        "Jarvis usage: " + U.spoken(),
    ])


if __name__ == "__main__":
    import sys
    print(debrief_facts() if "debrief" in sys.argv else facts())
