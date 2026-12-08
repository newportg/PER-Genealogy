"""Convert the GEDCOM file into data.js (window.GENEALOGY) for the static site."""
import json
import re
import sys
from pathlib import Path

here = Path(__file__).parent
raw_dir = here.parent / "Vault" / "raw"
src = Path(sys.argv[1]) if len(sys.argv) > 1 else max(raw_dir.glob("*.ged"), key=lambda f: f.stat().st_mtime)
print("Using", src)

records, stack = {}, []
for raw in src.read_text(encoding="utf-8-sig").splitlines():
    m = re.match(r"^(\d+) (?:(@[^@]+@) )?(\S+)(?: (.*))?$", raw)
    if not m:
        continue
    lvl, xref, tag, val = int(m[1]), m[2], m[3], m[4] or ""
    node = {"tag": tag, "val": val, "kids": []}
    if lvl == 0:
        node["type"] = tag
        if xref:
            records[xref] = node
        stack = [node]
        continue
    if tag in ("CONC", "CONT"):
        stack[-1]["val"] += ("\n" if tag == "CONT" else "") + val
        continue
    del stack[lvl:]
    stack[-1]["kids"].append(node)
    stack.append(node)


def kid(n, tag):
    return next((k for k in n["kids"] if k["tag"] == tag), None)


def event(n, tag):
    e = kid(n, tag)
    if not e:
        return None
    d, p = kid(e, "DATE"), kid(e, "PLAC")
    return {"date": d["val"] if d else "", "place": p["val"] if p else ""}


people, fams = {}, {}
for x, r in records.items():
    if r["type"] == "FAM":
        fams[x] = {
            "h": (kid(r, "HUSB") or {}).get("val"),
            "w": (kid(r, "WIFE") or {}).get("val"),
            "c": [k["val"] for k in r["kids"] if k["tag"] == "CHIL"],
            "m": event(r, "MARR"),
        }
for x, r in records.items():
    if r["type"] != "INDI":
        continue
    name = (kid(r, "NAME") or {}).get("val", "").replace("/", " ")
    people[x] = {
        "name": " ".join(name.split()) or "Unknown",
        "sex": (kid(r, "SEX") or {}).get("val", ""),
        "birth": event(r, "BIRT"),
        "death": event(r, "DEAT"),
        "famc": [k["val"] for k in r["kids"] if k["tag"] == "FAMC"],
        "fams": [k["val"] for k in r["kids"] if k["tag"] == "FAMS"],
    }


def ref(pid):
    return pid.strip("@") if pid in people else None


def dedupe(items):
    return list(dict.fromkeys(items))


out = []
for x, p in people.items():
    parents, spouses, children, siblings = [], [], [], []
    for f in p["famc"]:
        fam = fams.get(f)
        if not fam:
            continue
        parents += [ref(i) for i in (fam["h"], fam["w"]) if ref(i)]
        siblings += [ref(c) for c in fam["c"] if c != x and ref(c)]
    for f in p["fams"]:
        fam = fams.get(f)
        if not fam:
            continue
        sp = fam["w"] if fam["h"] == x else fam["h"]
        if ref(sp):
            spouses.append({"id": ref(sp), "m": fam["m"]})
        children += [ref(c) for c in fam["c"] if ref(c)]
    out.append({
        "id": x.strip("@"), "n": p["name"], "s": p["sex"], "b": p["birth"], "d": p["death"],
        "p": dedupe(parents), "sp": spouses, "c": dedupe(children), "sib": dedupe(siblings),
    })

out.sort(key=lambda p: p["n"].lower())

sources = {x: (kid(r, "TITL") or {}).get("val", "") for x, r in records.items() if r["type"] == "SOUR"}


def walk(n):
    for k in n["kids"]:
        yield k
        yield from walk(k)


extras = {}
for x, r in records.items():
    if r["type"] != "INDI":
        continue
    cites, seen = [], set()
    for k in walk(r):
        if k["tag"] == "SOUR" and k["val"] in sources:
            pg = kid(k, "PAGE")
            c = (sources[k["val"]], pg["val"] if pg else "")
            if c not in seen:
                seen.add(c)
                cites.append(c)
    ev = {}
    for tag in ("BAPM", "RESI", "BURI", "OCCU", "CENS", "EMIG", "IMMI"):
        items = []
        for k in r["kids"]:
            if k["tag"] == tag:
                d, pl = kid(k, "DATE"), kid(k, "PLAC")
                items.append({"v": k["val"], "date": d["val"] if d else "", "place": pl["val"] if pl else ""})
        items = [i for i in items if any(i.values())]
        if items:
            ev[tag] = items
    desc = " ".join((kid(r, "_DSCR") or {}).get("val", "").split())
    notes = [" ".join(k["val"].split()) for k in r["kids"] if k["tag"] == "NOTE" and k["val"] and k["val"] not in records]
    extra = {"src": [{"t": t, "p": p} for t, p in cites], "ev": ev, "desc": desc, "notes": notes}
    if cites or ev or desc or notes:
        extras[x.strip("@")] = extra
(here.parent / "scripts" / "people-extras.json").write_text(
    json.dumps(extras, ensure_ascii=False, indent=1), encoding="utf-8"
)
(here / "data.js").write_text(
    "window.GENEALOGY=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n",
    encoding="utf-8",
)
print(f"{len(out)} people written")
