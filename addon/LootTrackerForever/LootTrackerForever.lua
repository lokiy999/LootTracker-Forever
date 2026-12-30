-- LootTracker Forever: records kills and loot for forever.lokiy.dev. Not the V+ addon: WoW Forever has the modern API
-- and no combat log for addons. Kills come from PARTY_KILL (you and your party only), loot from the loot window.
-- Why it works this way: docs/FINDINGS.md. The save file: docs/FORMAT.md.
-- DRAFT: replayed against real LootProbe data, but this addon itself hasn't run in game yet (TODO 4.7).

local ADDON = "LootTrackerForever"
local VERSION = "0.8.0"

local issecret = issecretvalue or function() return false end

local LOOT_SLOT_MONEY = 2
local GATHER_SPELLS = { 8613, 2575, 2366, 921, 7620, 13262 } -- skinning, mining, herbs, pick pocket, fishing, disenchant
local FISHING, DISENCHANT = 7620, 13262
local KILL_XP_WINDOW = 2   -- seconds between a kill and its XP line, either way round
local LOOT_CHECK_DELAY = 1.5
local GATHER_WINDOW = 2
local START_WINDOW = 2     -- seconds between clicking a bag item and the disenchant cast starting on it
local TOUCH_WINDOW = 8     -- the same up to the cast finishing, for a cast whose start wasn't seen
local CAST_WINDOW = 10     -- a disenchant start older than this isn't the cast that just finished
local CRAFT_WINDOW = 3     -- seconds between a cast and its "You create:" line
local MAX_TAPS = 3000

local db
local me, realm, myGuid
local seen = {}          -- corpse / object GUIDs already counted this session
local taps, tapCount = {}, 0  -- mob GUID -> last state seen while it was alive
local gatherNames = {}   -- spell name -> the spell ID in GATHER_SPELLS (every rank shares the name)
local lastGather, lastXp = -100, -100
local lastGatherSkill
local touched, touchedAt = nil, -100  -- the last bag item clicked or used: what a disenchant was cast on
local castItem, castAt = nil, -100    -- that item when a disenchant cast started (nil = no fresh click)
local disenchanted                    -- that item, once a disenchant cast finished
local lastSpell, lastSpellAt = nil, -100
local lastKill, lastKillTime
-- "npc:g" of every kill and counted corpse: a corpse looted without a kill record (someone else's killing blow, or none
-- at all) still counts as a kill in the window, once (0.7.1). Dungeons not: there every kill counts, hidden.
local killKeys = {}
local window, line1, line2

-- A secret value can't be stored or tested: nil means "couldn't read it"
local function plain(v)
	if issecret(v) then return nil end
	return v
end

local function place(ev)
	ev.zone = plain(GetRealZoneText())
	ev.map = C_Map and plain(C_Map.GetBestMapForUnit("player"))
	local name, kind, _, diff, _, _, _, instId = GetInstanceInfo()
	if plain(kind) and kind ~= "none" then
		ev.inst, ev.diff, ev.instId = plain(name), plain(diff), plain(instId)
	end
end

