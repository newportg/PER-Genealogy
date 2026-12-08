"""Generate one Markdown note per person in Vault/wiki/people from genealogy-site/data.js.

Run genealogy-site/build-data.py first so data.js is current. Existing notes are overwritten.
"""
import json
import re
import unicodedata
from pathlib import Path

root = Path(__file__).resolve().parent.parent
data = (root / "genealogy-site" / "data.js").read_text(encoding="utf-8")
people = json.loads(data[data.index("=") + 1:].rstrip().rstrip(";"))
out_dir = root / "Vault" / "wiki" / "people"
out_dir.mkdir(parents=True, exist_ok=True)
by_id = {p["id"]: p for p in people}


def slug(p):
    base = unicodedata.normalize("NFKD", p["n"]).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "unknown"
    return f"{base}-{p['id'].lstrip('I')[-8:].lower()}"


def years(p):
    def y(e):
        m = re.search(r"\d{4}", e["date"]) if e else None
        return m[0] if m else ""
    b, d = y(p["b"]), y(p["d"])
    return f"{b or '?'}–{d}" if (b or d) else ""


def event(e):
    if not e:
        return "Unknown"
    return ", ".join(x for x in (e["date"], e["place"]) if x) or "Unknown"


def link(pid, note=""):
    q = by_id[pid]
    text = f"[{q['n']}]({slug(q)}.md)"
    extra = " · ".join(x for x in (years(q), note) if x)
    return f"- {text}" + (f" ({extra})" if extra else "")


def section(title, lines):
    return f"## {title}\n\n" + ("\n".join(lines) if lines else "None recorded") + "\n"


names = {p["id"]: slug(p) for p in people}
assert len(set(names.values())) == len(names), "slug collision"

extras_path = root / "scripts" / "people-extras.json"
extras = json.loads(extras_path.read_text(encoding="utf-8")) if extras_path.exists() else {}
research = {}
for f in sorted((root / "scripts" / "research").glob("out-*.json")):
    for pid, r in json.loads(f.read_text(encoding="utf-8")).items():
        merged = research.setdefault(pid, {"findings": [], "images": []})
        merged["findings"] += r.get("findings", [])
        merged["images"] += r.get("images", [])

EVENT_LABELS = {"BAPM": "Baptism", "RESI": "Residence", "BURI": "Burial", "OCCU": "Occupation",
                "CENS": "Census", "EMIG": "Emigration", "IMMI": "Immigration"}


def extra_sections(pid):
    x = extras.get(pid)
    if not x:
        return []
    out = []
    lines = []
    if x["desc"]:
        lines.append(x["desc"])
    for tag, items in x["ev"].items():
        for i in items:
            detail = ", ".join(v for v in (i["v"], i["date"], i["place"]) if v)
            lines.append(f"- **{EVENT_LABELS.get(tag, tag)}:** {detail}")
    lines += [f"- {n}" for n in x["notes"]]
    if lines:
        out.append("## Other recorded details\n\n" + "\n".join(lines) + "\n")
    if x["src"]:
        out.append("## Sources in the family tree\n\n" + "\n".join(
            f"- {s['t']}" + (f" — {s['p']}" if s["p"] else "") for s in x["src"]) + "\n")
    return out


def research_section(pid, depth):
    r = research.get(pid)
    if not r:
        return []
    lines = []
    for f in r.get("findings", []):
        lines.append(f"- **{f['category'].capitalize()}** ({f['confidence']} confidence): {f['summary']} — [source]({f['url']})")
    for im in r.get("images", []):
        rel = f"../../assets/people/{im['file']}"
        lines.append(f"\n![{im['caption']}]({rel})\n\n*{im['caption']}. {im['credit']}; {im['license']}. [Source]({im['url']})*")
    if not lines:
        return []
    return ["## Online research\n\nMatched on name, dates and place from public sources; treat as leads to verify.\n\n" + "\n".join(lines) + "\n"]


for p in people:
    spouses = []
    for s in p["sp"]:
        m = s["m"]
        note = "m. " + ", ".join(x for x in (m["date"], m["place"]) if x) if m and (m["date"] or m["place"]) else ""
        spouses.append(link(s["id"], note))
    title = p["n"].replace('"', "'")
    body = [
        "---",
        f'title: "{title}"',
        f"gedcom_id: {p['id']}",
        f"sex: {p['s'] or 'unknown'}",
        f'born: "{event(p["b"])}"',
        f'died: "{event(p["d"])}"',
        "tags: [person]",
        "---",
        "",
        f"# {p['n']}",
        "",
        f"- **Born:** {event(p['b'])}",
        f"- **Died:** {event(p['d'])}",
        "",
        section("Parents", [link(i) for i in p["p"]]),
        section("Spouses", spouses),
        section("Siblings", [link(i) for i in p["sib"]]),
        section("Children", [link(i) for i in p["c"]]),
        *extra_sections(p["id"]),
        *research_section(p["id"], 0),
    ]
    (out_dir / f"{names[p['id']]}.md").write_text("\n".join(body), encoding="utf-8")

index = ["# People", "", f"{len(people)} people from the Gary Newport Family Tree.", ""]
index += [f"- [{p['n']}]({names[p['id']]}.md)" + (f" ({years(p)})" if years(p) else "") for p in people]
(out_dir / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
print(f"{len(people)} notes written to {out_dir}")
