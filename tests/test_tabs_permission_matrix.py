"""The overlay tabs' permission matrix (docs/overlay-tabs/spec.md §2, §3, §7):
tier T0..T5 × tab (events, loot, trades, jobs) × scope (all present, the
tab's read scope missing, its write scope missing) × module switch on/off ×
ASOP's ``DESKTOP_TABS`` flag on/off → whether the tab shows, the state each
of its panels draws, and whether its write actions show.

Real code throughout, no network: the contract fixtures
(``tests/fixtures/asop/tabs``) parsed by the tabs' own parsers, the tiers of
``tests/fixtures/asop/home/me_t*.json`` (``asop_home.parse_me``, Fleet 919
and Night Owls renamed to the tab fixtures' ``g919`` and ``g222``), the
pages' own drawing (``LootPage.set_view``, ``tab_trades.build_model``,
``JobsFeed`` drawing a ``JobsPage``, ``EventsPage.set_view``), the feeds'
write rules (``loot_can_pick``, ``jobs_can_write``, Events' two scopes) and,
for the flag, ``asop_tabs.record`` of ASOP's 404 ``not_enabled`` answer and
the drawer's ``set_tab_server_off``.

Each tab's answer is cut down "as ASOP sends it" to this person (the
website's access rules, §2): Loot and Jobs rows only from servers where they
are a viewer or above with the module on; Events those plus their own
sign-ups anywhere; Trades unchanged (buyer or seller, no role or module
check). The expected side (``expected``) is written from the spec's rules,
not from the app's code.

- T0: signed out. T1: no ASOP server. T2: member on both. T3: viewer on
  Fleet 919, member on Night Owls. T4: as T3, event creator on Fleet 919.
  T5: manager on Fleet 919, viewer on Night Owls.
- "module off" turns Events, Loot and Jobs off on Fleet 919 (Trades has no
  module switch).
- The flag only covers Loot, Trades and Jobs: Events reads the older
  ``/api/desktop/events``, which ``DESKTOP_TABS`` does not switch.
"""

from __future__ import annotations

import copy
import json
from datetime import timedelta
from pathlib import Path
import pytest
from PyQt6.QtCore import QObject

from src.gui import sco_events_page as sep
from src.gui import tab_jobs as tj
from src.gui import tab_loot as tl
from src.gui import tab_trades as tt
from src.utils import asop_events as ev
from src.utils import asop_home as h
from src.utils import asop_tabs as at
from src.utils.asop_link import AsopError

pytestmark = pytest.mark.unit

HOME = Path(__file__).parent / "fixtures" / "asop" / "home"
TABS = Path(__file__).parent / "fixtures" / "asop" / "tabs"
GUILDS = {"111": "g919", "222": "g222"}
READY_EXAMPLE = {"events": "next_op", "loot": "my_turn", "trades": "pending_unread",
                 "jobs": "posted_and_crewing"}
MODULE = {"events": "events", "loot": "loot", "jobs": "jobs", "trades": None}
READ_SCOPE = {name: at.TABS[name].scope for name in at.TAB_ORDER}
# Events signs up with events:write; Loot picks with loot:write, Jobs takes
# and leaves with jobs:write; Trades has no write.
WRITE_SCOPE = {"events": "events:write", "loot": "loot:write", "jobs": "jobs:write",
               "trades": None}
ALL_SCOPES = sorted(set(READ_SCOPE.values()) | {s for s in WRITE_SCOPE.values() if s})
TIERS = ("T0", "T1", "T2", "T3", "T4", "T5")
SCOPES = ("present", "read_missing", "write_missing")
VIEWER_UP = ("viewer", "creator", "manager")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


EXAMPLES = {tab: _load(TABS / f"{tab}.json") for tab in at.TAB_ORDER}


# ── Inputs: who the person is, what ASOP sends them ─────────────────────────


def _me(tier: str, module: str) -> dict:
    me = copy.deepcopy(_load(HOME / f"me_{tier.lower()}.json"))
    for s in me["access"]:
        s["guildId"] = GUILDS[s["guildId"]]
        s["modules"] = {name: not (module == "off" and s["guildId"] == "g919")
                        for name in ("events", "loot", "jobs", "market")}
    return me


def _account(tier: str, tab: str, scope: str):
    if tier == "T0":
        return None
    scopes = list(ALL_SCOPES)
    if scope == "read_missing":
        scopes.remove(READ_SCOPE[tab])
    elif scope == "write_missing" and WRITE_SCOPE[tab]:
        scopes.remove(WRITE_SCOPE[tab])
    return {"token": "asopd_matrix", "username": "Rook", "discordId": "100", "scopes": scopes}