local function add(ev)
	db.seq = db.seq + 1
	ev.id = myGuid .. ":" .. db.seq
	ev.t = GetServerTime()
	place(ev)
	db.events[#db.events + 1] = ev
	return ev
end

-- "Creature-0-7085-0-2-1501-18FB74DBB6" -> "Creature", 1501, the whole GUID, "18FB74DBB6" (unique to that mob)
local function parseGuid(guid)
	guid = plain(guid)
	if type(guid) ~= "string" then return end
	-- Players are shorter ("Player-6949-00A39D60") and only give the kind
	local id, tail = guid:match("^%a+%-%d+%-[^-]*%-[^-]*%-[^-]*%-(%d+)%-(%w+)$")
	return guid:match("^%a+"), tonumber(id), guid, tail
end

-- A mob's tag only shows while it's alive: UnitIsTapDenied = someone outside the group got it first
local function noteUnit(unit)
	unit = plain(unit)
	if type(unit) ~= "string" then return end
	if unit ~= "target" and not unit:find("^nameplate") then return end
	local guid = plain(UnitGUID(unit))
	if type(guid) ~= "string" or plain(UnitIsDead(unit)) ~= false then return end
	local denied = plain(UnitIsTapDenied(unit))
	if denied == nil then return end
	if tapCount >= MAX_TAPS then taps, tapCount = {}, 0 end
	local t = taps[guid]
	if not t then
		t = {}
		taps[guid] = t
		tapCount = tapCount + 1
	end
	t.denied, t.name = denied, plain(UnitName(unit)) or t.name
end

local function refresh()
	if not window then return end
	local s = db.stats
	line1:SetText(("Kills %d   Items %d   %s"):format(s.kills or 0, s.items, GetCoinTextureString and
		GetCoinTextureString(s.copper) or (s.copper .. "c")))
	line2:SetText(#db.events > 0 and ("%d events ready to upload"):format(#db.events) or "Nothing to upload yet")
end

-- One event per corpse / object. A window can hold several sources (area loot): each gets its own event.
local function readWindow(gathering, skill)
	local bySource, order = {}, {}
	for slot = 1, GetNumLootItems() do
		local link = plain(GetLootSlotLink(slot))
		local _, _, count, _, quality = GetLootSlotInfo(slot)
		local money = plain(GetLootSlotType(slot)) == LOOT_SLOT_MONEY
		local source = { GetLootSourceInfo(slot) }
		local itemId = type(link) == "string" and tonumber(link:match("|Hitem:(%d+)"))
		-- GetLootSourceInfo returns guid, quantity, guid, quantity, ...: each source's share of the slot.
		-- On a money slot the quantity is that source's copper, before any group split.
		for i = 1, #source, 2 do
			local kind, id, guid, tail = parseGuid(source[i])
			if guid and not seen[guid] then
				local e = bySource[guid]
				if not e then
					e = { type = "loot", items = {}, g = tail }
					-- The loot window doesn't name its source; the target or an earlier look at it usually does
					if plain(UnitGUID("target")) == guid then e.name = plain(UnitName("target")) end
					e.name = e.name or (taps[guid] and taps[guid].name)
					if kind == "Creature" or kind == "Vehicle" then e.src, e.npc = "mob", id
					elseif kind == "GameObject" then e.src, e.obj = "object", id
					else e.src = "other" end
					-- Disenchanting gives an item's loot: a corpse opened right after it is a normal corpse
					if gathering and not (skill == DISENCHANT and e.src ~= "other") then
						e.how, e.skill = "gather", skill
						if skill == DISENCHANT then e.from = disenchanted end
					end
					bySource[guid] = e
					order[#order + 1] = guid
				end
				local share = plain(source[i + 1])
				if money then
					e.copper = (e.copper or 0) + (share or 0)
				elseif itemId then
					e.items[#e.items + 1] = { id = itemId, count = share or plain(count) or 1, q = plain(quality) }
				end
			end
		end
	end
	return bySource, order
end

local function onLootReady()
	local fishing = IsFishingLoot and plain(IsFishingLoot()) == true
	local recent = GetTime() - lastGather < GATHER_WINDOW
	local gathering = recent or fishing
	local skill = fishing and FISHING or (recent and lastGatherSkill or nil)
	local bySource, order = readWindow(gathering, skill)
	for _, guid in ipairs(order) do
		local ev = bySource[guid]
		-- One disenchant is one loot window: a bag or clam opened just after it is not part of it
		if ev.skill == DISENCHANT then disenchanted, lastGather = nil, 0 end
		-- Pick pocketing leaves the mob alive, so its real corpse must still count later
		if not (ev.how and ev.src == "mob") then seen[guid] = true end
		add(ev)
		if ev.src == "mob" and not ev.how then
			db.stats.corpses = db.stats.corpses + 1
			local key = (ev.npc or "?") .. ":" .. (ev.g or "?")
			if not ev.inst and ev.g and not killKeys[key] then
				killKeys[key] = true
				db.stats.kills = (db.stats.kills or 0) + 1
			end
		end
		db.stats.items = db.stats.items + #ev.items
		db.stats.copper = db.stats.copper + (ev.copper or 0)
	end
	refresh()
end

-- PARTY_KILL fires for you and your party, never strangers. Three things decide later if an unlooted kill was empty:
-- tap (was the mob ours), xp (did it pay XP) and left (a corpse with loot nobody took says nothing about drops).
local function onPartyKill(killer, victim)
	-- In dungeons the game hides who died (and who killed it): only the count is left
	if issecret(victim) then
		local size = plain(GetNumGroupMembers())
		add({ type = "kill", hidden = 1, grp = size and size > 1 and size or nil })
		db.stats.kills = (db.stats.kills or 0) + 1
		refresh()
		return
	end
	local killerKind, _, killerGuid = parseGuid(killer)
	local kind, id, guid, tail = parseGuid(victim)
	if not guid or (kind ~= "Creature" and kind ~= "Vehicle") then return end
	local t = taps[guid]
	local ev = { type = "kill", npc = id, g = tail, name = t and t.name }
	local counted = killKeys[(id or "?") .. ":" .. (tail or "?")]
	killKeys[(id or "?") .. ":" .. (tail or "?")] = true
	ev.by = killerGuid == myGuid and "me" or (killerKind == "Player" and "party" or "pet")
	if t then ev.tap = t.denied and 0 or 1 end
	local size = plain(GetNumGroupMembers())
	if size and size > 1 then ev.grp = size end
	if GetTime() - lastXp < KILL_XP_WINDOW then ev.xp = 1 end
	add(ev)
	lastKill, lastKillTime = ev, GetTime()
	if not counted then db.stats.kills = (db.stats.kills or 0) + 1 end
	refresh()
	if C_Timer and CanLootUnit then
		C_Timer.After(LOOT_CHECK_DELAY, function()
			local ok, hasLoot = pcall(CanLootUnit, guid)
			if ok and plain(hasLoot) == true then ev.left = 1 end
		end)
	end
end

-- "You gain 40 experience." is a quest or discovery; only lines naming a mob belong to a kill
local UNNAMED_XP

local function onXp(msg)
	if issecret(msg) or (UNNAMED_XP and msg:find(UNNAMED_XP)) then return end
	lastXp = GetTime()
	if lastKill and GetTime() - lastKillTime < KILL_XP_WINDOW then lastKill.xp = 1 end
end

-- The item is the one clicked when the cast starts: a click on something else during the cast is not it (0.7.3; Linen
-- Cloth got recorded as disenchanted)
local function onSpellStart(unit, _, spellId)
	if plain(unit) ~= "player" then return end
	spellId = plain(spellId)
	if not spellId or gatherNames[C_Spell.GetSpellName(spellId) or ""] ~= DISENCHANT then return end
	castAt = GetTime()
	castItem = castAt - touchedAt < START_WINDOW and touched or nil
end

local function onSpell(unit, _, spellId)
	if plain(unit) ~= "player" then return end
	spellId = plain(spellId)
	if not spellId then return end
	lastSpell, lastSpellAt = spellId, GetTime()
	local skill = gatherNames[C_Spell.GetSpellName(spellId) or ""]
	if skill then
		lastGather, lastGatherSkill = GetTime(), skill
		if skill == DISENCHANT then
			if GetTime() - castAt < CAST_WINDOW then
				disenchanted = castItem
			else
				disenchanted = GetTime() - touchedAt < TOUCH_WINDOW and touched or nil
			end
			castItem, castAt = nil, -100
		end
	end
end

-- Disenchanting targets a bag item, and no event says which: the last bag item clicked (or used) before the cast starts
-- is it.
-- Post-hooks only (hooksecurefunc), so nothing of Blizzard's is tainted.
local function onTouch(bag, slot)
	local get = C_Container and C_Container.GetContainerItemLink or GetContainerItemLink
	local link = get and plain(get(bag, slot))
	local id = type(link) == "string" and tonumber(link:match("|Hitem:(%d+)"))
	if id then touched, touchedAt = id, GetTime() end
end

local function hookBags()
	for _, name in ipairs({ "PickupContainerItem", "UseContainerItem" }) do
		if C_Container and C_Container[name] then hooksecurefunc(C_Container, name, onTouch) end
		if _G[name] then hooksecurefunc(name, onTouch) end
	end
end

-- Global strings like "%s receives loot: %s." -> a pattern with two captures. The final full stop is optional:
-- Forever's own lines drop it ("You receive loot: [Linen Cloth]") while other players' lines keep it.
local function pattern(s)
	s = s:gsub("%%%d%$", "%%"):gsub("%.$", "")
	s = s:gsub("([%(%)%.%+%-%*%?%[%]%^%$])", "%%%1")
	s = s:gsub("%%s", "(.+)"):gsub("%%d", "(%%d+)")
	return "^" .. s .. "%.?$"
end

local SELF, OTHER, SELF_N, OTHER_N, WON, YOU_WON, MADE, MADE_N

local function setupPatterns()
	MADE = LOOT_ITEM_CREATED_SELF and pattern(LOOT_ITEM_CREATED_SELF)
	MADE_N = LOOT_ITEM_CREATED_SELF_MULTIPLE and pattern(LOOT_ITEM_CREATED_SELF_MULTIPLE)
	SELF = LOOT_ITEM_SELF and pattern(LOOT_ITEM_SELF)
	OTHER = LOOT_ITEM and pattern(LOOT_ITEM)
	SELF_N = LOOT_ITEM_SELF_MULTIPLE and pattern(LOOT_ITEM_SELF_MULTIPLE)
	OTHER_N = LOOT_ITEM_MULTIPLE and pattern(LOOT_ITEM_MULTIPLE)
	WON = LOOT_ROLL_WON and pattern(LOOT_ROLL_WON)
	YOU_WON = LOOT_ROLL_YOU_WON and pattern(LOOT_ROLL_YOU_WON)
	UNNAMED_XP = COMBATLOG_XPGAIN_FIRSTPERSON_UNNAMED and pattern(COMBATLOG_XPGAIN_FIRSTPERSON_UNNAMED)
end

local function itemOf(link)
	return tonumber(link:match("|Hitem:(%d+)"))
end

-- Forever starts roll lines with a link to its loot history: "|HlootHistory:12|h[Loot]|h: You won: [Malachite]"
local function withoutHistoryLink(msg)
	return (msg:gsub("^|HlootHistory:[^|]*|h%[[^%]]*%]|h: ", ""))
end

local function onLootChat(msg)
	if issecret(msg) then
		db.skipped = (db.skipped or 0) + 1
		return
	end
	msg = withoutHistoryLink(msg)
	local a, b, c
	-- "You create: [Linen Bandage]x2": crafting, with the recipe cast just before it
	if MADE_N then
		a, b = msg:match(MADE_N)
		if not (a and itemOf(a)) then a = nil end
	end
	if not a and MADE then
		a = msg:match(MADE)
		if a and itemOf(a) then b = 1 else a = nil end
	end
	if a then
		local spell = GetTime() - lastSpellAt < CRAFT_WINDOW and lastSpell or nil
		return add({ type = "made", item = itemOf(a), count = tonumber(b) or 1, spell = spell })
	end
	if YOU_WON then
		a = msg:match(YOU_WON)
		if a and itemOf(a) then return add({ type = "won", item = itemOf(a), who = me }) end
	end
	if WON then
		a, b = msg:match(WON)
		if b and itemOf(b) then return add({ type = "won", item = itemOf(b), who = a }) end
	end
	if SELF_N then
		a, b = msg:match(SELF_N)
		if a and itemOf(a) then return add({ type = "got", item = itemOf(a), count = tonumber(b), who = me }) end
	end
	if OTHER_N then
		a, b, c = msg:match(OTHER_N)
		if b and itemOf(b) then return add({ type = "got", item = itemOf(b), count = tonumber(c), who = a }) end
	end
	if SELF then
		a = msg:match(SELF)
		if a and itemOf(a) then return add({ type = "got", item = itemOf(a), count = 1, who = me }) end
	end
	if OTHER then
		a, b = msg:match(OTHER)
		if b and itemOf(b) then return add({ type = "got", item = itemOf(b), count = 1, who = a }) end
	end
end

local encounterStart

local function onEncounterEnd(id, name, diff, size, ok)
	id, name, diff, size, ok = plain(id), plain(name), plain(diff), plain(size), plain(ok)
	add({ type = "boss", encounter = id, name = name, size = size, ok = ok, difficulty = diff,
		secs = encounterStart and (GetServerTime() - encounterStart) or nil })
	encounterStart = nil
end

-- Collection snapshot (0.6.0): what this character has learned and wears, for forever.lokiy.dev/collection/.
-- TSM's file has no worn gear, and on Forever mounts and companions are learned for the account (the item is used up).
-- Forever's API may lack any of these calls: each is checked, run in pcall, and a part nothing can read stays unset.
local MAX_NAME = 100
local WORN_SLOTS = 19

local function results(ok, ...)
	if ok then return ... end
end

-- f(...) if f is a function and doesn't raise; nothing otherwise
local function call(f, ...)
	if type(f) == "function" then return results(pcall(f, ...)) end
end

local function text(v)
	v = plain(v)
	if type(v) ~= "string" or v == "" then return nil end
	return v:sub(1, MAX_NAME)
end

local function number(v)
	v = plain(v)
	if type(v) ~= "number" or v <= 0 then return nil end
	return v
end

local function snapshot()
	db.collection = db.collection or {}
	local c = db.collection[myGuid] or {}
	db.collection[myGuid] = c
	c.t = GetServerTime()
	return c
end

-- The old companion list (Classic): kind "MOUNT" or "CRITTER". nil = the call doesn't exist.
local function companions(kind)
	local n = number(call(GetNumCompanions, kind))
	if not n and type(GetNumCompanions) ~= "function" then return nil end
	local list = {}
	for i = 1, n or 0 do
		local npc, name, spell = call(GetCompanionInfo, kind, i)
		npc, spell = number(npc), number(spell)
		if npc or spell then list[#list + 1] = { npc = npc, spell = spell, name = text(name) } end
	end
	return list
end

local function readMounts()
	local mj = C_MountJournal
	local ids = mj and call(mj.GetMountIDs)
	if type(ids) == "table" and #ids > 0 then
		local list = {}
		for _, id in ipairs(ids) do
			local name, spell, _, _, _, _, _, _, _, _, collected = call(mj.GetMountInfoByID, id)
			id = number(id)
			if id and plain(collected) == true then list[#list + 1] = { id = id, spell = number(spell), name = text(name) } end
		end
		return list
	end
	return companions("MOUNT")
end

-- One row per kind of pet, with how many are owned. The pet journal's own filter and search decide what it lists.
local function readPets()
	local pj = C_PetJournal
	local total = pj and number(call(pj.GetNumPets))
	if total then
		local list, bySpecies = {}, {}
		for i = 1, total do
			local _, species, owned, _, _, _, _, name, _, _, npc = call(pj.GetPetInfoByIndex, i)
			species = number(species)
			if species and plain(owned) == true then
				local p = bySpecies[species]
				if p then
					p.n = p.n + 1
				else
					p = { species = species, npc = number(npc), name = text(name), n = 1 }
					bySpecies[species] = p
					list[#list + 1] = p
				end
			end
		end
		return list
	end
	return companions("CRITTER")
end

local function readWorn()
	if type(GetInventoryItemID) ~= "function" then return nil end
	local list = {}
	for slot = 1, WORN_SLOTS do
		local id = number(call(GetInventoryItemID, "player", slot))
		if id then
			local q = plain(call(GetInventoryItemQuality, "player", slot))
			list[#list + 1] = { slot = slot, id = id, q = type(q) == "number" and q or nil }
		end
	end
	return list
end

-- 0.6.1: transmog appearances collected per category (Head, Chest, One-Handed Swords...): C_TransmogCollection.
-- Categories are numbered from 1 (the game's Enum.TransmogCollectionType); one the game has no name or appearances
-- for is skipped. nil = no transmog collection in this game.
local TRANSMOG_CATEGORIES = 40

local function readTransmog()
	local tc = C_TransmogCollection
	if not (tc and type(tc.GetCategoryCollectedCount) == "function" and type(tc.GetCategoryTotal) == "function") then
		return nil
	end
	local list = {}
	for cat = 1, TRANSMOG_CATEGORIES do
		local total = plain(call(tc.GetCategoryTotal, cat))
		if type(total) == "number" and total > 0 then
			local have = plain(call(tc.GetCategoryCollectedCount, cat))
			local name = text((call(tc.GetCategoryInfo, cat)))
			list[#list + 1] = { cat = cat, name = name, have = type(have) == "number" and have or nil, total = total }
		end
	end
	return list
end

-- The profession window that is open: its name, skill, and the recipes known and not known (spell IDs).
-- unknown stays nil when the game only lists known recipes (the old trade skill window).
local function readTradeSkill()
	local ts = C_TradeSkillUI
	if ts then
		-- Another player's or a guild's recipe list isn't ours
		for _, f in ipairs({ "IsTradeSkillLinked", "IsTradeSkillGuild", "IsNPCCrafting" }) do
			if plain(call(ts[f])) == true then return end
		end
		local ids = call(ts.GetAllRecipeIDs)
		if type(ids) == "table" and #ids > 0 then
			local info = call(ts.GetBaseProfessionInfo)
			if type(info) ~= "table" or not text(info.professionName) then info = call(ts.GetChildProfessionInfo) end
			local prof, skill, max
			if type(info) == "table" then
				prof, skill, max = text(info.professionName), plain(info.skillLevel), plain(info.maxSkillLevel)
			end
			if not prof then prof, skill, max = call(ts.GetTradeSkillLine) end
			if not text(prof) then prof, skill, max = call(GetTradeSkillLine) end
			prof = text(prof)
			if not prof then return end
			local known, unknown = {}, {}
			for _, id in ipairs(ids) do
				id = number(id)
				local r = id and call(ts.GetRecipeInfo, id)
				if type(r) == "table" then
					local learned = plain(r.learned)
					if learned == true then known[#known + 1] = id
					elseif learned == false then unknown[#unknown + 1] = { id = id, name = text(r.name) } end
				end
			end
			return prof, { skill = number(skill), max = number(max), known = known, unknown = unknown }
		end
	end
	-- The old window: known recipes only, each one's spell from its link ("|Henchant:2963|h")
	local n = number(call(GetNumTradeSkills))
	local prof, skill, max = call(GetTradeSkillLine)
	prof = text(prof)
	if not (n and prof) or plain(call(IsTradeSkillLinked)) == true then return end
	local known = {}
	for i = 1, n do
		local _, kind = call(GetTradeSkillInfo, i)
		local link = plain(call(GetTradeSkillRecipeLink, i))
		local id = kind ~= "header" and type(link) == "string" and tonumber(link:match("|Henchant:(%d+)"))
		if id then known[#known + 1] = id end
	end
	return prof, { skill = number(skill), max = number(max), known = known }
end

local SNAP = {
	mounts = function() local v = readMounts(); if v then snapshot().mounts = v end end,
	pets = function() local v = readPets(); if v then snapshot().pets = v end end,
	worn = function() local v = readWorn(); if v then snapshot().worn = v end end,
	transmog = function() local v = readTransmog(); if v then snapshot().transmog = v end end,
	recipes = function()
		local prof, r = readTradeSkill()
		if not prof then return end
		local c = snapshot()
		c.recipes = c.recipes or {}
		r.t = c.t
		c.recipes[prof] = r -- other professions keep their last scan
	end,
}

local pendingSnap = {}

-- Several events in a row (equipping a set, the recipe list loading) make one read, a moment later
local function snapLater(what, delay)
	if pendingSnap[what] then return end
	pendingSnap[what] = true
	local function run()
		pendingSnap[what] = nil
		local ok, err = pcall(SNAP[what])
		if not ok then db.errors = (db.errors or 0) + 1; db.lastError = tostring(err) end
	end
	if C_Timer and C_Timer.After then C_Timer.After(delay, run) else run() end
end

-- 0.8.0: the looks (transmog appearances) the account has collected, for forever.lokiy.dev/transmog/. db.looks, once per
-- account: every character reads the same ones (checked in game 2026-12-30: 1,625 on a Priest and a Paladin). Read in
-- small steps, never in combat, and only stored when a scan is complete. How the IDs are written: docs/FORMAT.md.
local LOOK_MAX = 400000   -- look source IDs run to about 318,500 in 1.60.1
local LOOK_STEP = 4000    -- IDs asked per step
local LOOK_TICK = 0.05    -- seconds between steps
local LOOK_WAIT = 10      -- after login
local LOOK_AGAIN = 300    -- at least this long between two scans
local LOOK_CHUNK = 190    -- characters per string: the server refuses any text over 200
local DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
local looksOwned          -- source ID -> true, once a scan is complete
local looksChanged = {}   -- learned (true) or lost (false) while a scan runs, which may have passed them already
local looksBusy, looksWaiting, looksSaving, looksDone = false, false, false, -LOOK_AGAIN

local function base36(n)
	local out = ""
	repeat
		local d = n % 36
		out = DIGITS:sub(d + 1, d + 1) .. out
		n = (n - d) / 36
	until n == 0
	return out
end

-- { [id] = true } -> strings of the sorted IDs, each written as the step from the one before, in base 36; and how many
local function packIds(set)
	local ids, out, line, last = {}, {}, nil, 0
	for id in pairs(set) do ids[#ids + 1] = id end
	table.sort(ids)
	for _, id in ipairs(ids) do
		local s = base36(id - last)
		last = id
		if line and #line + 1 + #s <= LOOK_CHUNK then
			line = line .. " " .. s
		else
			out[#out + 1] = line
			line = s
		end
	end
	out[#out + 1] = line
	return out, #ids
end

local function unpackIds(lines, set)
	local id = 0
	for _, line in ipairs(lines or {}) do
		for s in line:gmatch("%w+") do
			id = id + tonumber(s, 36)
			set[id] = true
		end
	end
	return set
end

local function saveOwned()
	db.looks = db.looks or {}
	db.looks.t = GetServerTime()
	db.looks.owned, db.looks.n = packIds(looksOwned)
end

-- The game's own list of looks, collected or not. It leaves out what the character's class can't use, so the lists of
-- all characters are added up, until the game is updated.
local function saveList(lists)
	local _, build = GetBuildInfo()
	build = tostring(build)
	local old = {}
	if db.looks.build == build then
		for _, row in ipairs(db.looks.list or {}) do old[row.cat] = row.ids end
	end
	local rows = {}
	for cat = 1, TRANSMOG_CATEGORIES do
		local set = unpackIds(old[cat], lists[cat] or {})
		if next(set) then rows[#rows + 1] = { cat = cat, ids = (packIds(set)) } end
	end
	if #rows > 0 then db.looks.build, db.looks.list = build, rows end
end

local function readCategory(cat, spot)
	local set = {}
	local looks = call(C_TransmogCollection.GetCategoryAppearances, cat, spot)
	if type(looks) ~= "table" then return set end
	for _, look in ipairs(looks) do
		local id = type(look) == "table" and number(look.visualID)
		if id and plain(look.isHideVisual) ~= true then set[id] = true end
	end
	return set
end

local function canScan()
	local tc = C_TransmogCollection
	return C_Timer and C_Timer.After and tc and type(tc.PlayerHasTransmogItemModifiedAppearance) == "function"
end

local function scanLooks()
	if looksBusy then return end
	looksBusy, looksChanged = true, {}
	local has, owned, lists, nextId, cat = C_TransmogCollection.PlayerHasTransmogItemModifiedAppearance, {}, {}, 1, 1
	-- The game wants to know which slot is being dressed; the category decides what it lists
	local spot = TransmogUtil and call(TransmogUtil.GetTransmogLocation, "HEADSLOT", 0, 0)
	-- true = finished
	local function step()
		if nextId <= LOOK_MAX then
			for id = nextId, nextId + LOOK_STEP - 1 do
				if plain(has(id)) == true then owned[id] = true end
			end
			nextId = nextId + LOOK_STEP
			return false
		elseif spot and cat <= TRANSMOG_CATEGORIES then
			lists[cat] = readCategory(cat, spot)
			cat = cat + 1
			return false
		end
		-- Nothing at all: the collection wasn't loaded yet, so what was saved before stays
		if next(owned) then
			for id, have in pairs(looksChanged) do owned[id] = have or nil end
			looksOwned = owned
			saveOwned()
			saveList(lists)
		end
		return true
	end
	local function run()
		if InCombatLockdown() then return C_Timer.After(5, run) end
		local ok, done = pcall(step)
		if not ok then db.errors = (db.errors or 0) + 1; db.lastError = tostring(done) end
		if ok and not done then return C_Timer.After(LOOK_TICK, run) end
		looksBusy, looksDone = false, GetTime()
	end
	run()
end

-- Looks changed: one new scan, not sooner than LOOK_AGAIN after the last one
local function looksLater()
	if looksWaiting or not canScan() then return end
	looksWaiting = true
	C_Timer.After(math.max(LOOK_WAIT, looksDone + LOOK_AGAIN - GetTime()), function()
		looksWaiting = false
		if looksBusy then looksLater() else scanLooks() end
	end)
end

-- One look learned or lost: saved a moment later, without waiting for the next scan
local function onLook(id, have)
	id = number(id)
	if not id then return end
	looksChanged[id] = have
	if not looksOwned then return end
	looksOwned[id] = have or nil
	if looksSaving then return end
	looksSaving = true
	C_Timer.After(2, function()
		looksSaving = false
		local ok, err = pcall(saveOwned)
		if not ok then db.errors = (db.errors or 0) + 1; db.lastError = tostring(err) end
	end)
end

local function makeWindow()
	window = CreateFrame("Frame", "LootTrackerForeverWindow", UIParent, "BackdropTemplate")
	window:SetSize(250, 62)
	window:SetBackdrop({ bgFile = "Interface\\ChatFrame\\ChatFrameBackground",
		edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 12,
		insets = { left = 3, right = 3, top = 3, bottom = 3 } })
	window:SetBackdropColor(0.07, 0.06, 0.08, 0.85)
	window:SetMovable(true)
	window:EnableMouse(true)
	window:RegisterForDrag("LeftButton")
	window:SetScript("OnDragStart", window.StartMoving)
	window:SetScript("OnDragStop", function(self)
		self:StopMovingOrSizing()
		local point, _, _, x, y = self:GetPoint()
		db.settings.pos = { point, x, y }
	end)
	local pos = db.settings.pos
	window:SetPoint(pos and pos[1] or "CENTER", UIParent, pos and pos[1] or "CENTER", pos and pos[2] or 0, pos and pos[3] or 200)
	local title = window:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	title:SetPoint("TOPLEFT", 10, -8)
	title:SetText("LootTracker Forever")
	line1 = window:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	line1:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -4)
	line2 = window:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
	line2:SetPoint("TOPLEFT", line1, "BOTTOMLEFT", 0, -3)
	window:SetShown(not db.settings.hidden)
	refresh()
end

-- The save file is shared by the whole account: the window's numbers are this character's, worked out from its events
local function countStats()
	local s = { kills = 0, corpses = 0, items = 0, copper = 0 }
	local prefix = myGuid .. ":"
	killKeys = {}
	for _, ev in ipairs(db.events) do
		if ev.id and ev.id:sub(1, #prefix) == prefix then
			local key = (ev.npc or "?") .. ":" .. (ev.g or "?")
			if ev.type == "kill" then
				if not (ev.g and killKeys[key]) then s.kills = s.kills + 1 end
				if ev.g then killKeys[key] = true end
			elseif ev.type == "loot" then
				if ev.src == "mob" and not ev.how then
					s.corpses = s.corpses + 1
					-- a corpse looted with no kill record counts as a kill too (open world, once)
					if not ev.inst and ev.g and not killKeys[key] then
						killKeys[key] = true
						s.kills = s.kills + 1
					end
				end
				s.items = s.items + #(ev.items or {})
				s.copper = s.copper + (ev.copper or 0)
			end
		end
	end
	return s
end

local function start()
	LootTrackerForeverDB = LootTrackerForeverDB or {}
	db = LootTrackerForeverDB
	db.format, db.game = 1, "forever"
	db.seq, db.session = db.seq or 0, (db.session or 0) + 1
	db.events, db.settings = db.events or {}, db.settings or {}
	me, realm, myGuid = UnitName("player"), GetRealmName(), UnitGUID("player")
	db.guid = myGuid
	db.stats = countStats()
	for _, spell in ipairs(GATHER_SPELLS) do
		local name = C_Spell and C_Spell.GetSpellName(spell)
		if name then gatherNames[name] = spell end
	end
	pcall(hookBags)
	local _, class = UnitClass("player")
	local _, _, _, interface = GetBuildInfo()
	db.realm, db.player, db.faction, db.class = realm, me, UnitFactionGroup("player"), class
	db.addon, db.interface = VERSION, interface
	db.chars = db.chars or {}
	db.chars[myGuid] = { player = me, realm = realm, faction = db.faction, class = class }
	setupPatterns()
	makeWindow()
	add({ type = "login", session = db.session })
	-- Mounts, pets and gear may not be loaded at PLAYER_LOGIN yet
	for _, what in ipairs({ "mounts", "pets", "worn", "transmog" }) do snapLater(what, 5) end
	looksLater()
	-- 0.7.0 / 0.7.1 switched the combat log on; 0.7.2 never touches it (Lokiy: it broke raid logs). Their settings go.
	db.settings.log, db.settings.logHistory = nil, nil
end

local frame = CreateFrame("Frame")
local HANDLERS = {
	LOOT_READY = onLootReady,
	CHAT_MSG_LOOT = onLootChat,
	CHAT_MSG_COMBAT_XP_GAIN = onXp,
	PARTY_KILL = onPartyKill,
	UNIT_SPELLCAST_START = onSpellStart,
	UNIT_SPELLCAST_SUCCEEDED = onSpell,
	UNIT_HEALTH = noteUnit,
	NAME_PLATE_UNIT_ADDED = noteUnit,
	PLAYER_TARGET_CHANGED = function() noteUnit("target") end,
	ENCOUNTER_START = function() encounterStart = GetServerTime() end,
	ENCOUNTER_END = onEncounterEnd,
	-- the collection snapshot
	NEW_MOUNT_ADDED = function() snapLater("mounts", 1) end,
	NEW_PET_ADDED = function() snapLater("pets", 1) end,
	COMPANION_LEARNED = function() snapLater("mounts", 1); snapLater("pets", 1) end,
	PLAYER_EQUIPMENT_CHANGED = function() snapLater("worn", 1) end,
	-- fires for every appearance learned (a whole loot window at once): one read a few seconds later
	TRANSMOG_COLLECTION_UPDATED = function() snapLater("transmog", 5); looksLater() end,
	TRANSMOG_COLLECTION_SOURCE_ADDED = function(id) onLook(id, true) end,
	TRANSMOG_COLLECTION_SOURCE_REMOVED = function(id) onLook(id, false) end,
	TRADE_SKILL_SHOW = function() snapLater("recipes", 1) end,
	TRADE_SKILL_LIST_UPDATE = function() snapLater("recipes", 2) end,
}
-- Events Forever may not have: registering an unknown event raises, so these are tried one by one
local OPTIONAL = { NEW_MOUNT_ADDED = true, NEW_PET_ADDED = true, COMPANION_LEARNED = true, PLAYER_EQUIPMENT_CHANGED = true,
	TRANSMOG_COLLECTION_UPDATED = true, TRANSMOG_COLLECTION_SOURCE_ADDED = true, TRANSMOG_COLLECTION_SOURCE_REMOVED = true,
	TRADE_SKILL_SHOW = true, TRADE_SKILL_LIST_UPDATE = true }

frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_LOGIN")
frame:SetScript("OnEvent", function(_, event, ...)
	if event == "PLAYER_LOGIN" then
		start()
		for e in pairs(HANDLERS) do
			if OPTIONAL[e] then pcall(frame.RegisterEvent, frame, e) else frame:RegisterEvent(e) end
		end
	elseif HANDLERS[event] and db then
		-- A boss fight must never show an error: a failed read loses that one record
		local ok, err = pcall(HANDLERS[event], ...)
		if not ok then db.errors = (db.errors or 0) + 1; db.lastError = tostring(err) end
	end
end)

SLASH_LOOTTRACKERFOREVER1 = "/ltf"
SlashCmdList.LOOTTRACKERFOREVER = function(msg)
	msg = (msg or ""):lower()
	if msg == "reset confirm" then
		db.events, db.stats = {}, { kills = 0, corpses = 0, items = 0, copper = 0 }
		refresh()
		print("LootTracker Forever: data cleared for every character. Only do this after your upload is safe.")
	elseif msg == "reset" then
		print("LootTracker Forever: this deletes everything not uploaded yet, on every character. Type /ltf reset confirm to do it.")
	else
		db.settings.hidden = window:IsShown()
		window:SetShown(not db.settings.hidden)
	end
end
