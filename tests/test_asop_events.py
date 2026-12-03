"""ASOP events for the overlay's Events section: phases, the corrected
clock, reading the list, moved events and the section's states."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.utils import asop_events as ev

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 5, 19, 0, tzinfo=timezone.utc)
TABLE = json.loads(
    (Path(__file__).parent / "fixtures" / "asop" / "eventPhases.json").read_text("utf-8")
)


def _t(text):
    return None if text is None else datetime.fromisoformat(text.replace("Z", "+00:00"))


@pytest.mark.parametrize("case", TABLE["cases"], ids=[c["name"] for c in TABLE["cases"]])
def test_phase_table_matches_asop(case):
    """The same table ASOP's own tests read (packages/shared/test/fixtures/eventPhases.json)."""
    e, now = case["event"], _t(case["now"])
    start, end, ended = _t(e["startTime"]), _t(e["endTime"]), _t(e["endedAt"])
    assert ev.event_phase(start, end, e["status"], now) == case["phase"]
    assert ev.alert_due(start, end, e["status"], now) == case["alertDue"]
    assert ev.keep_on_overlay(start, end, e["status"], ended, now, True) == case["keepSignedUp"]
    assert ev.keep_on_overlay(start, end, e["status"], ended, now, False) == case["keepOthers"]


class TestClock:
    def test_corrects_a_fast_pc_clock_allowing_for_the_round_trip(self):
        pc = [NOW + timedelta(minutes=7)]  # this PC runs 7 minutes fast
        clock = ev.AsopClock(now=lambda: pc[0])
        sent, received = pc[0], pc[0] + timedelta(seconds=2)
        clock.learn(NOW + timedelta(seconds=1), sent, received)
        assert clock.now() == NOW
        assert clock.is_off()
        pc[0] += timedelta(minutes=10)
        assert clock.now() == NOW + timedelta(minutes=10)

    def test_a_small_difference_is_not_worth_a_warning_and_nothing_known_is_zero(self):
        clock = ev.AsopClock(now=lambda: NOW)
        assert clock.now() == NOW and not clock.is_off()
        clock.learn(NOW + timedelta(seconds=40), NOW, NOW)
        assert not clock.is_off()
        clock.reset()
        assert clock.offset == timedelta(0)


