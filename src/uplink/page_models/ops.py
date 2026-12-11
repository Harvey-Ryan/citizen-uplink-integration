"""The page's OPS view (``ops.js``: ``opsList``, ``opCard``) from ASOP's events.

``ops_model`` takes the Events list Smart Citizen already reads
(``asop_events.EventList``) and gives the ``ops`` model: the next 7 days by
day, each op's row and card. ASOP has GOING (yes) and MAYBE; the page's CAN'T
takes the player off the op (``ANSWER_CHANGES``). Roles are picked on ASOP
(the card's "Sign up on ASOP" opens the op's page). Times are the player's own.
"""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo
from typing import Optional

from src.utils import asop_events as ev

DAYS = 7
# The page's answer -> ASOP's change.
ANSWER_CHANGES = {"going": ev.YES, "maybe": ev.MAYBE, "cant": ev.LEAVE}
_YOU = {"yes": "going", "maybe": "maybe"}

WHY = {
    ev.SIGNED_OUT: "Sign in to ASOP (Account) to see your ops.",
    ev.NEEDS_PERMISSION: "Sign in to ASOP again to see your ops.",
    ev.LOADING: "Loading your ops from ASOP...",
    ev.OFFLINE: "ASOP can't be reached right now. Your ops show again once it answers.",
}


def _span(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // 60))
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h} H {m} M"
    return f"{h} H" if h else f"{m} M"


def _day_label(day, today) -> str:
    if day == today:
        return "TODAY"
    if day == today + timedelta(days=1):
        return "TOMORROW"
    return day.strftime("%a %d %b").upper()


def _clock(t: datetime) -> str:
    return t.strftime("%H:%M")


def _op(e: "ev.OverlayEvent", now: datetime, tz: Optional[tzinfo]) -> dict:
    start = e.start.astimezone(tz)
    phase = e.phase_at(now)
    started = phase == "live"
    over = phase == "ended"
    if phase == "cancelled":
        chip, chip_state = "CANCELLED", "grey"
    elif started:
        chip, chip_state = "ON NOW", "green"
    elif phase == "soon":
        chip, chip_state = "SOON", "amber"
    else:
        chip, chip_state = (e.host_tag or ""), "green"
    if started:
        starts = "ON NOW"
    elif over or phase == "cancelled":
        starts = ""
    else:
        starts = "STARTS IN " + _span(e.start - now)
    open_roles = sum(1 for r in e.roles if r.taken < r.count)
    asop_line = (
        f"{len(e.roles)} ROLES · {open_roles} OPEN" if e.roles else "SIGN UP ON ASOP"
    )
    host_line = " · ".join(p for p in (e.host_name, f"{e.yes} GOING") if p)
    return {
        "id": e.id,
        "time": _clock(start),
        "dur": _span(e.end - e.start) if e.end else "",
        "started": started,
        "over": over,
        "title": e.name,
        "kind": "own",
        "chip": chip,
        "chipState": chip_state,
        "chipFill": False,
        "hostLine": host_line,
        "host": e.host_name,
        "where": e.muster_point,
        "ships": "",
        "when": start.strftime("%a %d %b %H:%M").upper(),
        "long": _span(e.end - e.start) if e.end else "",
        "starts": starts,
        "soon": phase == "soon",
        "you": _YOU.get(e.mine.status, ""),
        "going": e.yes,
        "maybe": e.maybe,
        "goingNames": [],
        "maybeNames": [],
        "text": e.briefing_summary,
        "asop": {"url": e.web_url} if e.web_url else None,
        "asopLine": asop_line,
        "canChange": e.can_change,
    }


def ops_model(
    events: "Optional[ev.EventList]",
    state: str,
    now: datetime,
    on: bool = True,
    tz: Optional[tzinfo] = None,
) -> dict:
    """The ``ops`` model. *state* is ``asop_events.view_state``; *tz* the
    player's zone (None: this PC's)."""
    today = now.astimezone(tz).date()
    days = [today + timedelta(days=i) for i in range(DAYS)]
    model = {
        "on": on,
        "title": "OPS",
        "state": "green",
        "canAnswer": False,
        "canJoin": False,  # parties come with chunk 9
        "ops": [],
        "days": [],
        "why": WHY.get(state, ""),
        "selDef": "",
    }
    if state != ev.READY or events is None:
        model["state"] = "grey"
        return model
    shown = [
        e for e in events.events
        if e.start.astimezone(tz).date() in days and e.phase_at(now) != "ended"
    ]
    shown.sort(key=lambda e: e.start)
    model["ops"] = [_op(e, now, tz) for e in shown]
    model["days"] = [
        {
            "label": _day_label(d, today),
            "ids": [e.id for e in shown if e.start.astimezone(tz).date() == d],
        }
        for d in days
    ]
    model["canAnswer"] = any(e.can_change for e in shown)
    mine = ev.next_op(shown, now)
    model["selDef"] = mine.id if mine else ""
    return model


def answer_change(events: "Optional[ev.EventList]", arg) -> Optional[tuple]:
    """The page's ``rsvp`` press (``{"op": id, "answer": going|maybe|cant}``)
    as ``(guild id, event id, change, None)`` for the events worker, or None
    when it names no op it can change. Pressing the answer you already gave
    takes it back."""
    if events is None or not isinstance(arg, dict):
        return None
    op = next((e for e in events.events if e.id == arg.get("op")), None)
    answer = arg.get("answer")
    if op is None or answer not in ANSWER_CHANGES or not op.can_change:
        return None
    change = ANSWER_CHANGES[answer]
    if _YOU.get(op.mine.status) == answer:
        change = ev.LEAVE
    return (op.guild_id, op.id, change, None)


def op_url(events: "Optional[ev.EventList]", arg) -> Optional[str]:
    """The ASOP page of the op the ``asop`` press names."""
    if events is None or not isinstance(arg, dict):
        return None
    op = next((e for e in events.events if e.id == arg.get("op")), None)
    return op.web_url if op else None
