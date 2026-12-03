"""Overlay tabs (Events, Loot, Trades, Jobs): the shared, Qt-free part.

Spec: docs/overlay-tabs/spec.md (source of truth), built on
docs/ui-redesign/03-spec.md (§5 states). The contract is the pinned
docs/overlay-tabs/desktop-tabs.json.

BASE-BRANCH CONTRACT (``tabs/base``). The tab branches build on:

- ``TABS`` / ``TAB_ORDER``: one ``TabSpec`` per tab (path, scope, poll and
  stale rules, parser, whether its page is built).
- ``fetch_tab(tab, token, request)``: one read, the clock learned from
  ``serverNow`` (the ``asop_home._fetch`` pattern).
- ``outcome_of(exc)`` and ``record(fetch, outcome, data, now)``: what a read
  that ended means for the tab's ``TabFetch``.
- ``tab_due(tab, fetch, now, visible)`` and ``poll_s(tab, data)``: when to
  read again (only while the tab or its drawer section shows).
- ``tab_panel_state(tab, ...)``: one panel's ``asop_home.PanelState``, in the
  §5 vocabulary (``asop_home.STATES``), rows capped to the density.
- ``tab_visible(tab, fetch)``: False once ASOP said 404 ``not_enabled``.
- ``hotkey_clash(...)``: the tab hotkeys' clash rule (spec §4).

Each tab branch fills its own parser below (``parse_loot_tab``,
``parse_trades_tab``, ``parse_jobs_tab``) and its ``loot_*`` / ``trades_*`` /
``jobs_*`` row functions, and turns its ``TabSpec.built`` on with its page.

ASOP answers a tab that is switched off on the server (``DESKTOP_TABS``) with
404 ``{code: "not_enabled"}``: the tab is hidden, no new state, and asked
again on the next ``/me`` refresh (``asop_home.POLL_S["me"]``). A token
without the tab's scope gets 403 ``missing_scope`` (needs-scope state), any
401 is the expired state, and a read that fails with an answer cached shows
that answer as stale ("Offline: showing 18:51").
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.utils import asop_events, asop_home
from src.utils.asop_events import AsopClock, parse_events  # noqa: F401 (TABS["events"])
from src.utils.asop_home import (
    EMPTY, ERROR, EXPIRED, LOADING, LOCKED, MAX_ROWS, NEEDS_SCOPE, READY, SIGNED_OUT,
    STALE, T3_VIEWER, Fetch, PanelState,
)

# ── Outcomes of one read (the values workers.py uses, plus not_enabled) ────
OK, SIGNED_OUT_OUTCOME, OFFLINE, FAILED = "ok", "signed_out", "offline", "failed"
NEEDS_PERMISSION = "needs_permission"  # 403 missing_scope
NOT_ENABLED = "not_enabled"            # 404 not_enabled: the tab is hidden
OUTCOMES = (OK, SIGNED_OUT_OUTCOME, OFFLINE, FAILED, NEEDS_PERMISSION, NOT_ENABLED)
NOT_ENABLED_CODE = "not_enabled"

# ── Poll rules (spec §2), seconds ────────────────────────────────────────────
LOOT_HURRY_S = 30          # a draft is on my turn, or two picks or fewer away
LOOT_HURRY_PICKS = 2
# A failed read is tried again sooner, but not on every tick.
RETRY_AFTER_FAIL_S = 30


# ── Parsers: one per tab. Events' exists; the tab branches fill the rest ─────


# ── Loot (tabs/loot): the answer, its rows and the W2 pick ──────────────────
#
# ``GET /api/desktop/loot`` (schema ``LootTab``) answers the Loot tab's four
# questions (spec §1) in order: drafts (is it my turn, what is left), wins
# (7 days), the last op, and what is not delivered (officers only). The pick
# (W2) is ``POST /guilds/{g}/loot/sessions/{s}/pick {itemId}`` with a fresh
# ``Idempotency-Key`` per confirm, behind ``loot:write``.

# The panels, in the order of the questions (spec §1, §4).
LOOT_PANELS = ("turn", "wins", "last_op", "undelivered")
LOOT_WIN_DAYS = 7
# ErrorEnvelope codes a pick can be refused with, each with its own words
# (``tab_loot.refused.<code>``); anything else shows ASOP's own message.
LOOT_REFUSAL_CODES = ("missing_scope", "not_enabled", "not_your_turn", "already_taken",
                      "gone", "rate_limited", "bad_request")
_LOOT_ID_MAX = 64


@dataclass(frozen=True)
class LootItem:
    item_id: str
    name: str
    quantity: int
    quality: Optional[int]


@dataclass(frozen=True)
class LootDraft:
    session_id: str
    guild_id: str
    guild_tag: str
    event_id: str
    event_name: str
    my_turn: bool
    picks_before_me: Optional[int]  # None: not started, or no pick left
    round: int
    total_rounds: int
    items_left_count: int
    items_left: tuple[LootItem, ...]


@dataclass(frozen=True)
class LootWin:
    """One awarded item: a win (``guild_tag``, ``event_name`` set) or a row
    of the last op. ``winner_name`` "" while nobody has it yet."""

    item_name: str
    quantity: int
    winner_id: str
    winner_name: str
    mine: bool
    delivered: Optional[bool]  # only sent to the host's creators and managers
    assigned_at: Optional[datetime]
    guild_tag: str = ""
    event_name: str = ""


@dataclass(frozen=True)
class LootOp:
    session_id: str
    guild_id: str
    guild_tag: str
    event_name: str
    status: str  # OPEN | COMPLETED
    completed_at: Optional[datetime]
    rows: tuple[LootWin, ...]
    more: int
    event_id: str = ""


@dataclass(frozen=True)
class LootUndelivered:
    guild_id: str
    guild_tag: str
    session_id: str
    event_name: str
    item_name: str
    quantity: int
    winner_name: str
    assigned_at: datetime


@dataclass(frozen=True)
class LootTab:
    server_now: datetime
    drafts: tuple[LootDraft, ...]
    wins: tuple[LootWin, ...]
    last_op: Optional[LootOp]
    undelivered: tuple[LootUndelivered, ...]
    can_see_undelivered: bool
    servers_unavailable: bool = False
    hidden_guilds: int = 0


def _loot_id(value) -> str:
    return asop_home._id(value, _LOOT_ID_MAX) or ""


def _loot_count(value, default: int = 0) -> int:
    return asop_events._int(value, default)


def _loot_person(value) -> tuple[str, str]:
    if not isinstance(value, dict):
        return "", ""
    return (asop_home._id(value.get("discordId"), 32) or "",
            asop_events._text(value.get("username"), asop_home.NAME_MAX) or "?")


def _loot_item(raw) -> Optional[LootItem]:
    if not isinstance(raw, dict):
        return None
    item_id, name = _loot_id(raw.get("itemId")), asop_events._text(raw.get("name"))
    if not item_id or not name:
        return None
    quality = raw.get("qualityLevel")
    return LootItem(item_id, name, max(1, _loot_count(raw.get("quantity"), 1)),
                    quality if isinstance(quality, int) and not isinstance(quality, bool)
                    else None)


def _loot_draft(raw) -> Optional[LootDraft]:
    if not isinstance(raw, dict):
        return None
    session, guild = _loot_id(raw.get("sessionId")), asop_home._id(raw.get("guildId"), 32)
    if not session or not guild:
        return None
    before = raw.get("picksBeforeMe")
    items = raw.get("itemsLeft") if isinstance(raw.get("itemsLeft"), list) else ()
    left = tuple(x for x in map(_loot_item, items) if x is not None)
    rounds = max(1, _loot_count(raw.get("totalRounds"), 1))
    return LootDraft(
        session_id=session, guild_id=guild,
        guild_tag=asop_events._text(raw.get("guildTag"), asop_home.NAME_MAX),
        event_id=_loot_id(raw.get("eventId")),
        event_name=asop_events._text(raw.get("eventName"), asop_events.NAME_MAX),
        my_turn=raw.get("myTurn") is True,
        picks_before_me=before if isinstance(before, int) and not isinstance(before, bool)
        and before >= 0 else None,
        round=min(max(1, _loot_count(raw.get("round"), 1)), rounds),
        total_rounds=rounds,
        items_left_count=max(len(left), _loot_count(raw.get("itemsLeftCount"))),
        items_left=left,
    )


def _loot_win(raw) -> Optional[LootWin]:
    if not isinstance(raw, dict):
        return None
    name = asop_events._text(raw.get("itemName"), asop_events.NAME_MAX)
    if not name:
        return None
    winner_id, winner_name = _loot_person(raw.get("winner"))
    return LootWin(
        item_name=name, quantity=max(1, _loot_count(raw.get("quantity"), 1)),
        winner_id=winner_id, winner_name=winner_name, mine=raw.get("mine") is True,
        delivered=asop_home._bool(raw.get("delivered")),
        assigned_at=asop_events._when(raw.get("assignedAt")),
        guild_tag=asop_events._text(raw.get("guildTag"), asop_home.NAME_MAX),
        event_name=asop_events._text(raw.get("eventName"), asop_events.NAME_MAX),
    )


def _loot_op(raw) -> Optional[LootOp]:
    if not isinstance(raw, dict):
        return None
    session, guild = _loot_id(raw.get("sessionId")), asop_home._id(raw.get("guildId"), 32)
    if not session or not guild:
        return None
    rows = raw.get("rows") if isinstance(raw.get("rows"), list) else ()
    return LootOp(
        session_id=session, guild_id=guild,
        guild_tag=asop_events._text(raw.get("guildTag"), asop_home.NAME_MAX),
        event_name=asop_events._text(raw.get("eventName"), asop_events.NAME_MAX),
        status="COMPLETED" if raw.get("status") == "COMPLETED" else "OPEN",
        completed_at=asop_events._when(raw.get("completedAt")),
        rows=tuple(x for x in map(_loot_win, rows) if x is not None),
        more=_loot_count(raw.get("more")),
        event_id=_loot_id(raw.get("eventId")),
    )


def _loot_undelivered(raw) -> Optional[LootUndelivered]:
    if not isinstance(raw, dict):
        return None
    name = asop_events._text(raw.get("itemName"), asop_events.NAME_MAX)
    at = asop_events._when(raw.get("assignedAt"))
    guild = asop_home._id(raw.get("guildId"), 32)
    if not name or at is None or not guild:
        return None
    return LootUndelivered(
        guild_id=guild, guild_tag=asop_events._text(raw.get("guildTag"), asop_home.NAME_MAX),
        session_id=_loot_id(raw.get("sessionId")),
        event_name=asop_events._text(raw.get("eventName"), asop_events.NAME_MAX),
        item_name=name, quantity=max(1, _loot_count(raw.get("quantity"), 1)),
        winner_name=_loot_person(raw.get("winner"))[1], assigned_at=at,
    )


def _loot_list(data: dict, key: str, parse) -> tuple:
    raw = data.get(key)
    return tuple(x for x in map(parse, raw) if x is not None) if isinstance(raw, list) else ()


def parse_loot_tab(data) -> Optional[LootTab]:
    """``GET /api/desktop/loot``'s ``data`` (schema ``LootTab``) as a
    ``LootTab``, or None when it is not one (no ``serverNow``). Malformed
    rows are left out, as ``asop_events.parse_events`` does. What is not
    delivered is dropped unless ``canSeeUndelivered`` (ASOP's officer rule)."""
    if not isinstance(data, dict):
        return None
    server_now = asop_events._when(data.get("serverNow"))
    if server_now is None:
        return None
    can_see = data.get("canSeeUndelivered") is True
    return LootTab(
        server_now=server_now,
        drafts=_loot_list(data, "drafts", _loot_draft),
        wins=_loot_list(data, "wins", _loot_win),
        last_op=_loot_op(data.get("lastOp")),
        undelivered=_loot_list(data, "undelivered", _loot_undelivered) if can_see else (),
        can_see_undelivered=can_see,
        servers_unavailable=data.get("serversUnavailable") is True,
        hidden_guilds=asop_home._hidden(data.get("hiddenGuilds")),
    )


def loot_panels(tab: Optional[LootTab]) -> tuple[str, ...]:
    """The panels the Loot tab shows, in question order: Not delivered only
    when ASOP said the reader can see it (``canSeeUndelivered``)."""
    if tab is not None and tab.can_see_undelivered:
        return LOOT_PANELS
    return LOOT_PANELS[:-1]


def loot_drafts(tab: LootTab) -> list[LootDraft]:
    """My turn first, then by picks before me (not started or no pick left
    last), then by event name."""
    def key(d: LootDraft):
        before = d.picks_before_me
        return (not d.my_turn, before is None, before or 0, d.event_name.casefold())
    return sorted(tab.drafts, key=key)


def loot_turn_draft(tab: Optional[LootTab]) -> Optional[LootDraft]:
    """The first draft on my turn with something left to pick, or None."""
    if tab is None:
        return None
    return next((d for d in loot_drafts(tab) if d.my_turn and d.items_left), None)


def loot_wins(tab: LootTab, now: datetime) -> list[LootWin]:
    """My wins of the last ``LOOT_WIN_DAYS`` days, newest first."""
    since = now - timedelta(days=LOOT_WIN_DAYS)
    keep = [w for w in tab.wins if w.assigned_at is None or w.assigned_at >= since]
    return sorted(keep, key=lambda w: w.assigned_at or now, reverse=True)


def loot_op_rows(tab: LootTab) -> list[LootWin]:
    """The last op's rows, mine first (otherwise as ASOP sent them)."""
    if tab.last_op is None:
        return []
    return sorted(tab.last_op.rows, key=lambda r: not r.mine)


def loot_undelivered(tab: LootTab) -> list[LootUndelivered]:
    """What is not delivered, oldest first; empty unless the reader may see it."""
    if not tab.can_see_undelivered:
        return []
    return sorted(tab.undelivered, key=lambda u: u.assigned_at)


def loot_can_pick(account) -> bool:
    """Whether the sign-in carries the pick's scope (``loot:write``)."""
    return asop_home.has_scope(account, WRITE_SCOPE["loot"])


def loot_pick_path(draft: LootDraft) -> str:
    """The W2 route for *draft*, built from its ids (never a path ASOP sent)."""
    from urllib.parse import quote
    return (f"/guilds/{quote(draft.guild_id, safe='')}/loot/sessions/"
            f"{quote(draft.session_id, safe='')}/pick")


def loot_web_path(guild_id: str, session_id: str, event_id: str = "") -> str:
    """The website's page for a draft's or an op's loot, from its ids,
    escaped as the pick route is: the event's loot page when the session
    belongs to an event, else the session's own page (under ``/dashboard``)."""
    from urllib.parse import quote
    guild = quote(guild_id, safe="")
    if event_id:
        return f"/servers/{guild}/events/{quote(event_id, safe='')}/loot"
    return f"/servers/{guild}/loot/sessions/{quote(session_id, safe='')}"


def loot_overflow(tab: Optional[LootTab], panel: str) -> int:
    """Rows ASOP itself left out of *panel* (beyond what it sent): the
    items left past ``itemsLeft`` in drafts on my turn, the last op's
    ``more``. Added to the page's own "+N more"."""
    if tab is None:
        return 0
    if panel == "turn":
        return sum(max(0, d.items_left_count - len(d.items_left))
                   for d in tab.drafts if d.my_turn)
    if panel == "last_op" and tab.last_op is not None:
        return tab.last_op.more
    return 0


@dataclass(frozen=True)
class LootPickResult:
    """What a pick came back with: ``ok`` and ASOP's ``audit_ref``, or the
    refusal's ``code`` (``LOOT_REFUSAL_CODES``, "" for none) and message."""

    ok: bool
    audit_ref: str = ""
    code: str = ""
    message: str = ""
    status: int = 0


def loot_pick(token: str, request, draft: LootDraft, item_id: str,
              idempotency_key: str) -> LootPickResult:
    """W2: pick *item_id* for myself on my turn in *draft*. Sends the
    confirm's *idempotency_key*; a repeat answers ASOP's stored result.

    A refusal (an ``ErrorEnvelope``) comes back as a result with its code;
    a 401 (``AsopSignedOut``) and a failure to reach ASOP (status 0) raise,
    as ``fetch_tab`` does."""
    from src.utils import asop_link
    try:
        data = request("POST", loot_pick_path(draft), token=token, body={"itemId": item_id},
                       headers={"Idempotency-Key": idempotency_key})
    except asop_link.AsopSignedOut:
        raise
    except asop_link.AsopError as exc:
        if exc.status == 0:
            raise
        code = exc.code if exc.code in LOOT_REFUSAL_CODES else ""
        return LootPickResult(False, code=code, message=str(exc), status=exc.status)
    ref = data.get("auditRef") if isinstance(data, dict) else None
    return LootPickResult(True, audit_ref=asop_events._text(ref, 40))


# ── Trades (tabs/trades): read only, buyer or seller, no locked state ──────

TRADE_PENDING = "PENDING"
TRADE_STATUSES = (TRADE_PENDING, "ACCEPTED", "DECLINED", "CANCELLED")
TRADES_LIST_MAX = 20     # the contract's maxItems per list


@dataclass(frozen=True)
class Trade:
    """One ``TradeRow``: a request on the reader's listing (incoming) or one
    the reader made (outgoing). Message text is never sent, only counts."""

    trade_id: str
    guild_id: str
    item_name: str
    quantity: float
    other_id: str
    other_name: str          # the buyer (incoming) or the seller (outgoing)
    status: str              # TRADE_STATUSES
    updated_at: datetime
    unread: int              # messages the reader has not read
    last_message_at: Optional[datetime]
    web_url: Optional[str]   # only an ASOP or Discord link, else None (never opened)

    @property
    def pending(self) -> bool:
        return self.status == TRADE_PENDING


@dataclass(frozen=True)
class TradesTab:
    server_now: datetime
    incoming: tuple[Trade, ...]
    outgoing: tuple[Trade, ...]
    pending_incoming: int
    unread_total: int
    hidden_guilds: int = 0
    servers_unavailable: bool = False


def _trade(r) -> Optional[Trade]:
    if not isinstance(r, dict):
        return None
    tid, gid = asop_home._id(r.get("tradeId")), asop_home._id(r.get("guildId"), 32)
    item, status = r.get("itemName"), r.get("status")
    updated = asop_events._when(r.get("updatedAt"))
    other = r.get("other") if isinstance(r.get("other"), dict) else {}
    qty = asop_home._number(r.get("quantityRequested"))
    if not (tid and gid and isinstance(item, str) and item.strip() and updated
            and status in TRADE_STATUSES):
        return None
    return Trade(
        trade_id=tid,
        guild_id=gid,
        item_name=asop_events._text(item, asop_events.NAME_MAX),
        quantity=qty if qty is not None and qty > 0 else 0.0,
        other_id=asop_home._id(other.get("discordId"), 32) or "",
        other_name=asop_events._text(other.get("username"), asop_home.NAME_MAX) or "?",
        status=status,
        updated_at=updated,
        unread=asop_events._int(r.get("unread")),
        last_message_at=asop_events._when(r.get("lastMessageAt")),
        web_url=asop_events._url(r.get("webUrl")),
    )


def _trades(raw) -> tuple[Trade, ...]:
    if not isinstance(raw, list):
        return ()
    return tuple(x for x in map(_trade, raw[:TRADES_LIST_MAX]) if x is not None)


def parse_trades_tab(data) -> Optional[TradesTab]:
    """``GET /api/desktop/trades``'s ``data`` (schema ``TradesTab``) as a
    ``TradesTab``, or None when it is not one (no ``serverNow``, or
    ``incoming``/``outgoing`` not lists). Malformed rows are left out."""
    if not isinstance(data, dict):
        return None
    server_now = asop_events._when(data.get("serverNow"))
    if server_now is None or not isinstance(data.get("incoming"), list) \
            or not isinstance(data.get("outgoing"), list):
        return None
    return TradesTab(
        server_now=server_now,
        incoming=_trades(data.get("incoming")),
        outgoing=_trades(data.get("outgoing")),
        pending_incoming=asop_events._int(data.get("pendingIncoming")),
        unread_total=asop_events._int(data.get("unreadTotal")),
        hidden_guilds=asop_home._hidden(data.get("hiddenGuilds")),
        servers_unavailable=data.get("serversUnavailable") is True,
    )


def trades_incoming(tab: Optional[TradesTab]) -> list[Trade]:
    """Requests on the reader's listings (spec §1 question 1): Pending
    first, otherwise in ASOP's order (newest first, as the contract sends
    them). Only Pending moves; nothing is re-sorted by time here."""
    if tab is None:
        return []
    return sorted(tab.incoming, key=lambda x: not x.pending)  # stable: ASOP's order kept


def trades_outgoing(tab: Optional[TradesTab]) -> list[Trade]:
    """The reader's own requests (question 3), in ASOP's order (newest first)."""
    return [] if tab is None else list(tab.outgoing)


def trades_hidden_counts(tab: Optional[TradesTab], shown_incoming: int,
                         shown_outgoing: int) -> tuple[int, int]:
    """(unread messages, Pending requests) the rows on screen do not show:
    *shown_incoming* and *shown_outgoing* rows of each panel are drawn, while
    ``unreadTotal`` and ``pendingIncoming`` count every trade, including those
    past the row cap or past the list's 20."""
    if tab is None:
        return 0, 0
    incoming = trades_incoming(tab)[:shown_incoming]
    rows = incoming + trades_outgoing(tab)[:shown_outgoing]
    unread = tab.unread_total - sum(x.unread for x in rows)
    pending = tab.pending_incoming - sum(1 for x in incoming if x.pending)
    return max(0, unread), max(0, pending)


def trades_panel_url(trades: list[Trade], fallback: str) -> str:
    """Where a panel's "+N more" goes: its first row's own link, else *fallback*."""
    return next((x.web_url for x in trades if x.web_url), fallback)


def trades_web_url(tab: Optional[TradesTab], fallback: str) -> str:
    """Where "Open trades on ASOP" and "+N more" go. The contract has no
    tab-wide link, so: the first row's own link (the listing's server
    Marketplace), Pending requests first, else *fallback* (the dashboard)."""
    return trades_panel_url(trades_incoming(tab) + trades_outgoing(tab), fallback)


def parse_jobs_tab(data):
    """``GET /api/desktop/jobs``'s ``data`` (schema ``JobsTab``) as a
    ``JobsTab``, or None when it is not one (no ``serverNow``). Malformed
    rows are left out, as ``asop_events.parse_events`` does."""
    if not isinstance(data, dict):
        return None
    server_now = asop_events._when(data.get("serverNow"))
    if server_now is None:
        return None

    def rows(key: str) -> tuple:
        raw = data.get(key)
        if not isinstance(raw, list):
            return ()
        return tuple(j for j in map(_job, raw) if j is not None)

    return JobsTab(server_now=server_now, open=rows("open"), posted=rows("posted"),
                   crewing=rows("crewing"),
                   hidden_guilds=asop_home._hidden(data.get("hiddenGuilds")),
                   servers_unavailable=data.get("serversUnavailable") is True)


# ── Jobs (spec §1 Jobs, §3 W1, §4; owned by ``tabs/jobs``) ───────────────────

# The Jobs tab's panels, in spec §1's order: 1 open jobs I can take, 2 my
# posted jobs (who took them, full?), 3 the jobs I crew.
JOBS_PANELS = ("open", "posted", "crewing")
JOB_KINDS = ("HAULING", "ESCORT", "MINING", "SALVAGE", "CRAFTING", "BOUNTY", "MEDICAL", "OTHER")
JOB_STATUSES = ("OPEN", "DONE", "CANCELLED", "EXPIRED")
JOB_MINE = ("poster", "crew", "none")
# W1 (spec §3): the two writes, by the path's last part.
JOB_TAKE, JOB_LEAVE = "take", "leave"
JOB_WRITES = (JOB_TAKE, JOB_LEAVE)
# ASOP's refusal codes for W1 (contract ErrorEnvelope) -> the words shown
# (``tab_jobs.refused.<word>`` in ui.json). A 4xx with no code ASOP knows
# shows ASOP's own words (``JOB_REFUSED_SERVER``, ``refusal_words``); a
# 401 says the session ended (``JOB_REFUSED_EXPIRED``); a 5xx or an answer
# the app can't read says "failed".
JOB_REFUSED_SERVER, JOB_REFUSED_EXPIRED = "server", "expired"
JOB_REFUSALS = {
    "job_full": "job_full", "already_taken": "already_taken", "not_on_crew": "not_on_crew",
    "gone": "gone", "rate_limited": "rate_limited", "missing_scope": "missing_scope",
    "not_enabled": "not_enabled", "bad_request": "bad_request",
}
JOB_TEXT_MAX = 120


@dataclass(frozen=True)
class JobPerson:
    discord_id: str
    username: str


@dataclass(frozen=True)
class Job:
    """One ``JobRow``."""

    id: str
    guild_id: str
    guild_tag: str
    kind: str
    title: str
    reward: str
    location: str
    when_text: str
    slots: int
    taken: int
    poster: JobPerson
    status: str
    expires_at: Optional[datetime]
    created_at: Optional[datetime]
    crew: tuple[JobPerson, ...]
    mine: str
    can_take: bool
    web_url: str

    @property
    def is_open(self) -> bool:
        return self.status == "OPEN"

    @property
    def full(self) -> bool:
        return self.taken >= self.slots


@dataclass(frozen=True)
class JobsTab:
    server_now: datetime
    open: tuple[Job, ...] = ()
    posted: tuple[Job, ...] = ()
    crewing: tuple[Job, ...] = ()
    hidden_guilds: int = 0
    servers_unavailable: bool = False


def _person(p) -> Optional[JobPerson]:
    if not isinstance(p, dict):
        return None
    pid, name = asop_home._id(p.get("discordId"), 32), p.get("username")
    if not pid or not isinstance(name, str) or not name.strip():
        return None
    return JobPerson(pid, asop_events._text(name, asop_home.NAME_MAX))


def _job(r) -> Optional[Job]:
    if not isinstance(r, dict):
        return None
    jid, gid = asop_home._id(r.get("id")), asop_home._id(r.get("guildId"), 32)
    title = asop_events._text(r.get("title"), JOB_TEXT_MAX)
    slots = r.get("slots")
    poster = _person(r.get("poster"))
    status = r.get("status")
    if not (jid and gid and title and poster and status in JOB_STATUSES
            and isinstance(slots, int) and not isinstance(slots, bool) and slots >= 1):
        return None
    crew = r.get("crew")
    kind = r.get("kind") if r.get("kind") in JOB_KINDS else "OTHER"
    mine = r.get("mine") if r.get("mine") in JOB_MINE else "none"
    url = asop_events._url(r.get("webUrl")) or ""
    return Job(
        id=jid, guild_id=gid,
        guild_tag=asop_events._text(r.get("guildTag"), asop_home.EVENT_TAG_MAX),
        kind=kind, title=title,
        reward=asop_events._text(r.get("reward"), JOB_TEXT_MAX),
        location=asop_events._text(r.get("location"), JOB_TEXT_MAX),
        when_text=asop_events._text(r.get("whenText"), JOB_TEXT_MAX),
        slots=slots, taken=asop_events._int(r.get("taken")),
        poster=poster, status=status,
        expires_at=asop_events._when(r.get("expiresAt")),
        created_at=asop_events._when(r.get("createdAt")),
        crew=(tuple(p for p in map(_person, crew) if p is not None)
              if isinstance(crew, list) else ()),
        mine=mine,
        # Take only an OPEN job ASOP says the reader can take (spec §3).
        can_take=r.get("canTake") is True and status == "OPEN",
        web_url=url,
    )


def jobs_fill(job: Job) -> str:
    """The fill as ASOP's website writes it: "1/3" (a word, never colour)."""
    return f"{min(job.taken, job.slots)}/{job.slots}"


def jobs_status_key(job: Job) -> str:
    """The status word's key under ``tab_jobs.status``: "full" for an OPEN
    job with every slot taken, "open", or the closed status ("done",
    "cancelled", "expired")."""
    if job.is_open:
        return "full" if job.full else "open"
    return job.status.lower()


def _job_visible(job: Job, access) -> bool:
    """The app filters again by the tiers ``/me`` gave (redesign §1.2): an
    open job seen through a server where the reader lacks the viewer role
    or the Job Board is off never shows. Unknown access, or a server Discord
    did not list, keeps the row (ASOP already filtered it)."""
    if access is None:
        return True
    server = access.server(job.guild_id)
    if server is None:
        return bool(access.servers_unavailable)
    return server.module_on("jobs") and server.tier >= T3_VIEWER


def jobs_rows(tab: Optional[JobsTab], panel: str, access=None) -> list[Job]:
    """*panel*'s jobs (``JOBS_PANELS``) in the order shown. Open jobs: those
    the reader can take first, newest first as ASOP sent them, filtered by
    the tiers. Posted and crewing are the reader's own rows: OPEN first,
    then closed, as ASOP sent them."""
    if tab is None:
        return []
    assert panel in JOBS_PANELS, panel
    rows = list(getattr(tab, panel))
    if panel == "open":
        # Only jobs the reader can take (ASOP sends only those; the app
        # checks again, and by the tiers /me gave).
        return [j for j in rows if j.can_take and _job_visible(j, access)]
    return sorted(rows, key=lambda j: not j.is_open)


def jobs_can_leave(job: Job) -> bool:
    """Leave is offered on an OPEN job the reader crews."""
    return job.is_open and job.mine == "crew"


def jobs_write_path(action: str, guild_id: str, job_id: str) -> str:
    """W1's path under ``/api/desktop`` (``takeJob`` / ``leaveJob``)."""
    from urllib.parse import quote
    assert action in JOB_WRITES, action
    return f"/guilds/{quote(guild_id, safe='')}/jobs/{quote(job_id, safe='')}/{action}"


def jobs_write(action: str, guild_id: str, job_id: str, token: str, key: str, request):
    """Send W1 with *key* as its ``Idempotency-Key``; ASOP's ``auditRef`` and
    the job as it now is (``Job`` or None). Raises as *request* does
    (``asop_link.AsopError`` with ASOP's ``code``) and ``ValueError`` for an
    answer without an ``auditRef``."""
    data = request("POST", jobs_write_path(action, guild_id, job_id), token=token,
                   headers={"Idempotency-Key": key})
    ref = data.get("auditRef") if isinstance(data, dict) else None
    if not isinstance(ref, str) or not ref.strip():
        raise ValueError("ASOP answered a job write without an auditRef")
    return asop_events._text(ref, 64), _job(data.get("job"))


def jobs_apply(tab: Optional[JobsTab], job: Optional[Job]) -> Optional[JobsTab]:
    """*tab* with *job* (a write's answer) where it now belongs: crewing when
    the reader is on its crew, their posted jobs when they posted it, open
    when they can take it, else gone; in place where it already was, else
    first. The read that follows every write has the last word."""
    if tab is None or job is None:
        return tab
    target = ("crewing" if job.mine == "crew" else "posted" if job.mine == "poster"
              else "open" if job.can_take else "")
    panels = {}
    for panel in JOBS_PANELS:
        rows = list(getattr(tab, panel))
        idx = next((i for i, j in enumerate(rows) if j.id == job.id
                   and j.guild_id == job.guild_id), None)
        if idx is not None and panel == target:
            rows[idx] = job
        elif idx is not None:
            del rows[idx]
        elif panel == target:
            rows.insert(0, job)
        panels[panel] = tuple(rows)
    return replace(tab, **panels)


def jobs_refusal(exc) -> str:
    """The word (``tab_jobs.refused.<word>``) for a write that raised *exc*:
    ASOP's code mapped by ``JOB_REFUSALS``; "offline" when ASOP was not
    reached (a timeout too: the write may have landed); "expired" for a 401;
    "server" for any other 4xx, whose words ``refusal_words`` gives;
    else "failed" (a 5xx, an answer the app can't read)."""
    status = getattr(exc, "status", None)
    code = getattr(exc, "code", "") or ""
    if status == 401:
        return JOB_REFUSED_EXPIRED
    if code in JOB_REFUSALS:
        return JOB_REFUSALS[code]
    if status == 0:
        return "offline"
    if isinstance(status, int) and 400 <= status < 500 and refusal_words(exc):
        return JOB_REFUSED_SERVER
    return "failed"


def refusal_words(exc) -> str:
    """ASOP's own words for a refusal (*exc*, or its text), redacted
    (``asop_link.redact``), on one line and at most ``JOB_TEXT_MAX``
    characters ("" when it sent none). Loot and Jobs both show them."""
    from src.utils.asop_link import redact
    text = " ".join(redact(str(exc)).split())
    if re.fullmatch(r"HTTP \d+", text):
        return ""  # no body: request_json's status line, not ASOP's words
    if len(text) > JOB_TEXT_MAX:
        text = text[:JOB_TEXT_MAX - 1].rstrip() + "…"
    return text


def jobs_more_url(rows) -> str:
    """Where a panel's "+N more" goes: the job board of the one server its
    *rows* come from, or "" (the tab's dashboard link) when they come from
    more than one server or carry no link."""
    guilds = {job.guild_id for job in rows}
    if len(guilds) != 1:
        return ""
    return next((job.web_url for job in rows if job.web_url), "")


def jobs_can_write(account) -> bool:
    """Whether the sign-in holds ``jobs:write`` (a sign-in saved without a
    scope list is let through; ASOP's 403 then says it)."""
    return asop_home.has_scope(account, WRITE_SCOPE["jobs"])


# ── The registry (spec §2, §4) ───────────────────────────────────────────────


@dataclass(frozen=True)
class TabSpec:
    name: str
    path: str                 # under /api/desktop
    scope: str                # read scope; without it: needs_scope
    poll_s: int               # while visible (Loot hurries, see poll_s())
    stale_after_s: int        # spec §4 stale thresholds
    parser: str               # name of this module's parser for the answer
    # Server switch on /me ``access[].modules`` that hides a server from the
    # tab (None: no switch, as Trades). ``asop_home.ServerAccess`` reads
    # events, loot, jobs and market (a missing one reads as on).
    module: Optional[str]
    # Whether the tab has a locked state (T1/T2). Trades has none: buyer or
    # seller only, signed in, no role or module check.
    lockable: bool
    # The tab's page is built: until then its drawer section, switch and
    # hotkey row never show. Each tab branch turns its own on.
    built: bool

    def parse(self, data):
        # Looked up at call time, so a tab branch's parser is the one used.
        return globals()[self.parser](data)


TAB_ORDER = ("events", "loot", "trades", "jobs")
TABS: dict[str, TabSpec] = {
    "events": TabSpec("events", "/events", "events:read", 60, 300, "parse_events",
                      "events", True, True),
    "loot": TabSpec("loot", "/loot", "loot:read", 120, 300, "parse_loot_tab",
                    "loot", True, True),
    "trades": TabSpec("trades", "/trades", "market:read", 60, 300, "parse_trades_tab",
                      None, False, True),
    "jobs": TabSpec("jobs", "/jobs", "jobs:read", 120, 600, "parse_jobs_tab",
                    "jobs", True, True),
}
# Write scopes (spec §3), named once for the tab branches' scope checks.
WRITE_SCOPE = {"loot": "loot:write", "jobs": "jobs:write"}


def is_built(tab: str) -> bool:
    """Whether *tab*'s page exists. Names that are not overlay tabs (home,
    blueprints, ...) count as built: this only gates the four tabs."""
    spec = TABS.get(tab)
    return spec is None or spec.built


def built_tabs() -> tuple[str, ...]:
    return tuple(name for name in TAB_ORDER if TABS[name].built)


# ── Talking to ASOP ──────────────────────────────────────────────────────────


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def fetch_tab(tab: str, token: str, request, clock: AsopClock = asop_events.CLOCK,
              pc_now=_utcnow):
    """``GET /api/desktop/<tab>``, parsed by the tab's parser, *clock*
    learning ASOP's time from ``serverNow``. Raises as *request* does
    (``asop_link.AsopError``, ``AsopSignedOut``), and ``ValueError`` for an
    answer the parser can't read; ``outcome_of`` names each."""
    spec = TABS[tab]
    return asop_home._fetch(spec.path, spec.parse, token, request, clock, pc_now,
                            f"a {tab} tab")


def is_not_enabled(exc) -> bool:
    """ASOP's 404 for a tab switched off on the server (``DESKTOP_TABS``)."""
    return getattr(exc, "status", None) == 404 and getattr(exc, "code", "") == NOT_ENABLED_CODE


def outcome_of(exc) -> str:
    """What a read that raised *exc* means: ``SIGNED_OUT_OUTCOME`` (any 401),
    ``NOT_ENABLED`` (404 not_enabled), ``NEEDS_PERMISSION`` (403
    missing_scope), ``OFFLINE`` (not reached) or ``FAILED``."""
    status = getattr(exc, "status", None)
    if status == 401:
        return SIGNED_OUT_OUTCOME
    if is_not_enabled(exc):
        return NOT_ENABLED
    if asop_events.is_missing_scope(exc):
        return NEEDS_PERMISSION
    return OFFLINE if status == 0 else FAILED


@dataclass
class TabFetch(Fetch):
    """``asop_home.Fetch`` plus what only a tab can hear: switched off on the
    server (hidden), and a 401 (expired)."""

    not_enabled: bool = False
    expired: bool = False


def record(fetch: TabFetch, outcome: str, data=None, now: Optional[datetime] = None) -> TabFetch:
    """*fetch* after a read that ended with *outcome* (``OUTCOMES``) at *now*
    (ASOP's clock). A failed read keeps the cached answer, so the panels show
    it stale ("Offline: showing 18:51"); a refusal drops nothing either."""
    assert outcome in OUTCOMES, outcome
    now = now or asop_events.CLOCK.now()
    out = replace(fetch, in_flight=False, tried_at=now)
    if outcome == OK:
        return replace(out, data=data, loaded_at=now, failed=False, missing_scope=False,
                       not_enabled=False, expired=False)
    if outcome == NOT_ENABLED:
        return replace(out, data=None, loaded_at=None, failed=False, not_enabled=True)
    if outcome == NEEDS_PERMISSION:
        return replace(out, missing_scope=True, not_enabled=False)
    if outcome == SIGNED_OUT_OUTCOME:
        return replace(out, expired=True)
    return replace(out, failed=True, not_enabled=False)


def tab_visible(tab: str, fetch: Optional[TabFetch] = None) -> bool:
    """A tab shows when its page is built and ASOP did not say it is off."""
    return is_built(tab) and not (fetch is not None and fetch.not_enabled)


# ── Polling (spec §2) ────────────────────────────────────────────────────────


def _field(item, attr: str, key: str):
    """A parsed draft's attribute, or the contract's key on a raw dict."""
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, attr, None)


