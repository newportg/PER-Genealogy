"""Geocode birth places with Nominatim (slowly, cached) and write genealogy-site/places.js."""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent
data = (root / "genealogy-site" / "data.js").read_text(encoding="utf-8")
people = json.loads(data[data.index("=") + 1:].rstrip().rstrip(";"))
cache_path = root / "scripts" / "research" / "geocode-cache.json"
cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
DELAY = 2.0

places = sorted({p["b"]["place"] for p in people if p["b"] and p["b"].get("place")})


def query(q):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "jsonv2", "limit": 1})
    req = urllib.request.Request(url, headers={"User-Agent": "family-tree-map/1.0 (personal genealogy project)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.loads(r.read().decode("utf-8"))
    time.sleep(DELAY)
    return res[0] if res else None


def clean(s):
    return re.sub(r"\s+", " ", s.replace("Worchestershire", "Worcestershire")).strip()


for place in places:
    if place in cache:
        continue
    parts = [x.strip() for x in clean(place).split(",") if x.strip()]
    hit = None
    try:
        for i in range(len(parts)):
            hit = query(", ".join(parts[i:]))
            if hit:
                cache[place] = [round(float(hit["lat"]), 4), round(float(hit["lon"]), 4), i]
                break
        else:
            cache[place] = None
    except Exception as e:
        print("error", place, e, flush=True)
        time.sleep(30)
        continue
    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

found = {k: v for k, v in cache.items() if v}
(root / "genealogy-site" / "places.js").write_text(
    "window.PLACES=" + json.dumps(found, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(f"{len(found)} of {len(places)} places geocoded")