def _dto(i=1, minutes=60, **extra):
    d = {
        "id": f"e{i}",
        "name": f"Op {i}",
        "hostGuildId": "100",
        "hostName": "Fleet 919",
        "hostTag": "F919",
        "guildId": "100",
        "startTime": (NOW + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z"),
        "endTime": None,
        "phase": "upcoming",
        "startVersion": "123",
        "musterPoint": "Lorville gate 3",
        "briefingSummary": None,
        "vcNames": ["Alpha", 5],
        "threadUrl": "https://discord.com/channels/100/200",
        "webUrl": "https://asop.f919.org/dashboard/servers/100",
        "briefingUrl": "javascript:alert(1)",
        "yes": 3,
        "maybe": 1,
        "slots": 4,
        "roles": [
            {"key": "p", "name": "Pilot", "count": 1, "taken": 1, "waiting": 2, "forMe": True},
            {"key": "g", "name": "Gunner", "count": 3, "taken": 2, "waiting": 0, "forMe": False},
            {"name": "broken"},
        ],
        "mine": {
            "status": "yes",
            "role": "g",
            "roleName": "Gunner",
            "waitlistRole": "p",
            "waitlistRoleName": "Pilot",
            "waitlistPlace": 2,
        },
        "canChange": True,
    }
    d.update(extra)
    return d


def _list(*events, **extra):
    d = {
        "serverNow": NOW.isoformat(),
        "events": list(events),
        "more": 0,
        "hiddenServers": 1,
        "serversUnavailable": False,
    }
    d.update(extra)
    return d


class TestParse:
    def test_reads_an_event(self):
        got = ev.parse_events(_list(_dto()))
        assert got.server_now == NOW and got.hidden_servers == 1
        e = got.events[0]
        assert (e.name, e.host_tag, e.muster_point, e.vc_names) == (
            "Op 1",
            "F919",
            "Lorville gate 3",
            ("Alpha",),
        )
        assert e.thread_url == "https://discord.com/channels/100/200"
        assert e.briefing_url is None  # only ASOP and Discord links are kept
        assert [r.key for r in e.roles] == ["p", "g"] and e.roles[0].full and not e.roles[1].for_me
        assert e.mine.signed_up and e.mine.waitlist_place == 2 and e.can_change

    @pytest.mark.parametrize(
        "bad",
        [
            {"id": 1},
            {"startTime": "soon"},
            {"startTime": "2026-12-05T20:00:00"},
            {"phase": "maybe-later"},
            {"guildId": None},
        ],
    )
    def test_leaves_out_a_malformed_event(self, bad):
        assert ev.parse_events(_list(_dto(1, **bad), _dto(2))).events[0].id == "e2"

    def test_not_a_list_is_none(self):
        assert ev.parse_events([]) is None
        assert ev.parse_events({"events": []}) is None

    def test_phase_moves_with_the_clock_but_keeps_asops_ended_and_cancelled(self):
        e = ev.parse_events(_list(_dto(minutes=20))).events[0]
        assert e.phase_at(NOW) == "upcoming"
        assert e.phase_at(NOW + timedelta(minutes=6)) == "soon"
        assert e.phase_at(NOW + timedelta(minutes=21)) == "live"
        gone = ev.parse_events(_list(_dto(minutes=20, phase="cancelled"))).events[0]
        assert gone.phase_at(NOW + timedelta(minutes=21)) == "cancelled"


class TestNextOp:
    def test_live_first_then_the_soonest_of_mine(self):
        none = {"status": "none", "role": None, "waitlistRole": None}
        evs = ev.parse_events(
            _list(
                _dto(1, minutes=30, mine=none),
                _dto(2, minutes=120),
                _dto(3, minutes=60),
                _dto(4, minutes=-10, phase="live"),
                _dto(5, minutes=-30, phase="ended"),
            )
        ).events
        assert ev.next_op(evs, NOW).id == "e4"
        assert ev.next_op([e for e in evs if e.id != "e4"], NOW).id == "e3"
        assert ev.next_op([evs[0]], NOW) is None


class TestMoved:
    def test_a_move_of_two_minutes_or_more_is_noted_for_a_day(self):
        tracker = ev.MovedTracker()
        first = ev.parse_events(_list(_dto(1, minutes=60), _dto(2, minutes=90))).events
        tracker.update(first, NOW)
        nudged = ev.parse_events(_list(_dto(1, minutes=61), _dto(2, minutes=150))).events
        tracker.update(nudged, NOW)
        assert tracker.was("e1") is None
        assert tracker.was("e2") == NOW + timedelta(minutes=90)
        tracker.update(nudged, NOW + timedelta(hours=25))
        assert tracker.was("e2") is None


class TestStates:
    ACCOUNT = {"token": "asopd_x", "scopes": ["alerts:read", "events:read", "events:write"]}

    def test_each_screen(self):
        old = {"token": "asopd_x", "scopes": ["alerts:read"]}
        loaded = ev.parse_events(_list())
        assert ev.view_state(None, False, None, None, NOW) == ev.SIGNED_OUT
        assert ev.view_state(old, False, loaded, NOW, NOW) == ev.NEEDS_PERMISSION
        # A sign-in saved without its scope list (every one before the list
        # was kept) shows the events; ASOP's 403 would say if it lacks them.
        unlisted = {"token": "asopd_x"}
        assert ev.view_state(unlisted, False, loaded, NOW, NOW) == ev.READY
        assert ev.view_state(unlisted, True, loaded, NOW, NOW) == ev.NEEDS_PERMISSION
        assert ev.view_state(self.ACCOUNT, True, loaded, NOW, NOW) == ev.NEEDS_PERMISSION
        assert ev.view_state(self.ACCOUNT, False, None, None, NOW) == ev.LOADING
        assert (
            ev.view_state(self.ACCOUNT, False, loaded, NOW, NOW + timedelta(minutes=30)) == ev.READY
        )
        assert (
            ev.view_state(self.ACCOUNT, False, loaded, NOW, NOW + timedelta(hours=2)) == ev.OFFLINE
        )
        assert not ev.is_stale(NOW, NOW + timedelta(minutes=4))
        assert ev.is_stale(NOW, NOW + timedelta(minutes=5))

    def test_countdown_rounds_up_to_the_minute(self):
        assert ev.countdown(NOW + timedelta(minutes=42, seconds=1), NOW) == (0, 0, 43)
        assert ev.countdown(NOW + timedelta(days=2, hours=3), NOW) == (2, 3, 0)
        assert ev.countdown(NOW - timedelta(minutes=1), NOW) == (0, 0, 0)
