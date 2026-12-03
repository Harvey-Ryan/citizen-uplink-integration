"""The Loot tab's write, W2 (docs/overlay-tabs/spec.md §3): pick an item for
myself on my snake-draft turn. A Pick asks a confirm row naming the item;
only Confirm sends, with a fresh Idempotency-Key each time, behind
``loot:write``; the result shows ASOP's auditRef, a refusal shows in words
and the tab reads again; a hotkey never sends one."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PyQt6.QtCore import QObject, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from src.gui import tab_loot
from src.gui import tab_page as tp
from src.gui.tab_loot import LootFeed, LootPage, LootView
from src.gui.tab_page import ACT_SIGN_IN_AGAIN, CONFIRM_LAPSE_MS
from src.utils import asop_tabs
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.asop_tabs import LootPickResult, TabFetch
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
FIX = json.loads((ROOT / "tests/fixtures/asop/tabs/loot.json").read_text("utf-8"))
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
CAN = {"token": "asopd_test", "username": "ryan", "scopes": ["loot:read", "loot:write"]}
CANNOT = {"token": "asopd_test", "username": "ryan", "scopes": ["loot:read"]}
KEY_RE = re.compile(r"[A-Za-z0-9-]{8,64}")
# The contract example's auditRef, at a real length.
REF = "LP-20261203-7KQ2M9XA4B3T7"


def tab(name="my_turn"):
    return asop_tabs.parse_loot_tab(FIX[name]["body"]["data"])


def turn_draft():
    return asop_tabs.loot_turn_draft(tab())


class FakeAsop:
    """Stands in for ``asop_link.request_json``: records each call and answers
    the pick from *pick* (a fixture name, or an exception), ``/loot`` from
    the my_turn example."""

    def __init__(self, pick="pick_ok"):
        self.calls, self.pick = [], pick

    def __call__(self, method, path, token=None, body=None, headers=None, **_):
        self.calls.append((method, path, body, dict(headers or {})))
        if method == "POST":
            if isinstance(self.pick, Exception):
                raise self.pick
            example = FIX[self.pick]
            if example["status"] != 200:
                err = example["body"]
                raise AsopError(example["status"], err["error"], err.get("code", ""))
            return example["body"]["data"]
        return FIX["my_turn"]["body"]["data"]


# ── The client ───────────────────────────────────────────────────────────────


class TestTheClient:
    def test_posts_the_item_with_its_key_to_the_pick_route(self):
        asop = FakeAsop()
        result = asop_tabs.loot_pick("tok", asop, turn_draft(), "it1", "key-12345678")
        assert asop.calls == [("POST", "/guilds/g919/loot/sessions/ls1/pick", {"itemId": "it1"},
                               {"Idempotency-Key": "key-12345678"})]
        assert result == LootPickResult(True, audit_ref=REF)

    def test_the_route_is_built_from_the_ids_never_from_pick_path(self):
        assert asop_tabs.loot_pick_path(turn_draft()) == "/guilds/g919/loot/sessions/ls1/pick"
        odd = asop_tabs.LootDraft("s/../x", "g 1", "T", "", "", True, 0, 1, 2, 0, ())
        assert asop_tabs.loot_pick_path(odd) == "/guilds/g%201/loot/sessions/s%2F..%2Fx/pick"

    @pytest.mark.parametrize("code", [c for c in asop_tabs.LOOT_REFUSAL_CODES
                                      if c != "bad_request"])
    def test_each_refusal_code_is_its_own_words(self, code):
        asop = FakeAsop(AsopError(409, "server words", code))
        result = asop_tabs.loot_pick("tok", asop, turn_draft(), "it1", "k" * 10)
        assert not result.ok and result.code == code
        text = tab_loot.pick_result_text(result)
        assert text == tr(f"tab_loot.refused.{code}") and "server words" not in text

    def test_bad_request_shows_asops_words(self):
        # ASOP PR #139: an Idempotency-Key reused for another change is 400
        # bad_request, and its words say so.
        words = "That Idempotency-Key was used for a different change."
        result = asop_tabs.loot_pick("tok", FakeAsop(AsopError(400, words, "bad_request")),
                                     turn_draft(), "it1", "k" * 10)
        assert result.code == "bad_request" and result.status == 400
        assert tab_loot.pick_result_text(result) == words

    def test_bad_request_without_words_has_its_own_line(self):
        result = asop_tabs.loot_pick("tok", FakeAsop(AsopError(400, "HTTP 400", "bad_request")),
                                     turn_draft(), "it1", "k" * 10)
        assert tab_loot.pick_result_text(result) == tr("tab_loot.refused.bad_request")

    def test_a_409_without_a_code_shows_asops_words(self):
        # The same key still being handled: 409 with no code (PR #139).
        words = "Still working on that request. Try again."
        result = asop_tabs.loot_pick("tok", FakeAsop(AsopError(409, words, "")),
                                     turn_draft(), "it1", "k" * 10)
        assert result.code == "" and tab_loot.pick_result_text(result) == tr(
            "tab_loot.refused.other", message=words)

    def test_the_contract_refusal_example(self):
        result = asop_tabs.loot_pick("tok", FakeAsop("pick_not_your_turn"), turn_draft(), "it1",
                                     "k" * 10)
        assert tab_loot.pick_result_text(result) == tr("tab_loot.refused.not_your_turn")

    def test_an_unknown_refusal_shows_asops_message(self):
        result = asop_tabs.loot_pick("tok", FakeAsop(AsopError(500, "Database busy", "")),
                                     turn_draft(), "it1", "k" * 10)
        assert tab_loot.pick_result_text(result) == tr("tab_loot.refused.other",
                                                       message="Database busy")

    @pytest.mark.parametrize("exc", [AsopError(0, "offline"), AsopSignedOut(401, "gone")])
    def test_not_reached_and_signed_out_raise(self, exc):
        with pytest.raises(AsopError):
            asop_tabs.loot_pick("tok", FakeAsop(exc), turn_draft(), "it1", "k" * 10)

    def test_no_answer_says_so(self):
        text = tab_loot.pick_result_text(LootPickResult(False, status=0))
        assert text == tr("tab_loot.not_sent")

    def test_a_401_says_the_session_ended(self):
        text = tab_loot.pick_result_text(LootPickResult(False, message="gone", status=401))
        assert text.startswith(tr("tabs.state.expired"))
        assert "refused" not in text

    def test_the_contract_refusal_wording(self):
        assert FIX["pick_not_your_turn"]["body"]["error"] == "It isn't your turn to pick."


class TestTheWorker:
    def run(self, asop, pick=("draft", "it1", "k" * 10)):
        from src.gui.workers import AsopLootWorker
        if pick is not None:
            pick = (turn_draft(), *pick[1:])
        worker = AsopLootWorker("tok", pick, request=asop)
        got = []
        worker.finished.connect(lambda *a: got.append(a))
        worker.run()
        return got[0]

    def test_a_pick_then_the_tab_again(self, qapp):
        asop = FakeAsop()
        outcome, loaded, result = self.run(asop)
        assert [c[0] for c in asop.calls] == ["POST", "GET"]
        assert outcome == asop_tabs.OK and isinstance(loaded, asop_tabs.LootTab)
        assert result.ok and result.audit_ref == REF

    def test_a_refusal_still_reads_the_tab(self, qapp):
        asop = FakeAsop("pick_not_your_turn")
        outcome, loaded, result = self.run(asop)
        assert [c[0] for c in asop.calls] == ["POST", "GET"]
        assert outcome == asop_tabs.OK and loaded is not None and result.code == "not_your_turn"

    def test_signed_out_during_the_pick(self, qapp):
        outcome, loaded, result = self.run(FakeAsop(AsopSignedOut(401, "gone")))
        assert outcome == asop_tabs.SIGNED_OUT_OUTCOME and loaded is None and not result.ok

    def test_the_pick_result_comes_before_the_read(self, qapp):
        from src.gui.workers import AsopLootWorker
        asop, order = FakeAsop(), []
        worker = AsopLootWorker("tok", (turn_draft(), "it1", "k" * 10), request=asop)
        worker.picked.connect(lambda r: order.append(("picked", len(asop.calls), r.ok)))
        worker.finished.connect(lambda *a: order.append(("finished", len(asop.calls))))
        worker.run()
        assert order == [("picked", 1, True), ("finished", 2)]

    def test_no_answer_still_reads_straight_away(self, qapp):
        asop = FakeAsop(AsopError(0, "timed out"))
        outcome, loaded, result = self.run(asop)
        assert [c[0] for c in asop.calls] == ["POST", "GET"]
        assert result.status == 0 and outcome == asop_tabs.OK

    def test_a_plain_read_sends_nothing(self, qapp):
        asop = FakeAsop()
        outcome, _, result = self.run(asop, pick=None)
        assert [c[0] for c in asop.calls] == ["GET"] and result is None


# ── The page: confirm, cancel, lapse, scope ─────────────────────────────────


@pytest.fixture
def page(qapp):
    p = LootPage()
    p.resize(360, 900)
    yield p
    p.deleteLater()


def show(page, account=CAN, busy=False):
    page.set_view(LootView(account, None, TabFetch(data=tab(), loaded_at=NOW), NOW,
                           asop_tabs.loot_can_pick(account), busy))


def picks(page):
    got = []
    page.pick_requested.connect(lambda *a: got.append(a))
    return got


def click_pick(page, row=1):
    page.panels["turn"].rows[row].activated.emit()
    return page.confirm_row


class TestConfirm:
    def test_a_pick_asks_first_naming_the_item(self, page):
        show(page)
        sent = picks(page)
        row = click_pick(page)
        assert row is not None and sent == []
        assert row.question.primary.text() == tr("tab_loot.confirm", item="P4-AR Rifle")
        assert row.confirm.text() == tr("tab_loot.confirm_button")
        assert row._timer.interval() == CONFIRM_LAPSE_MS == 10_000

    def test_confirm_sends_once_with_a_fresh_key_each_time(self, page):
        show(page)
        sent = picks(page)
        click_pick(page).confirm.click()
        click_pick(page).confirm.click()
        assert len(sent) == 2
        (d1, item1, key1, name1), (_, _, key2, _) = sent
        assert d1.session_id == "ls1" and item1 == "it1" and name1 == "P4-AR Rifle"
        assert KEY_RE.fullmatch(key1) and KEY_RE.fullmatch(key2) and key1 != key2
        assert page.result_row.primary.text() == tr("tab_loot.sending", item="P4-AR Rifle")

    def test_cancel_sends_nothing(self, page):
        show(page)
        sent = picks(page)
        click_pick(page).cancel.click()
        assert sent == [] and page.confirm_row is None

    def test_it_lapses_after_ten_seconds(self, page):
        show(page)
        sent = picks(page)
        row = click_pick(page)
        row._timer.timeout.emit()
        row.confirm.click()  # too late: the row is done
        assert sent == [] and page.confirm_row is None

    def test_a_confirm_row_goes_when_the_item_is_gone(self, page):
        show(page)
        click_pick(page)
        page.set_view(LootView(CAN, None, TabFetch(data=tab("waiting_open_op"), loaded_at=NOW),
                               NOW, True))
        assert page.confirm_row is None

    def test_no_pick_while_one_is_sent(self, page):
        show(page, busy=True)
        assert not any(r.actionable for r in page.panels["turn"].rows)


class TestScope:
    def test_without_loot_write_no_pick_and_a_sign_in_again_row(self, page):
        show(page, account=CANNOT)
        rows = page.panels["turn"].rows
        assert rows[1].primary.text() == tr("tab_loot.write_scope")
        asked = []
        page.action_requested.connect(lambda *a: asked.append(a))
        rows[1].activated.emit()
        assert asked == [("turn", ACT_SIGN_IN_AGAIN)] and page.confirm_row is None
        assert not rows[2].actionable

    def test_a_pick_key_without_the_scope_does_nothing(self, page):
        show(page, account=CANNOT)
        sent = picks(page)
        page.action_requested.emit("turn", "pick:ls1:it1")
        assert page.confirm_row is None and sent == []


class TestResult:
    def test_picking_stays_until_the_answer(self, page):
        show(page)
        click_pick(page).confirm.click()
        assert page.result_row.primary.text() == tr("tab_loot.sending", item="P4-AR Rifle")
        assert not page._result_timer.isActive()
        page.show_pick_result(LootPickResult(True, audit_ref=REF))
        assert page.result_row.primary.text() == tr("tab_loot.picked", ref=REF)
        assert page._result_timer.isActive()

    def test_a_real_ref_fits_a_compact_row(self, page):
        from src.gui.sco_overlay import DRAWER_PANEL_WIDTH
        page.show_pick_result(LootPickResult(True, audit_ref=REF))
        row = page.result_row
        label = row.primary
        assert REF in label.text() and len(REF) == 25
        # The row never asks for more than the drawer has, whatever the font
        # (Windows' Segoe UI is wider than the Linux test font): a ref that
        # does not fit is cut in the middle, so its unique end stays shown.
        assert row.minimumSizeHint().width() < DRAWER_PANEL_WIDTH - 60
        assert label.elide == Qt.TextElideMode.ElideMiddle
        page.show()
        QApplication.processEvents()
        label.resize(120, label.height())
        shown = label._shown()
        assert shown != label.text() and "\u2026" in shown
        assert shown.endswith(REF[-4:])
        # The whole ref is still readable: tooltip and screen readers.
        assert REF in label.toolTip() and REF in row.accessibleName()

    def test_success_shows_the_audit_ref(self, page):
        page.show_pick_result(LootPickResult(True, audit_ref=REF))
        assert page.result_row.primary.text() == tr("tab_loot.picked", ref=REF)
        assert page.result_row.glyph.text() == tp.RESULT_GLYPH["ok"]

    def test_a_refusal_shows_its_words_with_a_glyph(self, page):
        page.show_pick_result(LootPickResult(False, code="gone"))
        assert page.result_row.primary.text() == tr("tab_loot.refused.gone")
        assert page.result_row.glyph.text() == tp.RESULT_GLYPH["refused"]

    def test_it_goes_after_a_while(self, page):
        page.show_pick_result(LootPickResult(True, audit_ref="R"))
        assert page._result_timer.interval() == tp.RESULT_MS
        page._result_timer.timeout.emit()
        assert page.result_row is None


# ── The feed: confirm -> POST with the key -> GET, result shown ──────────────


class FakeWindow(QObject):
    def __init__(self, account=CAN):
        super().__init__()
        self._asop_account = account
        self._close_committed = False
        self.signed_out = 0
        self.session_changes = []

    def _asop_signed_out_remotely(self):
        self.signed_out += 1

    def _on_session_changed(self, reason=""):
        self.session_changes.append(reason)

    def _reap_worker(self, worker):
        pass


@pytest.fixture
def sync_worker(monkeypatch):
    """AsopLootWorker that runs at start(), on this thread."""
    from src.gui import workers

    class Now(workers.AsopLootWorker):
        def start(self):
            self.run()

    monkeypatch.setattr(workers, "AsopLootWorker", Now)


def asop_events_now():
    from src.utils import asop_events
    return asop_events.CLOCK.now()


def feed_for(qapp, account=CAN, pick="pick_ok"):
    asop = FakeAsop(pick)
    window = FakeWindow(account)
    page = LootPage()
    feed = LootFeed(window, page, request=asop)
    return feed, page, asop, window


class TestFeed:
    def test_first_sign_in_reads_once(self, qapp, sync_worker):
        feed, page, asop, _ = feed_for(qapp)
        feed.refresh()
        assert [c[:2] for c in asop.calls] == [("GET", "/loot")]
        assert isinstance(feed.fetch.data, asop_tabs.LootTab)

    def test_confirm_sends_the_key_then_reads_and_shows_the_ref(self, qapp, sync_worker):
        feed, page, asop, _ = feed_for(qapp)
        feed.refresh()
        asop.calls.clear()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        (m1, path, body, headers), (m2, path2, _, _) = asop.calls
        pick_path = "/guilds/g919/loot/sessions/ls1/pick"
        assert (m1, path, body) == ("POST", pick_path, {"itemId": "it1"})
        assert KEY_RE.fullmatch(headers["Idempotency-Key"])
        assert (m2, path2) == ("GET", "/loot")
        assert page.result_row.primary.text() == tr("tab_loot.picked", ref=REF)

    def test_a_refusal_is_shown_then_the_tab_is_read_again(self, qapp, sync_worker):
        feed, page, asop, _ = feed_for(qapp, pick="pick_not_your_turn")
        feed.refresh()
        asop.calls.clear()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert [c[0] for c in asop.calls] == ["POST", "GET"]
        assert page.result_row.primary.text() == tr("tab_loot.refused.not_your_turn")

    def test_a_missing_scope_refusal_stops_further_picks(self, qapp, sync_worker):
        feed, page, asop, _ = feed_for(qapp)
        asop.pick = AsopError(403, "no", "missing_scope")
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert feed.write_missing and not feed.can_pick()
        assert page.panels["turn"].rows[1].primary.text() == tr("tab_loot.write_scope")

    def test_a_not_enabled_pick_keeps_the_tab(self, qapp, sync_worker):
        # Writes need DESKTOP_TABS and DESKTOP_WRITES (ASOP PR #139): a pick
        # refused 404 not_enabled says so and never hides the tab, whose
        # read still works.
        feed, page, asop, _ = feed_for(qapp)
        asop.pick = AsopError(404, "Not enabled", "not_enabled")
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert page.result_row.primary.text() == tr("tab_loot.refused.not_enabled")
        assert not feed.fetch.not_enabled

    def test_a_not_enabled_pick_drops_pick_with_a_quiet_line(self, qapp, sync_worker):
        # As Jobs: ASOP refusing writes as not_enabled (DESKTOP_WRITES off)
        # drops Pick until the /me interval passes or a new sign-in, with a
        # quiet line that never asks to sign in again.
        from datetime import timedelta

        from src.utils import asop_home

        feed, page, asop, window = feed_for(qapp)
        asop.pick = AsopError(404, "Not enabled", "not_enabled")
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert feed.writes_off() and not feed.can_pick()
        rows = page.panels["turn"].rows
        line = rows[1]
        assert line.primary.text() == tr("tab_loot.writes_off")
        assert tr("tab_loot.writes_off") != tr("tab_loot.write_scope")
        assert not line.actionable
        assert not any(r.actionable for r in rows[2:])
        assert not any(tr("tab_loot.badge.pick") in b.text() for r in rows for b in r.badges)
        # A direct pick is refused with the same words, nothing sent.
        asop.calls.clear()
        feed.pick(turn_draft(), "it1", "k" * 10, "P4-AR Rifle")
        assert asop.calls == []
        assert page.result_row.primary.text() == tr("tab_loot.writes_off")
        # The /me interval later, Pick is back.
        feed.writes_off_at = asop_events_now() - timedelta(seconds=asop_home.POLL_S["me"])
        feed.refresh()
        assert feed.can_pick() and not feed.writes_off()
        assert page.panels["turn"].rows[1].primary.text() != tr("tab_loot.writes_off")
        # And a new sign-in clears it at once.
        feed.writes_off_at = asop_events_now()
        window._asop_account = dict(CAN, token="asopd_other")
        feed.refresh()
        assert feed.writes_off_at is None and feed.can_pick()

    def test_the_writes_off_line_is_translated_everywhere(self):
        for lang in sorted(p.name for p in (ROOT / "languages").iterdir() if p.is_dir()):
            leaf = json.loads((ROOT / "languages" / lang / "ui.json").read_text("utf-8"))[
                "tab_loot"]["writes_off"]
            if lang == "english":
                assert leaf == {"ht": "Picking from the overlay is switched off on ASOP",
                                "at": ""}
            else:
                assert leaf["ht"] == "" and leaf["at"].strip(), lang
                assert "ASOP" in leaf["at"], lang

    def test_the_feed_never_sends_without_the_scope(self, qapp, sync_worker):
        feed, page, asop, _ = feed_for(qapp, account=CANNOT)
        feed.refresh()
        asop.calls.clear()
        feed.pick(turn_draft(), "it1", "k" * 10, "P4-AR Rifle")
        assert asop.calls == []
        assert page.result_row.primary.text() == tr("tab_loot.write_scope")

    def test_sign_in_again(self, qapp, sync_worker):
        feed, page, _, window = feed_for(qapp, account=CANNOT)
        feed.on_action("turn", ACT_SIGN_IN_AGAIN)
        assert window.session_changes == ["needs_scope"]

    def test_a_401_signs_out(self, qapp, sync_worker):
        feed, page, asop, window = feed_for(qapp)
        asop.pick = AsopSignedOut(401, "gone")
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert window.signed_out == 1 and feed.fetch.expired

    def test_a_401_during_a_pick_shows_the_expired_words(self, qapp, sync_worker):
        feed, page, asop, window = feed_for(qapp)
        asop.pick = AsopSignedOut(401, "gone")
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        assert page.result_row.primary.text().startswith(tr("tabs.state.expired"))
        assert [c[0] for c in asop.calls].count("GET") == 1  # no read after the 401

    def test_the_usage_log_counts_picks_by_kind(self, qapp, sync_worker):
        feed, page, asop, window = feed_for(qapp)
        written = []
        window._sco_overlay = type("O", (), {"usage": type("U", (), {
            "write": lambda self, a, r: written.append((a, r))})(), "drawer": None})()
        feed.refresh()
        for pick in ("pick_ok", "pick_not_your_turn", AsopError(0, "timed out")):
            asop.pick = pick
            feed.unsure = None
            feed.refresh(fetch=True)
            page.panels["turn"].rows[1].activated.emit()
            page.confirm_row.confirm.click()
        assert written == [("loot_pick", "ok"), ("loot_pick", "not_your_turn"),
                           ("loot_pick", "no_answer")]

    def test_no_usage_log_when_it_is_off(self, qapp, sync_worker):
        feed, page, asop, window = feed_for(qapp)
        window._sco_overlay = type("O", (), {"usage": None, "drawer": None})()
        feed.refresh()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()   # nothing to write to, nothing breaks
        assert page.result_row.primary.text() == tr("tab_loot.picked", ref=REF)

    def test_polls_only_while_shown(self, qapp, sync_worker):
        feed, page, _, _ = feed_for(qapp)
        feed.refresh()
        assert not feed._timer.isActive()  # the page is not showing
        page.show()
        feed.refresh()
        assert feed._timer.isActive()
        page.hide()
        feed.refresh()
        assert not feed._timer.isActive()

    def test_not_enabled_hides_the_section_until_asop_says_otherwise(self, qapp, sync_worker):
        feed, page, asop, window = feed_for(qapp)

        class Drawer:   # BlueprintDrawer's switch for tabs ASOP turned off
            sections = ["home", "events", "loot", "blueprints"]
            off: set = set()

            def tab_server_off(self, tab):
                return tab in self.off

            def set_tab_server_off(self, tab, off):
                self.off = (self.off | {tab}) if off else (self.off - {tab})
                self.sections = [s for s in ["home", "events", "loot", "blueprints"]
                                 if s not in self.off]

            def set_sections(self, shown):   # never called by the feed
                raise AssertionError("the feed hides the tab only through set_tab_server_off")

        window._sco_overlay = type("O", (), {"drawer": Drawer(), "usage": None})()
        off = FIX["not_enabled"]["body"]

        def not_enabled(*a, **k):
            raise AsopError(404, off["error"], off["code"])

        feed._request = not_enabled
        feed.refresh()
        assert "loot" not in window._sco_overlay.drawer.sections
        assert feed._timer.isActive()  # asks again after the /me interval
        feed._request = asop
        feed._read()
        assert "loot" in window._sco_overlay.drawer.sections


class TestNoAnswer:
    """A pick ASOP did not answer may have landed (spec §3, W2)."""

    def unanswered(self, qapp, offline_read=True):
        feed, page, asop, window = feed_for(qapp, pick=AsopError(0, "timed out"))
        real = asop

        def request(method, path, **kw):
            if method == "GET" and offline_read:
                real.calls.append((method, path, None, {}))
                raise AsopError(0, "offline")
            return real(method, path, **kw)

        feed.refresh()
        feed._request = request
        asop.calls.clear()
        page.panels["turn"].rows[1].activated.emit()
        page.confirm_row.confirm.click()
        return feed, page, asop

    def pick_rows(self, page):
        return [r for r in page.panels["turn"].rows
                if any(b.text() == tab_loot.badge("pick") for b in r.badges)]

    def test_says_so_reads_at_once_and_holds_picks(self, qapp, sync_worker):
        feed, page, asop = self.unanswered(qapp)
        assert [c[0] for c in asop.calls] == ["POST", "GET"]
        assert page.result_row.primary.text() == tr("tab_loot.not_sent")
        assert feed.busy() and self.pick_rows(page) == []
        first = page.panels["turn"].rows[0]
        assert first.primary.text() == tr("tab_loot.again", item="P4-AR Rifle")

    def test_try_again_reuses_the_key(self, qapp, sync_worker):
        feed, page, asop = self.unanswered(qapp)
        key = asop.calls[0][3]["Idempotency-Key"]
        asop.calls.clear()
        page.panels["turn"].rows[0].activated.emit()
        question = tr("tab_loot.confirm_again", item="P4-AR Rifle")
        assert page.confirm_row.question.primary.text() == question
        page.confirm_row.confirm.click()
        method, path, body, headers = asop.calls[0]
        assert (method, body) == ("POST", {"itemId": "it1"})
        assert headers["Idempotency-Key"] == key

    def test_a_successful_read_brings_picks_back(self, qapp, sync_worker):
        feed, page, asop = self.unanswered(qapp, offline_read=False)
        # The follow-up read worked: the tab is what ASOP says now.
        assert feed.unsure is None and not feed.busy()
        assert self.pick_rows(page)
        assert page.result_row.primary.text() == tr("tab_loot.not_sent")


# ── No write from a hotkey ───────────────────────────────────────────────────


def test_a_tab_hotkey_opens_loot_and_writes_nothing(qapp, monkeypatch):
    from src.gui.sco_overlay import ScoOverlay
    o = ScoOverlay()
    o.set_reader(None)
    try:
        o.start()
        drawer = o.drawer
        monkeypatch.setattr(drawer, "activateWindow", lambda: None)
        show(drawer.loot_page)
        sent = picks(drawer.loot_page)
        o.toggle_tab("loot")
        assert drawer.open_section_name() == "loot"
        for target in (drawer, drawer.loot_page):
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F, Qt.Key.Key_Space):
                QTest.keyClick(target, key)
        assert sent == [] and drawer.loot_page.confirm_row is None
        # Even with a confirm row up, keys sent to the drawer do not confirm.
        click_pick(drawer.loot_page)
        for target in (drawer, drawer.loot_page):
            QTest.keyClick(target, Qt.Key.Key_Return)
        assert sent == [] and drawer.loot_page.confirm_row is not None
        assert drawer.loot_page.confirm_row.focusPolicy() == Qt.FocusPolicy.NoFocus
        o.toggle_tab("loot")
        assert not drawer.is_open() and sent == []
    finally:
        o.stop()


def test_nothing_but_the_page_asks_for_a_pick():
    """The pick's one way in is LootPage.pick_requested (a confirmed row):
    no hotkey or overlay code names it."""
    for name in ("sco_overlay.py", "global_hotkey.py", "overlay_tab.py"):
        text = (ROOT / "src/gui" / name).read_text("utf-8")
        assert "loot_pick" not in text and "pick_requested" not in text, name
