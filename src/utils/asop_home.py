"""Home: what the three panels show, worked out without Qt.

Spec: docs/ui-redesign/03-spec.md §1.2 (tiers), §2 (order inside panels),
§5 (panel states), §6 (data). The panels are Events, Loot rolls and In game
now. Events reuse the list MainWindow already reads for the drawer
(``asop_events.EventList``); this module only reads three more answers:

- ``GET /api/desktop/me``: ``access``, one entry per ASOP server the player
  is in, with their tier there and which modules the server has on.
- ``GET /api/desktop/loot/recent?days=7&limit=20`` (scope ``loot:read``).
- ``GET /api/desktop/presence`` (scope ``presence:read``).

Each answer carries ``serversUnavailable``: Discord would not list the
player's servers (or say their roles in some), so rows may be missing. With
no servers at all that is "Discord is busy" (never the outsider message);
with some, a short note on the panel.

ASOP already filters each answer by the website's rules. The app filters
again by the tiers ``/me`` gave, so a row the player may not see never
shows even if a server sends it. Malformed rows are left out, as
``asop_events.parse_events`` does.

Time is ASOP's (``asop_events.CLOCK``). Fetches learn the clock from
``serverNow`` the same way the events fetch does.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from src.gui.ui.tokens import STALE_AFTER_S
from src.utils import asop_events
from src.utils.asop_events import AsopClock, OverlayEvent, _int, _text, _when

PANELS = ("events", "loot", "players")

# ── Tiers (spec §1.2) ────────────────────────────────────────────────────────
T0_SIGNED_OUT, T1_OUTSIDER, T2_MEMBER, T3_VIEWER, T4_ORGANIZER, T5_OFFICER = range(6)
# ASOP's per-server word -> tier.
TIER_OF = {"member": T2_MEMBER, "viewer": T3_VIEWER, "creator": T4_ORGANIZER,
           "manager": T5_OFFICER}
# The role that unlocks each panel on a server (all three need the viewer role).
UNLOCKED_BY = {"events": "viewer", "loot": "viewer", "players": "viewer"}

# ── Scopes and modules ───────────────────────────────────────────────────────
PANEL_SCOPE = {"events": "events:read", "loot": "loot:read", "players": "presence:read"}
PRESENCE_WRITE_SCOPE = "presence:write"
# A server's module switch that hides it from a panel (None: no switch).
PANEL_MODULE = {"events": "events", "loot": "loot", "players": None, "jobs": "jobs",
                "trades": None}

# ── Polling (spec §7) ────────────────────────────────────────────────────────
POLL_S = {"events": 60, "loot": 120, "players": 30, "me": 600}
LOOT_DAYS = 7
LOOT_LIMIT = 20
EVENTS_DAYS = 7
# Rows per panel: comfortable (main window) and compact (overlay drawer).
MAX_ROWS = {"comfortable": 5, "compact": 3}

# ── Panel states (spec §5) ───────────────────────────────────────────────────
LOADING, EMPTY, ERROR, STALE, EXPIRED = "loading", "empty", "error", "stale", "expired"
LOCKED, NEEDS_SCOPE, READY, SIGNED_OUT = "locked", "needs_scope", "ready", "signed_out"
STATES = (LOADING, EMPTY, ERROR, STALE, EXPIRED, LOCKED, NEEDS_SCOPE, READY, SIGNED_OUT)

# Server names and tags share one limit: a tag is ASOP's "ally tag, else the
# name", and /me, loot and presence tags are matched with each other.
NAME_MAX = 100
# asop_events.parse_events cuts an event's hostTag to this many characters.
EVENT_TAG_MAX = 12


def _id(value, limit: int = 100) -> str | None:
    return value[:limit] if isinstance(value, str) and value else None


def _bool(value) -> bool | None:
    return value if isinstance(value, bool) else None


def _hidden(value) -> int:
    """``hiddenGuilds``: a count, or a list of the servers hidden."""
    if isinstance(value, list):
        return len(value)
    return _int(value)


# ── /me access ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ServerAccess:
    guild_id: str
    name: str
    tag: str
    tier: int  # T2_MEMBER .. T5_OFFICER
    events: bool  # module switches on that server
    loot: bool
    jobs: bool = True  # Job Board (jobsEnabled), since the overlay tabs
    market: bool = True  # Exchange (exchangeEnabled); Trades never hides on it

    def module_on(self, panel: str) -> bool:
        module = PANEL_MODULE[panel]
        return True if module is None else bool(getattr(self, module))


@dataclass(frozen=True)
class Access:
    servers: tuple[ServerAccess, ...]
    scopes: tuple[str, ...] = ()
    # Discord couldn't list the player's servers, or say their roles in
    # some: those are not in ``servers``.
    servers_unavailable: bool = False

    @property
    def discord_busy(self) -> bool:
        """No servers known, because Discord would not say (not an outsider)."""
        return not self.servers and self.servers_unavailable

    def server(self, guild_id: str) -> ServerAccess | None:
        return next((s for s in self.servers if s.guild_id == guild_id), None)

    def by_tag(self, tag: str) -> tuple[ServerAccess, ...]:
        return tuple(s for s in self.servers if s.tag and s.tag == tag)


def _server(s) -> ServerAccess | None:
    if not isinstance(s, dict):
        return None
    gid, tier = _id(s.get("guildId"), 32), TIER_OF.get(s.get("tier"))
    if gid is None or tier is None:
        return None
    modules = s.get("modules") if isinstance(s.get("modules"), dict) else {}
    return ServerAccess(
        guild_id=gid,
        name=_text(s.get("name"), NAME_MAX) or gid,
        tag=_text(s.get("tag"), NAME_MAX),
        tier=tier,
        # A missing switch reads as on: ASOP's default for every module, and
        # what an ASOP from before the overlay tabs (no jobs/market) means.
        events=modules.get("events") is not False,
        loot=modules.get("loot") is not False,
        jobs=modules.get("jobs") is not False,
        market=modules.get("market") is not False,
    )


def parse_me(data) -> Access | None:
    """``access`` and ``scopes`` from ``/me``'s data, or None when it isn't
    an answer. Malformed servers are left out."""
    if not isinstance(data, dict):
        return None
    raw = data.get("access")
    servers = tuple(x for x in map(_server, raw) if x is not None) if isinstance(raw, list) else ()
    scopes = tuple(s for s in data.get("scopes") or () if isinstance(s, str)) \
        if isinstance(data.get("scopes"), list) else ()
    return Access(servers, scopes, data.get("serversUnavailable") is True)


def best_tier(account, access: Access | None) -> int:
    """The tier that names the player (spec §1.2): their highest anywhere."""
    if account is None:
        return T0_SIGNED_OUT
    if access is None or not access.servers:
        # Discord busy is not an outsider, but no tier is known either.
        return T1_OUTSIDER
    return max(s.tier for s in access.servers)


@dataclass(frozen=True)
class PanelAccess:
    """Which of the player's servers a panel draws from."""

    visible: tuple[ServerAccess, ...]  # viewer role or better, module on
    locked: tuple[ServerAccess, ...]  # module on, but only the member tier
    module_off: int  # servers hidden because the module is off there

    @property
    def all_locked(self) -> bool:
        return not self.visible


