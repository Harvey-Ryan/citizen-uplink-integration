"""Record reads for Toad Uplink's extra game text (chunk 10), ported from
Toad Uplink's ``textbuilder/uplink_tags.py``.

Run once per generation (``text_extras.build_data``). Each function returns
the lines a part adds, worked out from the DataForge records, the game's own
text (base.ini) and the two tables :mod:`src.uplink.dcb_reader` reads out of
Game2.dcb, so Apply only joins text. The rules are Toad's, unchanged; how the
data works is in Toad's research-data-20261208.md.
"""

from __future__ import annotations

import collections
import os
import re
import xml.etree.ElementTree as ET


def xml_files(folder):
    for dp, _dn, fns in os.walk(folder):
        for fn in sorted(fns):
            if fn.lower().endswith(".xml"):
                yield os.path.join(dp, fn)


def to_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def loc_key(v):
    v = (v or "").strip()
    v = v[1:] if v.startswith("@") else v
    return "" if (not v or v.upper().startswith("LOC_")) else v


class TagTree:
    def __init__(self, table):
        self.t = table  # guid -> [name, parent guid]
        self._path, self._anc = {}, {}

    def path(self, g):
        if g not in self._path:
            parts, cur, n = [], g, 0
            while cur and n < 40:
                x = self.t.get(cur)
                if not x:
                    parts.insert(0, "?")
                    break
                parts.insert(0, x[0])
                cur, n = x[1], n + 1
            self._path[g] = "/".join(parts)
        return self._path[g]

    def ancestors(self, g):
        if g not in self._anc:
            out, cur, n = set(), g, 0
            while cur and n < 40:
                out.add(cur)
                cur, n = (self.t.get(cur) or [None, None])[1], n + 1
            self._anc[g] = out
        return self._anc[g]


# ------------------------------------------------------------------ ships

# Tag families that choose WHICH ship spawns; the rest of a spawn's tags label the
# spawned crew or ship.
SELECTOR_PREFIXES = (
    "AI/Faction/",
    "AI/Ship/CombatClass/",
    "AI/Ship/CombatRaiting/",
    "AI/ShipClass/",
    "AI/Ship/Unmanned",
    "AI/Ship/AlienShip",
    "AI/Ship/Job/",
    "AI/Spawning/GameMode/",
    "AI/Spawning/Exclusion/",
    "Ship/",
    "Missions/VehicleType/",
    "Missions/MissionType/Salvage/",
)


class Ships:
    def __init__(self, records, tree, loc):
        self.tree = tree
        self.ships = []
        low = {k.lower(): v for k, v in loc.items()}
        for p in xml_files(os.path.join(records, "entities", "spaceships")):
            root = ET.parse(p).getroot()
            name = root.tag.split(".", 1)[-1]
            tg = [r.get("value") for r in root.findall("./tags/Reference")]
            vcp = root.find(".//VehicleComponentParams")
            vkey = loc_key(vcp.get("vehicleName", "") if vcp is not None else "")
            closure = set()
            for g in tg:
                closure |= tree.ancestors(g)
            paths = {tree.path(g) for g in closure}
            if (
                "AI/Spawning/GameMode/AC" in paths and "AI/Spawning/GameMode/PU" not in paths
            ) or re.search(r"(^|_)(EA|AC)(_|$)", name):
                continue  # Arena Commander / Electronic Access copies
            full = low.get(vkey.lower(), "") if vkey else ""
            short = (low.get(vkey.lower() + "_short", "") if vkey else "") or full
            if not short:
                continue
            series = sorted(
                p_[len("Ship/Series/") :].split("/")[0]
                for p_ in paths
                if p_.startswith("Ship/Series/")
            )
            self.ships.append(
                {
                    "closure": closure,
                    "short": short.strip(),
                    "series": series[0] if series else "",
                    "excl": {
                        g for g in closure if tree.path(g).startswith("AI/Spawning/Exclusion/")
                    },
                }
            )

    def match(self, pos, neg):
        sel = [g for g in pos if self.tree.path(g).startswith(SELECTOR_PREFIXES)]
        pos_set = set(pos)
        out = []
        for s in self.ships:
            if s["excl"] and not (s["excl"] & pos_set):
                continue
            if all(g in s["closure"] for g in sel) and not any(g in s["closure"] for g in neg):
                out.append((s["short"], s["series"]))
        return out


