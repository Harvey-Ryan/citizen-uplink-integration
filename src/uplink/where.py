"""Where the player is, from Game.log: what a help call says (merge chunk 9).

Toad Uplink's helper (``toadlink.ps1``: ``Use-LogLine``, ``Get-Where``,
``Resolve-Place``, ``Resolve-Ship``) read the same lines. ``Where`` keeps only
what a help call needs, in memory: the place the game last named, the planet
the player was last near, the ship they last flew, the game server's id
(``shard[...]``, never an address) and their in-game name (only ever sent
with an open call, and only when the player lets it).

``Where.feed(line)`` takes one Game.log line (``LINE_PATTERN`` picks the ones
worth reading); ``Where.now(names)`` gives the call's fields. *names* is the
game's own text for ships and places (lower-case key -> text), read only when
a call is about to go (``read_names``).

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

# Game.log lines this reads (the game service's pattern, so other lines never reach it).
LINE_PATTERN = (
    r"<Join PU>|<Update Shard Id>|RequestLocationInventory|InvalidateAllTerrainCells"
    r"|ClearDriver|User Login Success|RequestFrontEnd\]"
)

HANDLE_RE = re.compile(r"^[A-Za-z0-9_-]{2,60}$")  # an RSI handle as Game.log writes it
_STAMP_RE = re.compile(r"^\ufeff?<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)")

BODIES = {
    "stanton1": "Hurston",
    "stanton1a": "Arial",
    "stanton1b": "Aberdeen",
    "stanton1c": "Magda",
    "stanton1d": "Ita",
    "stanton2": "Crusader",
    "stanton2a": "Cellin",
    "stanton2b": "Daymar",
    "stanton2c": "Yela",
    "stanton3": "ArcCorp",
    "stanton3a": "Lyria",
    "stanton3b": "Wala",
    "stanton4": "microTech",
    "stanton4a": "Calliope",
    "stanton4b": "Clio",
    "stanton4c": "Euterpe",
    "pyro1": "Pyro I",
    "pyro2": "Monox",
    "pyro3": "Bloom",
    "pyro4": "Pyro IV",
    "pyro5": "Pyro V",
    "pyro5a": "Ignis",
    "pyro5b": "Vatra",
    "pyro5c": "Adir",
    "pyro5d": "Fairo",
    "pyro5e": "Fuego",
    "pyro5f": "Vuur",
    "pyro6": "Terminus",
}
PLACES = {
    "rr_arc_leo": "Baijini Point",
    "rr_cru_leo": "Seraphim Station",
    "rr_hur_leo": "Everus Harbor",
    "rr_mic_leo": "Port Tressler",
    "rr_p3_leo": "Orbituary",
    "rr_p6_leo": "Ruin Station",
    "grimhex": "GrimHEX",
    "prisonmine_stanton1b": "Klescher Rehabilitation Facility",
    "stanton1_lorville": "Lorville",
    "stanton2_orison": "Orison",
    "stanton3_area18": "Area18",
    "stanton4_newbabbage": "New Babbage",
}
MAKERS = {
    "AEGS": "Aegis",
    "ANVL": "Anvil",
    "ARGO": "Argo",
    "BANU": "Banu",
    "CNOU": "C.O.",
    "CRUS": "Crusader",
    "DRAK": "Drake",
    "ESPR": "Esperia",
    "GAMA": "Gatac",
    "GRIN": "Greycat",
    "KRIG": "Kruger",
    "MISC": "MISC",
    "MRAI": "Mirai",
    "ORIG": "Origin",
    "RSI": "RSI",
    "TMBL": "Tumbril",
    "VNCL": "Vanduul",
    "XIAN": "Aopoa",
    "XNAA": "Aopoa",
}
_STATION_CODES = {"hur": "stanton1", "cru": "stanton2", "arc": "stanton3", "mic": "stanton4"}
_NAME_KEY_RE = re.compile(
    r"^\ufeff?((?:vehicle_name|rr_|stanton\d|pyro\d|nyx_|grimhex|levski|prisonmine)"
    r"[^=\r\n]*)=(.*)$",
    re.IGNORECASE,
)
_DROP_PART = re.compile(
    r"^(Outpost|AsteroidClusterBase|Monorail|Social|RR|LEO|\d+[A-Za-z]?|[A-Za-z]?\d+)$"
    r"|^(Stanton|Pyro|Nyx)\d*[a-z]?$"
)


def clean_name(text: str) -> str:
    """A game name as text: Smart Citizen's tags and favourite mark taken off
    ("*Drake Cutlass Blue [CRK]" -> "Drake Cutlass Blue")."""
    text = re.sub(r"\s*\[[^\]]*\]", "", text.replace("\\n", " "))
    text = re.sub(r"^\s*\*+", "", text)
    return " ".join(text.split())


def read_names(path: Optional[Path]) -> Dict[str, str]:
    """Ship and place names from the game's text (base.ini), lower-case key -> text;
    empty when the file isn't there."""
    names: Dict[str, str] = {}
    if path is None:
        return names
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = _NAME_KEY_RE.match(line.rstrip("\r\n"))
                if m:
                    names[m.group(1).lower()] = m.group(2)
    except OSError:
        return {}
    return names


@dataclass(frozen=True)
class Place:
    name: str = ""
    system: str = ""
    body: str = ""


