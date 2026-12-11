"""The page's HELP CALLS (``panels.js``: ``calls``, ``beacons``, the strip) and its HELP keys.

Toad Uplink's helper built these (``toad-uplink.ps1``: ``Get-CallsModel``,
the HELP keys) from files its own server wrote. ``calls_model`` builds the
``calls`` model from ``help_calls.HelpView``: other players' open calls on
ASOP, oldest first. ``keys_ui`` is ``S.ui.keys``: which HELP KIND is picked
and whether the player's own call is open.

The call fields the page reads: ``id``, ``name``, ``handle``, ``where``,
``org``, ``ship``, ``kind``, ``down``, ``same`` (on the player's game server:
true, false, or null when either isn't known), ``answered`` (the player said
they're on their way), ``to`` and ``party`` (Toad's SEND TO and parties:
"org" and "" until parties come, chunk 9 part 2).
"""

from __future__ import annotations

from typing import Optional

from src.uplink import help_calls as hc

TITLE = "HELP CALLS"

WHY = {
    hc.SIGNED_OUT: "Help calls need ASOP: sign in on the Account page.",
    hc.NEEDS_SIGN_IN: "Sign in to ASOP again (Account page) to see help calls.",
    hc.SERVER_OFF: "Help calls aren't switched on in ASOP yet.",
    hc.OFFLINE: "ASOP can't be reached right now. Help calls show again once it answers.",
    hc.LOADING: "Loading help calls from ASOP...",
}


def where_text(call) -> str:
    """Toad's ``Format-Where``: the place, then the star system when the place doesn't name it."""
    parts = [p for p in (call.place,) if p]
    if call.system and call.system not in call.place:
        parts.append(call.system)
    return ", ".join(parts) or "place unknown"


def _same(call, shard: str) -> Optional[bool]:
    if not call.shard or not shard:
        return None
    return call.shard == shard


def _row(call, shard: str) -> dict:
    return {
        "id": call.id,
        "name": call.username,
        "handle": call.handle,
        "where": where_text(call),
        "org": call.tags[0] if call.tags else "",
        "ship": call.ship,
        "kind": call.kind,
        "down": False,
        "same": _same(call, shard),
        "answered": call.on_it,
        "to": "org",
        "party": "",
    }


def calls_model(view: Optional["hc.HelpView"], on: bool = True) -> dict:
    if not on:
        return {
            "title": TITLE,
            "sub": "",
            "calls": [],
            "state": "grey",
            "why": "Help calls are switched off (Modules tab).",
            "ht": None,
        }
    if view is None or view.status != hc.READY:
        status = view.status if view is not None else hc.LOADING
        return {
            "title": TITLE,
            "sub": "",
            "calls": [],
            "state": "grey",
            "why": WHY.get(status, WHY[hc.OFFLINE]),
            "ht": None,
        }
    calls = [_row(c, view.shard) for c in view.calls]
    if not calls:
        return {
            "title": TITLE,
            "sub": "all clear: nobody needs help right now",
            "calls": [],
            "state": "green",
            "why": "",
            "ht": None,
        }
    sub = "1 open call" if len(calls) == 1 else f"{len(calls)} open calls"
    return {"title": TITLE, "sub": sub, "calls": calls, "state": "red", "why": "", "ht": None}


KIND_SUB = {
    "": "your help calls ask for any help",
    "medic": "your help calls ask for a medic",
    "backup": "your help calls ask for backup",
    "fuel": "your help calls ask for fuel",
    "mining": "your help calls ask for mining help",
}


def keys_ui(view: Optional["hc.HelpView"], on: bool = True) -> dict:
    if not on or view is None:
        return {
            "title": "HELP",
            "sub": "help calls are off" if not on else "",
            "state": "grey",
            "kind": "",
            "open": False,
        }
    usable = view.status == hc.READY
    sub = view.note or KIND_SUB.get(view.kind, KIND_SUB[""])
    if view.mine is not None:
        sub = view.note or "your help call is open: press HELP CALL again to close it"
    return {
        "title": "HELP",
        "sub": sub,
        "state": "green" if usable else "grey",
        "kind": view.kind,
        "open": view.mine is not None,
    }


__all__ = ["calls_model", "keys_ui", "where_text", "TITLE"]