# Smart Citizen's ship-group keywords, in its order (scripts/generate_enhancements_ini.py
# _SPAWN_KEYWORD_TABLE), ship rows only: the first word found in the group's name decides
# ("EscortShip" = friendly, but "EscortReinforcementsWave02" = hostile, because
# "reinforcement" comes before the plain "escort" row).
_KEYWORDS = (
    ("shiptodefend", "friendly"),
    ("ship to defend", "friendly"),
    ("escortship", "friendly"),
    ("escort ship", "friendly"),
    ("salvageable", "friendly"),
    ("recipientship", "friendly"),
    ("recipient", "friendly"),
    ("friendlyship", "friendly"),
    ("interdiction", "hostile"),
    ("acepilotship", "hostile"),
    ("acepilot", "hostile"),
    ("ace pilot", "hostile"),
    ("heist", "hostile"),
    ("security ships", "hostile"),
    ("security_ships", "hostile"),
    ("initialenemies", "hostile"),
    ("pirate", "hostile"),
    ("bandit", "hostile"),
    ("xeno", "hostile"),
    ("vulture", "hostile"),
    ("ninetails", "hostile"),
    ("nine tails", "hostile"),
    ("nine_tails", "hostile"),
    ("mauler", "hostile"),
    ("polaris", "hostile"),
    ("prospector", "hostile"),
    ("kopion", "hostile"),
    ("civilian", "friendly"),
    ("civillian", "friendly"),
    ("probe ", "objective"),
    ("probe1", "objective"),
    ("probe2", "objective"),
    ("probe3", "objective"),
    ("allies", "hostile"),
    ("ally", "hostile"),
    ("juggernaut", "hostile"),
    ("target", "hostile"),
    ("reinforcement", "hostile"),
    ("reinforcments", "hostile"),
    ("enemy", "hostile"),
    ("enemies", "hostile"),
    ("hostile", "hostile"),
    ("defender", "hostile"),
    ("wave", "hostile"),
    ("escort", "friendly"),
    ("friendly", "friendly"),
    ("protect", "friendly"),
)
_WRAPPER_HOSTILE = ("hostileshipspawn", "hostilespawn", "targetspawn", "eliminate", "boss")


def wave_kind(group, prop):
    n = (group or "").lower()
    for word, kind in _KEYWORDS:
        if word in n:
            return kind
    w = (prop or "").lower()
    return "hostile" if any(x in w for x in _WRAPPER_HOSTILE) else "unknown"


def pretty_label(name):
    n = (name or "").strip()
    if not n:
        return "Wave"
    m = re.match(r"(?i)^wave\s*0*(\d+)\b", n)
    if m:
        return "Wave " + m.group(1)
    m = re.search(r"(?i)reinforcements?\s*wave\s*0*(\d+)", n)
    if m:
        return "Reinforcements " + m.group(1)
    m = re.match(r"(?i)^drop-?off\s*0*(\d+)", n)
    if m:
        return "Drop-off " + m.group(1)
    table = {
        "initialenemies": "First wave",
        "defendlocationwrapperenemyships": "Attackers",
        "targets": "Target",
        "target": "Target",
        "enemy ships": "Enemies",
        "enemies": "Enemies",
        "starter wave": "Wave 1",
        "first wave": "Wave 1",
        "second wave": "Wave 2",
        "third wave": "Wave 3",
        "reinforcements": "Reinforcements",
        "acepilotship": "Ace pilot",
        "allies": "Enemy backup",
        "ally": "Enemy backup",
        "hostileallies": "Enemy backup",
    }
    if n.lower() in table:
        return table[n.lower()]
    n = (
        re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", n).replace("_", " ").strip()
    )  # "HostileWave2" -> "Hostile Wave 2"
    n = re.sub(r"\s+", " ", n)
    return n[:28]


def read_waves(prop, ships):
    pname = prop.get("missionVariableName", "")
    out = []
    for sg in prop.iter("SpawnDescription_ShipGroup"):
        gname = sg.get("Name") or ""
        lo = hi = 0
        found = set()
        for slot in sg.iter("SpawnDescription_ShipOptions"):
            amounts = []
            for sd in slot.iter("SpawnDescription_Ship"):
                amt = to_int(sd.get("concurrentAmount"))
                amounts.append(amt)
                if amt <= 0:
                    continue
                pos = [r.get("value") for r in sd.findall("./tags/tags/Reference")]
                neg = [r.get("value") for r in sd.findall("./negativeTags/tags/Reference")]
                found.update(ships.match(pos, neg))
            if amounts:
                lo += min(amounts)
                hi += max(amounts)
        if hi <= 0 or "turret" in gname.lower():
            continue
        if pname.startswith(("AcePilot", "AllEncounters_AcePilot")) and "Chance" not in pname:
            kind = "ace"
        else:
            kind = wave_kind(gname, pname)
        out.append({"kind": kind, "label": pretty_label(gname), "lo": lo, "hi": hi, "ships": found})
    return out