def panel_access(access: Access, panel: str) -> PanelAccess:
    on = [s for s in access.servers if s.module_on(panel)]
    return PanelAccess(
        visible=tuple(s for s in on if s.tier >= T3_VIEWER),
        locked=tuple(s for s in on if s.tier < T3_VIEWER),
        module_off=len(access.servers) - len(on),
    )


def has_scope(account, scope: str) -> bool:
    """Whether the saved sign-in was given *scope*. A sign-in saved without a
    scope list (older ones) is let through: ASOP's 403 says it instead."""
    scopes = account.get("scopes") if isinstance(account, dict) else None
    return not isinstance(scopes, list) or scope in scopes


# ── Loot rolls ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class LootRoll:
    id: str
    guild_id: str
    guild_tag: str
    session_id: str
    event_name: str
    item_name: str
    quantity: int
    method: str
    winner_id: str
    winner_name: str
    roll_value: float | None
    dkp_spent: int | None
    assigned_at: datetime
    delivered: bool | None  # only sent to creators and managers
    mine: bool


@dataclass(frozen=True)
class LootList:
    server_now: datetime
    rolls: tuple[LootRoll, ...]
    hidden_guilds: int = 0
    servers_unavailable: bool = False


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _roll(r) -> LootRoll | None:
    if not isinstance(r, dict):
        return None
    rid, gid, item = _id(r.get("id")), _id(r.get("guildId"), 32), r.get("itemName")
    at = _when(r.get("assignedAt"))
    winner = r.get("winner") if isinstance(r.get("winner"), dict) else None
    if not (rid and gid and isinstance(item, str) and item.strip() and at and winner):
        return None
    dkp = r.get("dkpSpent")
    return LootRoll(
        id=rid,
        guild_id=gid,
        guild_tag=_text(r.get("guildTag"), NAME_MAX),
        session_id=_id(r.get("sessionId")) or "",
        event_name=_text(r.get("eventName"), asop_events.NAME_MAX),
        item_name=_text(item, asop_events.NAME_MAX),
        quantity=max(1, _int(r.get("quantity"), 1)),
        method=_text(r.get("method"), 20),
        winner_id=_id(winner.get("discordId"), 32) or "",
        winner_name=_text(winner.get("username"), NAME_MAX) or "?",
        roll_value=_number(r.get("rollValue")),
        dkp_spent=dkp if isinstance(dkp, int) and not isinstance(dkp, bool) and dkp >= 0 else None,
        assigned_at=at,
        delivered=_bool(r.get("delivered")),
        mine=r.get("mine") is True,
    )


