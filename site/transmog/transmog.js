// The transmog page: every look, filtered in the browser. The filters live in the address, so a view can be linked.
// Data: /transmog/data.json (server/build_transmog.py): looks = [look ID, category, collected, [items], side, classes], an item =
// [ID, name, quality, required level, icon, armour type, source, collected, [mob, chance] or 0, [[vendor, zone], ...], side, classes].
// Side: 1 Alliance, 2 Horde, 3 both; an item's is 0 when no source is known.
// Classes: the bits of CLASSES that can get it, 0 = every class.
"use strict";
(() => {
  const FROM = { drop: "Drop", quest: "Quest", vendor: "Vendor", crafted: "Crafted", achievement: "Achievement" };
  const ARMOR = { cloth: "Cloth", leather: "Leather", mail: "Mail", plate: "Plate" };
  const SHOWS = { all: "All", have: "Have", missing: "Missing", unknown: "Missing, no known source" };
  const SIDES = { horde: ["Horde", 2], alliance: ["Alliance", 1], both: ["Both", 3] };  // Lokiy's characters are Horde
  const ONLY = { horde: ["Horde only", 2], alliance: ["Alliance only", 1], both: ["Both sides", 3] };
  const CLASSES = [["Druid", 1024, "#ff7c0a"], ["Hunter", 4, "#aad372"], ["Mage", 128, "#3fc7eb"], ["Paladin", 2, "#f48cba"], ["Priest", 16, "#ffffff"],
    ["Rogue", 8, "#fff468"], ["Shaman", 64, "#4da3ff"], ["Warlock", 256, "#a3a4f5"], ["Warrior", 1, "#c69b6d"]];
  const FIELDS = ["cat", "armor", "from", "only", "cls", "lmax"], PER_PAGE = 60;
  const $ = (id) => document.getElementById(id), esc = Site.esc, form = $("filters"), num = (n) => n.toLocaleString("en");
  let D = null, looks = [], rows = [], pageNo = 0, timer = 0;

  const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
  const icon = (n) => `https://wow.zamimg.com/images/wow/icons/medium/${encodeURIComponent(n || "inv_misc_questionmark")}.jpg`;
  const plain = (s) => String(s ?? "").toLowerCase().replace(/['’`]/g, "");
  const show = () => form.querySelector("[name=show]:checked")?.value || "all";
  // Limited to some classes: the few that can, or the few that can't
  const names = (bits) => CLASSES.filter(([, bit]) => bits & bit).map(([n]) => n);
  function forClass(bits) {
    if (!bits) return "";
    const can = names(bits), not = names(~bits);
    return `<span class="only"${can.length === 1 ? ` style="color:${CLASSES.find(([n]) => n === can[0])[2]}"` : ""}>${can.length <= 4 ? `${can.join(", ")} only` : `Not ${not.join(", ")}`}</span>`;
  }
  const side = () => document.querySelector("[name=side]:checked")?.value || "horde";
  const only = (s) => s === 1 || s === 2 ? `<span class="only side-${s === 1 ? "a" : "h"}">${s === 1 ? "Alliance" : "Horde"} only</span>` : "";

  // Items seen in the uploads have a page here; the rest are at Wowhead
  const link = (i) => `<a class="q${i.q}" href="${Site.name(i.id) != null ? `/item/#${i.id}` : `https://www.wowhead.com/forever/item=${i.id}`}" data-wowhead="item=${i.id}&amp;domain=forever">${esc(i.name)}</a>`;
  function where(i) {
    const out = [];
    if (i.drop) out.push(`Drops from ${esc(i.drop[0])}${i.drop[1] ? ` (${i.drop[1]}%)` : ""}`);
    if (i.vendors.length) out.push(`Sold by ${i.vendors.map(([n, z]) => esc(z ? `${n} in ${z}` : n)).join(", ")}`);
    if (!out.length) out.push(i.from ? { drop: "Drop", quest: "Quest reward", vendor: "Vendor", crafted: "Crafted", achievement: "Achievement" }[i.from] : "No known source");
    if (i.level) out.push(`level ${i.level}`);
    return out.join(" · ");
  }

  const marks = (i) => only(i.side) + forClass(i.cls);  // each item its own: another item of the look can be open to more

  function readState() {
    const p = new URLSearchParams(location.search), s = SHOWS[p.get("show")] ? p.get("show") : "all";
    form.q.value = p.get("q") || "";
    for (const r of form.querySelectorAll("[name=show]")) r.checked = r.value === s;
    const who = SIDES[p.get("side")] ? p.get("side") : "horde";
    for (const r of document.querySelectorAll("[name=side]")) r.checked = r.value === who;
    for (const n of FIELDS) { form[n].value = p.get(n) || ""; if (form[n].selectedIndex < 0) form[n].value = ""; }
    pageNo = Math.max(0, (parseInt(p.get("p"), 10) || 1) - 1);
  }
  function writeState() {
    const p = new URLSearchParams();
    if (form.q.value.trim()) p.set("q", form.q.value.trim());
    if (side() !== "horde") p.set("side", side());
    if (show() !== "all") p.set("show", show());
    for (const n of FIELDS) if (form[n].value) p.set(n, form[n].value);
    if (pageNo) p.set("p", pageNo + 1);
    const qs = p.toString();
    history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
  }

  // The side the list is about: the filter's, else the one chosen at the top
  const listSide = () => ONLY[form.only.value]?.[1] || SIDES[side()][1];

  // The class filter: "priest" = what a Priest can get, "priest-only" = what is marked for Priests (some marks name more classes)
  function classFits() {
    const [name, marked] = form.cls.value.split("-"), bit = (CLASSES.find(([n]) => n.toLowerCase() === name) || [])[1];
    if (!bit) return () => true;
    return (x) => x.cls ? !!(x.cls & bit) : !marked;
  }

  // Looks for the chosen side; what is collected always counts
  const inSide = () => { const s = SIDES[side()][1]; return looks.filter((l) => l.have || l.side & s); };

  // Armour type, source and level must fit one and the same item of the look
  function matches() {
    const s = listSide(), fits = classFits(), q = plain(form.q.value).split(/\s+/).filter(Boolean), id = form.q.value.trim(), f = Object.fromEntries(FIELDS.map((n) => [n, form[n].value]));
    const any = f.cls || f.armor || f.from || f.lmax !== "";
    return (f.only ? looks.filter((l) => l.side === s) : inSide()).filter((l) => (!f.cat || l.cat === +f.cat)
      && (!q.length || q.every((w) => l.find.includes(w)) || l.items.some((i) => String(i.id) === id))
      && (!l.cls || fits(l) || f.cls.endsWith("-only"))
      && (!any || l.items.some((i) => fits(i) && (l.have || !i.side || i.side & s) && (!f.armor || i.armor === f.armor) && (!f.from || i.from === f.from) && (f.lmax === "" || i.level <= +f.lmax))));
  }

  function render() {
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    pageNo = Math.min(pageNo, pages - 1);
    $("count").textContent = `${num(rows.length)} look${rows.length === 1 ? "" : "s"}`;
    const s = listSide(), fits = classFits();
    $("looks").innerHTML = rows.slice(pageNo * PER_PAGE, (pageNo + 1) * PER_PAGE).map((l) => {
      // An item the chosen side and class can get goes first
      const bad = (i) => !(i.side & s) + 2 * !fits(i), [first, ...rest] = [...l.items].sort((a, b) => bad(a) - bad(b));
      return `<li class="look${l.have ? " have" : ""}"><img src="${icon(first?.icon)}" alt="" loading="lazy" width="36" height="36"><div>
        <div class="top"><span>${first ? link(first) : `<span class="muted">Look ${l.id}, no item known</span>`}</span><span class="badge">${l.have ? "✓ Have" : "Missing"}</span></div>
        <div class="where">${first ? marks(first) : ""}${esc(D.cats[l.cat - 1])}${first?.armor ? `, ${first.armor}` : ""} · ${first ? where(first) : "No known source"}</div>
        ${rest.length ? `<details><summary>${rest.length} more item${rest.length === 1 ? "" : "s"} with this look</summary><ul>${rest.map((i) =>
          `<li>${link(i)}${i.have ? ' <span class="tick">✓</span>' : ""}<div class="where">${marks(i)}${where(i)}</div></li>`).join("")}</ul></details>` : ""}</div></li>`;
    }).join("") || '<li class="muted">No looks match these filters.</li>';
    for (const el of document.querySelectorAll(".pager")) el.innerHTML = pages < 2 ? "" : `<button type="button" data-page="${pageNo - 1}"${pageNo ? "" : " disabled"}>&larr; Prev</button>
      <span class="muted">Page ${pageNo + 1} of ${pages}</span><button type="button" data-page="${pageNo + 1}"${pageNo < pages - 1 ? "" : " disabled"}>Next &rarr;</button>`;
    for (const b of $("slots").children) b.setAttribute("aria-pressed", String(b.dataset.cat === form.cat.value));
  }
  function update(keepPage) {
    if (keepPage !== true) pageNo = 0;
    const found = matches();
    for (const s of Object.keys(SHOWS)) $(`n-${s}`).textContent = num(s === "all" ? found.length : found.filter((l) => l.state === s).length);
    rows = show() === "all" ? found : found.filter((l) => l.state === show());
    render(); writeState();
  }

  const bar = (have, total) => `<div class="bar"><i style="width:${total ? (100 * have / total).toFixed(1) : 0}%"></i></div>`;
  function overview() {
    const n = { have: 0, missing: 0, unknown: 0 }, per = new Map(), mine = inSide(), cat = form.cat.value;
    for (const l of mine) {
      n[l.state] += 1;
      const c = per.get(l.cat) || [0, 0]; c[0] += l.have; c[1] += 1; per.set(l.cat, c);
    }
    $("total").innerHTML = D.read ? `<strong>${num(n.have)} of ${num(mine.length)} looks (${Math.floor(100 * n.have / mine.length)}%)</strong>${bar(n.have, mine.length)}
      <p class="muted">${num(n.missing)} missing with a known source, ${num(n.unknown)} missing without one.${mine.length < looks.length ? ` ${num(looks.length - mine.length)} looks only the ${side() === "horde" ? "Alliance" : "Horde"} can get are left out.` : ""}</p>` :
      `<strong>${num(mine.length)} looks in the game</strong><p class="muted">Which ones Lokiy has shows after the first upload with LootTracker Forever 0.8.0.</p>`;
    $("read").textContent = D.read ? `Read in game on ${new Date(D.read * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.` : "";
    $("slots").innerHTML = [...per].sort((a, b) => a[0] - b[0]).map(([cat, [have, total]]) =>
      `<button type="button" data-cat="${cat}" aria-pressed="false"><span>${esc(D.cats[cat - 1])} <small>${num(have)} / ${num(total)}</small></span>${bar(have, total)}</button>`).join("");
    form.cat.innerHTML = opt("", "All") + [...per.keys()].sort((a, b) => a - b).map((c) => opt(c, D.cats[c - 1])).join("");
    form.cat.value = cat;
  }

  document.addEventListener("click", (e) => {
    const c = e.target.closest("[data-cat]"), p = e.target.closest("[data-page]");
    if (c) { form.cat.value = form.cat.value === c.dataset.cat ? "" : c.dataset.cat; update(); }
    else if (p) { pageNo = +p.dataset.page; render(); writeState(); $("results-top").scrollIntoView({ block: "start" }); }
  });

  fetch("/transmog/data.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => Site.ready.then(() => d)).then((d) => {
    D = d;
    looks = d.looks.map(([id, cat, have, items, who, cls]) => {
      items = items.map(([iid, name, q, level, ic, armor, from, got, drop, vendors, s, c]) => ({ id: iid, name, q, level, icon: ic, armor, from, have: got, drop, vendors, side: s, cls: c }));
      return { id, cat, have: !!have, items, side: who, cls, state: have ? "have" : items.some((i) => i.from) ? "missing" : "unknown",
        find: plain(items.map((i) => [i.name, i.drop ? i.drop[0] : "", ...i.vendors.flat()].join(" ")).join(" | ")) };
    });
    // Looks with an item first, by the level it needs
    looks.sort((a, b) => a.cat - b.cat || !a.items.length - !b.items.length || (a.items[0]?.level ?? 0) - (b.items[0]?.level ?? 0) || (a.items[0]?.name || "").localeCompare(b.items[0]?.name || ""));
    form.armor.innerHTML = opt("", "Any") + Object.entries(ARMOR).map(([k, v]) => opt(k, v)).join("");
    form.from.innerHTML = opt("", "Anywhere") + Object.entries(FROM).map(([k, v]) => opt(k, v)).join("");
    const group = (label, end, text) => `<optgroup label="${label}">${CLASSES.map(([n]) => opt(n.toLowerCase() + end, text(n))).join("")}</optgroup>`;
    form.cls.innerHTML = opt("", "Any") + group("Everything a class can get", "", (n) => n) + group("Only class items", "-only", (n) => `${n} items`);
    form.only.innerHTML = opt("", "Anyone") + Object.entries(ONLY).map(([k, [v]]) => opt(k, v)).join("");
    $("shows").innerHTML = Object.entries(SHOWS).map(([k, v]) => `<label class="chip"><input type="radio" name="show" value="${k}"><span>${v} <small id="n-${k}"></small></span></label>`).join("");
    $("sides").innerHTML = Object.entries(SIDES).map(([k, [v]]) => `<label class="chip"><input type="radio" name="side" value="${k}"><span>${v}</span></label>`).join("");
    $("sides").addEventListener("change", () => {
      if (side() !== "both" && form.only.value !== "both" && form.only.value !== side()) form.only.value = "";  // or the list shows the other side
      overview(); update(); });
    const start = (keepPage) => { readState(); overview(); readState(); update(keepPage); };  // the slot list depends on the side, the slot on the list
    start(true);
    form.addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(update, ["search", "number"].includes(e.target.type) ? 150 : 0); });
    form.addEventListener("submit", (e) => e.preventDefault());
    $("reset").addEventListener("click", () => { history.replaceState(null, "", location.pathname); start(); });
    window.addEventListener("popstate", () => start(true));
    form.classList.remove("loading");
  }).catch(() => { $("total").innerHTML = "<strong>Couldn't load the looks. Reload the page to try again.</strong>"; });
})();
