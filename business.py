"""Read-only business numbers for the morning briefing: sales from Stripe, visits from Cloudflare Web Analytics.

Nothing here can change anything: it only sends GET requests to Stripe and read-only GraphQL queries to
Cloudflare. Set it up in personal.py (BUSINESSES) and put the keys in .env next to this file (never
committed). Each business can have Stripe, Cloudflare, or both:

    BUSINESSES = [{
        "name": "My Shop",
        "stripe_key_env": "MYSHOP_STRIPE_KEY",      # a restricted, read-only Stripe key (rk_live_...)
        "cf_token_env": "MYSHOP_CF_TOKEN",          # Cloudflare API token with Account Analytics: Read
        "cf_account": "<Cloudflare account id>",
        "host": "myshop.com",                       # the site, as Cloudflare Web Analytics sees it
    }]

If a check fails, the line says "unavailable" and the briefing says so: Jarvis never guesses a number.
Demo mode (BUSINESS_DEMO = True in personal.py) reads made-up numbers, for recording videos.
Run by hand:  .venv/bin/python business.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import personal as _me
except ImportError:
    import personal_example as _me

BUSINESSES: list[dict] = list(getattr(_me, "BUSINESSES", []) or [])
DEMO: bool = bool(getattr(_me, "BUSINESS_DEMO", False))
ENV_FILE = Path(__file__).resolve().parent / ".env"
TIMEOUT = 12


def _env(name: str | None) -> str:
    if not name:
        return ""
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in ENV_FILE.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name:
                return v.split(" #")[0].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _day_start(d: dt.date) -> dt.datetime:
    return dt.datetime.combine(d, dt.time()).astimezone()   # local midnight, with timezone


def _money(cents: int, cur: str = "usd") -> str:
    v = cents / 100
    sign = "$" if cur.lower() == "usd" else ""
    return f"{sign}{v:,.0f}" if v >= 100 or v == int(v) else f"{sign}{v:,.2f}"


# ---------------------------------------------------------------- Stripe
def _stripe_get(key: str, path: str, params: dict) -> dict:
    url = f"https://api.stripe.com/v1/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def _paid(key: str, since: dt.datetime, until: dt.datetime) -> tuple[int, int, str]:
    """(cents received, number of payments, currency) for succeeded payments in [since, until)."""
    total = count = 0
    cur = "usd"
    params = {"limit": 100, "created[gte]": int(since.timestamp()), "created[lt]": int(until.timestamp())}
    for _ in range(20):   # up to 2,000 payments
        page = _stripe_get(key, "payment_intents", params)
        for pi in page.get("data", []):
            if pi.get("status") == "succeeded":
                total += pi.get("amount_received") or pi.get("amount") or 0
                count += 1
                cur = pi.get("currency") or cur
        if not page.get("has_more"):
            break
        params["starting_after"] = page["data"][-1]["id"]
    return total, count, cur


def stripe_line(b: dict) -> str:
    key = _env(b.get("stripe_key_env"))
    if not key:
        return f"{b['name']} sales: unavailable (no Stripe key set)."
    try:
        today = dt.date.today()
        y0, t0 = _day_start(today - dt.timedelta(days=1)), _day_start(today)
        m0 = _day_start(today.replace(day=1))
        y_c, y_n, cur = _paid(key, y0, t0)
        m_c, m_n, _ = _paid(key, m0, t0) if today.day > 1 else (0, 0, cur)
        # same stretch of last month, for the comparison
        last_m = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
        lm_end = last_m + dt.timedelta(days=today.day - 1)
        lm_c, _, _ = _paid(key, _day_start(last_m), _day_start(lm_end)) if today.day > 1 else (0, 0, cur)
    except Exception as e:  # noqa: BLE001
        return f"{b['name']} sales: unavailable (Stripe didn't answer: {str(e)[:80]})."
    line = (f"{b['name']} sales: yesterday {_money(y_c, cur)} from {y_n} order{'s' if y_n != 1 else ''}; "
            f"this month so far {_money(m_c, cur)} from {m_n} order{'s' if m_n != 1 else ''}")
    if today.day > 1:
        if lm_c:
            pct = round((m_c - lm_c) * 100 / lm_c)
            line += f", {'up' if pct >= 0 else 'down'} {abs(pct)}% on the same days last month ({_money(lm_c, cur)})"
        else:
            line += ", nothing in the same days last month to compare"
    return line + "."


# ---------------------------------------------------------------- Cloudflare Web Analytics
_CF_QUERY = """query($a: String!, $f: AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject!) {
  viewer { accounts(filter: { accountTag: $a }) {
    t: rumPageloadEventsAdaptiveGroups(limit: 1, filter: $f) { count sum { visits } }
    top: rumPageloadEventsAdaptiveGroups(limit: 3, filter: $f, orderBy: [count_DESC]) { count dimensions { requestPath } }
  } } }"""


def _cf(token: str, account: str, host: str, since: dt.datetime, until: dt.datetime) -> dict:
    f = {"datetime_geq": since.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "datetime_lt": until.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "requestHost": host, "requestPath_notlike": "/admin%"}
    body = json.dumps({"query": _CF_QUERY, "variables": {"a": account, "f": f}}).encode()
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError(out["errors"][0].get("message", "error"))
    return out["data"]["viewer"]["accounts"][0]


def traffic_line(b: dict) -> str:
    token = _env(b.get("cf_token_env"))
    if not (token and b.get("cf_account") and b.get("host")):
        return f"{b['name']} site visits: unavailable (Cloudflare not set up)."
    try:
        today = dt.date.today()
        y = _cf(token, b["cf_account"], b["host"], _day_start(today - dt.timedelta(days=1)), _day_start(today))
        w = _cf(token, b["cf_account"], b["host"], _day_start(today - dt.timedelta(days=7)), _day_start(today))
    except Exception as e:  # noqa: BLE001
        return f"{b['name']} site visits: unavailable (Cloudflare didn't answer: {str(e)[:80]})."
    yv = (y["t"][0]["sum"]["visits"] if y["t"] else 0)
    yp = (y["t"][0]["count"] if y["t"] else 0)
    wv = (w["t"][0]["sum"]["visits"] if w["t"] else 0)
    top = [g["dimensions"]["requestPath"] for g in y.get("top", []) if g["dimensions"]["requestPath"] != "/"][:2]
    line = (f"{b['name']} site: {yv} visit{'s' if yv != 1 else ''} and {yp} page view{'s' if yp != 1 else ''} yesterday, "
            f"{wv} visits in the last 7 days (about {round(wv / 7)} a day)")
    if top:
        line += f"; most viewed yesterday besides the home page: {', '.join(top)}"
    return line + "."


# ---------------------------------------------------------------- demo numbers for recording
def _demo(b: dict) -> list[str]:
    r = random.Random(dt.date.today().toordinal())
    y, n, m = r.randint(180, 900), r.randint(3, 14), r.randint(4000, 12000)
    return [f"{b['name']} sales: yesterday ${y:,} from {n} orders; this month so far ${m:,}, "
            f"up {r.randint(4, 30)}% on the same days last month. (Demo numbers.)",
            f"{b['name']} site visits: unavailable (Cloudflare didn't answer). (Demo: shows how a failed check is said.)"]


def facts() -> str:
    """Lines for the briefing. Empty when no business is set up."""
    if not BUSINESSES:
        return ""
    lines = ["Business numbers (read-only checks, already done for you; say 'unavailable' where it says so):"]
    for b in BUSINESSES:
        if DEMO:
            lines += [f"- {x}" for x in _demo(b)]
            continue
        if b.get("stripe_key_env"):
            lines.append(f"- {stripe_line(b)}")
        if b.get("cf_token_env"):
            lines.append(f"- {traffic_line(b)}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(facts() or "No businesses set up in personal.py (BUSINESSES).")