def parse_loot(data) -> LootList | None:
    """The usable rolls from ``/loot/recent``'s data, or None when it isn't a
    list. Malformed rolls are left out."""
    if not isinstance(data, dict):
        return None
    server_now = _when(data.get("serverNow"))
    if server_now is None:
        return None
    raw = data.get("rolls")
    rolls = tuple(x for x in map(_roll, raw) if x is not None) if isinstance(raw, list) else ()
    return LootList(server_now, rolls, _hidden(data.get("hiddenGuilds")),
                    data.get("serversUnavailable") is True)


# ── In game now (presence) ───────────────────────────────────────────────────


@dataclass(frozen=True)
class Player:
    discord_id: str
    username: str
    rsi_handle: str
    guild_tags: tuple[str, ...]
    since: datetime
    last_seen: datetime


@dataclass(frozen=True)
class PresenceList:
    server_now: datetime
    players: tuple[Player, ...]
    hidden_guilds: int = 0
    sharing: bool = False  # what ASOP holds for this player
    in_game: bool = False
    servers_unavailable: bool = False


def _player(p) -> Player | None:
    if not isinstance(p, dict):
        return None
    pid, name = _id(p.get("discordId"), 32), p.get("username")
    seen = _when(p.get("lastSeen"))
    # ASOP sends since: null when it missed the start (an old row): the
    # player is still in game, counted from their last heartbeat.
    since = _when(p.get("since")) or seen
    if not (pid and isinstance(name, str) and name.strip() and seen):
        return None
    tags = p.get("guildTags")
    return Player(
        discord_id=pid,
        username=_text(name, NAME_MAX),
        rsi_handle=_text(p.get("rsiHandle"), 60),
        guild_tags=tuple(_text(t, NAME_MAX) for t in tags if isinstance(t, str) and t.strip())[:10]
        if isinstance(tags, list) else (),
        since=since,
        last_seen=seen,
    )


def parse_presence(data) -> PresenceList | None:
    """The players from ``/presence``'s data, or None when it isn't a list."""
    if not isinstance(data, dict):
        return None
    server_now = _when(data.get("serverNow"))
    if server_now is None:
        return None
    raw = data.get("players")
    players = tuple(x for x in map(_player, raw) if x is not None) if isinstance(raw, list) else ()
    me = data.get("me") if isinstance(data.get("me"), dict) else {}
    return PresenceList(server_now, players, _hidden(data.get("hiddenGuilds")),
                        me.get("sharing") is True, me.get("inGame") is True,
                        data.get("serversUnavailable") is True)


# ── Talking to ASOP ──────────────────────────────────────────────────────────


