"""Parties on ASOP (merge chunk 9 part 2): the answers read and the requests sent.

ASOP's routes (``docs/api/desktop.json``, scopes ``party:read`` / ``party:write``,
off on ASOP unless ``DESKTOP_PARTIES=on``: 404 ``not_enabled``):

- ``GET /party?since=``: your party, asks for you, the beat's pace, and the
  calls, emotes and callouts newer than *since* that reach you.
- ``POST /party`` (new), ``/party/join``, ``/party/leave``, ``/party/end``,
  ``PATCH /party`` (private or open).
- ``PATCH`` / ``DELETE /party/members/<id>``: squad, squad lead, the lead;
  take out.
- ``POST /party/asks/<id>``: answer an invite or a request.
- ``PUT /party/beat``: online or away (and vitals, not sent yet), every
  ``beatMs`` while in a party; answers the state like ``GET``.
- ``POST /party/calls``, ``/party/callouts``.

Writes answer ``{done, state}``. Members' Discord ids stay in memory: the page
gets an opaque ``ref`` for each (``ref_of``), never the id.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

SQUADS = ("A", "B", "C", "D", "E", "F")
EMOTES = ("o7", "gg", "thanks", "hand")
CREW_CALLS = (
    "form-up",
    "on-me",
    "hold",
    "quantum",
    "weapons-free",
    "pirates",
    "toad-down",
    "regroup",
    "head-home",
    "gg",
)
# ASOP's PARTY_CALLOUTS, with Toad Uplink's words (key label, what pops up in the game).
CALLOUTS: Dict[str, Tuple[str, str]] = {
    "form-on-me": ("FORM ON ME", "Get to me and fly in formation."),
    "move-out": ("MOVE OUT", "Go now. Follow the plan."),
    "hold": ("HOLD", "Stop where you are and wait."),
    "weapons-free": ("WEAPONS FREE", "Fire at will on hostiles."),
    "regroup": ("REGROUP", "Break off and come back together."),
    "head-home": ("HEAD HOME", "Op is done. Back to base."),
}
DEFAULT_BEAT_MS = 5_000  # ASOP's PARTY_BEAT_MS (v1.77.1); ASOP's beatMs wins

GET, NEW, JOIN, LEAVE, END, PRIVATE = (
    ("GET", "/party"),
    ("POST", "/party"),
    ("POST", "/party/join"),
    ("POST", "/party/leave"),
    ("POST", "/party/end"),
    ("PATCH", "/party"),
)
BEAT, INVITES, CALLS, CALLOUT = (
    ("PUT", "/party/beat"),
    ("POST", "/party/invites"),
    ("POST", "/party/calls"),
    ("POST", "/party/callouts"),
)


def get_path(since: Optional[int]) -> str:
    return "/party" if since is None else f"/party?since={int(since)}"


def member_path(discord_id: str) -> str:
    return f"/party/members/{discord_id}"


def ask_path(ask_id: str) -> str:
    return f"/party/asks/{ask_id}"


def ref_of(discord_id: str) -> str:
    """What the page knows a member by: a short hash, never the Discord id."""
    return hashlib.sha256(("party:" + discord_id).encode("utf-8")).hexdigest()[:16]


_CODE_CHARS = re.compile(r"[^A-Za-z0-9]")


def normalise_code(typed: str) -> str:
    """A typed party code as ASOP shows it (ABC-DEF), or "" when it isn't 6 letters and numbers."""
    c = _CODE_CHARS.sub("", typed or "").upper()
    return f"{c[:3]}-{c[3:]}" if len(c) == 6 else ""


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def _pct(v) -> int:
    return (
        max(0, min(100, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else -1
    )


@dataclass(frozen=True)
class Member:
    discord_id: str
    name: str
    squad: str
    squad_lead: bool
    leader: bool
    you: bool
    state: str  # online, away, gone
    gone_minutes: Optional[int]
    health: int  # -1 = not known
    oxygen: int
    fuel: int
    help: bool

    @property
    def ref(self) -> str:
        return ref_of(self.discord_id)


@dataclass(frozen=True)
class Party:
    code: str
    private: bool
    you_lead: bool
    lead_squad: str
    max: int
    members: Tuple[Member, ...]


@dataclass(frozen=True)
class Ask:
    id: str
    kind: str  # invite, request, yes, no, out, ended
    from_id: str
    from_name: str


@dataclass(frozen=True)
class Event:
    id: int
    kind: str  # call, emote, callout
    what: str
    from_id: str
    from_name: str
    you: bool
    to_you: bool
    to_id: str
    to_squad: str


@dataclass
class PartyState:
    party: Optional[Party] = None
    asks: List[Ask] = field(default_factory=list)
    beat_ms: int = DEFAULT_BEAT_MS
    events: List[Event] = field(default_factory=list)
    top: int = 0


def _member(row) -> Optional[Member]:
    if not isinstance(row, dict) or not _s(row.get("discordId")):
        return None
    vitals = row.get("vitals") if isinstance(row.get("vitals"), dict) else {}
    squad = _s(row.get("squad"))
    gone = row.get("goneMinutes")
    state = _s(row.get("state"))
    return Member(
        discord_id=row["discordId"],
        name=_s(row.get("username")) or "Someone",
        squad=squad if squad in SQUADS else "",
        squad_lead=row.get("squadLead") is True and squad in SQUADS,
        leader=row.get("leader") is True,
        you=row.get("you") is True,
        state=state if state in ("online", "away", "gone") else "gone",
        gone_minutes=(
            int(gone) if isinstance(gone, (int, float)) and not isinstance(gone, bool) else None
        ),
        health=_pct(vitals.get("health")),
        oxygen=_pct(vitals.get("oxygen")),
        fuel=_pct(vitals.get("fuel")),
        help=row.get("help") is True,
    )


def _party(row) -> Optional[Party]:
    if not isinstance(row, dict) or not _s(row.get("code")):
        return None
    members = tuple(m for m in (_member(r) for r in (row.get("members") or [])) if m is not None)
    lead_squad = _s(row.get("leadSquad"))
    mx = row.get("max")
    return Party(
        code=row["code"],
        private=row.get("private") is True,
        you_lead=row.get("youLead") is True,
        lead_squad=lead_squad if lead_squad in SQUADS else "",
        max=int(mx) if isinstance(mx, int) and mx > 0 else 12,
        members=members,
    )


def _ask(row) -> Optional[Ask]:
    if not isinstance(row, dict) or not _s(row.get("id")):
        return None
    kind = _s(row.get("kind"))
    if kind not in ("invite", "request", "yes", "no", "out", "ended"):
        return None
    return Ask(row["id"], kind, _s(row.get("fromId")), _s(row.get("fromName")) or "Someone")


def _event(row) -> Optional[Event]:
    if not isinstance(row, dict) or not isinstance(row.get("id"), int):
        return None
    kind = _s(row.get("kind"))
    if kind not in ("call", "emote", "callout"):
        return None
    return Event(
        row["id"],
        kind,
        _s(row.get("what")),
        _s(row.get("fromId")),
        _s(row.get("fromName")) or "Someone",
        row.get("you") is True,
        row.get("toYou") is True,
        _s(row.get("toId")),
        _s(row.get("toSquad")),
    )


def parse(data) -> PartyState:
    """``GET /party``'s (or the beat's) ``data``; a write's ``data.state`` too."""
    if isinstance(data, dict) and isinstance(data.get("state"), dict):
        data = data["state"]
    if not isinstance(data, dict):
        return PartyState()
    beat = data.get("beatMs")
    top = data.get("eventsTop")
    return PartyState(
        party=_party(data.get("party")),
        asks=[a for a in (_ask(r) for r in (data.get("asks") or [])) if a is not None],
        beat_ms=int(beat) if isinstance(beat, int) and beat >= 1000 else DEFAULT_BEAT_MS,
        events=[e for e in (_event(r) for r in (data.get("events") or [])) if e is not None],
        top=int(top) if isinstance(top, int) and top >= 0 else 0,
    )


def done_of(data) -> str:
    return _s(data.get("done")) if isinstance(data, dict) else ""


__all__ = [
    "Member",
    "Party",
    "Ask",
    "Event",
    "PartyState",
    "parse",
    "done_of",
    "ref_of",
    "normalise_code",
    "get_path",
    "member_path",
    "ask_path",
    "SQUADS",
    "EMOTES",
    "CREW_CALLS",
    "CALLOUTS",
    "GET",
    "NEW",
    "JOIN",
    "LEAVE",
    "END",
    "PRIVATE",
    "BEAT",
    "INVITES",
    "CALLS",
    "CALLOUT",
]
