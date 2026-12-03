"""The overlay tab page frame (src/gui/tab_page.py, docs/overlay-tabs/spec.md §3):
panel states, the row cap and "+N more", one FreshnessLine, and ConfirmRow."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from src.gui import tab_page as tp
from src.utils import asop_home as h
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
ROWS = [tp.RowSpec(f"Row {i}", action=f"row:{i}") for i in range(5)]


@pytest.fixture
def page(qapp):
    p = tp.TabPage("jobs", [("posted", "Posted"), ("open", "Open")])
    p.resize(320, 600)
    yield p
    p.deleteLater()


def state(kind, **kw):
    return h.PanelState("posted", kind, **kw)


def capture(signal):
    got = []
    signal.connect(lambda *a: got.append(a))
    return got


def key(widget, k, repeat=False):
    widget.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier,
                                   "", repeat))


class TestPanels:
    def test_only_the_first_panel_has_a_freshness_line(self, page):
        assert not page.panels["posted"].freshness.isHidden()
        assert page.panels["open"].freshness.isHidden()

    def test_rows_cap_at_three_with_more_opening_the_web(self, page):
        page.set_web_url("https://asop.example/jobs")
        page.show_panel("posted", state(h.READY, loaded_at=NOW, age_s=10, more=0), ROWS)
        panel = page.panels["posted"]
        assert len(panel.rows) == 3
        assert panel.footer.text() == tr("tabs.more", n=2) and not panel.footer.isHidden()
        urls = capture(page.open_url)
        panel.footer_action.emit()
        assert urls == [("https://asop.example/jobs",)]

    def test_the_state_more_count_is_used(self, page):
        page.show_panel("posted", state(h.READY, loaded_at=NOW, age_s=10, more=4), ROWS[:3],
                        more_url="https://asop.example/x")
        assert page.panels["posted"].footer.text() == tr("tabs.more", n=4)

    def test_a_full_list_with_its_state_counts_once(self, page):
        # tab_panel_state counted the four rows past three; the same rows
        # handed in full must not count them again.
        page.show_panel("posted", state(h.READY, loaded_at=NOW, age_s=10, more=4),
                        ROWS + ROWS[:2],
                        more_url="https://asop.example/x")
        assert page.panels["posted"].footer.text() == tr("tabs.more", n=4)

    def test_a_row_click_asks_for_its_action(self, page):
        page.show_panel("posted", state(h.READY, loaded_at=NOW, age_s=10), ROWS[:1])
        asked = capture(page.action_requested)
        page.panels["posted"].rows[0].activated.emit()
        assert asked == [("posted", "row:0")]

    def test_loading_shows_the_skeleton(self, page):
        page.show_panel("posted", state(h.LOADING))
        assert not page.panels["posted"].skeleton.isHidden()

    @pytest.mark.parametrize("kind, action", [
        (h.SIGNED_OUT, tp.ACT_SIGN_IN), (h.EXPIRED, tp.ACT_SIGN_IN),
        (h.NEEDS_SCOPE, tp.ACT_SIGN_IN_AGAIN), (h.ERROR, tp.ACT_RETRY),
        (h.STALE, tp.ACT_REFRESH), (h.EMPTY, "")])
    def test_states_and_their_actions(self, page, kind, action):
        page.show_panel("posted", state(kind))
        panel = page.panels["posted"]
        assert panel.state.kind == kind
        asked = capture(page.action_requested)
        panel.state_action.emit(kind)
        assert asked == ([("posted", action)] if action else [])

    def test_needs_scope_names_the_tab(self, page):
        page.show_panel("posted", state(h.NEEDS_SCOPE))
        assert page.panels["posted"].state.title.text() == tr("tabs.needs_scope.jobs")

    def test_offline_shows_the_time_of_the_cached_answer(self, page):
        loaded = NOW - timedelta(minutes=3)
        page.show_panel("posted", state(h.STALE, loaded_at=loaded, age_s=180, offline=True),
                        ROWS[:1])
        text = page.panels["posted"].freshness.text()
        assert loaded.astimezone().strftime("%H:%M") in text
        assert page.panels["posted"].footer.text() == tr("tabs.action.refresh")

    def test_every_state_string_exists(self, page):
        for name in ("signed_out", "expired", "expired_body", "outsider", "locked",
                     "error", "discord_busy", "empty"):
            assert tr(f"tabs.state.{name}") != f"tabs.state.{name}"
        for tab in ("events", "loot", "trades", "jobs"):
            assert tr(f"tabs.needs_scope.{tab}") != f"tabs.needs_scope.{tab}"
            assert tr(f"tabs.section.{tab}") != f"tabs.section.{tab}"


class TestConfirmRow:
    def test_names_the_target_and_takes_no_focus(self, qapp):
        row = tp.ConfirmRow("Take Haul to Area18 for Fleet 919?")
        row.show()
        QApplication.processEvents()
        assert row.question.primary.text() == "Take Haul to Area18 for Fleet 919?"
        assert row.focusPolicy() == Qt.FocusPolicy.NoFocus
        assert not row.confirm.hasFocus() and not row.cancel.hasFocus()
        row.deleteLater()

    def test_confirm_emits_once(self, qapp):
        row = tp.ConfirmRow("Q?")
        ok, no = capture(row.confirmed), capture(row.cancelled)
        row.confirm.click()
        row.confirm.click()
        row.cancel.click()
        assert len(ok) == 1 and not no and row.done

    def test_enter_and_esc_but_never_a_repeat(self, qapp):
        row = tp.ConfirmRow("Q?")
        ok = capture(row.confirmed)
        key(row, Qt.Key.Key_Return, repeat=True)
        assert not ok and not row.done
        key(row, Qt.Key.Key_Return)
        assert len(ok) == 1
        row2 = tp.ConfirmRow("Q?")
        no = capture(row2.cancelled)
        key(row2, Qt.Key.Key_Escape)
        assert len(no) == 1

    def test_lapses_into_a_cancel(self, qapp):
        row = tp.ConfirmRow("Q?", lapse_ms=1)
        lapsed, no, ok = capture(row.lapsed), capture(row.cancelled), capture(row.confirmed)
        row._timer.timeout.emit()
        assert len(lapsed) == 1 and len(no) == 1 and not ok
        assert not row.confirm.isEnabled()

    def test_default_lapse_is_ten_seconds(self, qapp):
        assert tp.CONFIRM_LAPSE_MS == 10_000
        assert tp.ConfirmRow("Q?")._timer.interval() == 10_000

    def test_page_confirm_carries_the_payload(self, page):
        done = capture(page.write_confirmed)
        row = page.ask_confirm("open", "Take Haul?", payload={"id": "j1"})
        assert page.confirm_row is row
        row.confirm.click()
        assert done == [("open", {"id": "j1"})] and page.confirm_row is None

    def test_a_new_confirm_cancels_the_last(self, page):
        cancelled = capture(page.write_cancelled)
        page.ask_confirm("open", "A?", payload=1)
        page.ask_confirm("open", "B?", payload=2)
        assert cancelled == [("open", 1)]
        page.drop_confirm()
        assert cancelled == [("open", 1), ("open", 2)] and page.confirm_row is None


def test_built_only_from_components_with_no_raw_colours_or_sizes():
    src = (Path(__file__).resolve().parent.parent / "src" / "gui" / "tab_page.py").read_text(
        encoding="utf-8")
    assert not re.search(r"[\"']#[0-9a-fA-F]{3,8}[\"']", src)
    assert not re.search(r"rgba?\(", src)
    assert not re.search(r"\d+\s*px", src)
    assert "setStyleSheet" not in src and "QColor(" not in src
    assert "from src.gui.ui.components import" in src


class _WritingPage(tp.TabPage):
    WRITES = True


@pytest.fixture
def writing(qapp):
    p = _WritingPage("jobs", [("open", "Open jobs"), ("posted", "Your jobs")])
    p.resize(360, 600)
    p.show()
    QApplication.processEvents()
    yield p
    p.close()


class TestResultSlot:
    """One result line for the tabs that write (Loot, Jobs), in a slot that
    keeps its height, so the rows below never move under the cursor."""

    def test_a_read_only_tab_has_no_slot(self, page):
        assert page._result_slot is None and page.top_index() == 0
        with pytest.raises(RuntimeError):
            page.show_result("ok", "Taken")

    def test_the_rows_below_stay_put(self, writing):
        writing.show_panel("open", state(h.READY), [tp.RowSpec("Haul to Area18")])
        QApplication.processEvents()
        panel = writing.panels["open"]
        before = panel.mapTo(writing, panel.rect().topLeft())
        writing.show_result("sending", "Sending…", timed=False)
        QApplication.processEvents()
        assert panel.mapTo(writing, panel.rect().topLeft()) == before
        writing.show_result("ok", "Taken. Ref 7KQ2")
        QApplication.processEvents()
        assert panel.mapTo(writing, panel.rect().topLeft()) == before
        writing.clear_result()
        QApplication.processEvents()
        assert panel.mapTo(writing, panel.rect().topLeft()) == before

    def test_one_line_at_a_time_with_its_glyph_and_name(self, writing):
        writing.show_result("sending", "Sending…", timed=False)
        assert not writing._result_timer.isActive()
        writing.show_result("refused", "That job is full.")
        rows = writing._result_slot.findChildren(type(writing.result_row))
        assert [r for r in rows if r.isVisibleTo(writing)] == [writing.result_row]
        assert writing.result_kind == "refused"
        assert writing.result_row.glyph.text() == tp.RESULT_GLYPH["refused"]
        assert writing.result_row.accessibleName() == f"{tr('tabs.result_name')}: That job is full."
        assert writing._result_timer.interval() == tp.RESULT_MS == 8_000

    def test_the_line_lapses(self, writing):
        writing.show_result("ok", "Taken. Ref 7KQ2")
        writing._result_timer.timeout.emit()
        assert writing.result_row is None and writing.result_kind == ""

    def test_an_action_line_sends_its_action(self, writing):
        got = capture(writing.action_requested)
        writing.show_result("needs_scope", "Sign in again", tp.ACT_SIGN_IN_AGAIN)
        writing.result_row.activated.emit()
        assert got == [("open", tp.ACT_SIGN_IN_AGAIN)]

    def test_lines_above_the_panels_go_below_the_slot(self, writing):
        assert writing.top_index() == writing._box.indexOf(writing._result_slot) + 1
