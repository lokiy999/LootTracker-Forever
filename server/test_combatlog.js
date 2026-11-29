// Tests site/upload/combatlog.js (the upload page's combat log reader) on a made-up log.   node server/test_combatlog.js
"use strict";
const assert = require("assert");
const path = require("path");
const CL = require(path.join(__dirname, "..", "site", "upload", "combatlog.js"));

function read(lines) {
  const r = new CL.Reader();
  for (const l of lines) r.line(l);
  return r.result();
}

const ME = 'Player-6949-00A39D60,"Lokiy-Volaurin-Normal-EU",0x511,0x80000000';
const MATE = 'Player-6949-00F53B05,"Udolamin-Kael-Normal-EU",0x512,0x80000000';
const mob = (npc, g, name, inst = 2970) => `Creature-0-7083-${inst}-47697-${npc}-${g},"${name}",0xa48,0x80000000`;
const L = (time, ev, rest) => `11/28/2026 ${time}.1234  ${ev},${rest}`;
const VERSION = L("22:39:55", "COMBAT_LOG_VERSION", "22,ADVANCED_LOG_ENABLED,1,BUILD_VERSION,1.60.1,PROJECT_ID,18");
const DIED = (time, m) => L(time, "UNIT_DIED", `0000000000000000,nil,0x80000000,0x80000000,${m},0`);
const log = [
  VERSION,
  L("22:39:55", "ZONE_CHANGE", '2970,"Stranglethorn Vale",0'),
  L("22:39:55", "ZONE_CHANGE", '2970,"The Drowned City",1'),
  L("22:39:56", "SPELL_AURA_APPLIED", `${MATE},${MATE},2791,"Power Word: Fortitude",0x2,BUFF`),
  L("22:39:57", "SPELL_AURA_APPLIED", `${ME},${ME},429959,"Well-Rested",0x1,BUFF`),
  // ours: PARTY_KILL then UNIT_DIED; a group member's: UNIT_DIED first; a name with a comma
  L("22:44:26", "PARTY_KILL", `${ME},${mob(263055, "00100B4A00", "Crab")},0`),
  DIED("22:44:26", mob(263055, "00100B4A00", "Crab")),
  DIED("22:44:30", mob(268300, "00200B4A00", "Gorger, the Mindless")),
  L("22:44:30", "PARTY_KILL", `${MATE},${mob(268300, "00200B4A00", "Gorger, the Mindless")},0`),
  // died to someone else: no PARTY_KILL
  DIED("22:44:40", mob(263064, "000C8B4A00", "Snake")),
  // the same death twice, a player's death, a pet's
  DIED("22:44:41", mob(263055, "00100B4A00", "Crab")),
  DIED("22:44:42", `${MATE},0`),
  L("22:44:43", "PARTY_KILL", `${ME},Pet-0-7083-2970-47697-165189-0102B4A00,"Wolf",0x1111,0x80000000,0`),
  DIED("22:44:43", 'Pet-0-7083-2970-47697-165189-0102B4A00,"Wolf",0x1111,0x80000000'),
  // out to the open world, then a battleground
  L("23:00:00", "ZONE_CHANGE", '0,"Stranglethorn Vale",0'),
  L("23:00:05", "PARTY_KILL", `${ME},${mob(682, "00300B4A00", "Stranglethorn Tiger", 0)},0`),
  DIED("23:00:05", mob(682, "00300B4A00", "Stranglethorn Tiger", 0)),
  L("23:10:00", "ZONE_CHANGE", '489,"Warsong Gulch",0'),
  L("23:10:00", "ZONE_CHANGE", '489,"Warsong Gulch",1'),
  L("23:10:05", "PARTY_KILL", `${ME},${mob(3000, "00400B4A00", "Sentinel", 489)},0`),
  DIED("23:10:05", mob(3000, "00400B4A00", "Sentinel", 489)),
  "garbage line",
];

const r = read(log);
assert.strictEqual(r.build, "1.60.1");
assert.strictEqual(r.project, 18);
assert.strictEqual(r.owner, "Player-6949-00A39D60");
assert.strictEqual(r.player, "Lokiy");
assert.strictEqual(r.seen, 5, "creature deaths, each once");
assert.deepStrictEqual(r.deaths.map((d) => [d.npc, d.name, d.inst, d.instId, d.zone]), [
  [263055, "Crab", "The Drowned City", 2970, "The Drowned City"],
  [268300, "Gorger, the Mindless", "The Drowned City", 2970, "The Drowned City"],
  [682, "Stranglethorn Tiger", null, null, "Stranglethorn Vale"],
]);
assert.strictEqual(r.deaths[0].t, Math.floor(new Date(2026, 10, 28, 22, 44, 26).getTime() / 1000), "local time");
assert.strictEqual(CL.problem(r), null);

const lua = CL.toLua(r);
assert.ok(lua.startsWith("LootTrackerForeverDB = {"));
assert.ok(lua.includes('["via"] = "combatlog"') && lua.includes('["addon"] = "combatlog-1.60.1"'));
assert.ok(lua.includes('["id"] = "log:Creature-0-7083-2970-47697-263055-00100B4A00"'));
assert.ok(!lua.includes("Udolamin") && !lua.includes("Volaurin") && !lua.includes("Snake"), "no other names, no deaths not ours");
assert.ok(!lua.includes("Sentinel"), "no battlegrounds");

// what can't be uploaded
assert.match(CL.problem(read(["hello"])), /isn't a WoW combat log/);
assert.match(CL.problem(read([VERSION.replace("1.60.1", "1.15.7")])), /isn't from WoW Forever/);
assert.match(CL.problem(read([VERSION])), /character couldn't be found/);
assert.match(CL.problem(read(log.slice(0, 5))), /No mobs died/);
// quotes and backslashes in a name stay inside the Lua string
const odd = read([VERSION, log[4], L("22:44:26", "PARTY_KILL", `${ME},${mob(1, "0A", 'Bad\\"Name')},0`), DIED("22:44:26", mob(1, "0A", 'Bad\\"Name'))]);
assert.ok(CL.toLua(odd).includes('"Bad\\\\'), CL.toLua(odd));
console.log("ok: combat log reader (owner, deaths ours only, once, zones, battlegrounds, names, refusals)");
