"""Home's Qt-free model (src/utils/asop_home.py, spec §1.2, §2, §5, §6):
parsing ASOP's answers, order inside panels, staleness on ASOP's clock, and
every panel state."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.gui.ui.tokens import STALE_AFTER_S
from src.utils import asop_events
from src.utils import asop_home as h
from src.utils.asop_link import AsopError

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop" / "home"
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
SCOPES = json.loads((FIX / "me_t5.json").read_text())["scopes"]
ACCOUNT = {"token": "asopd_x", "username": "Rook", "discordId": "100", "scopes": SCOPES}


def load(name):
    return json.loads((FIX / name).read_text())


def access(tier="t5"):
    return h.parse_me(load(f"me_{tier}.json"))


EVENTS = asop_events.parse_events(load("events.json"))
LOOT = h.parse_loot(load("loot.json"))
PRESENCE = h.parse_presence(load("presence.json"))


def fetched(data, age_s=60, failed=False):
    return h.Fetch(data=data, loaded_at=NOW - timedelta(seconds=age_s), failed=failed)


# ── Parsing ──────────────────────────────────────────────────────────────────


class TestParsing:
    def test_me_access(self):
        a = access("t5")
        assert [(s.guild_id, s.name, s.tag, s.tier) for s in a.servers] == [
            ("111", "Fleet 919", "F919", h.T5_OFFICER), ("222", "Night Owls", "NOWL", h.T3_VIEWER)]
        assert a.servers[0].events and a.servers[0].loot
        assert "loot:read" in a.scopes

    def test_me_drops_malformed_servers(self):
        data = {"access": [{"guildId": "1", "tier": "boss"}, {"tier": "viewer"}, "x",
                           {"guildId": "2", "tier": "viewer", "modules": {"loot": False}}]}
        a = h.parse_me(data)
        assert [s.guild_id for s in a.servers] == ["2"]
        assert a.servers[0].events and not a.servers[0].loot
        assert a.servers[0].name == "2"  # no name: the id stands in

    def test_me_reads_jobs_and_market_switches(self):
        data = {"access": [{"guildId": "1", "tier": "viewer",
                            "modules": {"jobs": False, "market": False}},
                           {"guildId": "2", "tier": "viewer"}]}
        a, b = h.parse_me(data).servers
        assert not a.jobs and not a.market and a.events and a.loot
        assert b.jobs and b.market  # an older ASOP sends neither: on

    def test_me_not_an_answer(self):
        assert h.parse_me(None) is None and h.parse_me([]) is None
        assert h.parse_me({}).servers == ()

    def test_loot_drops_malformed_rows(self):
        assert [r.id for r in LOOT.rolls] == ["r1", "r2", "r3", "r4", "r5"]
        r1 = LOOT.rolls[0]
        assert (r1.item_name, r1.winner_name, r1.roll_value, r1.delivered, r1.mine) == (
            "Quantanium", "Ava", 87.0, False, False)

    def test_loot_bad_types(self):
        data = {"serverNow": "2026-12-03T20:00:00Z", "hiddenGuilds": ["a", "b"], "rolls": [
            {"id": "a", "guildId": "1", "itemName": "X", "assignedAt": "2026-12-03T19:00:00Z",
             "winner": {"username": "W"}, "rollValue": True, "delivered": "yes", "quantity": -3},
            {"id": "b", "guildId": "1", "itemName": "X", "assignedAt": "not a date",
             "winner": {}}]}
        lst = h.parse_loot(data)
        assert lst.hidden_guilds == 2
        (r,) = lst.rolls
        assert r.roll_value is None and r.delivered is None and r.quantity == 1

    def test_loot_needs_server_now(self):
        assert h.parse_loot({"rolls": []}) is None
        assert h.parse_loot("x") is None

    def test_presence(self):
        assert [p.username for p in PRESENCE.players] == ["Ava", "Bo", "Cy", "Rook"]
        assert PRESENCE.sharing is False and PRESENCE.in_game is False
        assert PRESENCE.players[2].guild_tags == ("F919", "NOWL")
        assert h.parse_presence({"players": []}) is None


# ── Talking to ASOP ──────────────────────────────────────────────────────────


class TestFetch:
    def test_fetch_loot_asks_the_route_and_learns_the_clock(self):
        calls = []
        clock = asop_events.AsopClock(now=lambda: NOW - timedelta(minutes=10))

        def request(method, path, token=None, body=None):
            calls.append((method, path, token))
            return load("loot.json")

        lst = h.fetch_loot("asopd_x", request, clock, pc_now=lambda: NOW - timedelta(minutes=10))
        assert calls == [("GET", "/loot/recent?days=7&limit=20", "asopd_x")]
        assert len(lst.rolls) == 5
        assert clock.offset == timedelta(minutes=10)

    def test_fetch_presence_and_me(self):
        paths = []

        def request(method, path, token=None, body=None):
            paths.append(path)
            return load("presence.json") if path == "/presence" else load("me_t3.json")

        clock = asop_events.AsopClock()
        assert h.fetch_presence("t", request, clock).players
        assert h.fetch_me("t", request, clock).servers
        assert paths == ["/presence", "/me"]

    def test_unreadable_answer_raises(self):
        with pytest.raises(ValueError):
            h.fetch_loot("t", lambda *a, **k: {"nope": 1}, asop_events.AsopClock())

    def test_missing_scope_is_raised_as_asop_said(self):
        def request(*a, **k):
            raise AsopError(403, "no", "missing_scope")

        with pytest.raises(AsopError) as caught:
            h.fetch_presence("t", request, asop_events.AsopClock())
        assert asop_events.is_missing_scope(caught.value)


# ── Tiers ────────────────────────────────────────────────────────────────────


class TestTiers:
    @pytest.mark.parametrize("name,tier", [("t1", h.T1_OUTSIDER), ("t2", h.T2_MEMBER),
                                           ("t3", h.T3_VIEWER), ("t4", h.T4_ORGANIZER),
                                           ("t5", h.T5_OFFICER)])
    def test_best_tier(self, name, tier):
        assert h.best_tier(ACCOUNT, access(name)) == tier

    def test_signed_out_is_t0(self):
        assert h.best_tier(None, access("t5")) == h.T0_SIGNED_OUT

    def test_panel_access_splits_visible_locked_and_module_off(self):
        a = h.parse_me({"access": [
            {"guildId": "1", "tier": "viewer", "modules": {"loot": False}},
            {"guildId": "2", "tier": "member"},
            {"guildId": "3", "tier": "manager"}]})
        pa = h.panel_access(a, "loot")
        assert [s.guild_id for s in pa.visible] == ["3"]
        assert [s.guild_id for s in pa.locked] == ["2"]
        assert pa.module_off == 1
        assert h.panel_access(a, "players").module_off == 0  # no module switch


# ── Order inside panels (spec §2) ────────────────────────────────────────────


class TestOrder:
    def test_events_live_first_then_by_start(self):
        rows = h.event_rows(EVENTS.events, access("t5"), NOW)
        assert [r.event.id for r in rows] == ["e1", "e2", "e3", "e4"]
        assert rows[0].live and rows[0].minutes == 0
        assert rows[1].minutes == 60

    def test_organizer_fill(self):
        rows = {r.event.id: r for r in h.event_rows(EVENTS.events, access("t4"), NOW)}
        assert rows["e1"].fill == "3/4" and rows["e2"].fill == "2/6"
        assert rows["e3"].fill == ""  # member there
        viewer = {r.event.id: r for r in h.event_rows(EVENTS.events, access("t3"), NOW)}
        assert all(r.fill == "" for r in viewer.values())

    def test_events_past_a_week_and_ended_are_left_out(self):
        late = asop_events.parse_events({"serverNow": "2026-12-03T20:00:00Z", "events": [
            {"id": "far", "guildId": "111", "name": "Far", "phase": "upcoming",
             "startTime": "2026-12-11T20:00:00Z"},
            {"id": "done", "guildId": "111", "name": "Done", "phase": "ended",
             "startTime": "2026-12-03T18:00:00Z"}]})
        assert h.event_rows(late.events, access("t5"), NOW) == []

    def test_loot_newest_first_mine_first_in_newest_session(self):
        rows = h.loot_rows(LOOT.rolls, access("t3"), NOW)
        # Newest session is s2 (r1 19:30, r2 19:20): my win r2 first, then r1, then r3.
        assert [r.roll.id for r in rows] == ["r2", "r1", "r3"]
        assert rows[0].you
        # The superset fixture sends delivered to everyone; the app shows what came.
        assert [r.roll.id for r in rows if r.not_delivered] == ["r1"]
        nulled = [r if r.delivered is not False else
                  h.LootRoll(**{**r.__dict__, "delivered": None}) for r in LOOT.rolls]
        assert not any(r.not_delivered for r in h.loot_rows(nulled, access("t3"), NOW))
        assert rows[1].age_minutes == 30

    def test_loot_not_delivered_from_the_answer(self):
        rows = h.loot_rows(LOOT.rolls, access("t5"), NOW)
        assert [r.roll.id for r in rows] == ["r4", "r1", "r2", "r3"]
        # Every false the answer holds (the matrix test sends it per tier).
        assert [r.roll.id for r in rows if r.not_delivered] == ["r4", "r1"]

    def test_loot_older_than_seven_days_dropped(self):
        assert "r5" not in [r.roll.id for r in h.loot_rows(LOOT.rolls, None, NOW)]

    def test_players_in_my_next_op_first(self):
        nxt = asop_events.next_op(EVENTS.events, NOW)
        assert nxt.id == "e2"
        rows = h.player_rows(PRESENCE.players, access("t5"), "100", nxt, NOW)
        assert [(r.player.username, r.in_my_op, r.tag) for r in rows] == [
            ("Ava", True, "F919"), ("Cy", True, "F919"), ("Bo", False, "NOWL")]
        assert rows[0].minutes == 80  # "for 1 h 20"

    def test_players_without_next_op_by_time_in_game(self):
        rows = h.player_rows(PRESENCE.players, access("t5"), "100", None, NOW)
        assert [r.player.username for r in rows] == ["Ava", "Bo", "Cy"]

    def test_players_leave_me_out(self):
        rows = h.player_rows(PRESENCE.players, None, "100", None, NOW)
        assert "Rook" not in [r.player.username for r in rows]


# ── Polling ──────────────────────────────────────────────────────────────────


class TestDue:
    @pytest.mark.parametrize("panel,every", [("events", 60), ("loot", 120), ("players", 30)])
    def test_intervals(self, panel, every):
        f = h.Fetch(data=object(), loaded_at=NOW)
        assert h.POLL_S[panel] == every
        assert not h.due(panel, f, NOW + timedelta(seconds=every - 5))
        assert h.due(panel, f, NOW + timedelta(seconds=every))

    def test_never_loaded_is_due_in_flight_is_not(self):
        assert h.due("loot", h.Fetch(), NOW)
        assert not h.due("loot", h.Fetch(in_flight=True), NOW)

    def test_a_failure_waits_before_the_next_try(self):
        f = h.Fetch(failed=True, tried_at=NOW)
        assert not h.due("players", f, NOW + timedelta(seconds=10))
        assert h.due("players", f, NOW + timedelta(seconds=30))


# ── Panel states (spec §5) ───────────────────────────────────────────────────


def state(panel="loot", account=ACCOUNT, acc=None, fetch=None, rows=None, **kw):
    acc = access("t5") if acc is None else acc
    fetch = fetch if fetch is not None else fetched(LOOT)
    rows = rows if rows is not None else h.loot_rows(LOOT.rolls, acc, NOW)
    return h.panel_state(panel, account=account, access=acc, fetch=fetch, rows=rows, now=NOW,
                         **kw)


class TestPanelStates:
    def test_ready(self):
        s = state()
        assert s.kind == h.READY and len(s.rows) == 4 and s.age_s == 60 and not s.offline

    def test_loading_and_error(self):
        assert state(fetch=h.Fetch(in_flight=True), rows=[]).kind == h.LOADING
        assert state(fetch=h.Fetch(failed=True), rows=[]).kind == h.ERROR

    def test_empty(self):
        assert state(fetch=fetched(h.LootList(NOW, ())), rows=[]).kind == h.EMPTY

    @pytest.mark.parametrize("panel", h.PANELS)
    def test_stale_after_its_limit(self, panel):
        limit = STALE_AFTER_S[panel]
        rows = [object()]
        assert state(panel, fetch=fetched(object(), limit - 1), rows=rows).kind == h.READY
        assert state(panel, fetch=fetched(object(), limit), rows=rows).kind == h.STALE

    def test_failed_with_data_cached_is_stale_offline(self):
        s = state(fetch=fetched(LOOT, 10, failed=True))
        assert s.kind == h.STALE and s.offline and s.rows

    def test_expired_and_signed_out(self):
        assert state(account=None).kind == h.SIGNED_OUT
        assert state(account=None, expired=True).kind == h.EXPIRED

    def test_needs_scope_from_the_account_or_asop(self):
        old = dict(ACCOUNT, scopes=["events:read", "events:write"])
        assert state(account=old).kind == h.NEEDS_SCOPE
        assert state(fetch=h.Fetch(missing_scope=True), rows=[]).kind == h.NEEDS_SCOPE
        # A sign-in saved without a scope list: ASOP's 403 decides.
        assert state(account={"token": "x"}).kind == h.READY

    def test_locked_outsider_and_member(self):
        s = state(acc=access("t1"), rows=[])
        assert s.kind == h.LOCKED and s.outsider
        s = state(acc=access("t2"), rows=[])
        assert s.kind == h.LOCKED and [x.name for x in s.locked] == ["Fleet 919", "Night Owls"]

    def test_partial_lock_note(self):
        a = access("t3")
        s = state(acc=a, rows=h.loot_rows(LOOT.rolls, a, NOW))
        assert s.kind == h.READY and s.note_locked == 1

    def test_compact_shows_three_rows_and_counts_the_rest(self):
        s = state(density="compact")
        assert len(s.rows) == 3 and s.more == 1

    def test_players_offer_the_switch_when_not_sharing(self):
        rows = []
        s = state("players", fetch=fetched(h.PresenceList(NOW, ())), rows=rows, sharing=False)
        assert s.kind == h.EMPTY and s.offer_sharing
        s = state("players", fetch=fetched(h.PresenceList(NOW, ())), rows=rows, sharing=True)
        assert not s.offer_sharing

    def test_staleness_follows_the_asop_clock(self):
        """Ages are on ASOP's clock (asop_events.CLOCK): a PC clock that is
        off moves nothing."""
        pc = [NOW]
        clock = asop_events.AsopClock(now=lambda: pc[0])
        clock.learn(NOW + timedelta(hours=1), NOW, NOW)  # this PC is an hour slow
        loaded = clock.now()
        pc[0] = NOW + timedelta(seconds=STALE_AFTER_S["loot"] - 1)
        fetch = h.Fetch(data=LOOT, loaded_at=loaded)
        assert state(fetch=fetch, rows=[object()]).kind  # sanity
        s = h.panel_state("loot", account=ACCOUNT, access=None, fetch=fetch, rows=[object()],
                          now=clock.now())
        assert s.kind == h.READY
        pc[0] += timedelta(seconds=1)
        s = h.panel_state("loot", account=ACCOUNT, access=None, fetch=fetch, rows=[object()],
                          now=clock.now())
        assert s.kind == h.STALE


class TestBuildHome:
    def test_bundles_three_panels(self):
        m = h.build_home(account=ACCOUNT, access=access("t5"), events=fetched(EVENTS),
                         loot=fetched(LOOT), players=fetched(PRESENCE), now=NOW)
        assert (m.events.kind, m.loot.kind, m.players.kind) == (h.READY,) * 3
        assert m.tier == h.T5_OFFICER and m.username == "Rook"
        assert m.panel("loot") is m.loot
        assert [r.player.username for r in m.players.rows][:2] == ["Ava", "Cy"]

    def test_hidden_servers_from_asop(self):
        ev = asop_events.EventList(NOW, EVENTS.events, hidden_servers=2)
        m = h.build_home(account=ACCOUNT, access=access("t5"), events=fetched(ev),
                         loot=fetched(LOOT), players=fetched(PRESENCE), now=NOW)
        assert m.events.hidden == 2

    def test_signed_out(self):
        m = h.build_home(account=None, access=None, events=h.Fetch(), loot=h.Fetch(),
                         players=h.Fetch(), now=NOW)
        assert m.tier == h.T0_SIGNED_OUT
        assert {m.events.kind, m.loot.kind, m.players.kind} == {h.SIGNED_OUT}


# ── Discord busy (ASOP's serversUnavailable) ────────────────────────────────


class TestServersUnavailable:
    def test_parsed_from_every_answer(self):
        assert access("busy").servers_unavailable and access("busy").discord_busy
        assert not access("t5").servers_unavailable and not access("t1").discord_busy
        assert LOOT.servers_unavailable is False and PRESENCE.servers_unavailable is False
        loot = h.parse_loot(dict(load("loot.json"), serversUnavailable=True))
        presence = h.parse_presence(dict(load("presence.json"), serversUnavailable=True))
        assert loot.servers_unavailable and presence.servers_unavailable
        # Only a real true counts.
        assert not h.parse_me(dict(load("me_t1.json"), serversUnavailable="yes")).discord_busy

    def test_busy_is_never_the_outsider(self):
        model = h.build_home(account=ACCOUNT, access=access("busy"), now=NOW,
                             events=fetched(asop_events.EventList(NOW, ())),
                             loot=fetched(LOOT), players=fetched(PRESENCE))
        for name in h.PANELS:
            st = model.panel(name)
            assert (st.kind, st.discord_busy, st.outsider) == (h.ERROR, True, False), name
        assert h.parse_me(load("me_t1.json")).discord_busy is False  # T1 stays outsider

    def test_busy_with_own_sign_ups_shows_them_with_a_note(self):
        model = h.build_home(account=ACCOUNT, access=access("busy"), now=NOW,
                             events=fetched(EVENTS), loot=fetched(LOOT),
                             players=fetched(PRESENCE))
        ev = model.events
        assert ev.rows and all(r.event.mine.signed_up for r in ev.rows)
        assert ev.kind == h.READY and ev.servers_unavailable and not ev.discord_busy

    def test_servers_listed_but_some_unknown_note_the_panel(self):
        partial = h.Access(access("t5").servers, SCOPES, servers_unavailable=True)
        model = h.build_home(account=ACCOUNT, access=partial, now=NOW, events=fetched(EVENTS),
                             loot=fetched(LOOT), players=fetched(PRESENCE))
        for name in h.PANELS:
            st = model.panel(name)
            assert st.kind == h.READY and st.servers_unavailable and not st.discord_busy, name

    def test_a_panel_answer_alone_notes_its_panel(self):
        loot = h.parse_loot(dict(load("loot.json"), serversUnavailable=True))
        model = h.build_home(account=ACCOUNT, access=access("t5"), now=NOW,
                             events=fetched(EVENTS), loot=fetched(loot),
                             players=fetched(PRESENCE))
        assert model.loot.servers_unavailable
        assert not model.events.servers_unavailable and not model.players.servers_unavailable


def test_a_player_with_no_since_is_kept():
    """ASOP's DTO allows since: null; the player still shows, timed from lastSeen."""
    data = load("presence.json")
    data["players"][0]["since"] = None
    del data["players"][1]["since"]
    lst = h.parse_presence(data)
    assert [p.username for p in lst.players] == ["Ava", "Bo", "Cy", "Rook"]
    ava = lst.players[0]
    assert ava.since == ava.last_seen
    rows = h.player_rows(lst.players, access("t5"), "100", None, NOW)
    assert "Ava" in [r.player.username for r in rows]
    # No lastSeen still drops the row: nothing says they are in game.
    data["players"][2]["lastSeen"] = None
    assert "Cy" not in [p.username for p in h.parse_presence(data).players]



def test_long_server_tags_are_kept_whole_and_still_match():
    """A tag is ASOP's "ally tag, else the name": it may be long. /me,
    loot and presence keep it whole (NAME_MAX), so they match each other;
    the event's host tag (cut at 12 by asop_events) still finds the op."""
    long = "Night Owls Squadron"
    me = load("me_t5.json")
    me["access"][1]["tag"] = long
    acc = h.parse_me(me)
    assert acc.servers[1].tag == long
    data = load("presence.json")
    for p in data["players"]:
        p["guildTags"] = [long if t == "NOWL" else t for t in p["guildTags"]]
    pres = h.parse_presence(data)
    ev = load("events.json")
    for e in ev["events"]:
        if e.get("hostTag") == "NOWL":
            e["hostTag"] = long
    events = asop_events.parse_events(ev)
    op = next(e for e in events.events if e.host_tag == long[:h.EVENT_TAG_MAX])
    rows = h.player_rows(pres.players, acc, "100", op, NOW)
    bo = next(r for r in rows if r.player.username == "Bo")
    assert bo.tag == long and bo.in_my_op and rows[0].in_my_op
