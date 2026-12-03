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
from datetime import datetime, timezone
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


def parse_loot_tab(data):
    """``GET /api/desktop/loot``'s ``data`` (schema ``LootTab``) as the Loot
    tab's own type, or None when it is not one.

    Owned by the ``tabs/loot`` branch (docs/overlay-tabs/spec.md §6), which
    replaces this stub. The parsed answer must carry ``server_now`` (the
    clock learns from it) and ``drafts``, each with ``my_turn`` and
    ``picks_before_me`` (``poll_s`` reads them)."""
    raise NotImplementedError("parse_loot_tab belongs to the tabs/loot branch")


def parse_trades_tab(data):
    """``GET /api/desktop/trades``'s ``data`` (schema ``TradesTab``), or None.

    Owned by the ``tabs/trades`` branch (docs/overlay-tabs/spec.md §6), which
    replaces this stub. The parsed answer must carry ``server_now``."""
    raise NotImplementedError("parse_trades_tab belongs to the tabs/trades branch")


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
# shows ASOP's own words (``JOB_REFUSED_SERVER``, ``jobs_refusal_text``); a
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
    "server" for any other 4xx, whose words ``jobs_refusal_text`` gives;
    else "failed" (a 5xx, an answer the app can't read)."""
    status = getattr(exc, "status", None)
    code = getattr(exc, "code", "") or ""
    if status == 401:
        return JOB_REFUSED_EXPIRED
    if code in JOB_REFUSALS:
        return JOB_REFUSALS[code]
    if status == 0:
        return "offline"
    if isinstance(status, int) and 400 <= status < 500 and jobs_refusal_text(exc):
        return JOB_REFUSED_SERVER
    return "failed"


def jobs_refusal_text(exc) -> str:
    """ASOP's own words for a refusal, redacted (``asop_link.redact``), on one
    line and at most ``JOB_TEXT_MAX`` characters ("" when it sent none)."""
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
                    "loot", True, False),
    "trades": TabSpec("trades", "/trades", "market:read", 60, 300, "parse_trades_tab",
                      None, False, False),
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
]
