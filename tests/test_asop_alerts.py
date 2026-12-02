"""ASOP's overlay alerts: reading them and the banner's queue (D5)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.utils.asop_alerts import QUEUE_MAX, AlertQueue, parse_alerts

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)


def _dto(i, kind="event.starting", minutes=30, at=None, **extra):
    d = {
        "id": f"{kind}:e{i}:1",
        "kind": kind,
        "title": f"Alert {i}",
        "body": "Body",
        "guildId": "1",
        "at": at or f"2026-12-02T20:{i:02d}:00.000Z",
        "expiresAt": (NOW + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z"),
        "url": None,
    }
    d.update(extra)
    return d


class TestParse:
    def test_reads_every_kind(self):
        alerts = parse_alerts([_dto(1), _dto(2, "trade.request"), _dto(3, "loot.open")])
        assert [a.kind for a in alerts] == ["event.starting", "trade.request", "loot.open"]
        assert alerts[0].title == "Alert 1" and alerts[0].expires_at == NOW + timedelta(minutes=30)

    @pytest.mark.parametrize(
        "bad",
        [
            {"kind": "admin.secret"},
            {"id": 5},
            {"title": None},
            {"expiresAt": "soon"},
            {"expiresAt": "2026-12-02T21:00:00"},  # no zone
        ],
    )
    def test_malformed_alerts_are_left_out(self, bad):
        assert parse_alerts([_dto(1, **bad)]) == []

    def test_not_a_list_is_nothing(self):
        assert parse_alerts({"oops": 1}) == [] and parse_alerts(None) == []

    def test_long_texts_are_cut(self):
        a = parse_alerts([_dto(1, title="T" * 500, body="B" * 500)])[0]
        assert len(a.title) == 80 and len(a.body) == 160


class TestQueue:
    def test_soonest_first_and_at_most_three(self):
        q = AlertQueue()
        q.offer(parse_alerts([_dto(i) for i in (5, 1, 4, 2, 3)]), NOW)
        assert len(q) == QUEUE_MAX == 3
        assert [q.take(NOW).title for _ in range(3)] == ["Alert 1", "Alert 2", "Alert 3"]
        assert q.take(NOW) is None

    def test_an_alert_is_shown_once_a_session(self):
        q = AlertQueue()
        q.offer(parse_alerts([_dto(1)]), NOW)
        q.take(NOW)
        assert q.offer(parse_alerts([_dto(1)]), NOW) == 0
        assert q.take(NOW) is None

    def test_one_waiting_is_not_queued_twice(self):
        q = AlertQueue()
        q.offer(parse_alerts([_dto(1)]), NOW)
        assert q.offer(parse_alerts([_dto(1)]), NOW) == 0 and len(q) == 1

    def test_expired_alerts_are_never_shown(self):
        q = AlertQueue()
        q.offer(parse_alerts([_dto(1, minutes=1)]), NOW)
        assert q.take(NOW + timedelta(minutes=2)) is None
        assert q.offer(parse_alerts([_dto(2, minutes=-1)]), NOW) == 0
