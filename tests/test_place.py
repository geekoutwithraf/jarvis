"""City lookup, without the internet.  python tests/test_place.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import place  # noqa: E402

R = [dict(name="Portland", admin1="Oregon", country="United States", country_code="US", latitude=45.5234, longitude=-122.6762, timezone="America/Los_Angeles"),
     dict(name="Portland", admin1="Maine", country="United States", country_code="US", latitude=43.6574, longitude=-70.2589, timezone="America/New_York"),
     dict(name="Portland", admin1="Victoria", country="Australia", country_code="AU", latitude=-38.33, longitude=141.6, timezone="Australia/Melbourne")]
state = lambda *p: (place.pick(R, list(p)) or {}).get("admin1")
assert state() == "Oregon"
assert state("ME") == state("maine") == state("Maine", "USA") == "Maine"
assert state("Australia") == "Victoria"
assert state("Texas") is None                      # never a wrong place
place._ask = lambda name: R if name == "Portland" else []
assert "Maine" in place.search("Portland Maine")["found"] and place.search("Portland, Texas") is None     # comma forgotten
place.CACHE = Path(tempfile.mkdtemp()) / "place.json"
calls = []
def fake(city):
    calls.append(city)
    return None if city == "Nowhere" else dict(lat=32.783, lon=-96.807, timezone="America/Chicago", country="FR" if "France" in city else "US", found=city)
place.search = fake
old = {"city": "Boston, MA", "lat": 42.36, "lon": -71.06, "timezone": "America/New_York", "units": "fahrenheit"}
assert place.resolve(old) == old and not calls     # old settings untouched, no lookup
a = place.resolve({"city": "Dallas, Texas"})
assert a["lat"] == 32.783 and a["units"] == "fahrenheit" and place.resolve({"city": "Dallas, Texas"}) == a and len(calls) == 1   # looked up once
assert place.resolve({"city": "Dallas, Texas", "lat": 40.71, "lon": -74.01, "units": "fahrenheit"})["lat"] == 32.783   # left-over sample numbers
assert place.resolve({"city": "Paris, France"})["units"] == "celsius"
assert place.resolve({"city": "Paris, France", "units": "fahrenheit"})["units"] == "fahrenheit"
assert place.resolve({"city": "Nowhere"}) is None
print("PASS  city lookup")
