// Reads a WoW Forever combat log (Logs\WoWCombatLog-*.txt) on the player's PC and keeps only the mobs that died to
// them or their group: NPC ID, name, time, where. Group members' names, damage and everything else never leave the PC.
// Used by upload/index.html in the browser and by server/test_combatlog.js in node. What it sends: docs/FORMAT.md,
// "Combat log uploads". Why: docs/TODO.md step 8 (the game hides from addons which mob died in dungeons).
(function (root) {
  "use strict";
  // "11/28/2026 22:44:26.6541  UNIT_DIED,..." (local time, no time zone)
  const LINE = /^(\d{1,2})\/(\d{1,2})\/(\d{4}) (\d{1,2}):(\d{2}):(\d{2})(?:\.\d+)?\s+([A-Z_]+),(.*)$/;
  const BATTLEGROUNDS = new Set([30, 489, 529, 2997]); // Alterac Valley, Warsong Gulch, Arathi Basin, Darkspear Islands: the site leaves them out
  const MAX_DEATHS = 100000;
  const MAX_NAME = 100;

  // Comma-separated, names in quotes (and a name may hold a comma)
  function fields(s) {
    const out = [];
    let i = 0;
    while (i < s.length) {
      if (s[i] === '"') {
        let j = s.indexOf('"', i + 1);
        if (j < 0) j = s.length;
        out.push(s.slice(i + 1, j));
        i = j + 2;
      } else {
        let j = s.indexOf(",", i);
        if (j < 0) j = s.length;
        out.push(s.slice(i, j));
        i = j + 1;
      }
    }
    return out;
  }

  function Reader() {
    this.version = null;
    this.build = null;
    this.project = null;
    this.owner = null;      // the player's own GUID: the first source flagged as "mine" and a player
    this.ownerName = null;
    this.zone = null;
    this.inst = null;
    this.instId = null;
    this.deaths = new Map(); // creature GUID -> death
    this.partyKills = new Set();
    this.lines = 0;
  }

  Reader.prototype.line = function (text) {
    const m = LINE.exec(text);
    if (!m) return;
    this.lines++;
    const ev = m[7];
    const special = ev === "UNIT_DIED" || ev === "PARTY_KILL" || ev === "ZONE_CHANGE" || ev === "COMBAT_LOG_VERSION";
    if (!special && this.owner) return;
    const f = fields(m[8]);
    if (!special) {
      // srcGUID, srcName, srcFlags: 0x400 a player, 0x1 "mine"
      const flags = parseInt(f[2], 16);
      if (f[0] && f[0].startsWith("Player-") && (flags & 0x40f) === 0x401) {
        this.owner = f[0];
        this.ownerName = String(f[1] || "").split("-")[0].slice(0, MAX_NAME);
      }
      return;
    }
    if (ev === "COMBAT_LOG_VERSION") {
      this.version = +f[0];
      const b = f.indexOf("BUILD_VERSION");
      const p = f.indexOf("PROJECT_ID");
      this.build = b >= 0 ? f[b + 1] : null;
      this.project = p >= 0 ? +f[p + 1] : null;
      return;
    }
    if (ev === "ZONE_CHANGE") {
      // ZONE_CHANGE,<instance ID>,"<name>",<difficulty>: difficulty 0 is the open world (or the loading in between)
      const id = +f[0];
      const diff = +f[2];
      this.zone = String(f[1] || "").slice(0, MAX_NAME) || null;
      this.inst = diff ? this.zone : null;
      this.instId = diff && id > 0 ? id : null;
      return;
    }
    // UNIT_DIED / PARTY_KILL: src GUID, name, flags, raid flags, then the mob: GUID, name, flags, raid flags
    const g = f[4];
    if (!g || !g.startsWith("Creature-")) return;
    if (ev === "PARTY_KILL") {
      this.partyKills.add(g);
      return;
    }
    if (this.deaths.has(g) || this.deaths.size >= MAX_DEATHS) return;
    const npc = +g.split("-")[5];
    if (!(npc > 0)) return;
    const t = Math.floor(new Date(+m[3], +m[1] - 1, +m[2], +m[4], +m[5], +m[6]).getTime() / 1000);
    this.deaths.set(g, { g, t, npc, name: String(f[5] || "").slice(0, MAX_NAME), zone: this.zone, inst: this.inst, instId: this.instId });
  };

  // Only mobs that died to the player or their group (a PARTY_KILL line), never in a battleground
  Reader.prototype.result = function () {
    const deaths = [];
    for (const d of this.deaths.values()) {
      if (this.partyKills.has(d.g) && !BATTLEGROUNDS.has(d.instId)) deaths.push(d);
    }
    deaths.sort((a, b) => a.t - b.t);
    return { version: this.version, build: this.build, project: this.project, owner: this.owner, player: this.ownerName,
             seen: this.deaths.size, deaths, lines: this.lines };
  };

  function luaString(s) {
    return '"' + String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/[\x00-\x1f]/g, " ") + '"';
  }

  // -> the text uploaded in place of the log: a LootTrackerForeverDB the server checks like any upload
  function toLua(r) {
    const out = ["LootTrackerForeverDB = {",
      `["format"] = 1, ["game"] = "forever", ["via"] = "combatlog", ["realm"] = "", ["player"] = ${luaString(r.player)},`,
      `["guid"] = ${luaString(r.owner)}, ["addon"] = ${luaString("combatlog-" + r.build)},`,
      '["events"] = {'];
    for (const d of r.deaths) {
      let row = `{ ["id"] = ${luaString("log:" + d.g)}, ["type"] = "death", ["t"] = ${d.t}, ["npc"] = ${d.npc}, ["name"] = ${luaString(d.name)}`;
      if (d.zone) row += `, ["zone"] = ${luaString(d.zone)}`;
      if (d.inst) row += `, ["inst"] = ${luaString(d.inst)}, ["instId"] = ${d.instId}`;
      out.push(row + " },");
    }
    out.push("},", "}", "");
    return out.join("\n");
  }

  // What's wrong with a read log, or null when it can be uploaded
  function problem(r) {
    if (!r.version) return "This isn't a WoW combat log (no COMBAT_LOG_VERSION line).";
    if (!/^1\.(6\d|[7-9]\d)\./.test(r.build || "")) return `This combat log isn't from WoW Forever (game version ${r.build || "unknown"}).`;
    if (!r.owner) return "Your character couldn't be found in this combat log.";
    if (!r.deaths.length) return "No mobs died to you or your group in this combat log.";
    return null;
  }

  // Browser: reads a File in pieces (logs are tens of MB), onProgress(0..1)
  async function readFile(file, onProgress) {
    const reader = new Reader();
    const decoder = new TextDecoder();
    const stream = file.stream().getReader();
    let rest = "", done = 0;
    for (;;) {
      const { value, done: end } = await stream.read();
      if (end) break;
      done += value.length;
      const lines = (rest + decoder.decode(value, { stream: true })).split("\n");
      rest = lines.pop();
      for (const l of lines) reader.line(l.endsWith("\r") ? l.slice(0, -1) : l);
      if (onProgress) onProgress(done / file.size);
    }
    if (rest) reader.line(rest);
    return reader.result();
  }

  const api = { Reader, toLua, problem, readFile, fields };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CombatLog = api;
})(typeof window !== "undefined" ? window : globalThis);
