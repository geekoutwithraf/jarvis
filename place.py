"""Turns the city in personal.py into the place the forecast needs, so nobody has to look up coordinates.

WEATHER = {"city": "Dallas, Texas"} is enough. The lookup is Open-Meteo's free city search (the same service as the
forecast, no key), done once and kept in .place.json. Old settings with "lat" and "lon" keep working as they are.
Run by hand:  python place.py "Portland, Maine"
"""
from __future__ import annotations

import json
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parent / ".place.json"
SEARCH = "https://geocoding-api.open-meteo.com/v1/search"
_STATES = ("AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|"
           "DC District of Columbia|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|"
           "KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|"
           "MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|"
           "NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|"
           "SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|"
           "WV West Virginia|WI Wisconsin|WY Wyoming")
STATES = {s[:2].lower(): s[3:].lower() for s in _STATES.split("|")}
COUNTRIES = {"usa": "us", "u.s.": "us", "u.s.a.": "us", "uk": "gb", "england": "gb", "scotland": "gb", "wales": "gb"}


def _plain(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).strip().lower()


def _fits(r: dict, part: str) -> bool:
    """Does "Texas", "TX", "United States" or "UK" describe this result?"""
    p = _plain(part)
    country = _plain(r.get("country_code"))
    if country == "us" and p in STATES:
        return _plain(r.get("admin1")) == STATES[p]
    return p in (_plain(r.get("admin1")), _plain(r.get("country")), country) or COUNTRIES.get(p) == country


def pick(results: list[dict], parts: list[str]) -> dict | None:
    """The best result that fits everything typed after the city. None rather than a wrong place."""
    return next((r for r in results if all(_fits(r, p) for p in parts)), None)


def _ask(name: str) -> list[dict]:
    q = urllib.parse.urlencode({"name": name, "count": 100, "language": "en", "format": "json"})
    with urllib.request.urlopen(f"{SEARCH}?{q}", timeout=6) as r:
        return json.loads(r.read()).get("results") or []


def search(city: str) -> dict | None:
    """Look a city up. None = no such place. Raises when there is no internet."""
    name, *rest = [p.strip() for p in city.split(",") if p.strip()] or [""]
    if not name:
        return None
    tries = [(name, rest)]
    words = name.split()
    if not rest:                     # typed without the comma: "Dallas Texas", "Raleigh North Carolina"
        tries += [(" ".join(words[:-n]), [" ".join(words[-n:])]) for n in (1, 2) if len(words) > n]
    hit = next((h for n, r in tries if (h := pick(_ask(n), r))), None)
    if not hit:
        return None
    return {"lat": round(hit["latitude"], 3), "lon": round(hit["longitude"], 3),
            "timezone": hit.get("timezone") or "auto", "country": hit.get("country_code") or "",
            "found": ", ".join(x for x in (hit["name"], hit.get("admin1"), hit.get("country")) if x)}


def _sample_left_over(w: dict) -> bool:
    """City changed, but the New York numbers from the old sample settings were left in."""
    return (w["lat"], w["lon"]) == (40.71, -74.01) and "new york" not in _plain(w.get("city"))


def resolve(w: dict) -> dict | None:
    """personal.WEATHER with lat, lon, timezone and units filled in. None = city not found."""
    if w.get("lat") is not None and w.get("lon") is not None and not _sample_left_over(w):
        return {"timezone": "auto", "units": "fahrenheit", **w}
    city = w.get("city") or ""
    try:
        saved = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if saved.get("city") != city or "lat" not in saved:
        hit = search(city)
        if not hit:
            return None
        saved = {"city": city, **hit}
        try:
            CACHE.write_text(json.dumps(saved), encoding="utf-8")
        except OSError:
            pass
    units = w.get("units") or ("fahrenheit" if saved["country"] == "US" else "celsius")
    return {"city": city, "lat": saved["lat"], "lon": saved["lon"], "timezone": saved["timezone"], "units": units}


if __name__ == "__main__":
    import sys
    print(search(" ".join(sys.argv[1:])) or "No such place. Try the city with its state or country, like: Portland, Maine")