def resolve_place(token: str, names: Dict[str, str]) -> Place:
    """A ``Location[...]`` token -> name, star system and body (empty when unknown)."""
    if not token or token.isdigit() or "INVALID" in token:
        return Place()
    t = token.lower()
    m = re.match(r"^RR_JP_(Stanton|Pyro|Nyx|Castra|Magnus|Terra)([A-Za-z]+)$", token)
    if m:
        return Place(m.group(2) + " Gateway", m.group(1))
    system = body = ""
    if m := re.match(r"^rr_(hur|cru|arc|mic)_", t):
        system, body = "Stanton", _STATION_CODES[m.group(1)]
    elif m := re.match(r"^rr_p(\d)_", t):
        system, body = "Pyro", "pyro" + m.group(1)
    elif m := re.match(r"^(stanton|pyro)(\d[a-z]?)_", t):
        system, body = m.group(1).title(), m.group(1) + m.group(2)
    elif re.search(r"(^|_)nyx(_|$|\d)", t):
        system = "Nyx"
    elif "grimhex" in t:
        system, body = "Stanton", "stanton2c"
    elif m := re.search(r"stanton(\d[a-z]?)", t):
        system, body = "Stanton", "stanton" + m.group(1)
    elif m := re.search(r"pyro(\d[a-z]?)", t):
        system, body = "Pyro", "pyro" + m.group(1)
    if t in names:
        name = clean_name(names[t])
    elif t in PLACES:
        name = PLACES[t]
    elif m := re.match(r"^rr_(hur|cru|arc|mic)_l(\d)$", t):
        name = f"{m.group(1).upper()}-L{m.group(2)} station"
    elif m := re.match(r"^rr_p(\d)_l(\d)$", t):
        name = f"Pyro rest stop {m.group(1)}-{m.group(2)}"
    else:
        # a made-up name from the token:
        # "Outpost_PAF_Stanton1b_Ruptura_2" -> "PAF Ruptura (Aberdeen)"
        parts = [p for p in token.split("_") if p and not _DROP_PART.match(p)]
        words = [
            re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", re.sub(r"([a-z])([A-Z])", r"\1 \2", p))
            for p in parts
        ]
        name = " ".join(words).strip()
        if len(name) < 3:
            name = ""
        elif body in BODIES:
            name += f" ({BODIES[body]})"
    return Place(name, system, body)


def resolve_ship(cls: str, names: Dict[str, str]) -> str:
    """A ship's class (``DRAK_Cutlass_Black``) as its name in the game's text,
    else made readable."""
    n = names.get("vehicle_name" + cls.lower())
    if n and clean_name(n):
        return clean_name(n)
    parts = cls.split("_")
    parts[0] = MAKERS.get(parts[0], parts[0])
    return " ".join(parts)


def _stamp(line: str) -> Optional[datetime]:
    m = _STAMP_RE.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class Where:
    """The player's last place, ship, game server and in-game name (thread-safe:
    lines come on the Game.log reader's thread, calls go from another)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loc: Optional[tuple] = None  # (token, at)
        self._near: Optional[tuple] = None  # (name, system, body, at)
        self._ship_cls = ""
        self.shard = ""
        self.handle = ""
        self.in_world = False

    def feed(self, line: str) -> None:
        at = _stamp(line) or datetime.now(timezone.utc)
        with self._lock:
            if "<Join PU>" in line:
                self.in_world = True
                if m := re.search(r"shard\[([A-Za-z0-9_-]{3,80})\]", line):
                    self.shard = m.group(1)
            elif "RequestFrontEnd]" in line:
                self.in_world = False
            elif m := re.search(
                r"<Update Shard Id> New Shard Id: ([A-Za-z0-9_-]{3,80})(?![A-Za-z0-9_-])", line
            ):
                self.shard = m.group(1)
            elif m := re.search(r"User Login Success - Handle\[([^\]\r\n]{1,80})\]", line):
                if HANDLE_RE.match(m.group(1)):
                    self.handle = m.group(1)
            elif m := re.search(r"RequestLocationInventory.*Location\[([^\]]+)\]", line):
                self._loc = (m.group(1), at)
            elif m := re.search(
                r"InvalidateAllTerrainCells> Planet OOC_(Stanton|Pyro|Nyx)_(\d+[a-z]?)_(\w+)", line
            ):
                code = (m.group(1) + m.group(2)).lower()
                self._near = (BODIES.get(code, m.group(3)), m.group(1), code, at)
            elif m := re.search(r"ClearDriver.*'([A-Za-z0-9_]+?)_\d{6,}'", line):
                self._ship_cls = m.group(1)

    def now(self, names: Dict[str, str], now: Optional[datetime] = None) -> dict:
        """The call's fields: system, place, ship, seenMinutes (None when unknown), shard."""
        now = now or datetime.now(timezone.utc)
        with self._lock:
            loc, near, ship_cls, shard = self._loc, self._near, self._ship_cls, self.shard
        system = place = ""
        seen = None
        p = resolve_place(loc[0], names) if loc else None
        if (
            p
            and (p.name or p.system)
            and (not near or near[3] <= loc[1] or (p.body and p.body == near[2]))
        ):
            system, place, seen = p.system or (near[1] if near else ""), p.name, loc[1]
        elif near:
            system, place, seen = near[1], "near " + near[0], near[3]
        out = {
            "system": system,
            "place": place,
            "ship": resolve_ship(ship_cls, names) if ship_cls else "",
            "seenMinutes": None,
            "shard": shard,
        }
        if seen is not None:
            out["seenMinutes"] = max(0, min(24 * 60, int((now - seen).total_seconds() // 60)))
        return out


__all__ = ["Where", "LINE_PATTERN", "read_names", "resolve_place", "resolve_ship", "clean_name"]
