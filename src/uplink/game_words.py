"""Toad Uplink's Game words (chunk 10): the org's own words in the game text,
ported from Toad Uplink pack 30's ``spacetoads-pack.ps1``.

The last layer of the one text build: Smart Citizen's text, then Anty's
extras (:mod:`src.uplink.text_extras`), then these words, as Toad laid them on
the file its builder wrote. Each part has its own switch, in the same
settings as the extras (``AppSettings.get_uplink_text_part``):

* :data:`FLAVOUR`: party markers say "Spacetoad", lines on HUD banners, the
  loading screen and the main menu (``lines`` in ``game_words.json``).
* :data:`DIVISION_TAGS`: the org's regular clients' contracts get their
  division's tag ("[VOID] Small Purchase Order") and a line at the top of
  their descriptions saying who runs them; ship names get their division's
  mark ("Drake Vulture [T&P]").
* :data:`HELP_HINT`: the downed screen says how to call for help: the help
  key when the Help calls module is on, else "in Discord".
* :data:`OP_MARKS`: the org's ops and hangouts on the star map, and the next
  op and the org's notice on the main menu (:mod:`src.uplink.op_marks`).

The words are Toad's, from ``words/game_words.json`` (pack 30's ``pack.json``).
Like Toad's pack, they go on every key they name, the player's own edits
included: Toad laid them on the whole file.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable

FLAVOUR = "flavour_text"
DIVISION_TAGS = "division_tags"
HELP_HINT = "help_hint"
OP_MARKS = "op_marks"
PARTS = (FLAVOUR, DIVISION_TAGS, HELP_HINT, OP_MARKS)

WORDS_FILE = "src/uplink/words/game_words.json"  # bundled: scripts/build/uplink_bundle.py
LB = "\\n"  # a line break inside a game text value
_TITLE = re.compile(r"(^|_)title(_|$)", re.I)
_DESC = re.compile(r"(^|_)(desc|description)(_|$)", re.I)


@lru_cache(maxsize=1)
def words() -> dict:
    from src.utils.resource_path import get_resource_path

    return json.loads(Path(get_resource_path(WORDS_FILE)).read_text(encoding="utf-8"))


def _game_text(s: str) -> str:
    """Game text keeps everything on one line: a real line break becomes the game's \\n."""
    return (s or "").replace("\r\n", LB).replace("\r", LB).replace("\n", LB)


def _field(s: str) -> str:
    return re.sub(r"[\r\n\t]+", " ", s or "").strip()


def _expand(template: str, values: dict) -> str:
    out = template
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def _division_values(d: dict) -> dict:
    return {"tag": _field(d.get("tag", "")), "name": _field(d.get("name", "")),
            "short": _field(d.get("short") or d.get("name", ""))}  # fmt: skip


def help_text(help_on: bool, w: "dict | None" = None) -> str:
    """How to call for help on this PC, for {help} in the downed-screen lines."""
    h = (w or words()).get("help", {})
    if not help_on:
        return h.get("none") or "call C.R.O.A.K. in Discord."
    return _expand(h.get("keys", ""), {"keys": h.get("hotkey", "Ctrl+Alt+H")})


# ------------------------------------------------------------------ fixed lines


def add_lines(merged: dict, w: dict, parts: set, help_on: bool) -> int:
    """The fixed lines: a line with {help} is the help hint's, the rest flavour."""
    low = {k.lower(): k for k in merged}
    hint = help_text(help_on, w)
    n = 0
    for line in w.get("lines", []):
        text = line.get("text", "")
        part = HELP_HINT if "{help}" in text else FLAVOUR
        key = low.get(str(line.get("key", "")).lower())
        if part not in parts or key is None:
            continue
        t = _game_text(text.replace("{help}", hint))
        mode = line.get("mode")
        if mode == "replace":
            merged[key] = t
        elif mode == "append":
            merged[key] = merged[key] + t
        elif mode == "prepend":
            merged[key] = t + merged[key]
        else:
            raise ValueError(f"game_words.json: unknown mode {mode!r} for {key}")
        n += 1
    return n


# ------------------------------------------------------------------ division tags


