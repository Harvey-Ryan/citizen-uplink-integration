"""Toad Uplink's extra game text, ported from its textbuilder (``uplink_tags.py``).

Chunk 10 of the merge (docs/uplink/chunks/10-one-text-build.md): one build and
one apply for all game text. These parts change the merged ``global.ini`` just
before Apply writes it, after Smart Citizen's own merge, so they read the
values Smart Citizen's enhancements already made (a title's route, a full
name's tags) and add to them, as Toad's builder did with Smart Citizen 3.0.1's
output. Each part has its own switch (``AppSettings.get_uplink_text_part``).

Two halves:

* :func:`build_data` reads the DataForge records once per generation (the same
  local extraction Smart Citizen's generator reads, nothing unpacked again) and
  returns the small facts the parts need. ``EnhancementsGeneratorWorker``
  writes them beside the enhancement INIs as :data:`DATA_FILE`.
* :func:`apply` changes the merged dict from those facts. Pure text work, no
  record reads, so the Apply button's already-applied check stays cheap.

Keys the player edited themselves (user.ini) are never touched. Every part
runs on its own: an error leaves that part out and the rest still goes in.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Callable, Iterable

logger = logging.getLogger(__name__)

DATA_FILE = "uplink_text_extras.json"
DATA_VERSION = 2
# Game2.dcb's tag tree and resource names, written into the DataForge cache
# by the extraction that read that Game2.dcb (unforge writes neither).
TABLES_FILE = "uplink_dcb_tables.json"
TABLES_VERSION = 1
# A real Game2.dcb is over 300 MB. Anything under this is not one (a test's
# stand-in for unp4k writes a few bytes), and is passed over quietly.
MIN_DCB_BYTES = 1_000_000
LB = "\\n"  # a line break inside a game text value

# The switches, in the order the parts run. Toad's own order: hauling titles,
# missile names, illegal goods, contract details.
HAULING_TITLES = "hauling_titles"
MISSILE_NAMES = "missile_names"
ILLEGAL_GOODS = "illegal_goods"
CONTRACT_DETAILS = "contract_details"  # Take again and Ships to expect
PARTS = (HAULING_TITLES, MISSILE_NAMES, ILLEGAL_GOODS, CONTRACT_DETAILS)
# with Game words' own switches (src/uplink/game_words.py), the one text build's
from src.uplink.game_words import PARTS as _WORD_PARTS  # noqa: E402

ALL_PARTS = PARTS + _WORD_PARTS


# ------------------------------------------------------------------ records


def _xml_files(folder: Path) -> Iterable[Path]:
    for dp, _dn, fns in os.walk(folder):
        for fn in sorted(fns):
            if fn.lower().endswith(".xml"):
                yield Path(dp) / fn


def loc_key(value: "str | None") -> str:
    """A record's text reference as a global.ini key: no "@", and "" for none."""
    v = (value or "").strip()
    v = v[1:] if v.startswith("@") else v
    return "" if (not v or v.upper().startswith("LOC_")) else v


def missile_pairs(records: Path) -> list:
    """[full name key, short name key] of every ship weapon whose record names
    both. Toad's finding: missiles and torpedoes spell their short keys
    "_Short", which Smart Citizen's tagger looks for as "_short", so their
    short names never get the full name's tags."""
    from lxml import etree as ET

    out = []
    folder = Path(records) / "entities" / "scitem" / "ships" / "weapons"
    for p in _xml_files(folder):
        try:
            root = ET.parse(str(p)).getroot()
        except ET.XMLSyntaxError:
            continue
        el = next(root.iter("Localization"), None)
        if el is None:
            continue
        name, short = loc_key(el.get("Name")), loc_key(el.get("ShortName"))
        if name and short and name.lower() != short.lower():
            out.append([name, short])
    return out


def write_tables(dcb_path: Path, cache_dir: Path) -> Path:
    """Read Game2.dcb's tag tree and resource names into the DataForge cache
    (:data:`TABLES_FILE`). Called by the extraction while its working folder
    still holds the Game2.dcb the cache was made from."""
    from src.uplink.dcb_reader import read_tables
    from src.utils.atomic_io import atomic_write_text

    tables = read_tables(Path(dcb_path))
    if len(tables["tags"]) < 1000:
        raise RuntimeError(f"Game2.dcb gave only {len(tables['tags'])} tags")
    out = Path(cache_dir) / TABLES_FILE
    atomic_write_text(out, json.dumps({"v": TABLES_VERSION, **tables}, ensure_ascii=False))
    logger.info(
        "Uplink text: %d tags and %d resource names read from %s",
        len(tables["tags"]),
        len(tables["resources"]),
        Path(dcb_path).name,
    )
    return out


