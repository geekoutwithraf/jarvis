"""Calendar events from the Mac Calendar app (every account synced there: Google, iCloud, Exchange).

Free and local, no Claude. macOS asks once for Calendars access; if it was refused, turn it on in
System Settings > Privacy & Security > Calendars. Run by hand:  .venv/bin/python mac_calendar.py
"""
from __future__ import annotations

import datetime as dt
import threading

try:                       # macOS only; on Windows the calendar reads as "not connected"
    import EventKit
    from Foundation import NSDate
except ImportError:
    EventKit = None

import plat as P

SKIP_CALENDARS = {"Siri Suggestions", "Scheduled Reminders", "Found in Natural Language"}
FULL_ACCESS = 3   # EKAuthorizationStatusFullAccess
NOT_ASKED = 0

_store = None
_lock = threading.Lock()


def _status() -> int:
    return int(EventKit.EKEventStore.authorizationStatusForEntityType_(EventKit.EKEntityTypeEvent))


def ensure_access(ask: bool = True) -> bool:
    """True when Jarvis can read the calendar. Asks macOS once (the Allow prompt) if never asked."""
    global _store
    if EventKit is None:
        return False
    with _lock:
        if _store is None:
            _store = EventKit.EKEventStore.alloc().init()
        if _status() == FULL_ACCESS:
            return True
        if _status() != NOT_ASKED or not ask:
            return False
        done, res = threading.Event(), {}

        def cb(granted, _err):
            res["ok"] = bool(granted)
            done.set()

        _store.requestFullAccessToEventsWithCompletion_(cb)
        done.wait(120)
        if res.get("ok"):
            _store = EventKit.EKEventStore.alloc().init()  # a store made before the grant sees nothing
        return bool(res.get("ok"))


def events(start: dt.datetime, end: dt.datetime) -> list[dict]:
    if EventKit is None:
        return []
    if not ensure_access(ask=False):
        raise PermissionError("no Calendars access")
    pred = _store.predicateForEventsWithStartDate_endDate_calendars_(
        NSDate.dateWithTimeIntervalSince1970_(start.timestamp()),
        NSDate.dateWithTimeIntervalSince1970_(end.timestamp()), None)
    out = []
    for e in _store.eventsMatchingPredicate_(pred) or []:
        cal = e.calendar().title() if e.calendar() else ""
        if cal in SKIP_CALENDARS:
            continue
        out.append({
            "title": str(e.title() or "(no title)"),
            "start": dt.datetime.fromtimestamp(e.startDate().timeIntervalSince1970()),
            "end": dt.datetime.fromtimestamp(e.endDate().timeIntervalSince1970()),
            "all_day": bool(e.isAllDay()),
            "calendar": str(cal),
            "location": str(e.location() or ""),
        })
    out.sort(key=lambda x: (not x["all_day"], x["start"]))
    seen, uniq = set(), []
    for e in out:   # the same holiday sits in 3 holiday calendars; same event on Google + Outlook
        k = (e["title"].strip().lower(), e["start"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return uniq


def _t(d: dt.datetime) -> str:
    return P.ftime(d, "%-I:%M %p").replace(":00 ", " ")


def day_lines(day: dt.date, from_now: bool = False) -> list[str]:
    start = dt.datetime.combine(day, dt.time())
    end = start + dt.timedelta(days=1)
    now = dt.datetime.now()
    lines = []
    for e in events(start, end):
        if from_now and not e["all_day"] and e["end"] <= now:
            continue  # already over
        where = f" at {e['location']}" if e["location"] and len(e["location"]) < 40 else ""
        when = "all day" if e["all_day"] else f"{_t(e['start'])} to {_t(e['end'])}"
        lines.append(f"{when}: {e['title']}{where}")
    return lines


def briefing_text() -> str:
    """Rest of today; after 5 PM also tomorrow."""
    if EventKit is None:
        return "Calendar: not connected on this computer yet."
    try:
        today = day_lines(dt.date.today(), from_now=True)
        parts = ["Calendar, rest of today:" if today else "Calendar, rest of today: nothing scheduled."]
        parts += [f"- {x}" for x in today]
        if dt.datetime.now().hour >= 17:
            tom = day_lines(dt.date.today() + dt.timedelta(days=1))
            parts.append("Calendar, tomorrow:" if tom else "Calendar, tomorrow: nothing scheduled.")
            parts += [f"- {x}" for x in tom]
        return "\n".join(parts)
    except PermissionError:
        return ("Calendar: not available, Jarvis needs Calendars access "
                "(System Settings, Privacy and Security, Calendars).")
    except Exception as e:  # noqa: BLE001
        return f"Calendar: couldn't read it ({e})."


def spoken(day: dt.date) -> str:
    """For "what's on my calendar today/tomorrow"."""
    if EventKit is None:
        return "I can't read your calendar on Windows yet, sir."
    is_today = day == dt.date.today()
    name = "today" if is_today else "tomorrow" if day == dt.date.today() + dt.timedelta(days=1) else day.strftime("%A")
    try:
        lines = day_lines(day, from_now=is_today)
    except PermissionError:
        return ("I don't have access to your calendar yet. Turn on Jarvis, or Python, under "
                "System Settings, Privacy and Security, Calendars.")
    if not lines:
        return f"Nothing {'else ' if is_today else ''}on your calendar {name}, sir."
    items = [x.replace(" to ", " until ", 1) for x in lines]
    head = f"{'One thing' if len(items) == 1 else f'{len(items)} things'} {'left ' if is_today else ''}{name}. "
    return head + ". ".join(items) + "."


if __name__ == "__main__":
    print("access:", ensure_access())
    print(briefing_text())