def _fetch(path: str, parse, token: str, request, clock: AsopClock,
           pc_now, what: str, learn: bool = True):
    sent = pc_now()
    data = request("GET", path, token=token)
    received = pc_now()
    loaded = parse(data)
    if loaded is None:
        raise ValueError(f"ASOP sent {what} the app can't read")
    server_now = getattr(loaded, "server_now", None) or (
        _when(data.get("serverNow")) if isinstance(data, dict) else None)
    if learn and server_now is not None:
        clock.learn(server_now, sent, received)
    return loaded


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def fetch_me(token: str, request, clock: AsopClock = asop_events.CLOCK, pc_now=_utcnow) -> Access:
    """``GET /me``. Raises as *request* does (``asop_link.AsopError``,
    ``AsopSignedOut``), and ``ValueError`` for an answer it can't read."""
    return _fetch("/me", parse_me, token, request, clock, pc_now, "an account")


def fetch_loot(token: str, request, clock: AsopClock = asop_events.CLOCK,
               pc_now=_utcnow) -> LootList:
    """``GET /loot/recent``. A token without ``loot:read`` gets ASOP's 403
    ``missing_scope`` (``asop_events.is_missing_scope``)."""
    return _fetch(f"/loot/recent?days={LOOT_DAYS}&limit={LOOT_LIMIT}", parse_loot, token,
                  request, clock, pc_now, "loot rolls")


def fetch_presence(token: str, request, clock: AsopClock = asop_events.CLOCK,
                   pc_now=_utcnow) -> PresenceList:
    """``GET /presence``. A token without ``presence:read`` gets ASOP's 403
    ``missing_scope``."""
    return _fetch("/presence", parse_presence, token, request, clock, pc_now, "a player list")


FETCHERS = {"me": fetch_me, "loot": fetch_loot, "players": fetch_presence}


# ── Order inside panels (spec §2) ────────────────────────────────────────────


@dataclass(frozen=True)
class EventRow:
    event: OverlayEvent
    live: bool
    minutes: int  # until the start, 0 once started
    fill: str  # "3/4" for organizers and officers, else ""


@dataclass(frozen=True)
class LootRow:
    roll: LootRoll
    you: bool
    not_delivered: bool  # delivered is false (ASOP sends it to creators and managers)
    age_minutes: int


@dataclass(frozen=True)
class PlayerRow:
    player: Player
    tag: str
    in_my_op: bool
    minutes: int  # in game for


def _minutes(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds()) // 60)


def event_rows(events, access: Access | None, now: datetime) -> list[EventRow]:
    """ACTIVE first (live), then upcoming by start, within EVENTS_DAYS.
    Servers the player can't view show only their own sign-ups (ASOP's rule);
    a server with the events module off shows nothing."""
    out = []
    horizon = now + timedelta(days=EVENTS_DAYS)
    for e in events:
        phase = e.phase_at(now)
        if phase not in ("upcoming", "soon", "live") or e.start > horizon:
            continue
        server = access.server(e.guild_id) if access is not None else None
        if access is not None:
            if server is None or not server.events:
                if not e.mine.signed_up:
                    continue
                if server is not None and not server.events:
                    continue
            elif server.tier < T3_VIEWER and not e.mine.signed_up:
                continue
        fill = ""
        if server is not None and server.tier >= T4_ORGANIZER and e.slots:
            fill = f"{e.yes}/{e.slots}"
        out.append(EventRow(e, phase == "live", _minutes(e.start - now), fill))
    out.sort(key=lambda r: (not r.live, r.event.start, r.event.name))
    return out


def loot_rows(rolls, access: Access | None, now: datetime) -> list[LootRow]:
    """Newest first, last LOOT_DAYS days, from servers where the player has
    the viewer role and loot is on. Within the newest session the player's
    own wins come first. "Not delivered" wherever ASOP sent delivered false
    (it sends it only to the host's event creators and managers)."""
    since = now - timedelta(days=LOOT_DAYS)
    keep = []
    for r in rolls:
        if r.assigned_at < since:
            continue
        server = access.server(r.guild_id) if access is not None else None
        # ASOP's rule (viewer role and loot on), whatever the server sent.
        if access is not None and (server is None or not server.loot or server.tier < T3_VIEWER):
            continue
        # ASOP sends delivered only to the host server's event creators and
        # managers (null for everyone else), so a false is shown as it comes.
        keep.append(LootRow(r, r.mine, r.delivered is False, _minutes(now - r.assigned_at)))
    keep.sort(key=lambda x: x.roll.assigned_at, reverse=True)
    if keep:
        newest = keep[0].roll.session_id
        head = [x for x in keep if x.roll.session_id == newest]
        tail = [x for x in keep if x.roll.session_id != newest]
        head.sort(key=lambda x: not x.you)  # stable: newest order kept within each half
        keep = head + tail
    return keep


