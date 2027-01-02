// Shared by every page: the menu with the search box (items, units, dungeons, zones, objects), item names, and links to the item
// pages (/item/#<id>).
// Load it as the first script in <body>. Names: /items.json (server/item_index.py); the search box also reads
// /db/data/search.json (server/build_db.py), when it is first used.
"use strict";
const Site = (() => {
  const PAGES = [["/", "Loot"], ["/db/", "Database"], ["/transmog/", "Transmog"], ["/crafting/", "Crafting & collection"], ["/upload/", "Upload"]];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let items = {}, list = null, list2 = null;
  // Resolves when the names are in; never fails: without them links show "item 123" until Wowhead's script fills them in
  const ready = fetch("/items.json", { cache: "no-cache" }).then((r) => r.ok ? r.json() : { items: {} })
    .then((d) => { items = d.items || {}; }).catch(() => {});
  const name = (id) => items[id]?.[0] ?? null;
  const quality = (id) => items[id]?.[1] ?? null;
  const sell = (id) => items[id]?.[2] ?? null;  // copper a vendor pays for one; null = not known yet
  // The private data (prices, sales, stock), behind the admin password. Only call getPrivate() on a click: the browser asks
  // for the password whenever it no longer has it. The crafting page's saved state remembers that this browser has signed
  // in, for the crafting page only (it loads the data by itself)
  const CRAFT_KEY = "forever-craft-v1";
  const saved = () => { try { return JSON.parse(localStorage.getItem(CRAFT_KEY) || "{}"); } catch { return {}; } };
  const signedIn = () => !!saved().tsmSignedIn;
  async function getPrivate() {
    const r = await fetch("/craft/api/tsm", { cache: "no-store" });
    if (!r.ok) throw new Error(r.status === 401 ? "Not signed in." : `The server answered ${r.status}.`);
    const d = await r.json();
    try { if (!signedIn()) localStorage.setItem(CRAFT_KEY, JSON.stringify({ ...saved(), tsmSignedIn: true })); } catch { /* not remembered */ }
    return d;
  }
  // Auction House prices from the private data d: TSM's public files for EU Normal Horde (craft/tsm_prices.py), fetched by
  // the server; CraftProfit's last scan for items TSM has no price for, or if TSM's files stopped coming (its scan is over a
  // day newer). Nothing over 30 days old. Wherever these show, the page must credit TradeSkillMaster with a link (its terms).
  //   get(id)  {price, kind, time, min}: kind "tsm" (market value; min = lowest buyout now, or 0), "mv" / "min" (CraftProfit)
  //   eu(id)   {price, rate, perDay, time}: EU-wide market value, share of auctions that sell, sold per day
  function market(d) {
    const t = d?.tsmPrices, c = d?.craftprofit, since = Date.now() / 1000 - 30 * 86400;
    const fresh = t?.updated >= since, euFresh = t?.euUpdated >= since;
    return {
      updated: fresh ? t.updated : null, realm: t?.realm,
      get(id) {
        const a = fresh ? t.prices[id] : null, b = c?.prices?.[id], ok = b && b[3] >= since;
        if (a && !(ok && b[3] > t.updated + 86400)) return { price: a[0], kind: "tsm", time: t.updated, min: a[1] };
        return ok ? { price: b[0], kind: b[1], time: b[3], min: 0 } : null;
      },
      eu(id) { const a = euFresh ? t.eu[id] : null; return a ? { price: a[0], rate: a[1], perDay: a[2], time: t.euUpdated } : null; },
    };
  }
  // Hovering still shows Wowhead's tooltip: data-wowhead says which item, whatever the link's address is.
  // text: another text than the name; "" = the icon alone
  function link(id, { q, name: given, text, cls = "" } = {}) {
    const n = given ?? name(id), rename = n == null && text == null;
    return `<a class="q${q ?? quality(id) ?? 1}${cls ? ` ${cls}` : ""}" href="/item/#${id}" data-wowhead="item=${id}&amp;domain=forever" data-wh-rename-link="${rename}"`
      + `${text === "" ? ` aria-label="${esc(n ?? `item ${id}`)}"` : ""}>${esc(text ?? n ?? `item ${id}`)}</a>`;
  }
  // Items whose name has every word typed (or the ID); names starting with it first, then words starting with it
  function search(term, max = 8) {
    const t = term.trim().toLowerCase(); if (!t) return [];
    list ??= Object.entries(items).map(([id, [n, q]]) => ({ id: +id, name: n, q, low: n.toLowerCase() }));
    const words = t.split(/\s+/), score = (x) => String(x.id) === t || x.low === t ? 0 : x.low.startsWith(t) ? 1 : ` ${x.low}`.includes(` ${t}`) ? 2 : 3;
    return list.filter((x) => String(x.id) === t || words.every((w) => x.low.includes(w)))
      .map((x) => ({ ...x, s: score(x) })).sort((a, b) => a.s - b.s || a.name.length - b.name.length || a.name.localeCompare(b.name)).slice(0, max);
  }
  // Everything else the database has, each with its page. Loaded when the search box is first used; without it only items are found
  let others = null, loading = null;
  const placeUrl = (n) => `/db/place/#${encodeURIComponent(n)}`;
  const json = (url) => fetch(url, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  // short-names.json: {full name of a place or boss: "ubrs brs +word"}. "+west" only counts next to another word that fits ("dm west")
  const loadOthers = () => loading ??= Promise.all([json("/db/data/search.json"), json("/shared/short-names.json").catch(() => ({}))])
    .then(([d, short]) => {
      const at = (n) => d.places[n]?.[0] || "";
      others = [...d.places.map(([name, kind]) => ({ name, kind, rank: 0, url: placeUrl(name) })),
        ...d.units.map(([id, name, place, boss]) => ({ id, name, kind: boss ? "Boss" : "Unit", rank: boss ? 1 : 2, url: `/db/unit/#${id}`, where: at(place) })),
        ...d.bosses.map(([name, place]) => ({ name, kind: "Boss", rank: 1, url: placeUrl(at(place)), where: at(place) })),
        ...d.objects.map((name) => ({ name, kind: "Object", rank: 4, url: `/db/?q=${encodeURIComponent(name)}` }))];
      for (const x of others) {
        x.low = plain(x.name);
        const s = x.kind === "Unit" || x.kind === "Object" || !Object.hasOwn(short, x.name) ? [] : short[x.name].split(" ");
        x.short = s.filter((w) => w[0] !== "+"); x.extra = s.filter((w) => w[0] === "+").map((w) => w.slice(1));
      }
    }).catch(() => { others = null; loading = null; });
  // "Archmage's Robe" is found with "archmages robe", "Stratholme (Live)" with "live strat": every word, any order
  const plain = (s) => String(s).toLowerCase().replace(/['’`()]/g, "");
  const LIMITS = { item: 6, place: 4, unit: 6, object: 2 };
  const isShort = (x, w, whole) => !!x.short?.some((s) => s === w || (!whole && w.length > 2 && s.startsWith(w)));
  const fitter = (words, whole) => (x) => { const rest = words.filter((w) => !x.low.includes(w) && !isShort(x, w, whole)); return rest.length < words.length && rest.every((w) => x.extra?.includes(w)); };
  // Places meant by a complete short name ("ubrs", "dm west"; not "cross" for crossroads), for the filters on /db/ and /db/units/; [] until loadOthers() is done
  function shortPlaces(term) {
    const words = plain(term).trim().split(/\s+/).filter(Boolean), fits = fitter(words, true);
    return (others || []).filter((x) => x.rank === 0 && fits(x) && !words.every((w) => x.low.includes(w))).map((x) => x.name);
  }
  // Items, units, places and objects with every word typed (or the ID): best match first, a few of each kind
  function find(term, max = 12) {
    const t = plain(term).trim(); if (!t) return [];
    list2 ??= Object.entries(items).map(([id, [n, q]]) => ({ id: +id, name: n, q, kind: "Item", rank: 3, url: `/item/#${id}`, low: plain(n) }));
    const words = t.split(/\s+/), left = { ...LIMITS };
    const fits = fitter(words);
    const score = (x) => x.short?.includes(t) || x.low === t || x.low === `the ${t}` || String(x.id) === t ? 0 : x.low.startsWith(t) || x.low.startsWith(`the ${t}`) || words.some((w) => x.short?.includes(w)) ? 1 : ` ${x.low}`.includes(` ${t}`) ? 2 : words.every((w) => ` ${x.low}`.includes(` ${w}`)) ? 3 : 4;
    return [...list2, ...(others || [])].filter((x) => String(x.id) === t || fits(x))
      .map((x) => ({ ...x, s: score(x) })).sort((a, b) => a.s - b.s || a.rank - b.rank || a.name.length - b.name.length || a.name.localeCompare(b.name))
      .filter((x) => left[x.kind === "Item" ? "item" : x.kind === "Object" ? "object" : x.kind === "Unit" || x.kind === "Boss" ? "unit" : "place"]-- > 0).slice(0, max);
  }

  const bar = document.createElement("div");
  bar.className = "sitebar";
  bar.innerHTML = `<div class="in"><nav aria-label="Pages">${PAGES.map(([href, label]) =>
    `<a href="${href}"${location.pathname.replace(/index\.html$/, "") === href ? ' aria-current="page"' : ""}>${esc(label).replace(" &amp; collection", '<span class="wide"> &amp; collection</span>')}</a>`).join("")}</nav>
    <div class="find"><input type="search" placeholder="Find items, units, dungeons…" aria-label="Find an item, unit, dungeon or zone by name or ID" role="combobox" aria-expanded="false"
      aria-controls="site-found" aria-autocomplete="list" autocomplete="off" spellcheck="false"><ul id="site-found" role="listbox" aria-label="Found" hidden></ul></div></div>`;
  document.body.prepend(bar);
  const input = bar.querySelector("input"), box = bar.querySelector("ul");
  let found = [], at = -1;
  const close = () => { box.hidden = true; at = -1; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); };
  const open = (x) => { close(); input.value = ""; input.blur(); location.href = x.url; };
  function show() {
    if (!input.value.trim()) return close();
    found = find(input.value);
    box.innerHTML = found.length ? found.map((x, i) => `<li id="site-f${i}" class="pick" role="option" data-i="${i}" aria-selected="${i === at}"><span class="${x.kind === "Item" ? `q${x.q ?? 1}` : "other"}">${esc(x.name)}</span><span class="kind">${x.where && x.where !== x.name ? `${esc(x.where)} · ` : ""}${x.kind}</span></li>`).join("")
      : '<li class="none" role="option" aria-disabled="true">Nothing found</li>';
    box.hidden = false; input.setAttribute("aria-expanded", "true");
    if (at >= 0) input.setAttribute("aria-activedescendant", `site-f${at}`); else input.removeAttribute("aria-activedescendant");
  }
  // What is there at once, then again with the rest: never wait for it to show items
  const refresh = () => { ready.then(show); if (!others) loadOthers().then(() => { if (document.activeElement === input) show(); }); };
  input.addEventListener("input", () => { at = -1; refresh(); });
  input.addEventListener("focus", () => { loadOthers(); if (input.value) refresh(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return close();
    if (e.key === "Enter") { e.preventDefault(); return Promise.all([ready, loadOthers()]).then(() => { const x = at >= 0 ? found[at] : find(input.value)[0]; if (x) open(x); else show(); }); }
    if (box.hidden || !found.length || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    at = (at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1) + found.length) % found.length; show();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  box.addEventListener("mousedown", (e) => { const li = e.target.closest("[data-i]"); e.preventDefault(); if (li) open(found[+li.dataset.i]); });
  return { ready, name, quality, sell, link, search, find, shortPlaces, loadOthers, placeUrl, esc, getPrivate, market };
})();
