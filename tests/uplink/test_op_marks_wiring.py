"""Op marks' wiring: the events worker reads ASOP's org notices when asked,
and the window hands Apply what it knows."""

from datetime import datetime, timezone
from types import SimpleNamespace

from src.gui.main_window import MainWindow
from src.gui.workers import ASOP_OK, AsopEventsWorker
from src.uplink import game_words, op_marks
from src.utils.asop_link import AsopError
from src.utils.settings import AppSettings
from tests.event_loop import pump_until
from tests.test_asop_events_wiring import TOKEN, _asop, _dto, _list

NOTICES = {"serverNow": "2026-12-10T18:00:00Z", "servers": [
    {"guildId": "1", "tag": "TOAD", "name": "Toads", "notice": "Hi", "noticeUntil": None,
     "hangout": "Orison (Stanton)"}]}  # fmt: skip


def _run(worker):
    got = []
    worker.finished.connect(lambda *a: got.append(a))
    worker.start()
    assert pump_until(lambda: got)
    worker.wait()
    return got[0]


class TestWorker:
    def test_notices_read_after_the_list_when_asked(self, qapp):
        request, calls = _asop([_list(_dto()), NOTICES])
        worker = AsopEventsWorker(TOKEN, request=request, notices=True)
        assert _run(worker)[0] == ASOP_OK
        assert [c[:2] for c in calls] == [("GET", "/events"), ("GET", "/org-notices")]
        assert worker.org_notices[0].hangout == "Orison (Stanton)"

    def test_not_asked_not_read(self, qapp):
        request, calls = _asop([_list(_dto())])
        worker = AsopEventsWorker(TOKEN, request=request)
        _run(worker)
        assert len(calls) == 1 and worker.org_notices is None

    def test_a_failed_notices_read_is_no_error(self, qapp):
        request, _ = _asop([_list(_dto()), AsopError(500, "boom")])
        worker = AsopEventsWorker(TOKEN, request=request, notices=True)
        outcome, loaded, _ = _run(worker)
        assert outcome == ASOP_OK and loaded is not None and worker.org_notices is None


class TestWindow:
    def test_due_follows_the_switch_and_the_interval(self, monkeypatch):
        on = {"v": True}
        monkeypatch.setattr(AppSettings, "get_uplink_text_part", staticmethod(lambda p: on["v"]))
        w = SimpleNamespace(_uplink_org_notices_at=None)
        due = MainWindow._uplink_org_notices_due
        assert due(w)
        import time

        w._uplink_org_notices_at = time.monotonic()
        assert not due(w)
        w._uplink_org_notices_at = time.monotonic() - op_marks.NOTICES_EVERY_S
        assert due(w)
        on["v"] = False
        assert not due(w)
        assert game_words.OP_MARKS in game_words.PARTS

    def test_snapshot_needs_the_events_list(self):
        w = SimpleNamespace(_asop_events=None, _uplink_org_notices=None)
        assert MainWindow._uplink_ops_snapshot(w) is None
        events = SimpleNamespace(events=())
        w = SimpleNamespace(_asop_events=events, _uplink_org_notices=None)
        snap = MainWindow._uplink_ops_snapshot(w)
        assert snap.ops == () and snap.now.tzinfo is not None
        assert snap.now <= datetime.now(timezone.utc).replace(year=2100)