def player_rows(players, access: Access | None, my_id: str, next_op: OverlayEvent | None,
                now: datetime) -> list[PlayerRow]:
    """Players in game (ASOP sends only fresh heartbeats), those in the
    server of the player's next op first, then the longest in game.

    ASOP's presence carries no roster, so "in my next op" means "in the
    server that hosts my next op" (its tag)."""
    op_tag = next_op.host_tag if next_op is not None else ""
    out = []

    def is_op(tag: str) -> bool:
        # asop_events cuts hostTag at EVENT_TAG_MAX; compare that much.
        return bool(op_tag) and tag[:EVENT_TAG_MAX] == op_tag[:EVENT_TAG_MAX]

    for p in players:
        if p.discord_id == my_id:
            continue
        tags = p.guild_tags
        if access is not None:
            seen = [t for t in tags if any(s.tier >= T3_VIEWER for s in access.by_tag(t))]
            if not seen:
                continue
            tags = tuple(seen)
        mine = next((t for t in tags if is_op(t)), "")
        tag = mine or (tags[0] if tags else "")
        out.append(PlayerRow(p, tag, bool(mine), _minutes(now - p.since)))
    out.sort(key=lambda r: (not r.in_my_op, r.player.since, r.player.username.lower()))
    return out


# ── Panel state (spec §5) ────────────────────────────────────────────────────


@dataclass
class Fetch:
    """What is known of one panel's data: the last answer, when it came (ASOP
    clock), whether the last fetch failed or was refused for a scope, and
    whether one is running."""

    data: object = None
    loaded_at: datetime | None = None
    failed: bool = False
    missing_scope: bool = False
    in_flight: bool = False
    tried_at: datetime | None = None  # when the last fetch ended, ok or not


@dataclass(frozen=True)
class PanelState:
    panel: str
    kind: str  # STATES
    rows: tuple = ()
    loaded_at: datetime | None = None
    age_s: int | None = None
    offline: bool = False  # stale because the last fetch failed
    locked: tuple[ServerAccess, ...] = ()  # servers that need a role (lock or note)
    outsider: bool = False  # T1: none of the player's servers use ASOP
    hidden: int = 0  # servers hidden because the module is off there
    more: int = 0  # rows past what the density shows
    offer_sharing: bool = False  # players: show the opt-in switch
    # Discord would not list the player's servers: with no servers known the
    # panel says "Discord is busy" (kind ERROR); with rows, a note.
    discord_busy: bool = False
    servers_unavailable: bool = False

    @property
    def note_locked(self) -> int:
        """Partial lock: rows show, and this many servers need a role."""
        return len(self.locked) if self.rows else 0


def due(panel: str, fetch: Fetch, now: datetime) -> bool:
    """Whether *panel* (or "me") should be read again at *now*."""
    if fetch.in_flight:
        return False
    if fetch.failed and fetch.tried_at is not None:
        # After a failure try again sooner, but not on every tick.
        if (now - fetch.tried_at).total_seconds() < min(POLL_S[panel], 30):
            return False
        return True
    if fetch.loaded_at is None:
        return True
    return (now - fetch.loaded_at).total_seconds() >= POLL_S[panel] - 1


