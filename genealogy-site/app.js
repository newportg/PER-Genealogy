const people = window.GENEALOGY || [];
const byId = new Map(people.map((p) => [p.id, p]));
const listEl = document.getElementById("list");
const detailEl = document.getElementById("detail");
const searchEl = document.getElementById("search");
let selected = null;
let view = "details";

const year = (e) => (e && /\d{4}/.exec(e.date || "") || [""])[0];
const lifespan = (p) => {
  const b = year(p.b), d = year(p.d);
  return b || d ? `${b || "?"} – ${d || (p.d ? "?" : "")}`.trim() : "";
};
const initials = (n) => n.split(" ").filter(Boolean).map((w) => w[0]).slice(0, 2).join("").toUpperCase() || "?";
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

function renderList() {
  const q = searchEl.value.trim().toLowerCase();
  const rows = people.filter((p) => !q || `${p.n} ${lifespan(p)}`.toLowerCase().includes(q));
  document.getElementById("count").textContent = rows.length.toLocaleString();
  listEl.replaceChildren();
  const frag = document.createDocumentFragment();
  rows.slice(0, 500).forEach((p) => {
    const li = el("li");
    const b = el("button", "index-row" + (p.id === selected ? " selected" : ""));
    b.type = "button";
    b.dataset.id = p.id;
    const copy = el("span", "index-row-copy");
    copy.append(el("strong", "", p.n), el("small", "", (p.b && p.b.place) || ""));
    b.append(el("span", "index-avatar", initials(p.n)), copy, el("span", "life", lifespan(p)));
    b.addEventListener("click", () => select(p.id));
    li.append(b);
    frag.append(li);
  });
  if (rows.length > 500) frag.append(el("li", "api-status", `Showing first 500 of ${rows.length}. Refine your search.`));
  listEl.append(frag);
}

function fact(label, ev) {
  const f = el("div", "fact");
  f.append(el("div", "section-kicker", label));
  const body = el("div");
  body.append(el("span", "", ev && ev.date ? ev.date : "Unknown"));
  if (ev && ev.place) body.append(el("small", "", ev.place));
  f.append(body);
  return f;
}

function group(title, items) {
  const g = el("div", "rel-group");
  g.append(el("h3", "", title.toUpperCase()));
  g.firstChild.append(el("span", "count-pill", String(items.length)));
  if (!items.length) {
    g.append(el("p", "none", "None recorded"));
    return g;
  }
  const list = el("div", "rel-list");
  items.forEach(({ id, note }) => {
    const p = byId.get(id);
    if (!p) return;
    const c = el("button", "rel-card");
    c.type = "button";
    c.append(el("strong", "", p.n), el("small", "", [lifespan(p), note].filter(Boolean).join(" · ") || "No dates"));
    c.addEventListener("click", () => select(id, true));
    list.append(c);
  });
  g.append(list);
  return g;
}

const ANCESTOR_DEPTH = 4;
const DESCENDANT_DEPTH = 4;

const places = window.PLACES || {};
const CURRENT_YEAR = new Date().getFullYear();
let map = null, markerLayer = null, mapYear = 1900, mapScope = "all", playTimer = null;
let sides = new Map();
// The MkDocs wiki is published one level above the app.
const WIKI_URL = window.WIKI_URL || "../";
document.getElementById("wiki-link").href = WIKI_URL;
function wikiNoteUrl(p) {
  const base = p.n.normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "unknown";
  return `${WIKI_URL}wiki/people/${base}-${p.id.replace(/^I/, "").slice(-8).toLowerCase()}/`;
}
const SIDE_LABEL = { P: "Paternal line", M: "Maternal line", B: "Both lines" };
const SIDE_COLOUR = { P: "#4aa3ff", M: "#ff8a5c", B: "#b27cff" };

