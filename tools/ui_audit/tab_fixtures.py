"""Fixture states for the overlay tab pages (docs/overlay-tabs/spec.md §4).

The tab twin of home_fixtures.py: every redesign §5 state each tab page can
reach, built from the contract examples in tests/fixtures/asop/tabs/ (and
the /me examples in tests/fixtures/asop/home/), plus the write states of
Loot and Jobs (a confirm row, a result line, writes switched off on ASOP, a
sign-in without the write scope). Used by the capture script
(capture_tabs.py), the a11y test (tests/test_tabs_a11y.py) and the visual
regression (tests/test_tabs_visual.py), so the three see the same states.

    page = make_page("loot")            # or a drawer's own page
    show(page, "loot", "ready")

Times are pinned to the examples' serverNow (``NOW``); a page that reads
the clock itself (Events) gets ``NOW`` too. Times shown as clock text
("Offline: showing 19:59") follow the process's time zone, so the visual
test pins TZ to UTC.
"""
from __future__ import annotations

import copy
import json
import pathlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
TABS_DIR = ROOT / "tests" / "fixtures" / "asop" / "tabs"
HOME_DIR = ROOT / "tests" / "fixtures" / "asop" / "home"
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
REF = "LP-20261203-7KQ2M9XA4B3T7"
TAB_ORDER = ("events", "loot", "trades", "jobs")

ALL_SCOPES = ["events:read", "events:write", "loot:read", "loot:write", "market:read",
              "jobs:read", "jobs:write"]
ACCOUNT = {"token": "asopd_fixture", "username": "ryan", "discordId": "100000000000000001",
           "scopes": ALL_SCOPES}

# The §5 states every tab reaches, then each tab's own (writes, notes).
COMMON = {
    "ready": "Answered: the rows, newest answer",
    "empty": "Answered, nothing to show (the tab's own empty line)",
    "loading": "First read under way (skeleton rows)",
    "error": "The first read failed; nothing cached",
    "stale": "Answer older than the tab's stale limit (Refresh offered)",
    "offline": "Last read failed, cached answer shown (Offline: showing …)",
    "expired": "ASOP answered 401: the session ended",
    "needs-scope": "The sign-in lacks the tab's read scope",
    "signed-out": "Not signed in",
}
LOCKED = {
    "locked": "T2 member: no viewer role anywhere (names the role that unlocks it)",
    "locked-outsider": "T1: none of the player's servers use ASOP",
}
CASES = {
    "events": {**COMMON, **LOCKED},
    "loot": {**COMMON, **LOCKED,
             "waiting": "A draft open, picks before me (no Pick yet)",
             "confirm": "Pick pressed: the confirm row names the item",
             "picked": "Pick confirmed: Picked. Ref …",
             "refused": "Pick refused: ASOP's reason in words",
             "writes-off": "ASOP refused a pick as not_enabled: Pick dropped, quiet line",
             "no-write-scope": "Sign-in without loot:write: Sign in again line"},
    # Trades is never locked (ASOP shows a trade to its buyer and seller only).
    "trades": dict(COMMON),
    "jobs": {**COMMON, **LOCKED,
             "confirm": "Take pressed: the confirm row names the job and server",
             "taken": "Take confirmed: Taken. Ref …",
             "refused": "Take refused: That job is full",
             "writes-off": "ASOP refused a write as not_enabled: Take/Leave dropped",
             "no-write-scope": "Sign-in without jobs:write: Sign in again line",
             "module-off": "Job Board switched off in the only server (hidden note)"},
}


