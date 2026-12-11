"""The page's FRIENDS ONLINE card (``panels.js``: ``friends``, ``orgBody``) from
ASOP's presence: who from the player's ASOP servers is in game right now.

``players_model`` takes Home's presence rows (``asop_home.player_rows``: only
players sharing, only servers where the reader may look, the reader left out)
and the state of Home's "players" panel. ASOP has no friends list, parties or
blocking yet, so the card shows the org list only, with no Invite or tools.
Sharing your own presence is a choice on the Account page.
"""

from __future__ import annotations

from src.utils import asop_home as h

TITLE = "IN GAME NOW"
EMPTY = "Nobody from your ASOP servers is sharing that they're in game right now."
MAX_PLAYERS = 30

WHY = {
    h.SIGNED_OUT: "Sign in to ASOP (Account) to see who is in game.",
    h.EXPIRED: "Your ASOP sign-in ended. Sign in again (Account).",
    h.NEEDS_SCOPE: "Sign in to ASOP again to see who is in game.",
    h.LOCKED: "None of your servers lets you see who is in game yet.",
    h.LOADING: "Loading who is in game from ASOP...",
    h.ERROR: "ASOP can't be reached right now. Who is in game shows again once it answers.",
}
_STATE = {h.READY: "green", h.EMPTY: "green", h.STALE: "amber", h.LOADING: "grey"}


def _since(minutes: int) -> str:
    hours, mins = divmod(max(0, minutes), 60)
    if hours:
        return f"in game {hours} h {mins} m" if mins else f"in game {hours} h"
    return f"in game {mins} m"


def _player(row: "h.PlayerRow") -> dict:
    p = row.player
    bits = [row.tag, p.rsi_handle if p.rsi_handle != p.username else "", _since(row.minutes)]
    if row.in_my_op:
        bits.append("your next op's server")
    note = " · ".join(b for b in bits if b)
    return {"ref": p.discord_id, "name": p.username, "ally": "", "friend": False,
            "note": note, "party": False, "invites": False}


def players_model(rows, state: str, on: bool = True, sharing: bool = False) -> dict:
    """The ``friends`` model. *rows* are ``asop_home.PlayerRow`` in order;
    *state* is Home's "players" panel state; *sharing* says whether the
    reader shares their own presence."""
    model = {"title": TITLE, "on": on, "can": False, "why": "", "whyKey": "",
             "friends": [], "blocked": [], "inParty": False, "canInvite": False,
             "sharing": sharing, "empty": EMPTY, "state": _STATE.get(state, "red")}
    if not on:
        model.update(why="Who is in game is switched off (Modules tab, Presence).",
                     state="grey")
        return model
    why = WHY.get(state)
    if why is not None:
        model["why"] = why
        return model
    model["can"] = True
    model["friends"] = [_player(r) for r in list(rows)[:MAX_PLAYERS]]
    return model


__all__ = ["players_model", "TITLE", "EMPTY", "MAX_PLAYERS"]
