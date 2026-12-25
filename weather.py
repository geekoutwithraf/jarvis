"""Weather answers on the Mac, from the same Open-Meteo forecast the dashboard shows (personal.py WEATHER).

"what's the weather", "will it rain tomorrow", "what's the weather this weekend", "forecast for Friday",
"how cold is it". Anything else returns None and goes on to the normal routing.
Run by hand:  .venv/bin/python weather.py "what's the weather this weekend"
"""
from __future__ import annotations

import datetime as dt
import re

import hud_state as H

WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
       51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
       66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains",
       80: "showers", 81: "showers", 82: "heavy showers", 85: "snow showers", 86: "snow showers",
       95: "thunderstorms", 96: "thunderstorms", 99: "thunderstorms"}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ASK = re.compile(r"\b(weather|forecast|temperature|rain|raining|snow|snowing|cold|hot|warm|umbrella|jacket)\b", re.I)
NOT_WEATHER = re.compile(r"\b(code|app|api|widget|dashboard|website|page|feature|build|deploy|email|text)\b", re.I)


def _city() -> str:
    return (H._W.get("city") or "").split(",")[0].strip()


def _day(d: dict, k: int, label: str) -> str:
    hi, lo = round(d["temperature_2m_max"][k]), round(d["temperature_2m_min"][k])
    rain = d["precipitation_probability_max"][k] or 0
    s = f"{label}, {WMO.get(d['weather_code'][k], 'mixed')}, high of {hi}, low of {lo}"
    return s + (f", {rain} percent chance of rain" if rain >= 30 else "")


def handle(text: str) -> str | None:
    low = text.lower()
    if not ASK.search(low) or NOT_WEATHER.search(low) or len(low.split()) > 14:
        return None
    w = H.weather()
    if not w and H.city_missing:
        return "I could not find your city, sir. Check how it is spelled in your settings."
    if not w or "daily" not in w:
        return "The weather is unavailable right now, sir."
    d, cur = w["daily"], w.get("current", {})
    dates = [dt.date.fromisoformat(x) for x in d["time"]]
    today = dt.date.today()
    where = f" in {_city()}" if _city() else ""

    def idx(day: dt.date) -> int | None:
        return dates.index(day) if day in dates else None

    if "weekend" in low:
        sat = today + dt.timedelta(days=(5 - today.weekday()) % 7)
        parts = [_day(d, k, lbl) for lbl, day in (("Saturday", sat), ("Sunday", sat + dt.timedelta(days=1)))
                 if (k := idx(day)) is not None]
        return f"This weekend{where}: " + ". ".join(parts) + "." if parts else "The weekend is past the forecast, sir."
    if "week" in low or "forecast" in low and not re.search(r"\b(today|tomorrow|tonight)\b|" + "|".join(DAYS), low):
        parts = [_day(d, k, dates[k].strftime("%A")) for k in range(1, min(6, len(dates)))]
        return f"The next few days{where}: " + ". ".join(parts) + "."
    if "tomorrow" in low:
        k = idx(today + dt.timedelta(days=1))
        return f"Tomorrow{where}: " + _day(d, k, "").lstrip(", ") + "." if k is not None else None
    for n, name in enumerate(DAYS):
        if name in low:
            day = today + dt.timedelta(days=(n - today.weekday()) % 7 or 7)
            k = idx(day)
            return (f"{name.title()}{where}: " + _day(d, k, "").lstrip(", ") + ".") if k is not None \
                else f"{name.title()} is past the forecast, sir."
    # now / today
    k = idx(today) or 0
    now = ""
    if cur:
        now = (f"Right now{where} it's {round(cur['temperature_2m'])} degrees and {WMO.get(cur['weather_code'], 'mixed')}, "
               f"feels like {round(cur['apparent_temperature'])}. ")
    return now + "Today: " + _day(d, k, "").lstrip(", ") + "."


if __name__ == "__main__":
    import sys
    print(handle(" ".join(sys.argv[1:]) or "what's the weather"))