def drafts_need_me(data) -> bool:
    """Whether a Loot answer has a draft on my turn or ``LOOT_HURRY_PICKS``
    picks or fewer away. Reads a parsed answer (``drafts`` of items with
    ``my_turn`` and ``picks_before_me``) or the contract's raw ``data``."""
    drafts = _field(data, "drafts", "drafts") if data is not None else None
    for d in drafts or ():
        if _field(d, "my_turn", "myTurn") is True:
            return True
        before = _field(d, "picks_before_me", "picksBeforeMe")
        if isinstance(before, int) and not isinstance(before, bool) and before <= LOOT_HURRY_PICKS:
            return True
    return False


def poll_s(tab: str, data=None) -> int:
    """How often *tab* is read while it shows: Loot 30 s while a draft has
    my turn or two picks or fewer before me, else 120 s; Trades 60 s; Jobs
    120 s; Events 60 s."""
    if tab == "loot" and drafts_need_me(data):
        return LOOT_HURRY_S
    return TABS[tab].poll_s


def tab_due(tab: str, fetch: TabFetch, now: datetime, visible: bool) -> bool:
    """Whether *tab* should be read at *now*. Only while it (or its drawer
    section) shows; a tab ASOP switched off is asked again after the /me
    interval; a failed read is retried after ``RETRY_AFTER_FAIL_S`` (or the
    poll interval, if shorter)."""
    if fetch.in_flight or fetch.expired:
        return False
    if fetch.not_enabled:
        return (fetch.tried_at is None
                or (now - fetch.tried_at).total_seconds() >= asop_home.POLL_S["me"])
    if not visible:
        return False
    every = poll_s(tab, fetch.data)
    if fetch.failed and fetch.tried_at is not None:
        return (now - fetch.tried_at).total_seconds() >= min(every, RETRY_AFTER_FAIL_S)
    if fetch.loaded_at is None:
        return True
    return (now - fetch.loaded_at).total_seconds() >= every - 1


