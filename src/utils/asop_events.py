"""ASOP events for the overlay drawer's Events section (Qt-free).

ASOP works the list out when asked (``GET /api/desktop/events``): the events
in the player's ASOP servers that they may see on ASOP's website, plus their
own sign-ups, from about a day ago to a week ahead. Signing up, maybe,
leaving and waitlists go to ``/api/desktop/guilds/<server>/events/<id>/rsvp``
and ``/waitlist``, which run the website's own rules on ASOP.

Time: ASOP sends its own clock with every list (``serverNow``). ``AsopClock``
keeps how far this PC's clock is off from it, and every countdown, phase and
the alert banner's expiry use the corrected time, so a PC clock a few minutes
out doesn't shift them. All maths is on UTC instants; only the drawer turns
them into the player's local time.

Phases follow ASOP's ``eventPhase`` (``packages/shared/src/desktop.ts`` in
ASOP Terminal). ``event_phase`` here is its twin, tested against the same
table (``tests/fixtures/asop/eventPhases.json``): keep the two in step.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

# Mirrors of ASOP's constants (packages/shared/src/desktop.ts).
LEAD = timedelta(minutes=15)  # EVENT_ALERT_LEAD_MS: "soon" and the banner start here
AFTER = timedelta(minutes=5)  # EVENT_ALERT_AFTER_MS: the banner ends here
STALE_LIVE = timedelta(hours=24)  # EVENT_STALE_LIVE_MS
ENDED_KEEP = timedelta(hours=1)  # EVENT_ENDED_KEEP_MS
RESCHEDULE = timedelta(minutes=2)  # EVENT_ALERT_RESCHEDULE_MS

PHASES = ("upcoming", "soon", "live", "ended", "cancelled")
EVENTS_SCOPES = ("events:read", "events:write")

# The card switches to its "starting" layout this long before the start.
STARTING = timedelta(minutes=30)
# A start that moved this much or more is shown as moved, for this long.
MOVED_NOTE = timedelta(hours=24)
# Refresh while the drawer shows the section, and otherwise.
POLL_OPEN_S = 60
POLL_CLOSED_S = 300
# The list is "not updated" after this, and hidden (card greyed) after STALE_HIDE.
STALE_WARN = timedelta(minutes=5)
STALE_HIDE = timedelta(hours=2)
# The Overlay tab warns when the PC clock is off by more than this.
CLOCK_WARN = timedelta(minutes=2)

NAME_MAX = 120
TEXT_MAX = 300


def _when(text) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def _text(value, limit: int = TEXT_MAX) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


# ── Phases (ASOP's eventPhase) ───────────────────────────────────────────────


def event_phase(start: datetime, end: datetime | None, status: str, now: datetime) -> str:
    """Where an event is in its life at *now* (``PHASES``)."""
    if status == "CANCELLED":
        return "cancelled"
    if status in ("ENDED", "COMPLETED"):
        return "ended"
    if end is not None and now >= end:
        return "ended"
    if now >= start:
        return "ended" if end is None and now - start >= STALE_LIVE else "live"
    return "soon" if start - now <= LEAD else "upcoming"


def ended_at(start: datetime, end: datetime | None, bot_ended: datetime | None) -> datetime:
    if end is not None:
        return end
    if bot_ended is not None:
        return bot_ended
    return start + STALE_LIVE


def alert_due(start: datetime, end: datetime | None, status: str, now: datetime) -> bool:
    return event_phase(start, end, status, now) in ("soon", "live") and now < start + AFTER


def keep_on_overlay(start, end, status, bot_ended, now, signed_up: bool) -> bool:
    phase = event_phase(start, end, status, now)
    if phase == "ended":
        return now - ended_at(start, end, bot_ended) < ENDED_KEEP
    if phase == "cancelled":
        return signed_up and now < start + AFTER
    return True


# ── The clock ────────────────────────────────────────────────────────────────


class AsopClock:
    """This PC's clock, corrected by ASOP's. Thread-safe: workers set it,
    the drawer and the banner read it."""

    def __init__(self, now=lambda: datetime.now(timezone.utc)):
        self._now = now
        self._offset = timedelta(0)
        self._known = False
        self._lock = threading.Lock()

    def learn(self, server_now: datetime, sent: datetime, received: datetime) -> None:
        """ASOP said *server_now*; the request left at *sent* and its answer
        came at *received* (both this PC's clock). Half the round trip is
        allowed for."""
        midpoint = sent + (received - sent) / 2
        with self._lock:
            self._offset = server_now - midpoint
            self._known = True

    def now(self) -> datetime:
        with self._lock:
            offset = self._offset
        return self._now() + offset

    @property
    def offset(self) -> timedelta:
        with self._lock:
            return self._offset

    def is_off(self) -> bool:
        """True when ASOP's clock and this PC's differ by more than CLOCK_WARN."""
        with self._lock:
            return self._known and abs(self._offset) > CLOCK_WARN

    def reset(self) -> None:
        with self._lock:
            self._offset = timedelta(0)
            self._known = False


# One clock for the app: the Events section and the alert banner share it.
CLOCK = AsopClock()


# ── The list ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class EventRole:
    key: str
    name: str
    count: int
    taken: int
    waiting: int
    for_me: bool

    @property
    def full(self) -> bool:
        return self.taken >= self.count


@dataclass(frozen=True)
class Mine:
    status: str  # yes | maybe | none
    role: str | None
    role_name: str | None
    waitlist_role: str | None
    waitlist_role_name: str | None
    waitlist_place: int | None

    @property
    def signed_up(self) -> bool:
        return self.status != "none" or self.waitlist_role is not None


@dataclass(frozen=True)
class OverlayEvent:
    id: str
    name: str
    host_name: str
    host_tag: str
    guild_id: str
    start: datetime
    end: datetime | None
    phase: str  # as ASOP said it at server_now
    start_version: str
    muster_point: str
    briefing_summary: str
    vc_names: tuple[str, ...]
    thread_url: str | None
    web_url: str | None
    briefing_url: str | None
    yes: int
    maybe: int
    slots: int | None
    roles: tuple[EventRole, ...]
    mine: Mine
    can_change: bool

    def phase_at(self, now: datetime) -> str:
        """The phase at *now*: ASOP's word for ended and cancelled (it knows
        the status), otherwise worked out from the times."""
        if self.phase in ("ended", "cancelled"):
            return self.phase
        return event_phase(self.start, self.end, "ACTIVE", now)

    def role(self, key: str | None) -> EventRole | None:
        return next((r for r in self.roles if r.key == key), None)


@dataclass(frozen=True)
class EventList:
    server_now: datetime
    events: tuple[OverlayEvent, ...]
    more: int = 0
    hidden_servers: int = 0
    servers_unavailable: bool = False


def _url(value) -> str | None:
    # Only links ASOP or Discord would send; anything else is dropped, never opened.
    if not isinstance(value, str):
        return None
    if value.startswith(("https://discord.com/", "https://asop.f919.org/")):
        return value[:500]
    return None


def _int(value, default: int = 0) -> int:
    return (
        value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else default
    )


def _role(r) -> EventRole | None:
    if (
        not isinstance(r, dict)
        or not isinstance(r.get("key"), str)
        or not isinstance(r.get("name"), str)
    ):
        return None
    return EventRole(
        r["key"][:100],
        _text(r["name"], 60),
        _int(r.get("count")),
        _int(r.get("taken")),
        _int(r.get("waiting")),
        r.get("forMe") is not False,
    )


def _mine(m) -> Mine:
    m = m if isinstance(m, dict) else {}
    status = m.get("status") if m.get("status") in ("yes", "maybe", "none") else "none"
    place = m.get("waitlistPlace")

    def s(key):
        v = m.get(key)
        return v[:100] if isinstance(v, str) and v else None

    return Mine(
        status,
        s("role"),
        s("roleName"),
        s("waitlistRole"),
        s("waitlistRoleName"),
        place if isinstance(place, int) and place > 0 else None,
    )


def _event(e) -> OverlayEvent | None:
    if not isinstance(e, dict):
        return None
    eid, guild, name = e.get("id"), e.get("guildId"), e.get("name")
    start = _when(e.get("startTime"))
    if not (isinstance(eid, str) and isinstance(guild, str) and isinstance(name, str) and start):
        return None
    if e.get("phase") not in PHASES:
        return None
    roles = (
        tuple(r for r in map(_role, e.get("roles") or ()) if r is not None)
        if isinstance(e.get("roles"), list)
        else ()
    )
    vcs = (
        tuple(_text(v, 60) for v in e.get("vcNames") or () if isinstance(v, str))[:10]
        if isinstance(e.get("vcNames"), list)
        else ()
    )
    slots = e.get("slots")
    return OverlayEvent(
        id=eid[:100],
        name=_text(name, NAME_MAX) or "?",
        host_name=_text(e.get("hostName"), 100),
        host_tag=_text(e.get("hostTag"), 12),
        guild_id=guild[:32],
        start=start,
        end=_when(e.get("endTime")),
        phase=e["phase"],
        start_version=str(e.get("startVersion") or ""),
        muster_point=_text(e.get("musterPoint"), 200),
        briefing_summary=_text(e.get("briefingSummary")),
        vc_names=vcs,
        thread_url=_url(e.get("threadUrl")),
        web_url=_url(e.get("webUrl")),
        briefing_url=_url(e.get("briefingUrl")),
        yes=_int(e.get("yes")),
        maybe=_int(e.get("maybe")),
        slots=(
            slots if isinstance(slots, int) and not isinstance(slots, bool) and slots >= 0 else None
        ),
        roles=roles,
        mine=_mine(e.get("mine")),
        can_change=e.get("canChange") is True,
    )


def parse_events(data) -> EventList | None:
    """The usable list from ``/events``' data, or None when it isn't one.
    Malformed events are left out."""
    if not isinstance(data, dict):
        return None
    server_now = _when(data.get("serverNow"))
    if server_now is None:
        return None
    events = (
        tuple(x for x in map(_event, data.get("events") or ()) if x is not None)
        if isinstance(data.get("events"), list)
        else ()
    )
    return EventList(
        server_now,
        events,
        _int(data.get("more")),
        _int(data.get("hiddenServers")),
        data.get("serversUnavailable") is True,
    )


def next_op(events, now: datetime) -> OverlayEvent | None:
    """The card's event: the soonest one the player said yes or maybe to
    (or waits for) that isn't over, live ones first."""
    mine = [
        e for e in events if e.mine.signed_up and e.phase_at(now) in ("upcoming", "soon", "live")
    ]
    return min(mine, key=lambda e: (e.phase_at(now) != "live", e.start), default=None)