// Classifies every ancestor by whether they descend through the start person's father (P) or mother (M); B means both.
function ancestorSides(p) {
  const seen = { P: new Set(), M: new Set() };
  const walk = (id, side) => {
    const q = byId.get(id);
    if (!q || seen[side].has(id)) return;
    seen[side].add(id);
    q.p.forEach((i) => walk(i, side));
  };
  p.p.forEach((id, i) => {
    const q = byId.get(id);
    walk(id, q && q.s === "F" ? "M" : q && q.s === "M" ? "P" : i === 0 ? "P" : "M");
  });
  const out = new Map();
  seen.P.forEach((id) => out.set(id, seen.M.has(id) ? "B" : "P"));
  seen.M.forEach((id) => { if (!out.has(id)) out.set(id, "M"); });
  return out;
}

function legend(p) {
  const l = el("div", "side-legend");
  l.append(el("span", "", `Relative to ${p.n}:`));
  ["P", "M", "B"].forEach((k) => {
    const s = el("span", "side-key", SIDE_LABEL[k]);
    s.style.borderColor = SIDE_COLOUR[k];
    l.append(s);
  });
  return l;
}

const birthYear = (p) => { const y = year(p.b); return y ? Number(y) : null; };
// People with no death date are assumed gone 90 years after birth, unless born after 1925.
const endYear = (p) => {
  const d = year(p.d);
  if (d) return Number(d);
  return birthYear(p) > 1925 ? Infinity : birthYear(p) + 90;
};
const mappable = people.filter((p) => birthYear(p) && p.b.place && places[p.b.place]);

function lineOf(p) {
  const ids = new Set();
  const up = (i) => { if (ids.has(i) || !byId.has(i)) return; ids.add(i); byId.get(i).p.forEach(up); };
  const down = (i) => { if (ids.has(i) || !byId.has(i)) return; ids.add(i); byId.get(i).c.forEach(down); };
  up(p.id);
  ids.delete(p.id);
  down(p.id);
  return ids;
}

function selectedPerson() { return byId.get(selected); }

function mapView() {
  const wrap = el("div", "map-view");
  if (!mappable.length) {
    wrap.append(el("p", "none", "Place coordinates have not been generated yet. Run scripts\\geocode-places.py."));
    return wrap;
  }
  const controls = el("div", "map-controls");
  const play = el("button", "button button-quiet", playTimer ? "Pause" : "Play");
  play.type = "button";
  play.id = "map-play";
  const slider = el("input");
  slider.type = "range";
  slider.id = "map-year";
  slider.min = String(Math.floor(Math.min(...mappable.map(birthYear)) / 10) * 10);
  slider.max = String(CURRENT_YEAR);
  slider.value = String(mapYear);
  slider.setAttribute("aria-label", "Year");
  const label = el("strong", "map-year-label", String(mapYear));
  label.id = "map-year-label";
  const scope = el("select");
  scope.id = "map-scope";
  scope.setAttribute("aria-label", "Who to show");
  [["all", "Everyone"], ["line", "Selected person's direct line"], ["P", "Paternal ancestors only"], ["M", "Maternal ancestors only"]].forEach(([v, t]) => {
    const o = el("option", "", t);
    o.value = v;
    scope.append(o);
  });
  scope.value = mapScope;
  controls.append(play, slider, label, scope);
  const status = el("p", "map-status");
  status.id = "map-status";
  const canvas = el("div", "map-canvas");
  canvas.id = "map-canvas";
  wrap.append(controls, legend(selectedPerson()), status, canvas);
  return wrap;
}

