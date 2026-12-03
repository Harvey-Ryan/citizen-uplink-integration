"""The overlay tabs' Qt-free core (src/utils/asop_tabs.py, docs/overlay-tabs/spec.md
§2 and §3): the tab registry, reads and their outcomes, polling, the panel
state (asop_home's PanelState and STATES, unchanged) and hotkey clashes."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.utils import asop_events, asop_home as h, asop_tabs as t
from src.utils.asop_link import AsopError, AsopSignedOut

pytestmark = pytest.mark.unit

HOME = Path(__file__).parent / "fixtures" / "asop" / "home"
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
SCOPES = json.loads((HOME / "me_t5.json").read_text())["scopes"]
TABS_FIX = json.loads((Path(__file__).parent / "fixtures" / "asop" / "tabs" / "events.json")
                      .read_text(encoding="utf-8"))
ACCOUNT = {"token": "asopd_x", "username": "Rook", "discordId": "100",
           "scopes": SCOPES + ["loot:read", "market:read", "jobs:read"]}


def access(tier="t5"):
    return h.parse_me(json.loads((HOME / f"me_{tier}.json").read_text()))


class TestRegistry:
    def test_order_and_scopes(self):
        assert t.TAB_ORDER == ("events", "loot", "trades", "jobs")
        assert {n: s.scope for n, s in t.TABS.items()} == {
            "events": "events:read", "loot": "loot:read",
            "trades": "market:read", "jobs": "jobs:read"}

    def test_poll_intervals(self):
        assert {n: t.poll_s(n) for n in t.TAB_ORDER} == {
            "events": 60, "loot": 120, "trades": 60, "jobs": 120}

    def test_only_events_is_built_until_the_tab_branches_land(self):
        # tabs/jobs built its page; Loot and Trades wait for their branches.
        assert t.built_tabs() == ("events", "jobs")
        assert t.is_built("home") and t.is_built("blueprints")
        assert not t.is_built("loot")

    @pytest.mark.parametrize("name, branch", [
        ("parse_loot_tab", "tabs/loot"), ("parse_trades_tab", "tabs/trades")])
    def test_parser_stubs_name_their_branch(self, name, branch):
        with pytest.raises(NotImplementedError, match=branch):
            getattr(t, name)({})

    def test_events_parses_with_asop_events(self):
        assert t.TABS["events"].parse(TABS_FIX["empty"]["body"]["data"]) is not None

    def test_idempotency_key_matches_the_contract_pattern(self):
        keys = {t.new_idempotency_key() for _ in range(5)}
        assert len(keys) == 5
        assert all(re.fullmatch(r"[A-Za-z0-9-]{8,64}", k) for k in keys)


class TestOutcomes:
    @pytest.mark.parametrize("exc, outcome", [
        (AsopSignedOut(401, "expired", ""), t.SIGNED_OUT_OUTCOME),
        (AsopError(401, "expired", ""), t.SIGNED_OUT_OUTCOME),
        (AsopError(404, "off", "not_enabled"), t.NOT_ENABLED),
        (AsopError(404, "gone", "not_found"), t.FAILED),
        (AsopError(403, "scope", "missing_scope"), t.NEEDS_PERMISSION),
        (AsopError(0, "unreachable", ""), t.OFFLINE),
        (AsopError(500, "boom", ""), t.FAILED),
        (ValueError("bad answer"), t.FAILED),
    ])
    def test_outcome_of(self, exc, outcome):
        assert t.outcome_of(exc) == outcome

    def test_fetch_tab_reads_the_tab_path_and_learns_the_clock(self):
        seen = []

        def request(method, path, token=None, body=None):
            seen.append((method, path, token))
            return TABS_FIX["next_op"]["body"]["data"]

        clock = asop_events.AsopClock(now=lambda: NOW)
        parsed = t.fetch_tab("events", "asopd_x", request, clock=clock, pc_now=lambda: NOW)
        assert seen == [("GET", "/events", "asopd_x")]
        assert parsed is not None and parsed.server_now is not None

    def test_fetch_tab_raises_as_request_does(self):
        def request(method, path, token=None, body=None):
            raise AsopError(404, "off", "not_enabled")

        with pytest.raises(AsopError) as info:
            t.fetch_tab("events", "x", request, clock=asop_events.AsopClock(),
                        pc_now=lambda: NOW)
        assert t.outcome_of(info.value) == t.NOT_ENABLED


class TestRecord:
    def test_ok_stores_the_answer(self):
        f = t.record(t.TabFetch(in_flight=True), t.OK, data="d", now=NOW)
        got = (f.data, f.loaded_at, f.failed, f.in_flight, f.tried_at)
        assert got == ("d", NOW, False, False, NOW)

    def test_a_failure_keeps_the_cached_answer(self):
        f = t.record(t.TabFetch(data="d", loaded_at=NOW), t.OFFLINE,
                     now=NOW + timedelta(minutes=1))
        assert f.data == "d" and f.failed and f.loaded_at == NOW

    def test_not_enabled_hides_the_tab(self):
        f = t.record(t.TabFetch(data="d", loaded_at=NOW), t.NOT_ENABLED, now=NOW)
        assert f.not_enabled and f.data is None
        assert not t.tab_visible("events", f)
        assert t.tab_visible("events", t.record(f, t.OK, data="d", now=NOW))

    def test_needs_permission_and_expired(self):
        assert t.record(t.TabFetch(), t.NEEDS_PERMISSION, now=NOW).missing_scope
        assert t.record(t.TabFetch(), t.SIGNED_OUT_OUTCOME, now=NOW).expired

    def test_an_unknown_outcome_is_refused(self):
        with pytest.raises(AssertionError):
            t.record(t.TabFetch(), "nope", now=NOW)


class TestPolling:
    def test_loot_hurries_for_my_turn_or_two_picks_away(self):
        assert t.poll_s("loot", {"drafts": [{"myTurn": True}]}) == 30
        assert t.poll_s("loot", {"drafts": [{"myTurn": False, "picksBeforeMe": 2}]}) == 30
        assert t.poll_s("loot", {"drafts": [{"myTurn": False, "picksBeforeMe": 3}]}) == 120
        assert t.poll_s("loot", {"drafts": []}) == 120

    def test_loot_reads_a_parsed_answer_too(self):
        class Draft:
            my_turn, picks_before_me = False, 1

        class Answer:
            drafts = (Draft(),)

        assert t.poll_s("loot", Answer()) == 30

    def test_due_only_while_visible(self):
        f = t.TabFetch(data="d", loaded_at=NOW - timedelta(seconds=61))
        assert t.tab_due("events", f, NOW, visible=True)
        assert not t.tab_due("events", f, NOW, visible=False)
        assert not t.tab_due("events", t.TabFetch(data="d", loaded_at=NOW - timedelta(seconds=30)),
                             NOW, visible=True)

    def test_first_read_in_flight_and_expired(self):
        assert t.tab_due("jobs", t.TabFetch(), NOW, visible=True)
        assert not t.tab_due("jobs", t.TabFetch(in_flight=True), NOW, visible=True)
        assert not t.tab_due("jobs", t.TabFetch(expired=True), NOW, visible=True)

    def test_a_failed_read_retries_after_30s(self):
        f = t.TabFetch(failed=True, tried_at=NOW - timedelta(seconds=29))
        assert not t.tab_due("jobs", f, NOW, visible=True)
        assert t.tab_due("jobs", f, NOW + timedelta(seconds=1), visible=True)

    def test_a_switched_off_tab_is_asked_again_after_the_me_interval(self):
        f = t.TabFetch(not_enabled=True, tried_at=NOW)
        later = NOW + timedelta(seconds=h.POLL_S["me"])
        assert not t.tab_due("loot", f, NOW + timedelta(seconds=60), visible=False)
        assert t.tab_due("loot", f, later, visible=False)


def _scenarios():
    rows = list(range(5))
    for tier in ("t1", "t2", "t3", "t5", "busy"):
        yield tier, h.Fetch(), []
        yield tier, h.Fetch(data="d", loaded_at=NOW - timedelta(seconds=60)), rows
        yield tier, h.Fetch(data="d", loaded_at=NOW - timedelta(seconds=400)), rows[:1]
        yield tier, h.Fetch(data="d", loaded_at=NOW - timedelta(seconds=60), failed=True), rows
        yield tier, h.Fetch(failed=True), []
        yield tier, h.Fetch(data="d", loaded_at=NOW), []


class TestPanelState:
    @pytest.mark.parametrize("panel", ["events", "loot"])
    @pytest.mark.parametrize("tier, fetch, rows", list(_scenarios()))
    def test_matches_home_for_events_and_loot(self, panel, tier, fetch, rows):
        home = h.panel_state(panel, account=ACCOUNT, access=access(tier), fetch=fetch,
                             rows=rows, now=NOW, density="compact")
        tab = t.tab_panel_state(panel, account=ACCOUNT, access=access(tier),
                                fetch=t.TabFetch(**vars(fetch)), rows=rows, now=NOW)
        assert tab == home

    def test_states_are_homes(self):
        f = t.TabFetch(data="d", loaded_at=NOW)
        for tab in t.TAB_ORDER:
            s = t.tab_panel_state(tab, account=ACCOUNT, access=access(), fetch=f,
                                  rows=[1], now=NOW)
            assert isinstance(s, h.PanelState) and s.kind in h.STATES

    def test_signed_out_expired_needs_scope(self):
        f = t.TabFetch()
        assert t.tab_panel_state("jobs", account=None, access=None, fetch=f, rows=[],
                                 now=NOW).kind == h.SIGNED_OUT
        assert t.tab_panel_state("jobs", account=ACCOUNT, access=None,
                                 fetch=t.TabFetch(expired=True), rows=[],
                                 now=NOW).kind == h.EXPIRED
        no_jobs = dict(ACCOUNT, scopes=["events:read"])
        assert t.tab_panel_state("jobs", account=no_jobs, access=None, fetch=f, rows=[],
                                 now=NOW).kind == h.NEEDS_SCOPE

    def test_rows_cap_at_three_and_count_the_rest(self):
        s = t.tab_panel_state("trades", account=ACCOUNT, access=access(),
                              fetch=t.TabFetch(data="d", loaded_at=NOW), rows=list(range(7)),
                              now=NOW)
        assert s.kind == h.READY and len(s.rows) == 3 and s.more == 4

    def test_jobs_goes_stale_at_ten_minutes(self):
        def state(age):
            return t.tab_panel_state("jobs", account=ACCOUNT, access=access(),
                                     fetch=t.TabFetch(data="d", loaded_at=NOW - timedelta(
                                         seconds=age)), rows=[1], now=NOW).kind
        assert state(599) == h.READY and state(600) == h.STALE

    def test_offline_with_cache_is_stale(self):
        s = t.tab_panel_state("trades", account=ACCOUNT, access=access(),
                              fetch=t.TabFetch(data="d", loaded_at=NOW, failed=True),
                              rows=[1], now=NOW)
        assert s.kind == h.STALE and s.offline

    def test_jobs_off_everywhere_hides_the_servers(self):
        data = json.loads((HOME / "me_t5.json").read_text())
        for server in data["access"]:
            server.setdefault("modules", {})["jobs"] = False
        s = t.tab_panel_state("jobs", account=ACCOUNT, access=h.parse_me(data),
                              fetch=t.TabFetch(data="d", loaded_at=NOW), rows=[], now=NOW)
        assert s.kind == h.EMPTY and s.hidden == len(data["access"])

    def test_trades_is_never_locked(self):
        s = t.tab_panel_state("trades", account=ACCOUNT, access=access("t1"),
                              fetch=t.TabFetch(data="d", loaded_at=NOW), rows=[], now=NOW)
        assert s.kind != h.LOCKED


class TestHotkeyClash:
    def test_clashes(self):
        others = {"events": "Ctrl+Alt+E", "loot": ""}
        assert t.hotkey_clash("loot", "", "Ctrl+Alt+B", others) == ""
        assert t.hotkey_clash("loot", "ctrl+alt+b", "Ctrl+Alt+B", others) == t.CLASH_DRAWER
        assert t.hotkey_clash("loot", "Ctrl+Alt+E", "Ctrl+Alt+B", others) == "events"
        assert t.hotkey_clash("events", "Ctrl+Alt+E", "Ctrl+Alt+B", others) == ""
        assert t.hotkey_clash("loot", "Ctrl+Alt+L", "Ctrl+Alt+B", others) == ""