# ── Moved events ─────────────────────────────────────────────────────────────


@dataclass
class MovedTracker:
    """Remembers the start each event was first shown with (this device only),
    and says when one has moved by RESCHEDULE or more: "Moved, was 8:00 PM"
    for MOVED_NOTE after the move was seen."""

    _seen: dict[str, datetime] = field(default_factory=dict)
    _moved: dict[str, tuple[datetime, datetime]] = field(
        default_factory=dict
    )  # id -> (was, noticed)

    def update(self, events, now: datetime) -> None:
        for e in events:
            was = self._seen.get(e.id)
            if was is not None and abs(e.start - was) >= RESCHEDULE:
                self._moved[e.id] = (was, now)
            self._seen[e.id] = e.start
        live = {e.id for e in events}
        for gone in [k for k in self._seen if k not in live]:
            self._seen.pop(gone, None)
        for k, (_, noticed) in list(self._moved.items()):
            if now - noticed >= MOVED_NOTE:
                self._moved.pop(k, None)

    def was(self, event_id: str) -> datetime | None:
        hit = self._moved.get(event_id)
        return hit[0] if hit else None


# ── Edge states ──────────────────────────────────────────────────────────────

SIGNED_OUT = "signed_out"
NEEDS_PERMISSION = "needs_permission"
LOADING = "loading"
READY = "ready"
OFFLINE = "offline"  # never loaded, or the last list is older than STALE_HIDE