def float_options(prop):
    vals = []
    for o in prop.iter("MissionPropertyValueOption_Float"):
        try:
            vals.append(float(o.get("value")))
        except (TypeError, ValueError):
            pass
    return vals


# ------------------------------------------------------------------ cooldowns

AVAIL = (
    ("hasPersonalCooldown", "HasPersonalCooldown"),
    ("personalCooldownTime", "PersonalCooldownTime"),
    ("personalCooldownTimeVariation", "PersonalCooldownTimeVariation"),
    ("canReacceptAfterAbandoning", "CanReacceptAfterAbandoning"),
    ("abandonedCooldownTime", "AbandonedCooldownTime"),
    ("abandonedCooldownTimeVariation", "AbandonedCooldownTimeVariation"),
    ("canReacceptAfterFailing", "CanReacceptAfterFailing"),
    ("onceOnly", "OnceOnly"),
)
PARAM_TO_ATTR = {p: a for a, p in AVAIL}


def param_overrides(elem):
    out = {}
    if elem is None:
        return out
    for tag in ("intParamOverrides/ContractIntParam", "boolParamOverrides/ContractBoolParam"):
        for p in elem.findall(tag):
            a = PARAM_TO_ATTR.get(p.get("param"))
            if a:
                out[a] = p.get("value")
    return out


def cooldown_of(av):
    """(once only, minutes after finishing or None, minutes after abandoning or 'no',
    can retake after failing).
    A time with its switch off is ignored (76 contracts set one; the switch is what the game reads).
    """

    def yes(k):
        return str(av.get(k)) == "1"

    fin = to_int(av.get("personalCooldownTime")) if yes("hasPersonalCooldown") else None
    ab = to_int(av.get("abandonedCooldownTime")) if yes("canReacceptAfterAbandoning") else "no"
    return (yes("onceOnly"), fin, ab, yes("canReacceptAfterFailing"))


