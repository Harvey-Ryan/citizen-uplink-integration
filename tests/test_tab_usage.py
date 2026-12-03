"""Opt-in local tab usage counts (src/utils/tab_usage.py, docs/overlay-tabs/spec.md §5)."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone

import pytest

from src.utils import tab_usage as u

pytestmark = pytest.mark.unit

T0 = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc).timestamp()


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def usage(tmp_path):
    clock, front = Clock(), {"v": True}
    log = u.TabUsage(tmp_path / "logs" / u.FILE_NAME, clock=clock,
                     game_foreground=lambda: front["v"])
    return log, clock, front


class TestEvents:
    def test_open_and_close(self, usage):
        log, clock, front = usage
        log.tab_open("loot", u.VIA_HOTKEY)
        clock.t += 42
        log.tab_close("loot")
        got = lines(log.path)
        assert got[0] == {"t": "2026-12-03T20:00:00Z", "event": "tab_open", "tab": "loot",
                          "via": "hotkey", "game_foreground": True}
        assert got[1] == {"t": "2026-12-03T20:00:42Z", "event": "tab_close", "tab": "loot",
                          "seconds": 42}

    def test_unknown_tab_or_via_writes_nothing(self, usage):
        log, *_ = usage
        log.tab_open("blueprints", u.VIA_CLICK)
        log.tab_open("loot", "voice")
        log.tab_close("jobs")  # never opened
        assert not log.path.exists()

    def test_write_keeps_kinds_only(self, usage):
        log, *_ = usage
        log.write("take", "refused")
        log.write("take", "Job 1234")     # not a kind: never written
        log.write("take", "job_1234")    # ids carry digits: refused
        assert [(e["action"], e["result"]) for e in lines(log.path)] == [("take", "refused")]

    def test_no_foreground_probe_reads_false(self, tmp_path):
        log = u.TabUsage(tmp_path / u.FILE_NAME, clock=Clock())
        log.tab_open("events", u.VIA_CLICK)
        assert lines(log.path)[0]["game_foreground"] is False

    def test_focus_lost_and_session(self, usage):
        log, clock, _ = usage
        log.note_foreground(True)
        clock.t += 600
        log.note_foreground(False)       # an alt-tab
        clock.t += 300
        log.note_foreground(True)
        clock.t += 300
        log.end_session()                # a stop is no alt-tab
        got = lines(log.path)
        assert [e["event"] for e in got] == ["game_focus_lost", "session"]
        assert got[1]["minutes_in_game"] == 15 and got[1]["tabs_enabled"] is True

    def test_no_session_without_game_time(self, usage):
        log, *_ = usage
        log.end_session()
        assert not log.path.exists()

    def test_an_unwritable_log_never_raises(self, tmp_path):
        blocker = tmp_path / "file"
        blocker.write_text("x")
        log = u.TabUsage(blocker / u.FILE_NAME, clock=Clock())
        log.tab_open("events", u.VIA_CLICK)


class TestSummary:
    def test_per_day_counts(self, usage, tmp_path):
        log, clock, front = usage
        log.tab_open("loot", u.VIA_HOTKEY)           # in front, no alt-tab after: avoided
        log.tab_close("loot")
        clock.t += 120
        log.tab_open("jobs", u.VIA_CLICK)            # in front, alt-tab 10 s later
        log.note_foreground(True)
        clock.t += 10
        log.note_foreground(False)
        front["v"] = False
        log.tab_open("events", u.VIA_DRAWER_HOTKEY)  # game not in front
        log.write("take", "ok")
        clock.t += 1
        log.note_foreground(True)
        clock.t += 3600
        log.end_session()
        (tmp_path / "logs" / u.FILE_NAME).open("a").write("not json\n")
        rows = u.summarize(u.read_events(log.path))
        assert len(rows) == 1
        r = rows[0]
        assert r["date_utc"] == "2026-12-03"
        assert r["opens"] == 3 and r["opens_loot_hotkey"] == 1 and r["opens_jobs_click"] == 1
        assert r["opens_events_drawer_hotkey"] == 1
        assert r["opens_game_in_front"] == 2 and r["alt_tabs_avoided"] == 1
        assert r["alt_tabs"] == 1 and r["writes"] == 1
        assert r["minutes_in_game"] == 60 and r["alt_tabs_per_hour"] == 1.0
        assert r["tabs_enabled"] == 1

    def test_days_split_in_utc(self, tmp_path):
        clock = Clock(T0 + 4 * 3600 - 1)           # 23:59:59
        log = u.TabUsage(tmp_path / u.FILE_NAME, clock=clock)
        log.tab_open("events", u.VIA_CLICK)
        clock.t += 2
        log.tab_open("events", u.VIA_CLICK)
        assert [r["date_utc"] for r in u.summarize(u.read_events(log.path))] == [
            "2026-12-03", "2026-12-04"]

    def test_export_csv(self, usage, tmp_path):
        log, *_ = usage
        log.tab_open("trades", u.VIA_CLICK)
        target = tmp_path / u.CSV_NAME
        assert u.export_csv(log.path, target) == 1
        with open(target, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        assert list(rows[0]) == u.columns()
        assert rows[0]["opens_trades_click"] == "1" and rows[0]["alt_tabs_per_hour"] == ""

    def test_missing_log_is_empty(self, tmp_path):
        assert u.read_events(tmp_path / "none.jsonl") == []