def has_events_scopes(account) -> bool:
    """Whether the saved sign-in was given the Events scopes. A sign-in saved
    without a scope list is let through, as ``asop_home.has_scope`` does:
    ASOP's 403 ``missing_scope`` says it instead. (Sign-ins never kept their
    list before, so a strict check sent every one of them to "Sign in again".)"""
    scopes = account.get("scopes") if isinstance(account, dict) else None
    return not isinstance(scopes, list) or all(s in scopes for s in EVENTS_SCOPES)


def view_state(
    account,
    missing_scope: bool,
    loaded: EventList | None,
    loaded_at: datetime | None,
    now: datetime,
    failed: bool = False,
) -> str:
    """Which screen the section shows. *failed*: the last fetch did not reach
    ASOP, so with nothing loaded yet the section says offline, not loading."""
    if account is None:
        return SIGNED_OUT
    if missing_scope or not has_events_scopes(account):
        return NEEDS_PERMISSION
    if loaded is None or loaded_at is None:
        return OFFLINE if failed else LOADING
    if now - loaded_at >= STALE_HIDE:
        return OFFLINE
    return READY


def is_stale(loaded_at: datetime | None, now: datetime) -> bool:
    return loaded_at is not None and now - loaded_at >= STALE_WARN


def countdown(start: datetime, now: datetime) -> tuple[int, int, int]:
    """(days, hours, minutes) until *start*, rounded up to the minute; zeros once started."""
    seconds = max(0, int((start - now).total_seconds()))
    minutes = -(-seconds // 60)
    return minutes // 1440, (minutes % 1440) // 60, minutes % 60


# ── Talking to ASOP ──────────────────────────────────────────────────────────

# What the drawer can ask for (``change``).
YES, MAYBE, LEAVE, WAITLIST, LEAVE_WAITLIST = "yes", "maybe", "leave", "waitlist", "leave_waitlist"
CHANGES = (YES, MAYBE, LEAVE, WAITLIST, LEAVE_WAITLIST)
# ASOP's code for a token signed in before the Events tab (403).
MISSING_SCOPE = "missing_scope"


def is_missing_scope(exc) -> bool:
    """True for ASOP's 403 for a token without the events scopes."""
    return getattr(exc, "status", None) == 403 and getattr(exc, "code", "") == MISSING_SCOPE


def fetch_events(
    token: str, request, clock: AsopClock = CLOCK, pc_now=lambda: datetime.now(timezone.utc)
) -> EventList:
    """``GET /events``, teaching *clock* ASOP's time from the answer. Raises
    ``asop_link.AsopError`` (or ``AsopSignedOut``) as *request* does, and
    ``ValueError`` for an answer that is not a list."""
    sent = pc_now()
    data = request("GET", "/events", token=token)
    received = pc_now()
    loaded = parse_events(data)
    if loaded is None:
        raise ValueError("ASOP sent an event list the app can't read")
    clock.learn(loaded.server_now, sent, received)
    return loaded


def change_request(guild_id: str, event_id: str, change: str, role: str | None = None):
    """The ``(method, path, body)`` for *change* (``CHANGES``) on one event.

    ``YES`` with a role key takes that role (no role: Unassigned); ``MAYBE``
    is on the roster without a role; ``LEAVE`` leaves the roster (and any
    waitlist); ``WAITLIST`` joins the line for a full role and
    ``LEAVE_WAITLIST`` leaves it."""
    from urllib.parse import quote

    base = f"/guilds/{quote(guild_id, safe='')}/events/{quote(event_id, safe='')}"
    if change == YES:
        return "PUT", base + "/rsvp", {"role": role}
    if change == MAYBE:
        return "PUT", base + "/rsvp", {"role": None, "tentative": True}
    if change == LEAVE:
        return "DELETE", base + "/rsvp", None
    if change == WAITLIST:
        if not role:
            raise ValueError("a waitlist needs a role")
        return "PUT", base + "/waitlist", {"role": role}
    if change == LEAVE_WAITLIST:
        return "DELETE", base + "/waitlist", None
    raise ValueError(f"unknown change {change!r}")


def send_change(
    token: str, request, guild_id: str, event_id: str, change: str, role: str | None = None
) -> None:
    """Ask ASOP for *change*; raises as *request* does when ASOP refuses."""
    method, path, body = change_request(guild_id, event_id, change, role)
    request(method, path, token=token, body=body)
