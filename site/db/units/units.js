// The unit list: every unit in the uploads, filtered and sorted in the browser like the item list (/db/db.js), filters in the
// address. Data: /db/data/units.json (server/build_db.py), one row per unit with the columns in "cols".
"use strict";
(() => {
  const SELECTS = ["place", "type", "rank", "min"], PER_PAGE = 50, FIRST_SORT = "looted";
  const COLUMNS = [["name", "Unit", "l"], ["level", "Level", ""], ["type", "Type", "l hide-s"], ["place", "Where", "l"], ["seen", "Killed", "hide-s"],
    ["looted", "Looted", ""], ["kinds", "Different drops", "hide-s"], ["last", "Last seen", "hide-s"]];
  const TEXT = ["name", "type", "place"];
  const $ = (id) => document.getElementById(id), esc = Site.esc, form = $("filters");
  let units = [], rows = [], sortKey = FIRST_SORT, sortDir = -1, pageNo = 0, timer = 0;

  const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
  const day = (t) => t ? new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" }) : "";
  const num = (n) => n.toLocaleString("en");
  const plain = (s) => String(s ?? "").toLowerCase().replace(/['’`]/g, "");
  const words = (s) => plain(s).split(/\s+/).filter(Boolean);
  // An option that doesn't exist (an old link) leaves the filter on "Any"
  const choose = (name, value) => { form[name].value = value || ""; if (form[name].selectedIndex < 0) form[name].value = ""; };

  function readState() {
    const p = new URLSearchParams(location.search), sort = p.get("sort") || `-${FIRST_SORT}`, key = sort.replace(/^-/, "");
    form.q.value = p.get("q") || "";
    for (const n of SELECTS) choose(n, p.get(n));
    [sortKey, sortDir] = COLUMNS.some(([k]) => k === key) ? [key, sort.startsWith("-") ? -1 : 1] : [FIRST_SORT, -1];
    pageNo = Math.max(0, (parseInt(p.get("p"), 10) || 1) - 1);
  }
  function writeState() {
    const p = new URLSearchParams();
    if (form.q.value.trim()) p.set("q", form.q.value.trim());
    for (const n of SELECTS) if (form[n].value) p.set(n, form[n].value);
    if (sortKey !== FIRST_SORT || sortDir !== -1) p.set("sort", (sortDir < 0 ? "-" : "") + sortKey);
    if (pageNo) p.set("p", pageNo + 1);
    const qs = p.toString();
    history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
  }
  function filter() {
    const f = Object.fromEntries(SELECTS.map((n) => [n, form[n].value])), q = words(form.q.value), id = form.q.value.trim(), short = Site.shortPlaces?.(id) || [];
    return units.filter((u) => (!q.length || String(u.id) === id || q.every((w) => u.find.includes(w)) || short.some((n) => u.places.includes(n))) && (!f.place || u.places.includes(f.place))
      && (!f.type || u.type === f.type) && (!f.rank || (f.rank === "none" ? !u.rank : u.rank === f.rank)) && u.looted >= +f.min);
  }
  // Found by a drop, not by its name or place: say which
  function via(u, q) {
    const rest = q.filter((w) => !u.own.includes(w)); if (!rest.length) return "";
    const hit = u.drops.find((i) => { const n = plain(Site.name(i)); return rest.every((w) => n.includes(w)); }) ?? u.drops.find((i) => plain(Site.name(i)).includes(rest[0]));
    return hit ? ` <span class="small muted">dropped ${Site.link(hit)}</span>` : "";
  }
  function render() {
    const q = words(form.q.value), list = [...rows].sort((a, b) => {
      const x = a[sortKey], y = b[sortKey];
      return (typeof x === "string" ? x.localeCompare(y) : x - y) * sortDir || b.looted - a.looted || b.seen - a.seen || a.name.localeCompare(b.name);
    });
    const pages = Math.max(1, Math.ceil(list.length / PER_PAGE));
    pageNo = Math.min(pageNo, pages - 1);
    const th = ([k, text, cls]) => `<th class="${cls}"${sortKey === k ? ` aria-sort="${sortDir < 0 ? "descending" : "ascending"}"` : ""}><button type="button" data-sort="${k}">${text}${sortKey === k ? (sortDir < 0 ? " ▾" : " ▴") : ""}</button></th>`;
    $("count").textContent = `${num(list.length)} unit${list.length === 1 ? "" : "s"}`;
    $("results-table").innerHTML = !list.length ? '<tbody><tr><td class="l muted">No units match these filters.</td></tr></tbody>'
      : `<thead><tr>${COLUMNS.map(th).join("")}</tr></thead><tbody>${list.slice(pageNo * PER_PAGE, (pageNo + 1) * PER_PAGE).map((u) =>
        `<tr><td class="l wrap"><a href="/db/unit/#${u.id}">${esc(u.name)}</a>${via(u, q)}</td><td>${u.levels}</td><td class="l hide-s muted">${esc([u.type, u.rank].filter(Boolean).join(", "))}</td>
        <td class="l wrap">${esc(u.place)}${u.places.length > 1 ? ` <span class="muted small">+${u.places.length - 1}</span>` : ""}</td><td class="hide-s">${num(u.seen)}</td><td>${num(u.looted)}</td><td class="hide-s">${u.kinds || ""}</td><td class="hide-s">${day(u.last)}</td></tr>`).join("")}</tbody>`;
    for (const el of document.querySelectorAll(".pager")) el.innerHTML = pages < 2 ? "" : `<button type="button" data-page="${pageNo - 1}"${pageNo ? "" : " disabled"}>&larr; Prev</button>
      <span class="muted">Page ${pageNo + 1} of ${pages}</span><button type="button" data-page="${pageNo + 1}"${pageNo < pages - 1 ? "" : " disabled"}>Next &rarr;</button>`;
  }
  let loaded = false;
  function update(keepPage) {
    if (keepPage !== true) pageNo = 0;
    rows = filter(); render(); writeState();
    // short names ("ubrs") come with the search data: filter again once it is here
    if (!loaded && form.q.value.trim()) Site.loadOthers?.().then(() => { if (loaded) return; loaded = true; rows = filter(); render(); });
  }

  document.addEventListener("click", (e) => {
    const s = e.target.closest("[data-sort]"), p = e.target.closest("[data-page]");
    if (s) {
      const k = s.dataset.sort;
      if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = TEXT.includes(k) ? 1 : -1; }
      pageNo = 0; render(); writeState();
      document.querySelector(`[data-sort="${k}"]`).focus();
    } else if (p) { pageNo = +p.dataset.page; render(); writeState(); $("results-top").scrollIntoView({ block: "start" }); }
  });

  fetch("/db/data/units.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => Site.ready.then(() => d)).then((d) => {
    units = d.units.map((row) => {
      const u = Object.fromEntries(d.cols.map((c, n) => [c, row[n]]));
      u.name = u.name || `NPC ${u.id}`; u.places = u.places.map((n) => d.places[n]); u.place = u.places[0] || "";
      u.level = u.lmax; u.levels = u.lmax ? (u.lmin === u.lmax ? u.lmax : `${u.lmin}–${u.lmax}`) : ""; u.kinds = u.drops.length;
      u.own = plain([u.name, ...u.places].join(" | "));
      u.find = `${u.own} | ${plain(u.drops.map((i) => Site.name(i) || "").join(" | "))}`;
      return u;
    });
    $("updated").textContent = `Updated ${day(d.updated)}.`;
    const sorted = (k) => [...new Set(units.flatMap((u) => u[k]))].filter(Boolean).sort((a, b) => a.localeCompare(b));
    form.place.innerHTML = opt("", "Anywhere") + sorted("places").map((s) => opt(s, s)).join("");
    form.type.innerHTML = opt("", "Any") + sorted("type").map((s) => opt(s, s)).join("");
    form.rank.innerHTML = opt("", "Any") + sorted("rank").map((s) => opt(s, s)).join("") + opt("none", "Normal or not known");
    readState(); update(true);
    form.addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(update, e.target.type === "search" ? 150 : 0); });
    form.addEventListener("submit", (e) => e.preventDefault());
    $("reset").addEventListener("click", () => { history.replaceState(null, "", location.pathname); readState(); update(); });
    window.addEventListener("popstate", () => { readState(); update(true); });
    form.classList.remove("loading");
  }).catch(() => { $("count").textContent = "Couldn't load the units. Reload the page to try again."; });
})();