# ── Panel state (redesign spec §5, the asop_home vocabulary) ─────────────────


def _locked_servers(spec: TabSpec, access) -> tuple[tuple, int]:
    """(servers with the module on whose tier is below viewer, servers
    hidden by the module switch) for a lockable tab."""
    servers = access.servers
    if spec.module in ("events", "loot", "jobs"):
        on = [s for s in servers if s.module_on(spec.module)]
    else:
        on = list(servers)
    locked = tuple(s for s in on if s.tier < T3_VIEWER)
    return locked, len(servers) - len(on)


def tab_panel_state(tab: str, *, account, access, fetch: TabFetch, rows: list,
                    now: datetime, panel: str = "", density: str = "compact",
                    hidden_by_server: int = 0,
                    unavailable_by_server: bool = False) -> PanelState:
    """The state one of *tab*'s panels shows, as ``asop_home.PanelState``
    with ``asop_home.STATES``.

    Same order as ``asop_home.panel_state``: signed out, expired, needs
    scope, Discord busy (no servers known and no own rows), locked (outsider,
    or every server lacks the viewer role, and no own rows; never for
    Trades), then the fetch: loading, error, empty, stale, ready. Stale is the
    tab's own threshold (``TabSpec.stale_after_s``) or a failed read with an
    answer cached (``offline``). Rows are capped to the density
    (``asop_home.MAX_ROWS``) and the rest counted in ``more``.

    *access* is ``asop_home.Access`` from ``/me`` (None while unknown)."""
    spec = TABS[tab]
    name = panel or tab
    if account is None:
        return PanelState(name, EXPIRED if fetch.expired else SIGNED_OUT)
    if fetch.expired:
        return PanelState(name, EXPIRED)
    if fetch.missing_scope or not asop_home.has_scope(account, spec.scope):
        return PanelState(name, NEEDS_SCOPE)
    locked, module_off = (), 0
    unavailable = unavailable_by_server or (access is not None and access.servers_unavailable)
    if spec.lockable and access is not None:
        if access.discord_busy and not rows:
            return PanelState(name, ERROR, discord_busy=True, servers_unavailable=True)
        if not access.servers and not access.servers_unavailable:
            return PanelState(name, LOCKED, outsider=True)
        locked, module_off = _locked_servers(spec, access)
        visible = len(access.servers) - module_off - len(locked)
        if not visible and not rows:
            hidden = max(hidden_by_server, module_off)
            if locked:
                return PanelState(name, LOCKED, locked=locked, hidden=hidden,
                                  servers_unavailable=unavailable)
            return PanelState(name, EMPTY, hidden=hidden, servers_unavailable=unavailable)
    hidden = max(hidden_by_server, module_off)
    if fetch.data is None:
        return PanelState(name, ERROR if fetch.failed else LOADING, locked=locked,
                          hidden=hidden, servers_unavailable=unavailable)
    age = int((now - fetch.loaded_at).total_seconds()) if fetch.loaded_at else None
    limit = MAX_ROWS.get(density, MAX_ROWS["compact"])
    shown = tuple(rows[:limit])
    stale = fetch.failed or (age is not None and age >= spec.stale_after_s)
    common = dict(rows=shown, loaded_at=fetch.loaded_at, age_s=age, offline=fetch.failed,
                  locked=locked, hidden=hidden, more=max(0, len(rows) - limit),
                  servers_unavailable=unavailable)
    if stale:
        return PanelState(name, STALE, **common)
    return PanelState(name, READY if shown else EMPTY, **common)