def panel_state(panel: str, *, account, access: Access | None, fetch: Fetch, rows: list,
                now: datetime, expired: bool = False, sharing: bool = False,
                hidden_by_server: int = 0, density: str = "comfortable",
                unavailable_by_server: bool = False) -> PanelState:
    """The state one panel shows. Order: signed out, expired, needs scope,
    Discord busy (no servers known and no own rows), locked (outsider or
    every server lacks the role and no own rows), then the fetch: loading,
    error, empty, stale, ready.

    *unavailable_by_server* is the panel answer's own ``serversUnavailable``."""
    if account is None:
        return PanelState(panel, EXPIRED if expired else SIGNED_OUT)
    if fetch.missing_scope or not has_scope(account, PANEL_SCOPE[panel]):
        return PanelState(panel, NEEDS_SCOPE)
    pa = panel_access(access, panel) if access is not None else None
    hidden = max(hidden_by_server, pa.module_off if pa else 0)
    unavailable = unavailable_by_server or (access is not None and access.servers_unavailable)
    if access is not None and access.discord_busy and not rows:
        # Not an outsider: Discord would not say which servers they are in.
        return PanelState(panel, ERROR, discord_busy=True, servers_unavailable=True)
    if access is not None and not access.servers and not access.servers_unavailable:
        return PanelState(panel, LOCKED, outsider=True)
    locked = pa.locked if pa else ()
    if pa is not None and pa.all_locked and not rows:
        if locked:
            return PanelState(panel, LOCKED, locked=locked, hidden=hidden,
                              servers_unavailable=unavailable)
        # Every server has this module off: nothing to show, nothing to unlock.
        return PanelState(panel, EMPTY, hidden=hidden,
                          offer_sharing=panel == "players" and not sharing,
                          servers_unavailable=unavailable)
    if fetch.data is None:
        return PanelState(panel, ERROR if fetch.failed else LOADING, locked=locked,
                          hidden=hidden, servers_unavailable=unavailable)
    age = int((now - fetch.loaded_at).total_seconds()) if fetch.loaded_at else None
    limit = MAX_ROWS.get(density, MAX_ROWS["comfortable"])
    shown = tuple(rows[:limit])
    stale = fetch.failed or (age is not None and age >= STALE_AFTER_S[panel])
    common = dict(rows=shown, loaded_at=fetch.loaded_at, age_s=age, offline=fetch.failed,
                  locked=locked, hidden=hidden, more=max(0, len(rows) - limit),
                  offer_sharing=panel == "players" and not sharing,
                  servers_unavailable=unavailable)
    if stale:
        return PanelState(panel, STALE, **common)
    return PanelState(panel, READY if shown else EMPTY, **common)


@dataclass(frozen=True)
class HomeModel:
    """Everything a HomeView draws: the three panels and who is looking."""

    events: PanelState
    loot: PanelState
    players: PanelState
    tier: int = T0_SIGNED_OUT
    username: str = ""
    now: datetime = field(default_factory=_utcnow)
    sharing: bool = False

    def panel(self, name: str) -> PanelState:
        return getattr(self, name)


def build_home(*, account, access: Access | None, events: Fetch, loot: Fetch,
               players: Fetch, now: datetime, expired: bool = False, sharing: bool = False,
               density: str = "comfortable") -> HomeModel:
    """The Home model from what MainWindow knows. ``events.data`` is the
    drawer's ``asop_events.EventList``; ``loot.data`` a ``LootList``;
    ``players.data`` a ``PresenceList``."""
    my_id = str((account or {}).get("discordId") or "")
    ev_list = events.data
    ev_rows = event_rows(ev_list.events, access, now) if ev_list is not None else []
    lt_rows = loot_rows(loot.data.rolls, access, now) if loot.data is not None else []
    nxt = asop_events.next_op(ev_list.events, now) if ev_list is not None else None
    pl_rows = (player_rows(players.data.players, access, my_id, nxt, now)
               if players.data is not None else [])
    common = dict(account=account, access=access, now=now, expired=expired, sharing=sharing,
                  density=density)
    return HomeModel(
        events=panel_state("events", fetch=events, rows=ev_rows,
                           hidden_by_server=ev_list.hidden_servers if ev_list else 0,
                           unavailable_by_server=bool(ev_list and ev_list.servers_unavailable),
                           **common),
        loot=panel_state("loot", fetch=loot, rows=lt_rows,
                         hidden_by_server=loot.data.hidden_guilds if loot.data else 0,
                         unavailable_by_server=bool(loot.data and loot.data.servers_unavailable),
                         **common),
        players=panel_state("players", fetch=players, rows=pl_rows,
                            hidden_by_server=players.data.hidden_guilds if players.data else 0,
                            unavailable_by_server=bool(
                                players.data and players.data.servers_unavailable),
                            **common),
        tier=best_tier(account, access),
        username=str((account or {}).get("username") or ""),
        now=now,
        sharing=sharing,
    )
