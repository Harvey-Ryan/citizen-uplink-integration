"""Help calls on ASOP (merge chunk 9): the answers read and the requests sent.

ASOP's routes (``docs/api/desktop.json``, scopes ``help:read`` / ``help:write``,
off on ASOP unless ``DESKTOP_HELP=on``: 404 ``not_enabled``):

- ``GET /help``: the reader's own open call (``mine``) and the calls they can
  see, open ones first, then ones closed in the last 15 minutes.
- ``POST /help``: open a call (or update the one already open).
- ``PATCH /help``: live updates of the open call.
- ``DELETE /help``: cancel it.
- ``POST /help/<id>/onit``: "on my way".

What a call says about the caller (in-game name, game server) is held only
while the call is open, here as on ASOP: nothing is written to disk or logged.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

KINDS = ("medic", "backup", "fuel", "mining")  # ASOP's HELP_KINDS; "" = any help
SYSTEMS = ("Stanton", "Pyro", "Nyx", "Castra", "Magnus", "Terra")

GET, OPEN, UPDATE, CANCEL = (
    ("GET", "/help"),
    ("POST", "/help"),
    ("PATCH", "/help"),
    ("DELETE", "/help"),
)


def onit_path(call_id: str) -> str:
    return f"/help/{call_id}/onit"


def _s(v) -> str:
    return v if isinstance(v, str) else ""


@dataclass(frozen=True)
class Call:
    id: str
    username: str
    kind: str
    system: str
    place: str
    ship: str
    handle: str
    shard: str
    open: bool
    mine: bool
    on_it: bool  # the reader said they're on their way
    helpers: Tuple[str, ...]
    tags: Tuple[str, ...]


@dataclass
class HelpState:
    mine: Optional[Call] = None
    calls: List[Call] = field(default_factory=list)
    unavailable: bool = False


def _call(row) -> Optional[Call]:
    if not isinstance(row, dict) or not _s(row.get("id")):
        return None
    on_it = row.get("onIt") if isinstance(row.get("onIt"), list) else []
    kind = _s(row.get("kind"))
    return Call(
        id=row["id"],
        username=_s(row.get("username")) or "Someone",
        kind=kind if kind in KINDS else "",
        system=_s(row.get("system")),
        place=_s(row.get("place")),
        ship=_s(row.get("ship")),
        handle=_s(row.get("handle")),
        shard=_s(row.get("shard")),
        open=row.get("closedAt") is None,
        mine=row.get("mine") is True,
        on_it=row.get("imOnIt") is True,
        helpers=tuple(_s(h.get("username")) for h in on_it if isinstance(h, dict)),
        tags=tuple(t for t in (row.get("guildTags") or []) if isinstance(t, str)),
    )


def parse(data) -> HelpState:
    """``GET /help``'s ``data`` (malformed rows left out)."""
    if not isinstance(data, dict):
        return HelpState()
    calls = [c for c in (_call(r) for r in (data.get("calls") or [])) if c is not None]
    return HelpState(
        mine=_call(data.get("mine")),
        calls=calls,
        unavailable=data.get("serversUnavailable") is True,
    )


def open_body(where: dict, kind: str, handle: str, show_name: bool = True) -> dict:
    """``POST /help``'s body from ``Where.now()`` and the player's HELP KIND."""
    body = {
        "kind": kind if kind in KINDS else "",
        "system": where.get("system") if where.get("system") in SYSTEMS else "",
        "place": where.get("place") or "",
        "ship": where.get("ship") or "",
    }
    if where.get("seenMinutes") is not None:
        body["seenMinutes"] = where["seenMinutes"]
    if where.get("shard"):
        body["shard"] = where["shard"]
    if show_name and handle:
        body["handle"] = handle
    elif not show_name:
        body["handle"] = ""  # "" takes it off the call
    return body


def changed_fields(sent: dict, now: dict) -> dict:
    """What a ``PATCH /help`` sends: the place, ship and game server that moved since *sent*."""
    return {
        k: now[k] for k in ("system", "place", "ship", "shard") if now.get(k, "") != sent.get(k, "")
    }


__all__ = [
    "Call",
    "HelpState",
    "parse",
    "open_body",
    "changed_fields",
    "onit_path",
    "KINDS",
    "SYSTEMS",
    "GET",
    "OPEN",
    "UPDATE",
    "CANCEL",
]