function updateMarkers(p) {
  const slider = document.getElementById("map-year");
  mapYear = Number(slider.value);
  document.getElementById("map-year-label").textContent = String(mapYear);
  const allowed = mapScope === "line" ? lineOf(p) : null;
  const groups = new Map();
  mappable.forEach((q) => {
    if (allowed && !allowed.has(q.id) && q.id !== p.id) return;
    if ((mapScope === "P" || mapScope === "M") && q.id !== p.id) {
      const s = sides.get(q.id);
      if (s !== mapScope && s !== "B") return;
    }
    if (birthYear(q) > mapYear || endYear(q) < mapYear) return;
    if (!groups.has(q.b.place)) groups.set(q.b.place, []);
    groups.get(q.b.place).push(q);
  });
  markerLayer.clearLayers();
  let shown = 0;
  groups.forEach((list, place) => {
    shown += list.length;
    const [lat, lon] = places[place];
    const hasSelected = list.some((q) => q.id === p.id);
    const found = new Set(list.map((q) => sides.get(q.id)).filter(Boolean));
    const side = found.size === 1 ? [...found][0] : found.size > 1 ? "B" : null;
    const base = side ? SIDE_COLOUR[side] : "#8361e6";
    const m = L.circleMarker([lat, lon], {
      radius: 5 + Math.sqrt(list.length) * 3,
      color: hasSelected ? "#ffcc4d" : base,
      fillColor: hasSelected ? "#ffcc4d" : base,
      fillOpacity: 0.6,
      weight: hasSelected ? 3 : 1,
    });
    const box = el("div", "map-popup");
    box.append(el("strong", "", place));
    list.slice(0, 15).forEach((q) => {
      const b = el("button", "map-person", `${q.n} (${lifespan(q)})`);
      b.type = "button";
      b.addEventListener("click", () => select(q.id, true));
      box.append(b);
    });
    if (list.length > 15) box.append(el("small", "", `…and ${list.length - 15} more`));
    m.bindPopup(box);
    m.addTo(markerLayer);
  });
  document.getElementById("map-status").textContent =
    `${shown} ${shown === 1 ? "person" : "people"} alive in ${mapYear} at birth places that could be located.`;
}

function initMap(p) {
  if (map) { map.remove(); map = null; }
  const canvas = document.getElementById("map-canvas");
  if (!canvas) return;
  if (!window.L) {
    canvas.replaceWith(el("p", "none", "The map library could not be loaded (check your internet connection)."));
    return;
  }
  const by = birthYear(p);
  if (by && !detailEl.dataset.yearSet) { mapYear = by; document.getElementById("map-year").value = String(by); }
  detailEl.dataset.yearSet = "1";
  map = L.map(canvas).setView([52.5, -1.8], 7);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);
  markerLayer = L.layerGroup().addTo(map);
  const slider = document.getElementById("map-year");
  slider.addEventListener("input", () => updateMarkers(p));
  document.getElementById("map-scope").addEventListener("change", (e) => { mapScope = e.target.value; updateMarkers(p); });
  document.getElementById("map-play").addEventListener("click", (e) => {
    if (playTimer) { clearInterval(playTimer); playTimer = null; e.target.textContent = "Play"; return; }
    e.target.textContent = "Pause";
    playTimer = setInterval(() => {
      if (Number(slider.value) >= Number(slider.max)) { slider.value = slider.min; }
      slider.value = String(Number(slider.value) + 1);
      updateMarkers(p);
    }, 120);
  });
  updateMarkers(p);
  map.invalidateSize();
}

function treeCard(p, current, note) {
  const side = !current && sides.get(p.id);
  const c = el("button", "tree-card" + (current ? " current" : "") + (side ? ` side-${side}` : ""));
  c.type = "button";
  c.append(el("strong", "", p.n), el("small", "", [lifespan(p), note].filter(Boolean).join(" · ") || "No dates"));
  if (!current) c.addEventListener("click", () => select(p.id, true));
  return c;
}

function ancestorNode(p, depth, seen) {
  const node = el("div", "pt-node");
  node.append(treeCard(p, depth === 0));
  const parents = depth < ANCESTOR_DEPTH && !seen.has(p.id) ? p.p.map((i) => byId.get(i)).filter(Boolean) : [];
  if (parents.length) {
    const next = new Set(seen).add(p.id);
    const col = el("div", "pt-parents");
    parents.forEach((par) => col.append(ancestorNode(par, depth + 1, next)));
    node.append(col);
  }
  return node;
}

function descendantNode(p, depth, seen) {
  const node = el("div", "dt-node");
  const spouse = p.sp.map((s) => byId.get(s.id)).filter(Boolean).map((s) => s.n).join(", ");
  node.append(treeCard(p, depth === 0, spouse && "m. " + spouse));
  const kids = depth < DESCENDANT_DEPTH && !seen.has(p.id) ? p.c.map((i) => byId.get(i)).filter(Boolean) : [];
  if (kids.length) {
    const next = new Set(seen).add(p.id);
    const list = el("div", "dt-children");
    kids.forEach((k) => list.append(descendantNode(k, depth + 1, next)));
    node.append(list);
  }
  return node;
}

