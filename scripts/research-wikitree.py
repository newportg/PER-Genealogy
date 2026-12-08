"""Look up direct-line ancestors on WikiTree (public API) and keep only strict matches.

A match needs the same surname, first given name and birth year, plus a shared place word
when both sides have a birth place. Living people (no death date, born after 1925) are skipped.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent
data = (root / "genealogy-site" / "data.js").read_text(encoding="utf-8")
people = json.loads(data[data.index("=") + 1:].rstrip().rstrip(";"))
by_id = {p["id"]: p for p in people}
start = sys.argv[1] if len(sys.argv) > 1 else "I162146167632"

seen, stack = set(), [start]
while stack:
    i = stack.pop()
    if i in seen:
        continue
    seen.add(i)
    stack += by_id[i]["p"]


def year(e):
    m = re.search(r"\d{4}", (e or {}).get("date", "") or "")
    return int(m[0]) if m else None


def words(s):
    return {w for w in re.findall(r"[a-z]{4,}", (s or "").lower()) if w not in {"england", "united", "kingdom"}}


def api(params):
    url = "https://api.wikitree.com/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "family-tree-research/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


results, checked = {}, 0
cache_path = root / "scripts" / "research" / "wikitree-cache.json"
cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
DELAY = 3.0
for pid in sorted(seen):
    p = by_id[pid]
    by_, dy = year(p["b"]), year(p["d"])
    if by_ is None or (dy is None and by_ > 1925):
        continue
    parts = p["n"].split()
    if len(parts) < 2:
        continue
    first, last = parts[0], parts[-1]
    checked += 1
    if pid in cache:
        res = cache[pid]
    else:
        try:
            res = api({"action": "searchPerson", "FirstName": first, "LastName": last, "BirthDate": str(by_),
                       "fields": "Name,FirstName,LastNameAtBirth,BirthDate,BirthLocation,DeathDate,DeathLocation,Id",
                       "format": "json"})[0].get("matches", [])
        except Exception as e:
            print("error", pid, e, flush=True)
            time.sleep(30)
            continue
        cache[pid] = res
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
        time.sleep(DELAY)
    for m in res:
        if str(m.get("BirthDate", ""))[:4] != str(by_) or (m.get("FirstName") or "").lower() != first.lower():
            continue
        if (m.get("LastNameAtBirth") or "").lower() != last.lower() and last.lower() not in (m.get("Name") or "").lower():
            continue
        a, b = words(p["b"]["place"] if p["b"] else ""), words(m.get("BirthLocation"))
        if a and b and not (a & b):
            continue
        conf = "high" if a and b else "medium"
        d = (m.get("DeathDate") or "")[:4]
        summary = (f"WikiTree profile {m['Name']}: born {m.get('BirthDate','')} {m.get('BirthLocation','')}".strip()
                   + (f", died {d} {m.get('DeathLocation','')}" if d and d != "0000" else ""))
        results.setdefault(pid, {"findings": [], "images": []})["findings"].append({
            "category": "record", "summary": summary + ".",
            "url": f"https://www.wikitree.com/wiki/{m['Name']}", "confidence": conf})


(root / "scripts" / "research" / "out-wikitree.json").write_text(
    json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"checked {checked}, matched {len(results)}")
