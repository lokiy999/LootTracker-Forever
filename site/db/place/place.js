// One dungeon, raid or zone, /db/place/#<name>: its bosses, everything that dropped there and its units. Without a name: all of
// them. Data: /db/data/places.json, unit names from /db/data/search.json (server/build_db.py); a dungeon has the loot page's numbers.
"use strict";
(() => {
  const ROWS = 30, $ = (id) => document.getElementById(id), esc = Site.esc, open = new Set();
  let P = null, names = new Map(), here = "";
  const num = (n) => n.toLocaleString("en"), clock = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
  const date = (t) => new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const unit = (id, name) => id ? `<a href="/db/unit/#${id}">${esc(name || names.get(id) || `NPC ${id}`)}</a>` : esc(name || "");
  const item = (i, q, icon) => `<span class="item"><img class="icon-s" src="https://wow.zamimg.com/images/wow/icons/small/${encodeURIComponent(icon || "inv_misc_questionmark")}.jpg" alt="" loading="lazy" width="18" height="18">${Site.link(i, { q: q ?? undefined })}</span>`;

  function table(key, title, head, rows, note = "") {
    if (!rows.length) return "";
    const shown = open.has(key) ? rows : rows.slice(0, ROWS);
    return `<h2>${title}</h2><div class="table-wrap"><table class="results"><thead><tr>${head.map(([h, cls]) => `<th class="${cls}">${h}</th>`).join("")}</tr></thead>
      <tbody>${shown.map((r) => `<tr>${r.map((c, n) => `<td class="${head[n][1]}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      ${rows.length > ROWS ? `<p class="pager"><button type="button" data-list="${key}">${open.has(key) ? "Show fewer" : `Show all ${num(rows.length)}`}</button></p>` : ""}${note ? `<p class="muted small">${note}</p>` : ""}`;
  }
  const link = (n) => `<a href="${Site.placeUrl(n)}">${esc(n)}</a>`;

  function all() {
    const list = Object.entries(P).sort(([a], [b]) => a.localeCompare(b)), of = (...kinds) => list.filter(([, p]) => kinds.includes(p.kind));
    $("name").textContent = "Dungeons and zones"; $("sub").textContent = "Every place in the uploads. Dungeons and raids first.";
    $("view").innerHTML = table("inst", "Dungeons and raids", [["Name", "l wrap"], ["Kind", "l"], ["Runs", ""], ["Bosses", "hide-s"], ["Different drops", ""]],
        of("Dungeon", "Raid").map(([n, p]) => [link(n), p.kind, num(p.runs), p.bosses.length || "", num(p.drops.length)]))
      + table("zones", "Zones", [["Name", "l wrap"], ["Units", ""], ["Different drops", ""]], of("Zone").map(([n, p]) => [link(n), num(p.units.length), num(p.drops.length)]));
  }
  function render() {
    const p = P?.[here];
    document.title = `${here || "Dungeons and zones"} · WoW Forever`;
    if (P && !here) return all();
    $("name").textContent = here || "Place"; $("sub").innerHTML = "";
    if (!p) { $("view").innerHTML = `<div class="card">${P ? "Nothing from here in any upload. " : "Couldn't load this place. Reload the page to try again. "}<a href="/db/place/">All places</a></div>`; return; }
    const q = encodeURIComponent(here), zone = p.kind === "Zone";
    $("sub").innerHTML = [p.kind, p.runs ? `${num(p.runs)} run${p.runs === 1 ? "" : "s"}` : "", p.secs ? `${Math.round(p.secs / 60)} minutes on average` : "", p.last ? `last ${date(p.last)}` : "",
      zone ? "" : `<a href="/#instances:${q}">Runs on the loot page</a>`, `<a href="/db/?place=${q}">Filter its items</a>`, `<a href="/db/units/?place=${q}">Filter its units</a>`, '<a href="/db/place/">All places</a>'].filter(Boolean).join(" · ");
    $("view").innerHTML = table("bosses", "Bosses", [["Boss", "l wrap"], ["Won", ""], ["Lost", ""], ["Fastest", ""]], p.bosses.map(([n, id, won, lost, best]) => [unit(id, n), num(won), lost ? num(lost) : "", best ? clock(best) : ""]))
      + table("drops", "Drops", [["Item", "l wrap"], ["Times", ""], ["Total", "hide-s"], ["Dropped by", "l wrap"]], p.drops.map(([i, iq, times, count, icon, npc]) => [item(i, iq, icon), num(times), num(count), unit(npc)]),
        `Best quality first. ${zone ? "" : "Gathered items aren't in this list. "}An item can drop from more units than the one named: its own page has them all.`)
      + table("units", "Units", [["Unit", "l wrap"], [zone ? "Seen" : "Killed", ""], ...(zone ? [] : [["Looted", ""]])], p.units.map(([id, kills, looted]) => [unit(id), num(kills), ...(zone ? [] : [num(looted)])]))
      + (p.drops.length || p.units.length || p.bosses.length ? "" : '<p class="muted">Only gathering here so far.</p>');
    window.$WowheadPower?.refreshLinks?.();
  }
  function pick() { try { here = decodeURIComponent(location.hash.slice(1)); } catch { here = ""; } open.clear(); }
  $("view").addEventListener("click", (e) => {
    const k = e.target.closest("[data-list]")?.dataset.list; if (!k) return;
    open.has(k) ? open.delete(k) : open.add(k); render();
  });
  window.addEventListener("hashchange", () => { pick(); render(); window.scrollTo(0, 0); });
  const get = (f) => fetch(`/db/data/${f}.json`, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  pick();
  Promise.all([get("places").then((d) => { P = d; }, () => {}), get("search").then((d) => { names = new Map(d.units.map(([id, n]) => [id, n])); }, () => {}), Site.ready]).then(render);
})();