# ── Writes (spec §3): shared bits only; W1 and W2 are the tab branches' ─────


def new_idempotency_key() -> str:
    """A fresh ``Idempotency-Key`` for one confirmed write (contract pattern
    ``^[A-Za-z0-9-]{8,64}$``)."""
    return str(uuid.uuid4())


# ── Tab hotkeys (spec §4) ────────────────────────────────────────────────────

CLASH_DRAWER = "drawer"
# A tab hotkey the overlay does not hold because it clashes (its problem word).
HOTKEY_CLASH = "clash"


def _same_keys(a: str, b: str) -> bool:
    return bool(a) and bool(b) and a.casefold() == b.casefold()


def hotkey_clash(tab: str, sequence: str, drawer_hotkey: str,
                 tab_hotkeys: dict[str, str]) -> str:
    """What *sequence* for *tab* would clash with: ``CLASH_DRAWER``, another
    tab's name, or "" for none (an empty sequence never clashes). A clash is
    refused in the setting (spec §4)."""
    if not sequence:
        return ""
    if _same_keys(sequence, drawer_hotkey):
        return CLASH_DRAWER
    for other in TAB_ORDER:
        if other != tab and _same_keys(sequence, tab_hotkeys.get(other, "")):
            return other
    return ""


__all__ = [
    "CLASH_DRAWER", "FAILED", "HOTKEY_CLASH", "NEEDS_PERMISSION", "NOT_ENABLED", "OFFLINE",
    "OK", "OUTCOMES",
    "SIGNED_OUT_OUTCOME", "TABS", "TAB_ORDER", "TabFetch", "TabSpec", "WRITE_SCOPE",
    "built_tabs", "drafts_need_me", "fetch_tab", "hotkey_clash", "is_built", "is_not_enabled",
    "new_idempotency_key", "outcome_of", "parse_jobs_tab", "parse_loot_tab", "parse_trades_tab",
    "poll_s", "record", "tab_due", "tab_panel_state", "tab_visible",
    "TRADE_PENDING", "TRADE_STATUSES", "Trade", "TradesTab", "trades_hidden_counts",
    "trades_incoming", "trades_outgoing", "trades_panel_url", "trades_web_url",
]
