// Shared by every page: the menu with the item search, item names, and links to the item pages (/item/#<id>).
// Load it as the first script in <body>. Names: /items.json (server/item_index.py).
"use strict";
const Site = (() => {
  const PAGES = [["/", "Loot"], ["/db/", "Database"], ["/transmog/", "Transmog"], ["/crafting/", "Crafting & collection"], ["/upload/", "Upload"]];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let items = {}, list = null;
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

  const bar = document.createElement("div");
  bar.className = "sitebar";
  bar.innerHTML = `<div class="in"><nav aria-label="Pages">${PAGES.map(([href, label]) =>
    `<a href="${href}"${location.pathname.replace(/index\.html$/, "") === href ? ' aria-current="page"' : ""}>${esc(label).replace(" &amp; collection", '<span class="wide"> &amp; collection</span>')}</a>`).join("")}</nav>
    <div class="find"><input type="search" placeholder="Find an item" aria-label="Find an item by name or ID" role="combobox" aria-expanded="false"
      aria-controls="site-found" aria-autocomplete="list" autocomplete="off" spellcheck="false"><ul id="site-found" role="listbox" aria-label="Items" hidden></ul></div></div>`;
  document.body.prepend(bar);
  const input = bar.querySelector("input"), box = bar.querySelector("ul");
  let found = [], at = -1;
  const close = () => { box.hidden = true; at = -1; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); };
  const open = (x) => { close(); input.value = ""; input.blur(); location.href = `/item/#${x.id}`; };
  function show() {
    if (!input.value.trim()) return close();
    found = search(input.value);
    box.innerHTML = found.length ? found.map((x, i) => `<li id="site-f${i}" class="pick q${x.q ?? 1}" role="option" data-i="${i}" aria-selected="${i === at}">${esc(x.name)}</li>`).join("")
      : '<li class="none" role="option" aria-disabled="true">No item found</li>';
    box.hidden = false; input.setAttribute("aria-expanded", "true");
    if (at >= 0) input.setAttribute("aria-activedescendant", `site-f${at}`); else input.removeAttribute("aria-activedescendant");
  }
  input.addEventListener("input", () => { at = -1; ready.then(show); });
  input.addEventListener("focus", () => { if (input.value) ready.then(show); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return close();
    if (e.key === "Enter") { e.preventDefault(); return ready.then(() => { const x = at >= 0 ? found[at] : search(input.value)[0]; if (x) open(x); else show(); }); }
    if (box.hidden || !found.length || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    at = (at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1) + found.length) % found.length; show();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  box.addEventListener("mousedown", (e) => { const li = e.target.closest("[data-i]"); e.preventDefault(); if (li) open(found[+li.dataset.i]); });
  return { ready, name, quality, sell, link, search, esc, getPrivate };
})();