function treeView(p) {
  const wrap = el("div", "tree-view");
  const anc = el("section", "tree-section");
  anc.append(el("h3", "", `ANCESTORS (UP TO ${ANCESTOR_DEPTH} GENERATIONS)`), legend(p));
  const pedigree = el("div", "pedigree");
  pedigree.append(ancestorNode(p, 0, new Set()));
  anc.append(p.p.length ? pedigree : el("p", "none", "No parents recorded"));
  const desc = el("section", "tree-section");
  desc.append(el("h3", "", `DESCENDANTS (UP TO ${DESCENDANT_DEPTH} GENERATIONS)`));
  desc.append(p.c.length ? descendantNode(p, 0, new Set()) : el("p", "none", "No children recorded"));
  wrap.append(anc, desc);
  return wrap;
}

function select(id, scroll) {
  const p = byId.get(id);
  if (!p) return;
  selected = id;
  sides = ancestorSides(p);
  if (playTimer) { clearInterval(playTimer); playTimer = null; }
  history.replaceState(null, "", "#" + id);
  const spouses = p.sp.map((s) => ({
    id: s.id,
    note: s.m && (s.m.date || s.m.place) ? "m. " + [s.m.date, s.m.place].filter(Boolean).join(", ") : "",
  }));
  const plain = (ids) => ids.map((i) => ({ id: i }));
  const parentsOf = (ids) => ids.map((i) => ({ id: i, note: sides.has(i) ? SIDE_LABEL[sides.get(i)] : "" }));
  const title = el("div", "detail-title");
  const text = el("div");
  text.append(el("div", "section-kicker", "PERSON"), el("h2", "", p.n),
    el("p", "", [p.s === "M" ? "Male" : p.s === "F" ? "Female" : "", lifespan(p)].filter(Boolean).join(" · ")));
  title.append(el("span", "detail-avatar", initials(p.n)), text);
  const facts = el("div", "facts");
  facts.append(fact("BORN", p.b), fact("DIED", p.d));
  const tabs = el("div", "view-tabs");
  [["details", "Details"], ["tree", "Tree view"], ["map", "Map"]].forEach(([key, label]) => {
    const t = el("button", "button button-quiet" + (view === key ? " active" : ""), label);
    t.type = "button";
    t.setAttribute("aria-pressed", String(view === key));
    t.addEventListener("click", () => { view = key; select(id); });
    tabs.append(t);
  });
  const wiki = el("a", "button button-quiet wiki-note", "Wiki note");
  wiki.href = wikiNoteUrl(p);
  tabs.append(wiki);
  const body = view === "tree"
    ? [treeView(p)]
    : view === "map"
    ? [mapView()]
    : [facts, group("Parents", parentsOf(p.p)), group("Spouses", spouses),
       group("Siblings", plain(p.sib)), group("Children", plain(p.c))];
  detailEl.replaceChildren(title, tabs, ...body);
  if (view === "map") initMap(p);
  else if (map) { map.remove(); map = null; }
  renderList();
  const row = listEl.querySelector(".selected");
  if (row && scroll) row.scrollIntoView({ block: "nearest" });
}

function showEmpty() {
  const d = el("div", "detail-empty");
  d.append(el("h2", "", "Select a person"), el("p", "", "Choose someone from the list to see their dates and family links."));
  detailEl.replaceChildren(d);
}

document.getElementById("total").textContent = people.length.toLocaleString();
searchEl.addEventListener("input", renderList);
document.getElementById("theme-toggle").addEventListener("click", (event) => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  event.currentTarget.textContent = next === "dark" ? "Light theme" : "Dark theme";
  event.currentTarget.setAttribute("aria-label", `Switch to ${next === "dark" ? "light" : "dark"} theme`);
});
window.addEventListener("hashchange", () => select(location.hash.slice(1), true));
renderList();
byId.has(location.hash.slice(1)) ? select(location.hash.slice(1), true) : showEmpty();
