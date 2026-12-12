"""The page's CONTRACTS (``panels.js``: ``list`` and ``ctCard``; the drawer and the COCKPIT card).

A port of Toad Uplink's ``Get-ContractsModel``, ``Get-ContractLine`` and
``Get-ContractCard`` (``member/toad-uplink.ps1``), built from the
``contracts`` module's ``ContractsView`` instead of ``session.json``. Times are
the player's own clock ("9:04 PM"), as Toad showed them.

The model: ``title``, ``sub``, ``state`` (green while a contract is on),
``empty`` (what shows with no rows), ``rows`` (each ``head``, ``line``,
``state``, ``key``, ``chips``, ``meta``, ``next``, ``steps``, ``got``),
``totals`` (``done``, ``failed``, ``rep``, ``bps``), ``blueprints`` and
``pickup`` (newest first), ``note``.
"""

from __future__ import annotations

from datetime import datetime, tzinfo
from typing import Optional

TITLE = "CONTRACTS"
SUB = "this game, from the game log"
MID_DOT = "  ·  "
NOTE = (
    "REP (est.) is what a contract pays in rep, as the app's game text reads it from the "
    "game's files. The game's log has no XP and no rep totals."
)
EMPTY_OFF = "Contracts are switched off (Modules tab)."
EMPTY_NO_GAME = "Your contracts show up here while Star Citizen runs."
EMPTY_NOT_ENGLISH = "Contracts show up here when the game's text is in English."
EMPTY_NONE = "No contracts yet. Accept one in the game: it shows up here."

_ROW_STATE = {"active": "green", "done": "grey", "dropped": "grey", "failed": "red"}
# The zone clock() shows times in: None is the PC's own (tests pin one).
CLOCK_ZONE: Optional[tzinfo] = None
_STEP = {"withdrawn": ("gone", "dropped"), "failed": ("failed", "failed")}


def clock(t: Optional[datetime]) -> str:
    """A log time (UTC) on the player's own clock: "9:04 PM" ('' when there is none)."""
    if t is None:
        return ""
    local = t.astimezone(CLOCK_ZONE)
    return f"{local.hour % 12 or 12}:{local.minute:02d} {'PM' if local.hour >= 12 else 'AM'}"


def contract_line(ct, named: bool) -> str:
    """The second line: the step it is on (or when it was taken), else how and when it
    ended; then its rewards."""
    parts = []
    if ct.state == "active":
        if ct.objective and named:
            parts.append(ct.objective)
        else:
            tm = clock(ct.at)
            parts.append("accepted " + tm if tm else "on it")
    else:
        parts.append(ct.state)
        tm = clock(ct.ended)
        if tm:
            parts.append(tm)
    parts.extend(r for r in ct.rewards if r)
    return MID_DOT.join(parts)


def contract_card(ct) -> dict:
    """The card's extras: key, chips, meta, next, steps and got."""
    active = ct.state == "active"
    chips = []
    if ct.giver:
        chips.append({"t": ct.giver, "st": ""})
    chips.extend({"t": tag, "st": ""} for tag in ct.tags if tag)
    if ct.rep is not None:
        chips.append(
            {"t": ("+" if ct.state == "done" else "") + f"{ct.rep} REP EST.", "st": ""}
        )
    if active:
        if ct.bp == "yes":
            chips.append({"t": "BLUEPRINT ON PAY", "st": ""})
        elif ct.bp == "maybe":
            chips.append({"t": "BLUEPRINT MAYBE", "st": ""})
        if ct.ace == "yes":
            chips.append({"t": "ACE PILOT", "st": "amber"})
        elif ct.ace == "maybe":
            chips.append({"t": "ACE PILOT MAYBE", "st": "amber"})
        if (ct.crew or 0) > 1:
            chips.append({"t": f"{ct.crew} ON IT", "st": ""})
    elif (ct.crew_most or 0) > 1:
        chips.append({"t": f"CREW {ct.crew_most}", "st": ""})
    last_open = max(
        (i for i, s in enumerate(ct.steps) if s.state == "open"), default=-1
    )
    steps = []
    for i, s in enumerate(ct.steps):
        if s.state == "done":
            st, when = "done", clock(s.ended)
        elif s.state == "open":
            st, when = ("now", "now") if i == last_open else ("open", clock(s.at))
        else:
            st, when = _STEP.get(s.state, ("left", ""))
        steps.append({"t": s.text, "st": st, "when": when})
    meta = []
    if active:
        if ct.at:
            meta.append("taken " + clock(ct.at))
    else:
        word = ct.state
        if ct.ended:
            word += " " + clock(ct.ended)
        meta.append(word)
        if ct.ended and ct.ended >= ct.at:
            meta.append(f"took {round((ct.ended - ct.at).total_seconds() / 60)} min")
    if steps:
        done = sum(1 for s in ct.steps if s.state == "done")
        meta.append(f"{done} of {len(steps)} steps done")
    got = [{"t": "Blueprint: " + b, "k": "bp"} for b in ct.blueprints if b]
    got += [
        {"t": f"You earned: {e} (pick it up at home)", "k": "earn"}
        for e in ct.earned
        if e
    ]
    return {
        "key": ct.key,
        "chips": chips,
        "meta": " · ".join(meta),
        "next": ct.objective if active and ct.objective else "",
        "steps": steps,
        "got": got,
    }


def contracts_model(view, on: bool = True) -> dict:
    """The page's ``contracts`` model from a ``contracts.ContractsView`` (None, or *on*
    False: the module is off)."""
    rows, bps, pickup = [], [], []
    n_done = n_failed = rep = 0
    if on and view is not None:
        for ct in view.contracts:
            head = ct.name
            line = contract_line(ct, bool(head))
            if not head:  # (the game names some contracts with nothing)
                head = (
                    ct.objective
                    if ct.objective and ct.state == "active"
                    else "Contract"
                )
            row = {
                "head": head,
                "line": line,
                "state": _ROW_STATE.get(ct.state, "grey"),
            }
            row.update(contract_card(ct))
            rows.append(row)
            if ct.state == "done":
                n_done += 1
                rep += ct.rep or 0
            elif ct.state == "failed":
                n_failed += 1
        for b in view.blueprints:
            if b.name:
                bps.append(
                    {
                        "name": b.name,
                        "from": b.contract or "contract unknown",
                        "when": clock(b.at),
                        "unknown": not b.contract,
                    }
                )
        for e in view.earned:
            if e.name:
                pickup.append({"name": e.name, "from": e.contract, "when": clock(e.at)})
    if not on or view is None:
        empty = EMPTY_OFF
    elif not view.game:
        empty = EMPTY_NO_GAME
    elif view.notices and not view.english:
        empty = EMPTY_NOT_ENGLISH
    else:
        empty = EMPTY_NONE
    totals = (
        {"done": n_done, "failed": n_failed, "rep": rep, "bps": len(bps)}
        if rows
        else None
    )
    return {
        "title": TITLE,
        "sub": SUB,
        "rows": rows,
        "state": "green" if any(r["state"] == "green" for r in rows) else "grey",
        "empty": empty,
        "totals": totals,
        "blueprints": bps[::-1],
        "pickup": pickup[::-1],
        "note": NOTE,
    }


def active_count(model: dict) -> int:
    """How many contracts are on (the CONTRACTS tab's number)."""
    return sum(1 for r in model.get("rows", ()) if r.get("state") == "green")


__all__ = ["contracts_model", "contract_card", "contract_line", "clock", "active_count"]
