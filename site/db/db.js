// The item database's list: every item seen, filtered and sorted in the browser. The filters live in the address, so a search can be
// linked. Data: /db/data/items.json (server/build_db.py), one row per item with the columns in "cols".
"use strict";
(() => {
  const QN = ["Poor", "Common", "Uncommon", "Rare", "Epic", "Legendary"];
  const BIND = { bop: "Binds when picked up", boe: "Binds when equipped", bou: "Binds when used", quest: "Quest item" };
  const SELECTS = ["type", "sec", "slot", "cls", "place", "kind", "fate", "bind"], RANGES = ["lmin", "lmax", "imin", "imax"];
  const PER_PAGE = 50, FIRST_SORT = "last";
  const $ = (id) => document.getElementById(id), esc = Site.esc, form = $("filters");
  let D = null, items = [], rows = [], sortKey = FIRST_SORT, sortDir = -1, pageNo = 0, timer = 0;

  const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
  const day = (t) => t ? new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" }) : "";
  const icon = (n) => `https://wow.zamimg.com/images/wow/icons/small/${encodeURIComponent(n || "inv_misc_questionmark")}.jpg`;
  // "Archmage's Robe" is found with "archmages robe": no apostrophes, any order, every word
  const plain = (s) => String(s ?? "").toLowerCase().replace(/['’`]/g, "");
  const words = (s) => plain(s).split(/\s+/).filter(Boolean);

  function statRow(k = "", v = "") {
    const div = document.createElement("div");
    div.className = "stat-row";
    div.innerHTML = `<select name="sk" aria-label="Stat">${opt("", "Stat…")}${D.stats.map(([key, label]) => opt(key, label)).join("")}</select>
      <span class="muted">&ge;</span><input name="sv" type="number" min="0" step="any" value="${esc(v)}" placeholder="any" aria-label="Minimum">
      <button type="button" class="x" aria-label="Remove stat filter">&times;</button>`;
    div.querySelector("select").value = k;
    div.querySelector(".x").addEventListener("click", () => { div.remove(); update(); });
    $("stat-rows").append(div);
  }
  const statFilters = () => [...$("stat-rows").children].map((r) => [r.querySelector("select").value, r.querySelector("input").value]).filter(([k]) => k);

  function fillSections() {
    const t = form.type.value, secs = t ? [...new Set(items.filter((i) => i.type === t).map((i) => i.section))].sort() : [];
    form.sec.innerHTML = opt("", "All") + secs.map((s) => opt(s, s)).join("");
    form.sec.disabled = !secs.length;
  }
  // An option that doesn't exist (an old link) leaves the filter on "Any"
  const choose = (name, value) => { form[name].value = value || ""; if (form[name].selectedIndex < 0) form[name].value = ""; };

  function readState() {
    const p = new URLSearchParams(location.search), ql = (p.get("ql") || "").split(",");
    form.q.value = p.get("q") || "";
    for (const c of form.querySelectorAll("[name=ql]")) c.checked = ql.includes(c.value);
    choose("type", p.get("type"));
    fillSections();
    for (const n of SELECTS) choose(n, p.get(n));
    for (const n of RANGES) form[n].value = p.get(n) || "";
    $("stat-rows").replaceChildren();
    for (const s of (p.get("stats") || "").split(",").filter(Boolean)) { const [k, v] = s.split(":"); if (D.stats.some(([key]) => key === k)) statRow(k, v || ""); }
    const sort = p.get("sort") || `-${FIRST_SORT}`;
    sortKey = sort.replace(/^-/, ""); sortDir = sort.startsWith("-") ? -1 : 1;
    pageNo = Math.max(0, (parseInt(p.get("p"), 10) || 1) - 1);
  }
  function writeState() {
    const p = new URLSearchParams(), ql = [...form.querySelectorAll("[name=ql]:checked")].map((c) => c.value), st = statFilters();
    if (form.q.value.trim()) p.set("q", form.q.value.trim());
    if (ql.length) p.set("ql", ql.join(","));
    for (const n of [...SELECTS, ...RANGES]) if (form[n].value) p.set(n, form[n].value);
    if (st.length) p.set("stats", st.map(([k, v]) => v ? `${k}:${v}` : k).join(","));
    if (sortKey !== FIRST_SORT || sortDir !== -1) p.set("sort", (sortDir < 0 ? "-" : "") + sortKey);
    if (pageNo) p.set("p", pageNo + 1);
    const qs = p.toString();
    history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
  }

  function filter() {
    const f = Object.fromEntries([...SELECTS, ...RANGES].map((n) => [n, form[n].value])), q = words(form.q.value), id = form.q.value.trim(), short = Site.shortPlaces?.(id) || [];
    const ql = new Set([...form.querySelectorAll("[name=ql]:checked")].map((c) => +c.value)), stats = statFilters().map(([k, v]) => [k, v === "" ? null : +v]);
    const within = (v, lo, hi) => (lo === "" || v >= +lo) && (hi === "" || v <= +hi);
    return items.filter((i) => (!q.length || String(i.id) === id || q.every((w) => i.find.includes(w)) || short.some((n) => i.places.includes(n)))
      && (!ql.size || ql.has(i.q)) && (!f.type || i.type === f.type) && (!f.sec || i.section === f.sec) && (!f.slot || i.slot === f.slot)
      && (f.cls === "" || i.cls & (1 << +f.cls)) && (!f.place || i.places.includes(f.place)) && (!f.kind || i.kinds.includes(f.kind))
      && (!f.fate || i[f.fate] > 0) && (!f.bind || (f.bind === "none" ? !i.bind : i.bind === f.bind))
      && within(i.lv, f.lmin, f.lmax) && within(i.il, f.imin, f.imax)
      && stats.every(([k, min]) => i.stats[k] !== undefined && (min === null || i.stats[k] >= min)));
  }

  // Stats in the filters, and the ones that matter for the chosen type, get a column of their own
  function statColumns() {
    const cols = ["weapons", "ranged"].includes(form.type.value) ? ["dps", "speed"] : ["cloth", "leather", "mail", "plate"].includes(form.type.value) ? ["armor"] : [];
    return [...new Set([...cols, ...statFilters().map(([k]) => k)])];
  }
  const COLUMNS = [["name", "Item", "l"], ["lv", "Req", "hide-s"], ["il", "iLvl", "hide-s"], ["section", "Type", "l hide-s"]];
  const SEEN = [["seen", "Seen", ""], ["top", "Mostly from", "l"], ["last", "Last seen", ""], ["first", "First seen", "hide-s"]];
  const TEXT = ["name", "section", "top"];
  const value = (i, k) => k === "top" ? i.topText : k === "name" || k === "section" ? i[k] : i[k] !== undefined && k !== "stats" ? i[k] : i.stats[k] ?? -1;
  const chance = (i) => i.top && i.top[3] ? ` <span class="muted">${i.top[2]} / ${i.top[3]}</span>` : "";

  // Found by where it drops, not by its name: say which source matched
  function via(i, q) {
    const rest = q.filter((w) => !plain(i.name).includes(w)), hit = rest.length && [...i.srcs, ...i.places].find((s) => plain(s).includes(rest[0]));
    return hit && !plain(i.topText).includes(rest[0]) ? ` <span class="muted small">also from ${esc(hit)}</span>` : "";
  }

  // The name box also finds units, dungeons and zones: links to their own pages above the items
  function also() {
    const el = $("also"), q = form.q.value.trim(), list = q.length < 2 ? [] : Site.find(q, 99).filter((x) => x.kind !== "Item" && x.kind !== "Object").slice(0, 8);
    el.hidden = !list.length;
    el.innerHTML = list.map((x) => `<a href="${x.url}">${esc(x.name)}<span class="muted small">${x.kind}</span></a>`).join("");
  }
  function render() {
    const q = words(form.q.value);
    const extra = statColumns(), short = { dps: "DPS", speed: "Speed", armor: "Armor" };
    const label = (k) => short[k] || (D.stats.find(([key]) => key === k) || [k, k])[1];
    const list = [...rows].sort((a, b) => {
      const x = value(a, sortKey), y = value(b, sortKey);
      return (typeof x === "string" ? x.localeCompare(y) : x - y) * sortDir || b.q - a.q || a.name.localeCompare(b.name);
    });
    const pages = Math.max(1, Math.ceil(list.length / PER_PAGE));
    pageNo = Math.min(pageNo, pages - 1);
    const th = ([k, text, cls]) => `<th class="${cls}"${sortKey === k ? ` aria-sort="${sortDir < 0 ? "descending" : "ascending"}"` : ""}><button type="button" data-sort="${k}">${esc(text)}${sortKey === k ? (sortDir < 0 ? " ▾" : " ▴") : ""}</button></th>`;
    $("count").textContent = `${list.length.toLocaleString("en")} item${list.length === 1 ? "" : "s"}`;
    $("results-table").innerHTML = !list.length ? '<tbody><tr><td class="l muted">No items match these filters.</td></tr></tbody>'
      : `<thead><tr>${[...COLUMNS, ...extra.map((k) => [k, label(k), ""]), ...SEEN].map(th).join("")}</tr></thead><tbody>${list.slice(pageNo * PER_PAGE, (pageNo + 1) * PER_PAGE).map((i) =>
        `<tr><td class="l wrap"><a class="item q${i.q}" href="/item/#${i.id}" data-wowhead="item=${i.id}&amp;domain=forever"><img class="icon-s" src="${icon(i.icon)}" alt="" loading="lazy" width="18" height="18"><span>${esc(i.name)}</span></a></td>
        <td class="hide-s">${i.lv || ""}</td><td class="hide-s">${i.il || ""}</td><td class="l hide-s muted">${esc(i.section)}</td>${extra.map((k) => `<td>${i.stats[k] ?? ""}</td>`).join("")}
        <td>${i.seen ? i.seen.toLocaleString("en") : i.made ? `<span class="muted">made ${i.made.toLocaleString("en")}</span>` : ""}</td><td class="l wrap">${i.top && i.top[4] ? `<a class="unit" href="/db/unit/#${i.top[4]}">${esc(i.topText)}</a>` : esc(i.topText)}${chance(i)}${via(i, q)}</td><td>${day(i.last)}</td><td class="hide-s">${day(i.first)}</td></tr>`).join("")}</tbody>`;
    for (const el of document.querySelectorAll(".pager")) el.innerHTML = pages < 2 ? "" : `<button type="button" data-page="${pageNo - 1}"${pageNo ? "" : " disabled"}>&larr; Prev</button>
      <span class="muted">Page ${pageNo + 1} of ${pages}</span><button type="button" data-page="${pageNo + 1}"${pageNo < pages - 1 ? "" : " disabled"}>Next &rarr;</button>`;
  }
  let loaded = false;
  function update(keepPage) {
    if (keepPage !== true) pageNo = 0;
    if (![...COLUMNS, ...SEEN].some(([k]) => k === sortKey) && !statColumns().includes(sortKey)) { sortKey = FIRST_SORT; sortDir = -1; }  // that stat's column is gone
    rows = filter(); render(); also(); writeState();
    // the short names come with the search data: filter again once it is here
    if (!loaded && form.q.value.trim()) Site.loadOthers().then(() => { if (loaded) return; loaded = true; rows = filter(); render(); also(); });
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

  fetch("/db/data/items.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => Site.ready.then(() => d)).then((d) => {
    D = d;
    items = d.items.map((row) => {
      const i = Object.fromEntries(d.cols.map((c, n) => [c, row[n]]));
      i.name = i.name || Site.name(i.id) || `Item ${i.id}`; i.q = i.q ?? Site.quality(i.id) ?? 1; i.stats = i.stats || {};
      i.type = d.types[i.type][0]; i.section = d.sections[i.section];
      i.places = i.places.map((n) => d.places[n]); i.kinds = i.kinds.map((n) => d.kinds[n]);
      const kind = i.top && d.kinds[i.top[0]];
      i.topText = !i.top ? i.made ? "Crafted" : "Only seen disenchanted" : kind === "Mob" || kind === "Chest or object" ? i.top[1] || kind : kind === "Disenchanting" ? kind : `${kind}${i.top[1] ? `, ${i.top[1]}` : ""}`;
      i.srcs = i.srcs.map((n) => d.srcs[n]);
      i.find = plain([i.name, i.topText, ...i.places, ...i.srcs].join(" | "));
      return i;
    });
    $("updated").textContent = `Updated ${day(d.updated)}.`;
    const used = new Set(items.map((i) => i.type)), sorted = (l) => [...l].filter(Boolean).sort((a, b) => a.localeCompare(b));
    form.type.innerHTML = opt("", "All") + d.types.filter(([k]) => used.has(k)).map(([k, n]) => opt(k, n)).join("");
    form.slot.innerHTML = opt("", "All") + sorted(new Set(items.map((i) => i.slot))).map((s) => opt(s, s)).join("");
    form.cls.innerHTML = opt("", "Any") + d.classes.map((c, n) => opt(n, c)).join("");
    form.place.innerHTML = opt("", "Anywhere") + sorted(d.places).map((s) => opt(s, s)).join("");
    form.kind.innerHTML = opt("", "Anything") + sorted(d.kinds).map((s) => opt(s, s)).join("");
    form.bind.innerHTML = opt("", "Any") + Object.entries(BIND).map(([k, v]) => opt(k, v)).join("") + opt("none", "Doesn't bind");
    $("qualities").innerHTML = QN.map((n, q) => `<label class="chip" style="--qc:var(--q${q})"><input type="checkbox" name="ql" value="${q}"><span>${n}</span></label>`).join("");
    readState(); update(true);
    form.addEventListener("input", (e) => {
      if (e.target.name === "type") fillSections();
      clearTimeout(timer);
      timer = setTimeout(update, ["search", "number"].includes(e.target.type) ? 150 : 0);
    });
    form.addEventListener("submit", (e) => e.preventDefault());
    $("add-stat").addEventListener("click", () => { statRow(); $("stat-rows").lastElementChild.querySelector("select").focus(); });
    $("reset").addEventListener("click", () => { history.replaceState(null, "", location.pathname); readState(); update(); });
    window.addEventListener("popstate", () => { readState(); update(true); });
    form.classList.remove("loading");
  }).catch(() => { $("count").textContent = "Couldn't load the items. Reload the page to try again."; });
})();
