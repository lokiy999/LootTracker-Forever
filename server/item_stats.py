"""Type, slot, level, binding, usable classes and stats of an item, read from its Wowhead Forever tooltip (wowhead_details.py),
for the filters of the item database /db/. The method and layout come from the Vanilla+ database; no data does.

    lines(html) -> tooltip lines        details(name, quality, lines) -> {type, section, lv, il, sl, b, cl, st}
"""
import html as html_lib
import re

CLASSES = ["Warrior", "Paladin", "Hunter", "Rogue", "Priest", "Shaman", "Mage", "Warlock", "Druid"]
ALL_CLASSES = (1 << len(CLASSES)) - 1
TYPES = [("weapons", "Weapons"), ("ranged", "Ranged weapons & ammo"), ("cloth", "Cloth armor"), ("leather", "Leather armor"),
         ("mail", "Mail armor"), ("plate", "Plate armor"), ("accessories", "Cloaks, jewelry & trinkets"),
         ("shields", "Shields, off-hands & relics"), ("consumables", "Consumables"), ("recipes", "Recipes"),
         ("containers", "Bags & quivers"), ("mounts", "Mounts & pets"), ("quest", "Quest items"),
         ("other", "Trade goods & other"), ("junk", "Junk"), ("unknown", "Not looked up yet")]

# ---- tooltip -> lines
SKIP = re.compile(r'<div class="[^"]*(?:whtt-maxstack|whtt-droppedby|whtt-dropchance)[^"]*">.*?</div>', re.S)
MONEY = re.compile(r'<span class="money(gold|silver|copper)">([\d,]+)</span>')


def lines(tip):
    """The tooltip's text lines, name left out. A two-column row becomes one line: "Chest, Cloth", "27 - 51 Damage, Speed 1.90"."""
    t = SKIP.sub("", tip or "")
    t = MONEY.sub(lambda m: m.group(2) + m.group(1)[0], t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"</td>\s*<th>(.*?)</th>", lambda m: (", " if re.sub(r"<[^>]+>", "", m.group(1)).strip() else "") + m.group(1) + "</td>", t)
    t = re.sub(r"<br\s*/?>|</?(?:table|tr|td|div|p|ul|li)\b[^>]*>", "\n", t)
    t = html_lib.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    out = [re.sub(r" {2,}", " ", ln).strip() for ln in t.split("\n")]
    return [ln for ln in out if ln][1:]


# ---- type
ARMOR_SLOTS = ("Head", "Shoulder", "Chest", "Wrist", "Hands", "Waist", "Legs", "Feet")
MATERIALS = {"Cloth": "cloth", "Leather": "leather", "Mail": "mail", "Plate": "plate"}
ACCESSORY = {"Back": "Cloaks", "Neck": "Necks", "Finger": "Rings", "Trinket": "Trinkets", "Shirt": "Shirts", "Tabard": "Tabards"}
MELEE = ("One-Hand", "Two-Hand", "Main Hand", "Off Hand")
RANGED = {"Bow": "Bows", "Gun": "Guns", "Crossbow": "Crossbows", "Wand": "Wands", "Thrown": "Thrown", "Arrow": "Arrows", "Bullet": "Bullets"}
RECIPES = {"Pattern:": "Patterns", "Plans:": "Plans", "Recipe:": "Recipes", "Formula:": "Formulas", "Schematic:": "Schematics", "Manual:": "Manuals"}
SLOT_RE = re.compile(r"^(Head|Neck|Shoulder|Back|Chest|Shirt|Tabard|Wrist|Hands|Waist|Legs|Feet|Finger|Trinket|Main Hand|Off Hand|"
                     r"One-Hand|Two-Hand|Held In Off-hand|Ranged|Projectile|Ammo|Thrown|Relic|Wand|Gun|Bow|Crossbow)(?:, (.+))?$")


def plural(s):
    return s if s.endswith("s") else s + ("es" if s.endswith(("x", "sh")) else "s")


def slot_of(lns):
    return next((m for m in map(SLOT_RE.match, lns[:7]) if m), None)