def _families(keys: Iterable[str], w: dict) -> list:
    """Each family with its contract title and description keys. A key goes
    to the first family whose pattern matches it."""
    fams = []
    for f in w.get("families", []):
        rx = re.compile("(?:" + ")|(?:".join(f.get("keys", [])) + ")", re.I)
        fams.append({"f": f, "rx": rx, "titles": [], "descs": []})
    for k in keys:
        is_title = bool(_TITLE.search(k))
        if not is_title and not _DESC.search(k):
            continue
        for fam in fams:
            if fam["rx"].search(k):
                fam["titles" if is_title else "descs"].append(k)
                break
    return fams


def add_division_tags(merged: dict, w: dict) -> int:
    """The division's tag in front of its families' contract titles, and who
    runs them at the top of their descriptions."""
    divisions = w.get("divisions", {})
    fams = _families(list(merged), w)
    n = 0
    for fam in fams:
        d = divisions.get(fam["f"].get("division"))
        if not d:
            continue
        tag = _game_text(_expand(w.get("division_tag", ""), _division_values(d)))
        for k in fam["titles"]:
            merged[k] = tag + merged[k]
            n += 1
    if not w.get("division_note"):
        return n
    noted = set()
    for fam in fams:
        d = divisions.get(fam["f"].get("division"))
        if not d:
            continue
        template = fam["f"].get("note") or w["division_note"]
        note = _game_text(_expand(template, _division_values(d)))
        stems = []
        for k in fam["titles"]:
            m = _TITLE.search(k)
            if m.start() > 0:
                stems.append(k[: m.start() + 1].lower())
        for k in fam["descs"]:
            if k in noted or not any(k.lower().startswith(st) for st in stems):
                continue
            noted.add(k)
            merged[k] = note + merged[k]
    return n


def add_ship_marks(merged: dict, w: dict) -> int:
    """A division's mark after its ships' names. A listed name matches the
    start of a ship's name, with or without its maker, and ends where a word
    ends; of several, the longest match wins."""
    sp = w.get("ships", {})
    divisions = w.get("divisions", {})
    if not sp.get("name_keys"):
        return 0
    name_rx = re.compile(sp["name_keys"], re.I)
    wanted = []
    for div, names in (sp.get("divisions") or {}).items():
        d = divisions.get(div)
        if not d:
            continue
        mark = _game_text(_expand(sp.get("division_mark", ""), _division_values(d)))
        for name in names:
            t = _field(name)
            if t:
                wanted.append(
                    (re.compile(r"^(?:\S+\s+)?" + re.escape(t) + r"(?![^\W_])", re.I), mark)
                )
    n = 0
    for k in list(merged):
        if not name_rx.search(k):
            continue
        v = merged[k]
        # keep Smart Citizen's own marks: a * in front (a favourite) and line breaks at the end
        lead, rest = ("*", v[1:]) if v.startswith("*") else ("", v)
        tail = ""
        while rest.endswith(LB):
            tail = LB + tail
            rest = rest[: -len(LB)]
        rest = rest.rstrip()
        plain = rest.lstrip()
        if not plain:
            continue
        best, best_len = None, -1
        for rx, mark in wanted:
            m = rx.match(plain)
            if m and len(m.group(0)) > best_len:
                best, best_len = mark, len(m.group(0))
        if best is None:
            continue
        merged[k] = lead + rest + best + tail
        n += 1
    return n


# ------------------------------------------------------------------ the step


def apply(merged: dict, enabled: Iterable[str], help_on: bool = False, ops=None) -> dict:
    """Lay the switched-on Game words on *merged* (key -> value), in place, in
    Toad's order: fixed lines, division tags and notes, ship marks, then the
    op marks from *ops* (``op_marks.Ops``, what the app knew at Apply)."""
    on = set(enabled) & set(PARTS)
    if not on:
        return {}
    w = words()
    summary = {"lines": add_lines(merged, w, on, help_on)}
    if DIVISION_TAGS in on:
        summary["division_tags"] = add_division_tags(merged, w)
        summary["ship_marks"] = add_ship_marks(merged, w)
    if OP_MARKS in on:
        from src.uplink import op_marks

        summary.update(op_marks.apply(merged, w, ops))
    return summary