def _seen(me: dict, tab: str) -> set:
    """The servers whose rows ASOP sends for *tab*: viewer or above, module on."""
    return {s["guildId"] for s in me["access"]
            if s["tier"] in VIEWER_UP and s["modules"].get(MODULE[tab], True)}


def _as_asop_sends(tab: str, me: dict, now=None) -> dict:
    data = copy.deepcopy(EXAMPLES[tab][READY_EXAMPLE[tab]]["body"]["data"])
    now = now or ev.CLOCK.now()
    seen = _seen(me, tab)
    if tab == "loot":
        data["drafts"] = [d for d in data["drafts"] if d["guildId"] in seen]
        tags = {d["guildTag"] for d in EXAMPLES["loot"]["my_turn"]["body"]["data"]["drafts"]
                if d["guildId"] in seen}
        data["wins"] = [w for w in data["wins"] if w.get("guildTag") in tags]
        # The fixture's dates are fixed and the tab shows only the last LOOT_WIN_DAYS of
        # wins, so date them from the test's clock (newest first, as ASOP sends them).
        for i, w in enumerate(data["wins"]):
            w["assignedAt"] = (now - timedelta(hours=i + 1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        if data.get("lastOp") and data["lastOp"]["guildId"] not in seen:
            data["lastOp"] = None
        if not seen:
            data["canSeeUndelivered"], data["undelivered"] = False, []
    elif tab == "jobs":
        for key in ("open", "posted", "crewing"):
            data[key] = [j for j in data[key] if j["guildId"] in seen]
    elif tab == "events":
        data["events"] = [e for e in data["events"] if e["guildId"] in seen
                          or e["mine"]["status"] != "none" or e["mine"]["waitlistRole"]]
    return data


# ── The app's real code ─────────────────────────────────────────────────────


def _capture(page) -> dict:
    """Record what each panel is drawn with: (state kind, row specs)."""
    drawn = {}
    original = page.show_panel

    def show_panel(key, state, rows=(), **kw):
        drawn[key] = (state.kind, list(rows))
        return original(key, state, rows, **kw)
    page.show_panel = show_panel
    return drawn


def _loot(account, access, fetch, now):
    page = tl.LootPage()
    drawn = _capture(page)
    can_pick = account is not None and at.loot_can_pick(account)  # LootFeed.can_pick
    page.set_view(tl.LootView(account, access, fetch, now, can_pick))
    writes = any(r.action.startswith(tl.ACT_PICK) for _, rows in drawn.values() for r in rows)
    page.deleteLater()
    return drawn, writes


def _trades(account, access, fetch, now):
    page = tt.TradesPage()
    drawn = _capture(page)
    page.set_model(tt.build_model(account, fetch, now))
    page.deleteLater()
    return drawn, False  # read only (spec §3: no trade writes)


class _Window(QObject):
    """The bits of MainWindow a JobsFeed reads."""

    def __init__(self, account):
        super().__init__()
        self._asop_account = account
        self._sco_overlay = None
        self._close_committed = False


def _jobs(account, access, fetch, now):
    window = _Window(account)
    feed = tj.JobsFeed(window, fetch_worker=lambda *a: None, write_worker=lambda *a: None,
                       access=lambda: access)
    page = tj.JobsPage()
    drawn = _capture(page)
    feed.register(page)   # reads the sign-in; nothing is fetched (no network)
    feed.fetch = fetch
    page._drawn = None
    drawn.clear()
    feed._draw()
    writes = any(r.action.startswith((tj.ROW_TAKE, tj.ROW_LEAVE))
                 for _, rows in drawn.values() for r in rows)
    feed._closed = True
    page.deleteLater()
    return drawn, writes


def _events(account, access, fetch, now):
    page = sep.EventsPage(now=lambda: now, open_url=lambda _u: None)
    drawn = _capture(page)
    data = fetch.data if not fetch.not_enabled else None
    state = ev.view_state(account, fetch.missing_scope, data, fetch.loaded_at, now)
    page.set_view(sep.EventsView(state=state, events=data, loaded_at=fetch.loaded_at,
                                 account=account, access=access))
    roles = any(r.action.startswith(sep.ROLE_ACTION) for _, rows in drawn.values()
                for r in rows)
    buttons = any(b.isVisibleTo(page) and b.isEnabled() for b in (
        page._signup_btn, page._maybe_btn, page._leave_btn, page._leave_line_btn))
    page.deleteLater()
    return drawn, roles or buttons


DRAW = {"events": _events, "loot": _loot, "trades": _trades, "jobs": _jobs}


def actual(qapp, tier, tab, scope, module, flag):
    """(tab shows in the drawer, {panel: state kind}, write actions show)."""
    now = ev.CLOCK.now()
    account = _account(tier, tab, scope)
    me = _me(tier, module) if tier != "T0" else None
    access = h.parse_me(me) if me is not None else None
    fetch = at.TabFetch()
    if account is not None:
        # What ASOP answers the feed's read.
        if flag == "off" and tab != "events":
            outcome, data = at.outcome_of(AsopError(404, "Not enabled", "not_enabled")), None
        elif scope == "read_missing":
            outcome, data = at.outcome_of(AsopError(403, "Sign in again", "missing_scope")), None
        else:
            outcome, data = at.OK, at.TABS[tab].parse(_as_asop_sends(tab, me, now))
        fetch = at.record(fetch, outcome, data, now)
    shows = at.tab_visible(tab, fetch)
    if not shows:
        return False, {}, False
    drawn, writes = DRAW[tab](account, access, fetch, now)
    return True, {k: kind for k, (kind, _rows) in drawn.items()}, writes


# ── The spec's rules (the oracle) ────────────────────────────────────────────


def expected(tier, tab, scope, module, flag):
    """(shows, {panel: kind}, writes) from spec §2-§5 and redesign §1.2/§5."""
    panels = _panels_drawn(tier, tab, module)
    if tier == "T0":
        return True, {p: h.SIGNED_OUT for p in panels}, False
    if flag == "off" and tab != "events":
        return False, {}, False          # 404 not_enabled: the tab is hidden
    needs_both = tab == "events"         # Events has always asked for both scopes
    if scope == "read_missing" or (needs_both and scope == "write_missing"):
        return True, {p: h.NEEDS_SCOPE for p in _panels_drawn("T0", tab, module)}, False
    me = _me(tier, module)
    data = _as_asop_sends(tab, me)
    rows = _oracle_rows(tab, data)
    lockable = tab != "trades"
    any_server = bool(me["access"])
    viewer_on = bool(_seen(me, tab)) if MODULE[tab] else True
    member_on = any(s["modules"].get(MODULE[tab] or "", True) for s in me["access"])
    if lockable and not any_server:
        # Outsider (§3 "locked (T1/T2…)"): locked even beside an own
        # sign-up kept from a server they have since left; nothing to act on.
        return True, {p: h.LOCKED for p in _panels_drawn("T0", tab, module)}, False
    states = {}
    for p in panels:
        if rows.get(p):
            states[p] = h.READY
        elif lockable and not viewer_on and not any(rows.values()) and member_on:
            states[p] = h.LOCKED                 # a role would unlock it
        else:
            states[p] = h.EMPTY
    can_write = scope == "present" and WRITE_SCOPE[tab] is not None
    writes = can_write and _oracle_writable(tab, data)
    return True, states, writes


def _oracle_rows(tab: str, data: dict) -> dict:
    if tab == "loot":
        return {"turn": data["drafts"], "wins": data["wins"],
                "last_op": data["lastOp"]["rows"] if data["lastOp"] else [],
                "undelivered": data["undelivered"] if data["canSeeUndelivered"] else []}
    if tab == "trades":
        return {"incoming": data["incoming"], "outgoing": data["outgoing"]}
    if tab == "jobs":
        return {"open": [j for j in data["open"] if j["canTake"]], "posted": data["posted"],
                "crewing": data["crewing"]}
    nxt = data["events"]
    return {"next": nxt, "roles": [r for e in nxt[:1] for r in e.get("roles", [])]}


def _oracle_writable(tab: str, data: dict) -> bool:
    if tab == "loot":
        return any(d["myTurn"] and d["itemsLeft"] for d in data["drafts"])
    if tab == "jobs":
        return (any(j["canTake"] for j in data["open"])
                or any(j["status"] == "OPEN" and j["mine"] == "crew" for j in data["crewing"]))
    if tab == "events":
        return any(e["canChange"] for e in data["events"])
    return False


def _panels_drawn(tier, tab, module) -> list:
    """The panels each page draws through show_panel for that answer (T0:
    with no answer, so none of the panels only an answer brings)."""
    if tab == "trades":
        return ["incoming", "outgoing"]
    if tab == "jobs":
        return list(at.JOBS_PANELS)
    if tab == "loot":
        if tier == "T0":
            return ["turn", "wins", "last_op"]
        data = _as_asop_sends("loot", _me(tier, module))
        return ["turn", "wins", "last_op"] + (["undelivered"] if data["canSeeUndelivered"]
                                              else [])
    if tier == "T0":
        return ["next"]
    data = _as_asop_sends("events", _me(tier, module))
    return ["next", "roles"] if data["events"] and data["events"][0].get("roles") else ["next"]


# ── The matrix ───────────────────────────────────────────────────────────────

CASES = [(tier, tab, scope, module, flag)
         for tier in TIERS for tab in at.TAB_ORDER for scope in SCOPES
         for module in ("on", "off") for flag in ("on", "off")]


@pytest.fixture(autouse=True)
def clock():
    ev.CLOCK.reset()
    yield
    ev.CLOCK.reset()


def test_the_matrix_is_whole():
    assert len(CASES) == 6 * 4 * 3 * 2 * 2 == 288


@pytest.mark.parametrize("tier, tab, scope, module, flag", CASES)
def test_matrix(qapp, tier, tab, scope, module, flag):
    assert actual(qapp, tier, tab, scope, module, flag) == expected(
        tier, tab, scope, module, flag)


# ── Rows the matrix does not name, checked once ─────────────────────────────


def test_jobs_open_shows_only_takeable_jobs_from_visible_servers(qapp):
    """T3 on Fleet 919 sees j1 and j2 to take; j3 (canTake false) never."""
    shows, states, writes = actual(qapp, "T3", "jobs", "present", "on", "on")
    data = at.parse_jobs_tab(_as_asop_sends("jobs", _me("T3", "on")))
    assert [j.id for j in at.jobs_rows(data, "open", h.parse_me(_me("T3", "on")))] == [
        "j1", "j2"]
    assert shows and states["open"] == h.READY and writes


def test_t2_loot_lock_names_both_servers(qapp):
    me = _me("T2", "on")
    fetch = at.record(at.TabFetch(), at.OK, at.parse_loot_tab(_as_asop_sends("loot", me)),
                      ev.CLOCK.now())
    state = at.tab_panel_state("loot", account=_account("T2", "loot", "present"),
                               access=h.parse_me(me), fetch=fetch, rows=[],
                               now=ev.CLOCK.now(), panel="turn")
    assert state.kind == h.LOCKED
    assert [s.name for s in state.locked] == ["Fleet 919", "Night Owls"]


def test_trades_never_locks_for_an_outsider(qapp):
    shows, states, writes = actual(qapp, "T1", "trades", "present", "on", "on")
    assert shows and set(states.values()) == {h.READY} and not writes


def test_a_tab_switched_off_on_asop_leaves_the_drawer(qapp):
    """The feeds' one call: 404 not_enabled hides the tab through
    set_tab_server_off; the next good answer shows it again in its place."""
    from src.gui.sco_overlay import ScoOverlay
    overlay = ScoOverlay()
    drawer = overlay.drawer
    drawer.set_sections(["home", "events", "loot", "trades", "jobs", "blueprints"])
    for tab in ("loot", "trades", "jobs"):
        off = at.record(at.TabFetch(), at.outcome_of(AsopError(404, "x", "not_enabled")))
        drawer.set_tab_server_off(tab, not at.tab_visible(tab, off))
        assert tab not in drawer.shown_sections()
    for tab in ("loot", "trades", "jobs"):
        drawer.set_tab_server_off(tab, False)   # a new sign-in, or ASOP on again
    assert drawer.shown_sections() == ["home", "events", "loot", "trades", "jobs",
                                       "blueprints"]
    overlay.deleteLater()


def test_stale_and_offline_follow_the_tab_threshold(qapp):
    """Loot goes stale at 5 min, Jobs at 10 (spec §4)."""
    me = _me("T5", "on")
    access = h.parse_me(me)
    for tab, after in (("loot", 300), ("jobs", 600), ("trades", 300)):
        data = at.TABS[tab].parse(_as_asop_sends(tab, me))
        then = ev.CLOCK.now() - timedelta(seconds=after)
        fetch = at.record(at.TabFetch(), at.OK, data, then)
        drawn, _ = DRAW[tab](_account("T5", tab, "present"), access, fetch, ev.CLOCK.now())
        assert h.STALE in {kind for kind, _ in drawn.values()}, tab