def classify(name, quality, lns):
    """(type key, section)"""
    text = "\n".join(lns)
    for prefix, section in RECIPES.items():
        if name.startswith(prefix):
            return "recipes", section  # before the slot: a recipe's tooltip also shows the crafted item
    if re.match(r"^(Libram|Grimoire|Tome|Codex|Book|Guide):|^Grimoire of ", name):
        return "recipes", "Class books & guides"
    m = slot_of(lns)
    if m:
        slot, sub = m.group(1), m.group(2) or ""
        if slot in ARMOR_SLOTS:
            return (MATERIALS[sub], slot) if sub in MATERIALS else ("accessories", "Other armor")
        if slot in ACCESSORY:
            return "accessories", ACCESSORY[slot]
        if slot == "Held In Off-hand":
            return "shields", "Held in off-hand"
        if slot == "Relic":
            return "shields", f"Relics: {plural(sub)}" if sub else "Relics"
        if slot == "Off Hand" and sub == "Shield":
            return "shields", "Shields"
        if slot in MELEE:
            return ("other", "Fishing poles") if sub == "Fishing Pole" else ("weapons", f"{plural(sub) if sub else 'Other'} ({slot})")
        key = sub or slot
        return "ranged", RANGED.get(key, plural(key))
    if re.search(r"^\d+ Slot .*(Bag|Quiver|Pouch)", text, re.M):
        return "containers", "Quivers & ammo pouches" if re.search(r"Quiver|Ammo Pouch", text) else "Bags"
    if "Use:" in text and re.search(r"summon and dismiss|rideable|\bmount\b", text, re.I):
        return "mounts", "Mounts" if re.search(r"rideable|\bmount\b", text, re.I) else "Pets"
    if "Quest Item" in lns or "This Item Begins a Quest" in lns:
        return "quest", "Quest items"
    if "Use:" in text:
        low = text.lower()
        for test, section in (("while eating" in low, "Food"), ("while drinking" in low, "Drinks"),
                              ("Requires First Aid" in text or "Bandage" in name, "Bandages"), (re.search(r"Potion|Draught", name), "Potions"),
                              (re.search(r"Elixir|Flask", name), "Elixirs & flasks"), ("Scroll" in name, "Scrolls"),
                              ("Classes: Rogue" in text and "Poison" in name, "Poisons"),
                              (re.search(r"Oil|Sharpening|Weightstone|Armor Kit|Scope", name), "Item enhancements"),
                              ("Requires Engineering" in text or re.search(r"Bomb|Grenade|Dynamite|Charge|Firework|Rocket", name), "Engineering & fireworks")):
            if test:
                return "consumables", section
        if "Requires Enchanting" in text or "Teaches you" in text:
            return "recipes", "Other recipes"
        return ("junk", "Junk") if quality == 0 else ("consumables", "Other usable items")
    if quality == 0:
        return "junk", "Junk"
    return "other", "Crafting reagents" if "Crafting Reagent" in lns else "Other"


# ---- who can use it: the classic armor and weapon skills
def mask(*names):
    return sum(1 << CLASSES.index(n) for n in names)


ARMOR_USERS = {"cloth": ALL_CLASSES, "leather": mask("Warrior", "Paladin", "Hunter", "Rogue", "Shaman", "Druid"),
               "mail": mask("Warrior", "Paladin", "Hunter", "Shaman"), "plate": mask("Warrior", "Paladin")}
SHOOTERS = mask("Warrior", "Hunter", "Rogue")
WEAPON_USERS = {"Daggers": mask("Warrior", "Hunter", "Rogue", "Priest", "Shaman", "Mage", "Warlock", "Druid"),
                "Fist Weapons": mask("Warrior", "Hunter", "Rogue", "Shaman", "Druid"), "Polearms": mask("Warrior", "Paladin", "Hunter"),
                "Staffs": mask("Warrior", "Hunter", "Priest", "Shaman", "Mage", "Warlock", "Druid"),
                "Axes": mask("Warrior", "Paladin", "Hunter", "Shaman"),
                "Maces": mask("Warrior", "Paladin", "Rogue", "Priest", "Shaman", "Druid"),
                "Swords": mask("Warrior", "Paladin", "Hunter", "Rogue", "Mage", "Warlock"),
                "Wands": mask("Priest", "Mage", "Warlock"), **{k: SHOOTERS for k in ("Bows", "Guns", "Crossbows", "Thrown", "Arrows", "Bullets")}}
WEAPON_USERS["Staves"] = WEAPON_USERS["Staffs"]
TWO_HAND = {"Maces": mask("Warrior", "Paladin", "Shaman", "Druid"), "Swords": mask("Warrior", "Paladin", "Hunter")}
RELICS = {"Relics: Idols": mask("Druid"), "Relics: Librams": mask("Paladin"), "Relics: Totems": mask("Shaman")}


def usable(kind, section, lns):
    for ln in lns:
        if ln.startswith("Classes: "):
            return sum(1 << CLASSES.index(c.strip()) for c in ln[9:].split(",") if c.strip() in CLASSES) or ALL_CLASSES
    if kind in ARMOR_USERS:
        return ARMOR_USERS[kind]
    if section == "Shields":
        return mask("Warrior", "Paladin", "Shaman")
    if section in RELICS:
        return RELICS[section]
    if kind not in ("weapons", "ranged"):
        return ALL_CLASSES
    what, hand = re.match(r"^(.+?)(?: \((.+)\))?$", section).groups()
    users = WEAPON_USERS.get(what, ALL_CLASSES)
    if hand == "Two-Hand":
        return TWO_HAND.get(what, users)
    return users & SHOOTERS if hand == "Off Hand" else users


