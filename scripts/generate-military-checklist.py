"""Writes Vault/wiki/military-research.md: men born 1860-1927 with pre-filled links to free record searches."""
import json, re
from pathlib import Path
from urllib.parse import quote

root = Path(__file__).resolve().parent.parent
text = (root / "genealogy-site" / "data.js").read_text(encoding="utf-8")
people = json.loads(text[text.index("["):text.rindex("]") + 1])
by_id = {p["id"]: p for p in people}


def year(d):
    m = re.search(r"\d{4}", (d or {}).get("date") or "")
    return int(m.group()) if m else None


def ancestors(start):
    seen, stack = set(), [start]
    while stack:
        i = stack.pop()
        if i in seen or i not in by_id:
            continue
        seen.add(i)
        stack.extend(by_id[i]["p"])
    return seen


line = ancestors("I162146167632")
men = sorted(
    (p for p in people if p["s"] == "M" and year(p["b"]) and 1860 <= year(p["b"]) <= 1927),
    key=lambda p: (p["n"].split()[-1], year(p["b"])),
)

out = [
    "---", "title: Military records checklist", "tags: [genealogy, military]", "---", "",
    "# Military records checklist", "",
    "Men in the tree born 1860-1927 (old enough for WWI or WWII). Searches need to be run in a browser; "
    "CWGC only lists those who died in service.", "",
    "| Name | Born | Died | Line | Searches |", "|---|---|---|---|---|",
]
for p in men:
    parts = p["n"].split()
    first, last = parts[0], parts[-1]
    by, dy = year(p["b"]), year(p["d"])
    cwgc = f"https://www.cwgc.org/find-records/find-war-dead/search-results/?Surname={quote(last)}&Forename={quote(first)}"
    iwm = f"https://livesofthefirstworldwar.iwm.org.uk/searchlives/{quote(first + ' ' + last)}"
    tna = f"https://discovery.nationalarchives.gov.uk/results/r?_q={quote(p['n'])}&_sd={by}&_ed={by}&_hb=tna"
    fwr = f"https://uk.forceswarrecords.com/search?q={quote(p['n'])}"
    out.append(
        f"| {p['n']} | {by} | {dy or ''} | {'direct' if p['id'] in line else ''} | "
        f"[CWGC]({cwgc}) [LLFW]({iwm}) [TNA]({tna}) [FWR]({fwr}) |"
    )
(root / "Vault" / "wiki" / "military-research.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print(len(men), "men written")