def fmt_min(m):
    if m >= 1440 and m % 1440 == 0:
        d = m // 1440
        return "{} day{}".format(d, "" if d == 1 else "s")
    if m >= 60 and m % 60 == 0:
        return "~{} h".format(m // 60)
    return "~{} min".format(m)


def fmt_wait(vals):
    """'right away', 'in ~15 min', 'in ~15-45 min', 'right away to ~1 h'."""
    vals = sorted(set(0 if v is None else v for v in vals))
    if vals[-1] <= 0:
        return "right away"
    if len(vals) == 1:
        return "in " + fmt_min(vals[0])
    hi = fmt_min(vals[-1])
    if vals[0] <= 0:
        return "right away to " + hi
    lo = fmt_min(vals[0])
    unit = hi.split(" ", 1)[1]
    if lo.endswith(" " + unit):
        return "in {}-{} {}".format(lo.rsplit(" ", 1)[0], hi.lstrip("~").rsplit(" ", 1)[0], unit)
    return "in {} to {}".format(lo, hi.lstrip("~"))


def cooldown_line(cds):
    """One line for every contract that shares a description: when the same player may
    take it again."""
    once = {c[0] for c in cds}
    abs_ = [c[2] for c in cds]
    fails = {c[3] for c in cds}
    if once == {True}:
        parts = ["after finishing: never (once only)"]
    else:
        parts = ["after finishing: " + fmt_wait([c[1] for c in cds if not c[0]])]
    nums = [a for a in abs_ if a != "no"]
    if not nums:
        parts.append("after abandoning: no")
    elif len(nums) < len(abs_):
        parts.append("after abandoning: varies")
    else:
        parts.append("after abandoning: " + fmt_wait(nums))
    parts.append(
        "after failing: " + ("yes" if fails == {True} else "no" if fails == {False} else "varies")
    )
    return "<EM4>Take again:</EM4> " + " | ".join(parts)


# ------------------------------------------------------------------ contracts

CONTRACT_TAGS = {"CareerContract", "Contract"}


def load_templates(records):
    out = {}
    for p in xml_files(os.path.join(records, "contracts", "contracttemplates")):
        root = ET.parse(p).getroot()
        title = desc = ""
        for lid in root.iter("LocID"):
            k = loc_key(lid.get("value", ""))
            if not k:
                continue
            if "_title" in k.lower() and not title:
                title = k
            elif "_desc" in k.lower() and not desc:
                desc = k
        props = {}
        cp = root.find("./contractProperties")
        if cp is not None:
            for mp in cp.findall("MissionProperty"):
                props[prop_key(mp)] = mp
        out[root.get("__ref")] = {"title": title, "desc": desc, "props": props}
    return out


def prop_key(mp):
    """A property overrides the template's one of the same name; ~3,300 have no name and
    each stands alone."""
    return mp.get("missionVariableName") or ("#", id(mp))


def direct_props(elem):
    out = {}
    po = elem.find("./propertyOverrides") if elem is not None else None
    if po is not None:
        for mp in po.findall("MissionProperty"):
            out[prop_key(mp)] = mp
    return out


def contract_info(props, ships):
    waves, ace = [], 0.0
    for k, mp in props.items():
        if mp.find("./value/MissionPropertyValue_ShipSpawnDescriptions") is not None:
            waves += read_waves(mp, ships)
        if k in ("AcePilotChance_BP", "AllEncounters_AcePilotChance_BP"):
            vals = float_options(mp)
            ace = max(vals) if vals else 0.0
    return waves, ace


def scan_contracts(records, ships):
    """Every released contract: its description key, cooldown, waves, ace chance."""
    templates = load_templates(records)
    out = []
    for p in xml_files(os.path.join(records, "contracts", "contractgenerator")):
        root = ET.parse(p).getroot()
        par = {c: pa for pa in root.iter() for c in pa}
        gens = root.find("./generators")
        if gens is None:
            continue
        for h in list(gens):
            if h.get("notForRelease") == "1":
                continue
            da = h.find("./defaultAvailability")
            h_av = dict(da.attrib) if da is not None else {}
            cparams = h.find("./contractParams")
            h_ov = param_overrides(cparams)
            h_props = direct_props(cparams)
            for c in h.iter():
                if c.tag not in CONTRACT_TAGS or c.get("notForRelease") == "1":
                    continue
                up, nested = par.get(c), False
                while up is not None and up is not h:
                    if up.tag in CONTRACT_TAGS:
                        nested = True
                        break
                    up = par.get(up)
                if nested:
                    continue
                po = c.find("./paramOverrides")
                av = dict(h_av)
                av.update(h_ov)
                av.update(param_overrides(po))
                tmpl = templates.get(c.get("template", "")) or {}
                tp = c.find(".//ContractStringParam[@param='Title']")
                dp = c.find(".//ContractStringParam[@param='Description']")
                title = loc_key(tp.get("value", "")) if tp is not None else ""
                desc = loc_key(dp.get("value", "")) if dp is not None else ""
                title = title or tmpl.get("title", "")
                desc = desc or tmpl.get("desc", "")
                props = dict(tmpl.get("props", {}))
                props.update(h_props)
                props.update(direct_props(po))
                waves, ace = contract_info(props, ships)
                out.append(
                    {
                        "title": title,
                        "desc": desc,
                        "cd": cooldown_of(av),
                        "waves": waves,
                        "ace": ace,
                    }
                )
    return out


def scan_legacy(records, ships):
    out = []
    for p in xml_files(os.path.join(records, "missionbroker")):
        root = ET.parse(p).getroot()
        if root.get("__type") != "MissionBrokerEntry" or root.get("notForRelease") == "1":
            continue
        av = {a: root.get(a) for a, _ in AVAIL if root.get(a) is not None}
        waves = []
        for mp in root.iter("MissionProperty"):
            if mp.find("./value/MissionPropertyValue_ShipSpawnDescriptions") is not None:
                waves += read_waves(mp, ships)
        out.append(
            {
                "title": loc_key(root.get("title")),
                "desc": loc_key(root.get("description")),
                "cd": cooldown_of(av) if av else None,
                "waves": waves,
                "ace": 0.0,
            }
        )
    return out


def series_label(series, names):
    names = sorted(names)
    if len(names) == 1:
        return names[0]
    words = [n.split() for n in names]
    common = []
    for parts in zip(*words):
        if len(set(parts)) != 1:
            break
        common.append(parts[0])
    if common:
        return " ".join(common)
    s = series.replace("_Series", " series").replace("_", " ").strip()
    return s or names[0]


def ship_text(found, max_names=6, max_groups=7, any_ship=80):
    """Ship names, or for a big pool the ship families with a count."""
    names = sorted({n for n, _s in found}, key=str.lower)
    if len(names) <= max_names + 1:
        return ", ".join(names)
    if len(names) >= any_ship:
        return "almost any ship ({} kinds)".format(len(names))
    fam = collections.defaultdict(set)
    for n, s in found:
        fam[s or n].add(n)
    labels = sorted({series_label(s, ns) for s, ns in fam.items()}, key=str.lower)
    shown = labels[:max_groups]
    more = len(labels) - len(shown)
    return "{} kinds: {}{}".format(
        len(names), ", ".join(shown), " +{} more".format(more) if more else ""
    )


def ships_block(entries, max_lines=4):
    """The SHIPS TO EXPECT lines for every contract sharing one description; waves with
    the same ships share a line."""
    by_label = collections.OrderedDict()  # label -> [lo, hi, ships] across every contract
    for e in entries:
        for w in e["waves"]:
            if w["kind"] != "hostile" or not w["ships"]:
                continue
            x = by_label.setdefault(w["label"], [w["lo"], w["hi"], set()])
            x[0], x[1] = min(x[0], w["lo"]), max(x[1], w["hi"])
            x[2] |= w["ships"]
    merged = collections.OrderedDict()  # frozenset(ships) -> {label: [lo, hi]}
    for label, (lo, hi, found) in by_label.items():
        merged.setdefault(frozenset(found), collections.OrderedDict())[label] = [lo, hi]
    lines = []
    for ships_, labels in merged.items():
        heads = [
            "{} x{}".format(lb, lo if lo == hi else "{}-{}".format(lo, hi))
            for lb, (lo, hi) in labels.items()
        ]
        head = ", ".join(heads[:3]) + (" +{} more".format(len(heads) - 3) if len(heads) > 3 else "")
        lines.append("<EM4>{}:</EM4> {}".format(head, ship_text(ships_)))
    if len(lines) > max_lines:
        extra = len(lines) - (max_lines - 1)
        lines = lines[: max_lines - 1] + ["<EM4>...</EM4> {} more ship lists".format(extra)]
    chances = sorted({round(e["ace"] * 100) for e in entries if e["ace"] > 0})
    aces = set()
    for e in entries:
        for w in e["waves"]:
            if w["kind"] == "ace":
                aces |= w["ships"]
    if chances and aces:  # a chance with no ace ship to spawn means no ace
        pct = (
            "{}%".format(chances[0])
            if len(chances) == 1
            else "{}-{}%".format(chances[0], chances[-1])
        )
        lines.append("<EM4>Ace pilot ({} chance):</EM4> {}".format(pct, ship_text(aces)))
    return lines


def contract_entries(records, tree_table, loc):
    """{description key: [Take again line or "", SHIPS TO EXPECT lines]} for
    every released contract description the game's own text has."""
    tree = TagTree(tree_table)
    ships = Ships(records, tree, loc)
    entries = scan_contracts(records, ships)
    legacy = scan_legacy(records, ships)
    by_desc = collections.defaultdict(list)
    for e in entries:
        if e["desc"]:
            by_desc[e["desc"]].append(e)
    new_keys = set(by_desc)
    for e in legacy:  # the newer system wins where both name a description
        if e["desc"] and e["desc"] not in new_keys and e["cd"] is not None:
            by_desc[e["desc"]].append(e)
    out = {}
    for key, es in by_desc.items():
        if key not in loc:
            continue
        cds = [e["cd"] for e in es if e["cd"] is not None]
        line = cooldown_line(cds) if cds else ""
        # every description is listed, even with nothing to add: Toad's builder
        # tidied the end of each one it looked at
        out[key] = [line, ships_block(es)]
    return out, len(ships.ships)


# ------------------------------------------------------------------ illegal and controlled goods


def illegal_entries(records, stock, resources):
    """[name key, description key or "", lines] for every illegal or controlled good."""
    ref_rx = re.compile(rb'__ref="([0-9a-f-]{36})"')
    ents = {}
    for p in xml_files(os.path.join(records, "entities", "commodities")):
        with open(p, "rb") as fh:
            m = ref_rx.search(fh.read(2048))
        if m:
            ents[m.group(1).decode()] = p
    name_cache = {}

    def key_of(g):
        if g in resources:
            return resources[g]
        p = ents.get(g)
        if not p:
            return ""
        if p not in name_cache:
            root = ET.parse(p).getroot()
            k = ""
            for tag, attr in (
                ("SCItemPurchasableParams", "displayName"),
                ("EntityUIDisplayParams", "displayName"),
                ("Localization", "Name"),
            ):
                for el in root.iter(tag):
                    k = loc_key(el.get(attr, ""))
                    if k:
                        break
                if k:
                    break
            name_cache[p] = k
        return name_cache[p]

    jur, folder_of = {}, {}
    jdir = os.path.join(records, "lawsystem", "jurisdictions")
    for p in xml_files(jdir):
        root = ET.parse(p).getroot()
        ref = root.get("__ref")
        rel = os.path.relpath(p, jdir).replace("\\", "/")
        folder_of[ref] = rel.split("/")[0] if "/" in rel else ""
        classes = []  # the game gives classes no names, only a carry limit
        for cl in root.findall("./controlledSubstanceClasses/ControlledSubstanceClass"):
            try:
                cap = float(cl.get("maxPossessionSCU"))
            except (TypeError, ValueError):
                cap = 0.0
            classes.append(
                (
                    cap,
                    [r.get("value") for r in cl.findall("./commodities/Reference")]
                    + [r.get("value") for r in cl.findall("./resources/Reference")],
                )
            )
        jur[ref] = {
            "name": stock.get(loc_key(root.get("name")), "") or root.tag.split(".", 1)[-1],
            "parent": root.get("parentJurisdiction"),
            "respects": root.get("respectsParentJurisdictionLaws") == "1",
            "banned": [r.get("value") for r in root.findall("./prohibitedGoods/Reference")]
            + [r.get("value") for r in root.findall("./prohibitedResources/Reference")],
            "classes": classes,
        }
    if not jur:
        raise RuntimeError("no law-system jurisdictions in the records")

    def chain(ref):
        out, cur, n = [], ref, 0
        while cur in jur and n < 10:
            out.append(cur)
            if not jur[cur]["respects"]:
                break
            cur, n = jur[cur]["parent"], n + 1
        return out

    # loc key -> place -> strictest rule there: 0.0 = illegal, else the most one may carry (SCU)
    rule = collections.defaultdict(dict)
    unresolved = 0
    for ref in jur:
        for src in chain(ref):
            s = jur[src]
            for cap, goods in [(0.0, s["banned"])] + list(s["classes"]):
                for g in goods:
                    k = key_of(g)
                    if not k:
                        unresolved += 1
                        continue
                    old = rule[k].get(ref)
                    rule[k][ref] = cap if old is None else min(old, cap)

    roots = [r for r, j in jur.items() if not j["parent"]]
    under = {
        r: {x for x in jur if r in chain(x)} for r in roots
    }  # everyone who obeys that root's law
    folders = collections.defaultdict(set)
    for r in jur:
        folders[folder_of.get(r, "")].add(r)

    def place(r):
        fo = folder_of.get(r, "")
        nm = jur[r]["name"]
        return (
            nm
            if fo in ("", "stanton") or fo.lower() in nm.lower()
            else "{} ({})".format(nm, fo.capitalize())
        )

    def names(refs):
        """Places a player knows: 'UEE space' (or 'other UEE space'), 'Pyro', 'Nyx',
        else each place."""
        refs, out = set(refs), []
        for r in roots:
            if r in refs and len(under[r]) > 1:
                out.append(jur[r]["name"] + (" space" if under[r] <= refs else " space elsewhere"))
                refs -= under[r]
        for fo, members in sorted(folders.items()):
            if fo and len(members) > 1 and members <= refs:
                out.append(fo.capitalize())
                refs -= members
        out += sorted(place(r) for r in refs)
        return ", ".join(out)

    def fmt_cap(c):
        return ("%.3f" % c).rstrip("0").rstrip(".")

    low = {k.lower(): k for k in stock}
    out = []
    for k, places in sorted(rule.items()):
        key = low.get(k.lower())
        if not key:
            continue
        groups = collections.defaultdict(set)
        for r, cap in places.items():
            groups[cap].add(r)
        parts = []
        for cap in sorted(groups):
            label = "Illegal" if cap <= 0 else "Controlled (carry max {} SCU)".format(fmt_cap(cap))
            parts.append("<EM4>{}:</EM4> {}".format(label, names(groups[cap])))
        free = set(jur) - set(places)
        if free:
            parts.append("<EM4>Legal:</EM4> " + names(free))
        out.append([key, low.get((k + "_desc").lower(), ""), parts])
    return out, unresolved