def _json(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def example(tab: str, name: str) -> dict:
    return copy.deepcopy(_json(TABS_DIR / f"{tab}.json")[name]["body"]["data"])


def _access(tier_file: str | None = None):
    from src.utils import asop_home as h
    if tier_file:
        return h.parse_me(_json(HOME_DIR / tier_file))
    return h.parse_me({"scopes": ALL_SCOPES, "access": [
        {"guildId": "g919", "name": "Fleet 919", "tag": "F919", "tier": "viewer",
         "modules": {"events": True, "loot": True, "jobs": True, "market": True}}]})


def _module_off(module: str):
    from src.utils import asop_home as h
    return h.parse_me({"scopes": ALL_SCOPES, "access": [
        {"guildId": "g919", "name": "Fleet 919", "tag": "F919", "tier": "viewer",
         "modules": {module: False}}]})


def _account_without(scope: str) -> dict:
    return dict(ACCOUNT, scopes=[s for s in ALL_SCOPES if s != scope])


def _fetch(tab: str, case: str, data, empty_data=None):
    """The ``TabFetch`` and account for the common states of a list tab."""
    from src.utils import asop_tabs as at
    loaded = at.TabFetch(data=data, loaded_at=NOW - timedelta(seconds=10), tried_at=NOW)
    account = ACCOUNT
    if case in ("ready", "confirm", "picked", "taken", "refused", "writes-off",
                "no-write-scope", "waiting"):
        return loaded, account
    if case in ("empty", "locked", "locked-outsider", "module-off"):
        return replace(loaded, data=empty_data), account
    if case == "loading":
        return at.TabFetch(in_flight=True), account
    if case == "error":
        return at.TabFetch(failed=True, tried_at=NOW), account
    if case == "stale":
        stale_s = at.TABS[tab].stale_after_s
        return replace(loaded, loaded_at=NOW - timedelta(seconds=stale_s + 60)), account
    if case == "offline":
        return at.record(replace(loaded, loaded_at=NOW - timedelta(minutes=1)), at.OFFLINE,
                         None, NOW), account
    if case == "expired":
        return at.TabFetch(expired=True), account
    if case == "needs-scope":
        return at.TabFetch(missing_scope=True), account
    if case == "signed-out":
        return at.TabFetch(), None
    raise KeyError(f"{tab}: no case {case}")


def _access_for(case: str, module: str):
    if case == "locked":
        return _access("me_t2.json")
    if case == "locked-outsider":
        return _access("me_t1.json")
    if case == "module-off":
        return _module_off(module)
    return _access()


# ── Pages ────────────────────────────────────────────────────────────────────


def make_page(tab: str):
    """A new page for *tab*, as the drawer builds it (compact, in the overlay)."""
    if tab == "events":
        from src.gui.sco_events_page import EventsPage
        return EventsPage(now=lambda: NOW, open_url=lambda url: None)
    if tab == "loot":
        from src.gui.tab_loot import LootPage
        return LootPage()
    if tab == "trades":
        from src.gui.tab_trades import TradesPage
        return TradesPage()
    if tab == "jobs":
        from src.gui.tab_jobs import JobsPage
        return JobsPage()
    raise KeyError(tab)


def reset(page) -> None:
    """Forget a confirm row or a result line from the last case."""
    page.drop_confirm()
    page.clear_result()


def show(page, tab: str, case: str) -> None:
    """Draw *case* of *tab* on *page* (a page from ``make_page`` or a drawer's)."""
    reset(page)
    {"events": _show_events, "loot": _show_loot, "trades": _show_trades,
     "jobs": _show_jobs}[tab](page, case)


def _show_events(page, case: str) -> None:
    from src.gui.sco_events_page import EventsView
    from src.utils import asop_events as ev
    page._now = lambda: NOW
    data = ev.parse_events(example("events", "next_op"))
    empty = ev.parse_events(example("events", "empty"))
    account, access = ACCOUNT, _access_for(case, "events")

    def loaded(events, age=timedelta(seconds=30), failed=False):
        at_ = NOW - age
        return EventsView(state=ev.view_state(account, False, events, at_, NOW, failed),
                          events=events, loaded_at=at_, account=account, access=access,
                          failed=failed)

    if case == "ready":
        view = loaded(data)
    elif case in ("empty", "locked", "locked-outsider"):
        view = loaded(empty)
    elif case == "loading":
        view = EventsView(state=ev.LOADING, account=account, access=access)
    elif case == "error":
        view = EventsView(state=ev.OFFLINE, account=account, access=access, failed=True)
    elif case == "stale":
        view = loaded(data, age=timedelta(minutes=6))
    elif case == "offline":
        view = loaded(data, age=timedelta(minutes=1), failed=True)
    elif case == "expired":
        view = EventsView(state=ev.SIGNED_OUT, expired=True)
    elif case == "needs-scope":
        view = EventsView(state=ev.view_state(account, True, None, None, NOW), account=account)
    elif case == "signed-out":
        view = EventsView()
    else:
        raise KeyError(f"events: no case {case}")
    page.set_view(view)


def _show_loot(page, case: str) -> None:
    from src.gui import tab_loot
    from src.gui.tab_loot import LootView
    from src.utils import asop_tabs as at
    name = "waiting_open_op" if case == "waiting" else "my_turn"
    data = at.parse_loot_tab(example("loot", name))
    empty = at.parse_loot_tab(dict(example("loot", "member_nothing_open"),
                                   serversUnavailable=False))
    fetch, account = _fetch("loot", case, data, empty)
    access = _access_for(case, "loot")
    can_pick = case not in ("writes-off", "no-write-scope")
    if case == "no-write-scope":
        account = _account_without("loot:write")
    page.set_view(LootView(account, access, fetch, NOW, can_pick and account is not None,
                           False, None, case == "writes-off"))
    if case == "confirm":
        row = next(r for r in page.panels["turn"].rows if r.actionable)
        row.activated.emit()
    elif case == "picked":
        page.show_pick_result(at.LootPickResult(True, audit_ref=REF))
    elif case == "refused":
        page.show_pick_result(at.LootPickResult(False, status=409, code="already_taken"))


def _show_trades(page, case: str) -> None:
    from src.gui import tab_trades as tt
    from src.utils import asop_tabs as at
    data = at.parse_trades_tab(example("trades", "pending_unread"))
    empty = at.parse_trades_tab(example("trades", "empty"))
    fetch, account = _fetch("trades", case, data, empty)
    page.set_model(tt.build_model(account, fetch, NOW))


def _show_jobs(page, case: str) -> None:
    from src.utils import asop_tabs as at
    from src.utils.i18n import tr
    data = at.parse_jobs_tab(example("jobs", "posted_and_crewing"))
    empty = at.parse_jobs_tab(example("jobs", "all_empty"))
    fetch, account = _fetch("jobs", case, data, empty)
    access = _access_for(case, "jobs")
    if case == "no-write-scope":
        account = _account_without("jobs:write")
    states = {}
    for key in at.JOBS_PANELS:
        rows = at.jobs_rows(fetch.data, key, access)
        states[key] = at.tab_panel_state(
            "jobs", account=account, access=access, fetch=fetch, rows=rows, now=NOW,
            panel=key, hidden_by_server=fetch.data.hidden_guilds if fetch.data else 0,
            unavailable_by_server=bool(fetch.data is not None and fetch.data.servers_unavailable))
    urls = {k: at.jobs_more_url(at.jobs_rows(fetch.data, k, access)) for k in at.JOBS_PANELS}
    can_write = account is not None and case not in ("writes-off", "no-write-scope")
    page.busy = False
    page.set_model(states, access, can_write, case == "no-write-scope", urls)
    if case == "confirm":
        take = tr("tab_jobs.badge.take")
        row = next(r for r in page.panels["open"].rows
                   if any(b.text() == take for b in r.badges))
        row.activated.emit()
    elif case == "taken":
        page.write_done(at.JOB_TAKE, True, REF)
    elif case == "refused":
        page.write_done(at.JOB_TAKE, False, "job_full")


def all_cases():
    """(tab, case, description) for every tab and state, in tab order."""
    return [(tab, case, what) for tab in TAB_ORDER for case, what in CASES[tab].items()]