def write_no_tables(cache_dir: Path, reason: str) -> Path:
    """Record in the DataForge cache that its extraction read no tables
    (*reason*), so :func:`cache_missing` does not ask for another extraction
    at every start. The parts that need them stay out until one reads them."""
    from src.utils.atomic_io import atomic_write_text

    out = Path(cache_dir) / TABLES_FILE
    body = {"v": TABLES_VERSION, "tags": {}, "resources": {}, "none": reason}
    atomic_write_text(out, json.dumps(body, ensure_ascii=False))
    return out


def read_tables(cache_dir: Path) -> dict:
    """The tables :func:`write_tables` wrote, or {} when there are none."""
    try:
        data = json.loads((Path(cache_dir) / TABLES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get("v") == TABLES_VERSION else {}


def _illegal(records: Path, stock: dict, tables: dict) -> list:
    from src.uplink.text_records import illegal_entries

    for need in ("lawsystem/jurisdictions", "entities/commodities"):
        if not (Path(records) / need).is_dir():
            raise FileNotFoundError(f"no {need} in the DataForge cache: extract it again")
    entries, unresolved = illegal_entries(str(records), stock, tables.get("resources", {}))
    if unresolved:
        logger.info("Uplink text: %d law entries not found", unresolved)
    return entries


def _contracts(records: Path, stock: dict, tables: dict) -> dict:
    from src.uplink.text_records import contract_entries

    if not tables.get("tags"):
        raise LookupError("no tag tables from Game2.dcb: extract DataForge again")
    entries, n_ships = contract_entries(str(records), tables["tags"], stock)
    logger.info("Uplink text: %d contract descriptions, %d ships known", len(entries), n_ships)
    return entries


def build_data(records: Path, stock: "dict | None" = None, tables: "dict | None" = None) -> dict:
    """The facts :func:`apply` needs, read from the DataForge records, the
    game's own text (*stock*, the base.ini being generated) and Game2.dcb's
    *tables*. A part whose read fails is left out of the file (and so out of
    the game text); the rest still goes in."""
    stock = stock or {}
    tables = tables or {}
    data: dict = {"v": DATA_VERSION, "errors": []}
    reads = (
        (MISSILE_NAMES, lambda: missile_pairs(records)),
        (ILLEGAL_GOODS, lambda: _illegal(records, stock, tables)),
        (CONTRACT_DETAILS, lambda: _contracts(records, stock, tables)),
    )
    for part, read in reads:
        try:
            data[part] = read()
        except Exception as ex:  # this part is left out; the rest still goes in
            data["errors"].append(f"{part}: {type(ex).__name__}: {ex}")
            # Missing input (a cache extracted before chunk 10) is expected and
            # mended by the next extraction; anything else is worth a WARNING.
            missing = isinstance(ex, (FileNotFoundError, LookupError))
            logger.log(
                logging.INFO if missing else logging.WARNING,
                "Uplink text: %s left out: %s",
                part,
                ex,
            )
    return data


def write_data(forge_dir: Path, records: Path, base_ini: Path, folder: Path) -> Path:
    """Build the facts and write them whole into *folder* (the enhancements
    folder of the language being generated, whose *base_ini* it reads)."""
    from src.parser.ini_parser import parse_ini_file
    from src.utils.atomic_io import atomic_write_text

    stock = parse_ini_file(Path(base_ini)) if Path(base_ini).exists() else {}
    data = build_data(records, stock, read_tables(forge_dir))
    out = Path(folder) / DATA_FILE
    atomic_write_text(out, json.dumps(data, ensure_ascii=False))
    return out


_cache: dict = {}


def read_data(folder: "Path | None") -> dict:
    """The facts in *folder*, or {} when there are none or they can't be read.
    Kept until the file changes, since the Apply check runs after every reload."""
    if folder is None:
        return {}
    path = Path(folder) / DATA_FILE
    try:
        st = path.stat()
    except OSError:
        return {}
    sig = (str(path), st.st_mtime_ns, st.st_size)
    if _cache.get("sig") != sig:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict) or data.get("v") != DATA_VERSION:
            data = {}
        _cache.clear()
        _cache.update(sig=sig, data=data)
    return _cache["data"]


class NotGenerated(LookupError):
    """A part's facts are not in the generated data (yet)."""


# The parts whose facts come from the generated data (build_data), and those of
# them that also need what an extraction since chunk 10 adds to the DataForge
# cache: Game2.dcb's tables, and the law and commodity records.
DATA_PARTS = (MISSILE_NAMES, ILLEGAL_GOODS, CONTRACT_DETAILS)
CACHE_PARTS = (ILLEGAL_GOODS, CONTRACT_DETAILS)


def data_missing(folder: "Path | None", enabled: Iterable[str]) -> bool:
    """True when a switched-on part reads facts that *folder* has none of: no
    :data:`DATA_FILE`, or one from another version (a set generated before
    chunk 10). Generating again writes it, so the startup check and the
    Generate button count such a set as out of date."""
    return bool(set(enabled) & set(DATA_PARTS)) and not read_data(folder)


def cache_missing(forge_dir: "Path | None", enabled: Iterable[str]) -> bool:
    """True when a switched-on part needs what an extraction since chunk 10
    adds to the DataForge cache in *forge_dir* and the cache has no
    :data:`TABLES_FILE` (it was extracted before). Extracting again adds it, so
    the startup check and the Extract status count such a cache as out of
    date. Only looks for the file: the check runs while windows are built."""
    if forge_dir is None or not set(enabled) & set(CACHE_PARTS):
        return False
    return not (Path(forge_dir) / TABLES_FILE).is_file()


# ------------------------------------------------------------------ hauling titles

HAUL_GIVERS = (
    ("covalex", "Covalex"),
    ("redwind", "Red Wind"),
    ("deadsaints", "Dead Saints"),
    ("lingfamily", "Ling"),
    ("udm", "UDM"),
)
_RANK, _GRADE = r"~mission\(ReputationRank\)", r"~mission\(CargoGradeToken\)"
_SHORT = "~mission(ReputationRank) ~mission(CargoGradeToken) Haul"
# stock title (the part before Smart Citizen's " - A > B") -> shorter words; {g} = the giver
HAUL_RULES = (
    (r"^{r} Rank - (?:Direct )?{c} Cargo Haul$".format(r=_RANK, c=_GRADE), "{g}" + _SHORT),
    (r"^{r} Hauler Needed for (?:Direct )?{c} Shipment$".format(r=_RANK, c=_GRADE), "{g}" + _SHORT),
    (
        r"^DEAD SAINTS -+ {r} Rank(?:,| -) {c} (?:Scale )?Cargo (?:Run|Haul)$".format(
            r=_RANK, c=_GRADE
        ),
        "{g}" + _SHORT,
    ),
    (r"^Ling Family {r} Cargo Haul - {c} Scale$".format(r=_RANK, c=_GRADE), "{g}" + _SHORT),
    (r"^DEAD SAINTS - Trial Cargo Haul$", "{g}Trial Haul"),
    (r"^Opportunity for Independent Cargo Hauler$", "{g}Trial Haul"),
    (r"^Cargo Hauling Opportunity with Ling Hauling$", "{g}Trial Haul"),
    (r"^(?:Covalex|Ling) Cargo Hauling (?:Contractor )?Re-evaluation$", "{g}Re-evaluation Haul"),
    (r"^(.+?) Local (Delivery|Shipment) Route$", r"\1 Local \2"),
)
_HAUL_RX = tuple((re.compile(rx), to) for rx, to in HAUL_RULES)
# where the title's own words end: Smart Citizen's route ("- A > B") or its tags ("<EM4>[...]")
TITLE_END = re.compile(r" - ~mission\(\w+\|Address\)| - from ~mission\(| ?<EM4>")
_TITLE_KEY = re.compile(r"(?i)(^|_)title(_|$)")


def shorten_hauling(merged: dict, stock: dict, skip: set, data: dict) -> int:
    """Shorter hauling contract titles. Only the title's own words change;
    Smart Citizen's route and tags after them stay as they are. Read from the
    merged value, since Smart Citizen rewords some titles itself."""
    n = 0
    for k in stock:
        if k in skip or k not in merged or not _TITLE_KEY.search(k):
            continue
        cur = merged[k]
        m = TITLE_END.search(cur)
        head = cur[: m.start()] if m else cur
        h = re.sub(r"\s+", " ", head).strip()
        for rx, to in _HAUL_RX:
            if not rx.match(h):
                continue
            kl = k.lower()
            giver = next((g for p, g in HAUL_GIVERS if kl.startswith(p)), "")
            new = rx.sub(to.replace("{g}", (giver + " ") if giver else ""), h)
            rest = cur[len(head) :]
            merged[k] = new + (rest if rest.startswith(" ") or not rest else " " + rest)
            n += 1
            break
    return n


# ------------------------------------------------------------------ missile short names


def fix_missile_shorts(merged: dict, stock: dict, skip: set, data: dict) -> int:
    """Give a missile's or torpedo's short name the tags its full name got."""
    pairs = data.get(MISSILE_NAMES)
    if pairs is None:
        raise NotGenerated("no missile names in the generated data")
    low = {k.lower(): k for k in stock}
    n = 0
    for name_key, short_key in pairs:
        name, short = low.get(name_key.lower()), low.get(short_key.lower())
        if not name or not short or name == short or short in skip or short not in merged:
            continue
        full, base_full = merged.get(name, ""), stock.get(name, "")
        if not base_full or full == base_full or base_full not in full:
            continue  # the full name has no tag either
        if merged[short] != stock[short]:
            continue  # already tagged (Smart Citizen found it)
        pre, post = full.split(base_full, 1)
        merged[short] = pre + stock[short] + post
        n += 1
    return n


# ------------------------------------------------------------------ illegal and controlled goods


def tidy_end(v: str) -> str:
    """A value without trailing spaces or line breaks, so added lines join cleanly."""
    v = v.rstrip()
    while v.endswith(LB):
        v = v[: -len(LB)].rstrip()
    return v


def add_illegal(merged: dict, stock: dict, skip: set, data: dict) -> int:
    """ " [!]" on an illegal or controlled good's name, and where the law
    applies under its description."""
    entries = data.get(ILLEGAL_GOODS)
    if entries is None:
        raise NotGenerated("no illegal goods in the generated data")
    n = 0
    for key, dkey, lines in entries:
        if key in skip or key not in merged:
            continue
        if "[!]" not in merged[key]:
            merged[key] = merged[key].rstrip() + " [!]"
        if dkey and dkey not in skip and dkey in merged:
            merged[dkey] = tidy_end(merged[dkey]) + LB + LB + LB.join(lines)
        n += 1
    return n


# ------------------------------------------------------------------ contract details


def _last_section_is(v: str, header: str) -> bool:
    i = v.rfind("<EM3>")
    return i >= 0 and v.startswith("<EM3>" + header + "</EM3>", i)


def add_contract_text(merged: dict, stock: dict, skip: set, data: dict) -> int:
    """Under a contract's description: when it can be taken again, and the
    ships each hostile wave can spawn (with the ace pilot chance)."""
    entries = data.get(CONTRACT_DETAILS)
    if entries is None:
        raise NotGenerated("no contract details in the generated data")
    n = 0
    for key, (line, ships) in entries.items():
        if key not in merged or key in skip or key not in stock:
            continue
        v = tidy_end(merged[key])
        if line:
            if _last_section_is(v, "MISSION DETAILS"):
                v = v + LB + line
            else:
                v = v + (LB + LB if v else "") + "<EM3>MISSION DETAILS</EM3>" + LB + line
        if ships:
            v = v + LB + LB + "<EM3>SHIPS TO EXPECT</EM3>" + LB + LB.join(ships)
        merged[key] = v
        n += 1
    return n


# ------------------------------------------------------------------ the step

_RUNNERS: "dict[str, Callable[[dict, dict, set, dict], int]]" = {
    HAULING_TITLES: shorten_hauling,
    MISSILE_NAMES: fix_missile_shorts,
    ILLEGAL_GOODS: add_illegal,
    CONTRACT_DETAILS: add_contract_text,
}


def apply(
    merged: dict, stock: dict, user_keys: Iterable[str], data: dict, enabled: Iterable[str]
) -> dict:
    """Add the switched-on parts to *merged* (key -> value, the file about to be
    written), in place. *stock* is the game's own text (base.ini), *user_keys*
    the keys the player edited. Returns {part: keys changed} and "errors"."""
    on = set(enabled)
    skip = set(user_keys or ())
    summary: dict = {"errors": []}
    if not stock:
        return summary
    for part in PARTS:
        if part not in on:
            continue
        try:
            summary[part] = _RUNNERS[part](merged, stock, skip, data)
        except Exception as ex:  # this part is left out; the rest still goes in
            summary["errors"].append(f"{part}: {type(ex).__name__}: {ex}")
            # Facts not generated yet (NotGenerated) are the startup check's to
            # mend (data_missing, cache_missing), and this runs after every
            # reload: INFO. Anything else is a fault worth a WARNING.
            logger.log(
                logging.INFO if isinstance(ex, NotGenerated) else logging.WARNING,
                "Uplink text: %s left out: %s",
                part,
                ex,
            )
    return summary