# ---- stats: (key, label, pattern); values of the same key add up
N = r"([\d,.]+?)"
STATS = [
    ("str", "Strength", rf"^\+{N} Strength$"), ("agi", "Agility", rf"^\+{N} Agility$"), ("sta", "Stamina", rf"^\+{N} Stamina$"),
    ("int", "Intellect", rf"^\+{N} Intellect$"), ("spi", "Spirit", rf"^\+{N} Spirit$"), ("armor", "Armor", rf"^{N} Armor$"),
    ("block", "Block", rf"^{N} Block$"), ("ap", "Attack power", rf"^Equip: \+{N} Attack Power\.?$"),
    ("rap", "Ranged attack power", rf"^Equip: \+{N} ranged Attack Power\.?$"),
    ("feral", "Feral attack power", rf"^Equip: \+{N} Attack Power in Cat"),
    ("sp", "Spell damage & healing", rf"^Equip: Increases damage and healing done by magical spells and effects by up to {N}\.?$"),
    ("heal", "Healing", rf"^Equip: Increases healing done by spells and effects by up to {N}\.?$"),
    *[(k, f"{s} spell damage", rf"^Equip: Increases damage done by {s} spells and effects by up to {N}\.?$")
      for k, s in (("arcsp", "Arcane"), ("firsp", "Fire"), ("frosp", "Frost"), ("holsp", "Holy"), ("natsp", "Nature"), ("shasp", "Shadow"))],
    ("hit", "Hit %", rf"^Equip: Improves your chance to hit by {N}%"),
    ("crit", "Crit %", rf"^Equip: Improves your chance to get a critical strike by {N}%"),
    ("shit", "Spell hit %", rf"^Equip: Improves your chance to hit with spells by {N}%"),
    ("scrit", "Spell crit %", rf"^Equip: Improves your chance to get a critical strike with spells by {N}%"),
    ("def", "Defense", rf"^Equip: Increased Defense \+{N}\.?$"), ("dodge", "Dodge %", rf"^Equip: Increases your chance to dodge an attack by {N}%"),
    ("parry", "Parry %", rf"^Equip: Increases your chance to parry an attack by {N}%"),
    ("blockc", "Block chance %", rf"^Equip: Increases your chance to block attacks with a shield by {N}%"),
    ("bv", "Block value", rf"^Equip: Increases the block value of your shield by {N}\.?$"),
    ("mp5", "Mana per 5 sec", rf"^Equip: Restores {N} mana per 5 sec"), ("hp5", "Health per 5 sec", rf"^Equip: Restores {N} health per 5 sec"),
    ("pen", "Spell penetration", rf"^Equip: Decreases the magical resistances of your spell targets by {N}\.?$"),
    *[(k, f"{s} resistance", rf"^\+{N} {s} Resistance$")
      for k, s in (("arcres", "Arcane"), ("firres", "Fire"), ("frores", "Frost"), ("natres", "Nature"), ("shares", "Shadow"))],
    ("allres", "All resistances", rf"^(?:Equip: )?\+{N} All Resistances\.?$"), ("slots", "Bag slots", rf"^{N} Slot .*(?:Bag|Quiver|Pouch)$"),
]
STAT_RE = [(k, re.compile(rx)) for k, _, rx in STATS]
STAT_LABELS = [(k, label) for k, label, _ in STATS] + [("dps", "Damage per second"), ("speed", "Speed")]
SLOT_NAME = {k: "Ranged" for k in ("Wand", "Gun", "Bow", "Crossbow", "Thrown")}
BIND = {"Binds when picked up": "bop", "Binds when equipped": "boe", "Binds when used": "bou", "Quest Item": "quest"}


def num(s):
    v = float(s.replace(",", "").rstrip("."))
    return int(v) if v == int(v) else v


def details(name, quality, lns):
    """What the filters need of one item; only the fields it has."""
    kind, section = classify(name, quality, lns)
    out, st = {"type": kind, "section": section}, {}
    for ln in lns:
        m = re.match(r"^Item Level (\d+)$", ln)
        if m:
            out.setdefault("il", int(m.group(1)))
        m = re.match(r"^Requires Level (\d+)$", ln)
        if m:
            out.setdefault("lv", int(m.group(1)))
        if ln in BIND:
            out.setdefault("b", BIND[ln])
    if kind != "recipes":  # a recipe's tooltip shows the crafted item's slot and stats
        m = slot_of(lns)
        if m:
            out["sl"] = SLOT_NAME.get(m.group(1), m.group(1))
        for ln in lns:
            m = re.match(r"^\(([\d.]+) damage per second\)$", ln)
            if m:
                st.setdefault("dps", num(m.group(1)))
            m = re.search(r"Damage, Speed ([\d.]+)$", ln)
            if m:
                st.setdefault("speed", num(m.group(1)))
            for k, rx in STAT_RE:
                m = rx.match(ln)
                if m:
                    st[k] = round(st.get(k, 0) + num(m.group(1)), 2)
                    break
        for k in ("arcres", "firres", "frores", "natres", "shares") if "allres" in st else ():
            st[k] = st.get(k, 0) + st["allres"]
    if st:
        out["st"] = st
    users = usable(kind, section, lns)
    if users != ALL_CLASSES:
        out["cl"] = users
    return out
