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
DATA_VERSION = 1

# The switches, in the order the parts run. Toad's own order: hauling titles,
# missile names, illegal goods, contract details.
HAULING_TITLES = "hauling_titles"
MISSILE_NAMES = "missile_names"
PARTS = (HAULING_TITLES, MISSILE_NAMES)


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


def build_data(records: Path) -> dict:
    """The facts :func:`apply` needs, read from the DataForge records. A part
    whose read fails is left out of the file (and so out of the game text)."""
    data: dict = {"v": DATA_VERSION, "errors": []}
    for part, read in ((MISSILE_NAMES, missile_pairs),):
        try:
            data[part] = read(records)
        except Exception as ex:  # this part is left out; the rest still goes in
            data["errors"].append(f"{part}: {type(ex).__name__}: {ex}")
            logger.warning("Uplink text: %s left out: %s", part, ex)
    return data


def write_data(records: Path, folder: Path) -> Path:
    """Build the facts and write them whole into *folder* (the enhancements
    folder of the language being generated)."""
    from src.utils.atomic_io import atomic_write_text

    out = Path(folder) / DATA_FILE
    atomic_write_text(out, json.dumps(build_data(records), ensure_ascii=False))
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
        raise LookupError("no missile names in the generated data")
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


# ------------------------------------------------------------------ the step

_RUNNERS: "dict[str, Callable[[dict, dict, set, dict], int]]" = {
    HAULING_TITLES: shorten_hauling,
    MISSILE_NAMES: fix_missile_shorts,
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
            logger.warning("Uplink text: %s left out: %s", part, ex)
    return summary
