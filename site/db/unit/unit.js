// One unit's page, /db/unit/#<NPC id>: kills, where, every drop with its chance, what skinning gave and who got what last.
// Data: /db/data/unit/<id % 64>.json (server/build_db.py)
"use strict";
(() => {
  const SURE = 10;  // looted fewer times than this: the chances say little, and are shown grey
  const ROWS = 40, $ = (id) => document.getElementById(id), esc = Site.esc, files = {}, open = new Set();
  let id = 0;
  const num = (n) => n.toLocaleString("en"), times = (n) => n === 1 ? "once" : `${num(n)} times`;
  const date = (t) => new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const when = (t) => new Date(t * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const pct = (a, b) => { const p = 100 * a / b; return `${p >= 10 || p === 0 ? Math.round(p) : p.toFixed(p >= 1 ? 1 : 2)}%`; };
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
  const coins = (c) => [[Math.floor(c / 10000), "g"], [Math.floor(c / 100) % 100, "s"], [c % 100, "c"]].filter(([n]) => n).map(([n, u]) => n + u).join(" ");
  const place = ([name, inst]) => inst ? `<a href="/#instances:${encodeURIComponent(name)}">${esc(name)}</a>` : esc(name);
  const item = ([i, q, , , icon]) => `<span class="item"><img class="icon-s" src="https://wow.zamimg.com/images/wow/icons/small/${encodeURIComponent(icon || "inv_misc_questionmark")}.jpg" alt="" loading="lazy" width="18" height="18">${Site.link(i, { q: q ?? undefined })}</span>`;

  function table(key, title, head, rows, note = "") {
    if (!rows.length) return "";
    const shown = open.has(key) ? rows : rows.slice(0, ROWS);
    return `<h2>${title}</h2><div class="table-wrap"><table class="results"><thead><tr>${head.map(([h, cls]) => `<th class="${cls}">${h}</th>`).join("")}</tr></thead>
      <tbody>${shown.map((r) => `<tr>${r.map((c, n) => `<td class="${head[n][1]}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      ${rows.length > ROWS ? `<p class="pager"><button type="button" data-list="${key}">${open.has(key) ? "Show fewer" : `Show all ${num(rows.length)}`}</button></p>` : ""}${note ? `<p class="muted small">${note}</p>` : ""}`;
  }
  const rate = (n, of) => of >= SURE ? pct(n, of) : `<span class="muted">${pct(n, of)}</span>`;

  function render() {
    const file = files[id % 64], u = file?.[id], name = u ? u.name || `NPC ${id}` : id ? `NPC ${id}` : "Find a unit";
    document.title = `${name} · WoW Forever`;
    $("name").textContent = name;
    const wowhead = id ? `<a href="https://www.wowhead.com/forever/npc=${id}">Wowhead</a>` : "";
    if (!u) {
      $("sub").innerHTML = wowhead;
      $("view").innerHTML = `<div class="card">${!id ? "" : file ? "Not killed or looted in any upload. " : file === null ? "Couldn't load this unit. Reload the page to try again. " : "Loading… "}<a href="/db/units/">All units</a></div>`;
      return;
    }
    const level = u.lv[1] ? `Level ${u.lv[0] === u.lv[1] ? u.lv[1] : `${u.lv[0]}–${u.lv[1]}`}` : "";
    $("sub").innerHTML = [[level, esc(u.type)].filter(Boolean).join(" ") + (u.rank ? ` (${esc(u.rank)})` : ""), ...u.more.map(esc), wowhead].filter((x) => x.trim()).join(" · ");
    const unopened = u.looted - u.corpses - u.empty;  // boss kills whose corpse nobody in the uploads opened
    const facts = [["Killed", u.seen ? times(u.seen) : ""], ["Looted", u.corpses + u.empty ? times(u.corpses + u.empty) + (u.empty ? `, ${num(u.empty)} with nothing on it` : "") : unopened ? "" : "never: what it drops isn't known"],
      ["Not opened", unopened ? `${times(unopened)}: what it dropped is only known from the loot chat` : ""],
      ["Money", u.copper && u.corpses ? `${coins(Math.round(u.copper / u.corpses))} per corpse` : ""], ["Seen in", u.places.map((p) => place(p) + (u.places.length > 1 ? ` <span class="muted small">×${num(p[2])}</span>` : "")).join(", ")],
      ["Last seen", u.last ? date(u.last) : ""], ["Boss fight", u.boss ? [`won ${times(u.boss.kills)}`, u.boss.wipes ? `lost ${times(u.boss.wipes)}` : "", u.boss.best ? `fastest ${clock(u.boss.best)}` : ""].filter(Boolean).join(", ") : ""]];
    const few = u.looted && u.looted < SURE ? `Only ${u.looted === 1 ? "one kill" : `${u.looted} kills`} to go by: these chances are a rough guess, and it may drop more than this.` : "Chance = kills that dropped it, out of all looted ones. From a few players' own uploads.";
    $("view").innerHTML = `<div class="card"><dl class="facts">${facts.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl></div>`
      + (u.looted && !u.drops.length ? '<p class="muted">Looted, but no items on it so far.</p>' : "")
      + table("drops", "Drops", [["Item", "l wrap"], ["Dropped", ""], ["Chance", ""], ["Total", "hide-s"], ["Last", "hide-s"]], u.drops.map((d) =>
        [item(d) + (d[6] ? ` <span class="muted small">${d[6] === d[3] ? "" : `${num(d[6])} `}assumed</span>` : ""), `${num(d[2])} / ${num(u.looted)}`, rate(d[2], u.looted), num(d[3]), d[5] ? date(d[5]) : ""]), few + (u.drops.some((d) => d[6]) ? " Assumed = handed out right after the kill and never seen from anything else." : ""))
      + u.gathered.map(([skill, n, items]) => table(skill, esc(skill), [["Item", "l wrap"], ["Times", ""], ["Chance", ""], ["Total", "hide-s"]], items.map((d) => [item(d), `${num(d[2])} / ${num(n)}`, rate(d[2], n), num(d[3])]))).join("")
      + table("recs", "Latest drops", [["Item", "l wrap"], ["Who got it", "l"], ["Where", "l hide-s"], ["When", ""]], u.recs.map(([t, i, who, n, where, inst, assumed]) => {
        const d = u.drops.find((x) => x[0] === i) || [i];
        return [item(d) + (n > 1 ? ` <span class="muted small">×${num(n)}</span>` : "") + (assumed ? ' <span class="muted small">assumed</span>' : ""), who ? esc(who) : '<span class="muted small">not recorded</span>', where ? place([where, inst]) : "", when(t)];
      }), u.recsAll > u.recs.length ? `The latest ${u.recs.length} of ${num(u.recsAll)}.` : "");
    window.$WowheadPower?.refreshLinks?.();
  }
  async function load() {
    id = +(/^#(\d+)$/.exec(location.hash)?.[1] || 0); open.clear();
    const n = id % 64, file = id && !files[n] && fetch(`/db/data/unit/${n}.json`, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then((d) => { files[n] = d; }, () => { files[n] = null; });
    await Promise.all([file, Site.ready]);
    render();
  }
  $("view").addEventListener("click", (e) => {
    const k = e.target.closest("[data-list]")?.dataset.list; if (!k) return;
    open.has(k) ? open.delete(k) : open.add(k); render();
  });
  window.addEventListener("hashchange", () => { load(); window.scrollTo(0, 0); });
  load();
})();
