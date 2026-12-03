"""The overlay's Trades tab (docs/overlay-tabs/spec.md §1, §4, §6 tabs/trades):
the parser against the contract's examples, the order inside each panel,
every §4 state from fixtures (never locked), the compact page (panel order,
three rows then "+N more", glyph and word for status) and the feed's reads,
which only ever GET."""
from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QWidget

from src.gui import tab_page as tp
from src.gui import tab_trades as tt
from src.utils import asop_events, asop_home as h, asop_tabs as t
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop" / "tabs"
EXAMPLES = json.loads((FIX / "trades.json").read_text(encoding="utf-8"))
SERVER = json.loads((FIX / "server" / "trades.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
G919 = "https://asop.f919.org/dashboard/servers/g919/marketplace"
ACCOUNT = {"token": "asopd_x", "username": "Rook", "discordId": "100",
           "scopes": ["events:read", "market:read"]}


def data(name):
    return EXAMPLES[name]["body"]["data"]


def loaded(name="pending_unread", age_s=10, failed=False):
    tab = t.parse_trades_tab(data(name))
    return t.TabFetch(data=tab, loaded_at=NOW - timedelta(seconds=age_s),
                      tried_at=NOW, failed=failed)


def model(fetch, account=ACCOUNT, now=NOW):
    return tt.build_model(account, fetch, now)


# ── Parser ───────────────────────────────────────────────────────────────────


class TestParser:
    @pytest.mark.parametrize("name", [n for n, e in EXAMPLES.items()
                                      if not n.startswith("_") and e["status"] == 200])
    def test_every_ok_example_parses(self, name):
        tab = t.parse_trades_tab(data(name))
        assert tab is not None and tab.server_now == NOW

    def test_the_server_example_parses_every_row(self):
        tab = t.parse_trades_tab(SERVER["data"])
        assert [x.trade_id for x in tab.incoming] == ["clx7trade0001", "clx7trade0002"]
        first = tab.incoming[0]
        assert (first.item_name, first.quantity, first.other_name, first.status, first.unread) \
            == ("Quantanium", 6.5, "Kestrel", "PENDING", 2)
        assert first.last_message_at == datetime(2026, 12, 3, 20, 2, tzinfo=timezone.utc)
        assert tab.outgoing[0].last_message_at is not None
        assert tab.outgoing[1].last_message_at is None
        assert (tab.pending_incoming, tab.unread_total, tab.hidden_guilds) == (1, 3, 0)
        # asop.example is not ASOP: its links are dropped, never opened.
        assert all(x.web_url is None for x in tab.incoming + tab.outgoing)

    def test_asop_links_are_kept(self):
        tab = t.parse_trades_tab(data("pending_unread"))
        assert tab.incoming[0].web_url == G919

    def test_not_a_trades_answer(self):
        for bad in (None, [], {}, {"serverNow": "nope", "incoming": [], "outgoing": []},
                    {"serverNow": "2026-12-03T20:00:00Z", "incoming": {}, "outgoing": []},
                    {"serverNow": "2026-12-03T20:00:00Z", "incoming": []}):
            assert t.parse_trades_tab(bad) is None

    def test_malformed_rows_are_left_out(self):
        raw = json.loads(json.dumps(data("pending_unread")))
        raw["incoming"][0]["status"] = "HAGGLING"
        del raw["incoming"][1]["tradeId"]
        raw["incoming"][2]["updatedAt"] = "yesterday"
        raw["outgoing"][0] = "not a row"
        tab = t.parse_trades_tab(raw)
        assert len(tab.incoming) == 0 and len(tab.outgoing) == 2

    def test_bad_counts_read_as_zero(self):
        raw = json.loads(json.dumps(data("pending_unread")))
        raw["incoming"][0]["unread"] = -3
        raw["unreadTotal"] = "lots"
        tab = t.parse_trades_tab(raw)
        assert tab.incoming[0].unread == 0 and tab.unread_total == 0

    def test_the_registry_reads_it(self):
        assert t.TABS["trades"].parse(data("empty")) is not None
        assert t.TABS["trades"].built and t.tab_visible("trades")


# ── Order inside the panels (spec §1) ────────────────────────────────────────


def _trade(tid, status, minutes_ago):
    return t.Trade(tid, "g", "Item", 1, "", "X", status, NOW - timedelta(minutes=minutes_ago),
                   0, None, None)


class TestOrder:
    def test_incoming_moves_only_pending_up_keeping_asops_order(self):
        # ASOP sends newest by createdAt; updatedAt says nothing about that.
        tab = t.TradesTab(NOW, (_trade("a", "ACCEPTED", 1), _trade("b", "PENDING", 90),
                                _trade("c", "DECLINED", 5), _trade("d", "PENDING", 10)),
                          (), 2, 0)
        assert [x.trade_id for x in t.trades_incoming(tab)] == ["b", "d", "a", "c"]

    def test_outgoing_keeps_asops_order(self):
        tab = t.TradesTab(NOW, (), (_trade("a", "PENDING", 30), _trade("b", "DECLINED", 2)),
                          0, 0)
        assert [x.trade_id for x in t.trades_outgoing(tab)] == ["a", "b"]

    def test_the_fixtures_top_row_answers_question_one(self):
        rows = t.trades_incoming(t.parse_trades_tab(data("pending_unread")))
        assert rows[0].pending and rows[0].unread == 2

    def test_web_url_prefers_a_pending_rows_link_else_the_dashboard(self):
        tab = t.parse_trades_tab(data("pending_unread"))
        assert t.trades_web_url(tab, "fallback") == G919
        assert t.trades_web_url(t.parse_trades_tab(SERVER["data"]), "fallback") == "fallback"
        assert t.trades_web_url(None, "fallback") == "fallback"


# ── States (spec §4, redesign §5): every one from fixtures, never locked ─────


class TestStates:
    def kinds(self, m):
        return m.incoming.kind, m.outgoing.kind

    def test_loading(self):
        assert self.kinds(model(t.TabFetch(in_flight=True))) == (h.LOADING, h.LOADING)

    def test_ready(self):
        m = model(loaded())
        assert self.kinds(m) == (h.READY, h.READY)
        assert len(m.incoming.rows) == 3 and m.incoming.more == 0

    def test_empty(self):
        assert self.kinds(model(loaded("empty"))) == (h.EMPTY, h.EMPTY)

    def test_error_with_nothing_cached(self):
        fetch = t.record(t.TabFetch(), t.FAILED, now=NOW)
        assert self.kinds(model(fetch)) == (h.ERROR, h.ERROR)

    def test_stale_after_five_minutes(self):
        assert self.kinds(model(loaded(age_s=299))) == (h.READY, h.READY)
        m = model(loaded(age_s=300))
        assert self.kinds(m) == (h.STALE, h.STALE) and not m.incoming.offline

    def test_offline_shows_the_cached_answer(self):
        fetch = t.record(loaded(), t.OFFLINE, now=NOW)
        m = model(fetch)
        assert self.kinds(m) == (h.STALE, h.STALE) and m.incoming.offline
        assert len(m.incoming.rows) == 3

    def test_expired(self):
        fetch = t.record(loaded(), t.SIGNED_OUT_OUTCOME, now=NOW)
        assert self.kinds(model(fetch)) == (h.EXPIRED, h.EXPIRED)
        assert self.kinds(model(fetch, account=None)) == (h.EXPIRED, h.EXPIRED)

    def test_signed_out(self):
        assert self.kinds(model(t.TabFetch(), account=None)) == (h.SIGNED_OUT, h.SIGNED_OUT)

    def test_needs_scope_from_the_403_example(self):
        body = EXAMPLES["missing_scope"]["body"]
        outcome = t.outcome_of(AsopError(403, body["error"], body["code"]))
        fetch = t.record(t.TabFetch(), outcome, now=NOW)
        assert self.kinds(model(fetch)) == (h.NEEDS_SCOPE, h.NEEDS_SCOPE)

    def test_needs_scope_from_an_old_sign_in(self):
        old = dict(ACCOUNT, scopes=["events:read"])
        assert self.kinds(model(loaded(), account=old)) == (h.NEEDS_SCOPE, h.NEEDS_SCOPE)

    def test_not_enabled_hides_the_tab(self):
        body = EXAMPLES["not_enabled"]["body"]
        outcome = t.outcome_of(AsopError(404, body["error"], body["code"]))
        assert outcome == t.NOT_ENABLED
        assert not t.tab_visible("trades", t.record(t.TabFetch(), outcome, now=NOW))

    @pytest.mark.parametrize("fetch", [t.TabFetch(), loaded(), loaded("empty"),
                                       t.record(t.TabFetch(), t.FAILED, now=NOW)])
    def test_never_locked(self, fetch):
        m = model(fetch)
        assert h.LOCKED not in self.kinds(m)
        # Even with a /me that would lock a lockable tab.
        bare = h.Access(servers=(), servers_unavailable=False)
        s = t.tab_panel_state("trades", account=ACCOUNT, access=bare, fetch=fetch, rows=[],
                              now=NOW)
        assert s.kind != h.LOCKED

    def test_polls_every_minute_and_only_while_shown(self):
        fetch = loaded(age_s=61)
        assert t.poll_s("trades") == 60
        assert t.tab_due("trades", fetch, NOW, visible=True)
        assert not t.tab_due("trades", fetch, NOW, visible=False)
        assert not t.tab_due("trades", loaded(age_s=30), NOW, visible=True)


# ── Rows ─────────────────────────────────────────────────────────────────────


class TestRows:
    def test_glyph_and_word_never_colour_alone(self):
        tab = t.parse_trades_tab(data("pending_unread"))
        for trade in tab.incoming + tab.outgoing:
            row = tt.trade_row(trade, NOW)
            assert row.glyph == tt.STATUS_GLYPH[trade.status]
            assert row.badges[0] == tr(f"tab_trades.status.{trade.status.lower()}")
            # Plain strings: neutral badges, no colour carrying the meaning.
            assert all(isinstance(b, str) for b in row.badges)

    def test_unread_badge(self):
        trade = t.parse_trades_tab(data("pending_unread")).incoming[0]
        row = tt.trade_row(trade, NOW)
        assert row.badges == ("Pending", "2 unread")
        assert row.primary == "Quantanium" and row.secondary == "×12.5 · Ava"

    def test_time_is_relative_to_the_last_message(self):
        trade = t.parse_trades_tab(data("pending_unread")).incoming[0]
        assert tt.trade_row(trade, NOW).meta == tr("home.time.min_ago", n=20)
        quiet = replace(trade, last_message_at=None)
        assert tt.trade_row(quiet, NOW).meta == tr("home.time.h_ago", n=2)


# ── The page ─────────────────────────────────────────────────────────────────


@pytest.fixture
def page(qapp):
    p = tt.TradesPage()
    p.resize(360, 700)
    yield p
    p.deleteLater()


def capture(signal):
    got = []
    signal.connect(lambda *a: got.append(a))
    return got


def many_pending(n):
    raw = json.loads(json.dumps(data("pending_unread")))
    row = raw["incoming"][0]
    raw["incoming"] = [dict(row, tradeId=f"p{i}") for i in range(n)]
    return t.TabFetch(data=t.parse_trades_tab(raw), loaded_at=NOW, tried_at=NOW)


class TestPage:
    def test_panel_order_is_the_spec_order(self, page):
        assert list(page.panels) == ["incoming", "outgoing"]
        assert page.panels["incoming"].title.text() == "Requests on your listings"
        assert page.panels["outgoing"].title.text() == "Your requests"
        assert not page.panels["incoming"].freshness.isHidden()
        assert page.panels["outgoing"].freshness.isHidden()

    def test_top_row_is_the_pending_request_with_its_unread_badge(self, page):
        page.set_model(model(loaded()))
        first = page.panels["incoming"].rows[0]
        assert first.primary.text() == "Quantanium"
        assert [b.text() for b in first.badges] == ["Pending", "2 unread"]
        assert first.glyph.text() == "…"

    def test_three_rows_then_more(self, page):
        page.set_model(model(many_pending(7)))
        panel = page.panels["incoming"]
        assert len(panel.rows) == 3
        assert panel.footer.text() == tr("tabs.more", n=4) and not panel.footer.isHidden()
        urls = capture(page.open_url)
        panel.footer_action.emit()
        assert urls == [(G919,)]

    def test_footer_link_is_open_trades_on_asop(self, page):
        page.set_model(model(loaded()))
        assert page.open_asop.text() == "Open trades on ASOP" and not page.open_asop.isHidden()
        page.set_model(model(loaded("empty")))
        assert page.open_asop.text() == "Open trades on ASOP"
        urls = capture(page.open_url)
        page.open_asop.click()
        assert urls == [(tt.DASHBOARD_URL,)]

    def test_a_row_opens_its_trade(self, page):
        page.set_model(model(loaded()))
        urls = capture(page.open_url)
        page.panels["outgoing"].rows[0].activated.emit()
        assert urls == [(G919,)]

    def test_empty_lines(self, page):
        page.set_model(model(loaded("empty")))
        assert page.panels["incoming"].state.kind == "empty"
        assert page.panels["incoming"].state.title.text() == tr("tab_trades.incoming.empty")
        assert page.panels["outgoing"].state.title.text() == tr("tab_trades.outgoing.empty")

    @pytest.mark.parametrize("fetch, account, kind", [
        (t.TabFetch(), None, "signed_out"),
        (t.TabFetch(expired=True), ACCOUNT, "expired"),
        (t.TabFetch(missing_scope=True), ACCOUNT, "needs_scope"),
        (t.TabFetch(failed=True, tried_at=NOW), ACCOUNT, "error"),
    ])
    def test_message_states(self, page, fetch, account, kind):
        page.set_model(model(fetch, account=account))
        for key in tt.PANELS:
            assert page.panels[key].state.kind == kind

    def test_loading_shows_the_skeleton(self, page):
        page.show()
        page.set_model(model(t.TabFetch(in_flight=True)))
        assert page.panels["incoming"].skeleton.isVisible()
        page.hide()

    def test_stale_and_offline_rows_stay_with_the_freshness_line(self, page):
        page.set_model(model(t.record(loaded(), t.OFFLINE, now=NOW)))
        panel = page.panels["incoming"]
        assert len(panel.rows) == 3
        assert "Offline" in panel.freshness.text()

    def test_nothing_writes_and_nothing_takes_focus(self, page):
        page.set_model(model(loaded()))
        writes = capture(page.write_confirmed)
        for key in tt.PANELS:
            for row in page.panels[key].rows:
                row.activated.emit()
        assert page.confirm_row is None and writes == []
        for widget in page.findChildren(QWidget):
            assert widget.focusPolicy() == Qt.FocusPolicy.NoFocus, widget

    def test_retranslate_keeps_the_rows(self, page):
        page.set_model(model(loaded()))
        page.retranslate_ui()
        assert page.open_asop.text() == "Open trades on ASOP"
        assert len(page.panels["incoming"].rows) == 3


# ── The feed (reads only) ────────────────────────────────────────────────────


class FakeDrawer:
    """The drawer's one switch for a tab ASOP turned off."""

    def __init__(self):
        self.off, self.calls = set(), []

    def tab_server_off(self, tab):
        return tab in self.off

    def set_tab_server_off(self, tab, off):
        self.calls.append((tab, off))
        (self.off.add if off else self.off.discard)(tab)


class FakeWindow:
    def __init__(self, account=ACCOUNT):
        self._asop_account = account
        self._close_committed = False
        self.calls = []
        self._sco_overlay = SimpleNamespace(drawer=FakeDrawer())

    def _reap_worker(self, worker):
        worker.quit()
        worker.wait()

    def _asop_signed_out_remotely(self):
        self.calls.append("signed_out")
        self._asop_account = None

    def _on_asop_sign_in(self):
        self.calls.append("sign_in")

    def _on_session_changed(self, reason=""):
        self.calls.append(("session", reason))


class FakeRequest:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, method, path, token=None, **kw):
        self.calls.append((method, path))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def settle(feed, timeout=5.0):
    end = time.monotonic() + timeout
    while feed._worker is not None and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()
    assert feed._worker is None


@pytest.fixture
def clock():
    asop_events.CLOCK.reset()
    yield
    asop_events.CLOCK.reset()


def make_feed(page, answer, account=ACCOUNT):
    window, request = FakeWindow(account), FakeRequest(answer)
    feed = tt.TradesFeed(window, page, request=request)
    return feed, window, request


class TestFeed:
    def test_reads_while_the_page_shows_and_only_with_get(self, page, clock):
        feed, _w, request = make_feed(page, data("pending_unread"))
        page.show()
        feed.sync(True)
        settle(feed)
        assert request.calls == [("GET", "/trades")]
        assert feed.fetch.data is not None and len(page.panels["incoming"].rows) == 3
        page.hide()
        feed.sync(False)

    def test_hidden_page_reads_nothing(self, page, clock):
        feed, _w, request = make_feed(page, data("pending_unread"))
        feed.sync(True)
        settle(feed)
        assert request.calls == []
        assert page.panels["incoming"].state.kind != "locked"
        feed.sync(False)

    def test_not_enabled_hides_the_tab(self, page, clock):
        body = EXAMPLES["not_enabled"]["body"]
        feed, window, request = make_feed(page, AsopError(404, body["error"], body["code"]))
        drawer = window._sco_overlay.drawer
        page.show()
        feed.sync(True)
        settle(feed)
        assert drawer.calls == [("trades", True)] and not feed.shown
        page.hide()
        feed.sync(False)

    @pytest.mark.parametrize("forget", ["new_token", "signed_out"])
    def test_a_new_or_forgotten_sign_in_shows_the_tab_again(self, page, clock, forget):
        body = EXAMPLES["not_enabled"]["body"]
        feed, window, request = make_feed(page, AsopError(404, body["error"], body["code"]))
        drawer = window._sco_overlay.drawer
        page.show()
        feed.sync(True)
        settle(feed)
        assert drawer.tab_server_off("trades")
        if forget == "new_token":
            window._asop_account = dict(ACCOUNT, token="another-token")
        else:
            window._asop_account = None  # a 401 forgot the account
        request.answer = data("empty")
        feed.sync(True)
        settle(feed)
        assert drawer.calls[-1] == ("trades", False) and feed.shown
        page.hide()
        feed.sync(False)

    def test_a_401_signs_out_and_says_the_session_ended(self, page, clock):
        feed, window, _r = make_feed(page, AsopSignedOut(401, "gone"))
        page.show()
        feed.sync(True)
        settle(feed)
        assert window.calls == ["signed_out"]
        feed.sync(False)  # the window forgot the account
        assert page.panels["incoming"].state.kind == "expired"
        page.hide()

    def test_offline_keeps_the_last_answer(self, page, clock):
        feed, _w, request = make_feed(page, data("pending_unread"))
        page.show()
        feed.sync(True)
        settle(feed)
        request.answer = AsopError(0, "unreachable")
        feed.read()
        settle(feed)
        assert feed.fetch.failed and feed.fetch.data is not None
        assert page.panels["incoming"].rows and "Offline" in page.panels[
            "incoming"].freshness.text()
        page.hide()
        feed.sync(False)

    def test_actions(self, page, clock):
        feed, window, request = make_feed(page, data("empty"))
        feed.on_action("incoming", tp.ACT_SIGN_IN)
        feed.on_action("incoming", tp.ACT_SIGN_IN_AGAIN)
        assert window.calls == ["sign_in", ("session", "needs_scope")]
        feed.sync(False)
        feed.on_action("incoming", tp.ACT_RETRY)
        settle(feed)
        assert request.calls == [("GET", "/trades")]

    def test_a_new_sign_in_drops_the_old_answer(self, page, clock):
        feed, window, _r = make_feed(page, data("pending_unread"))
        page.show()
        feed.sync(True)
        settle(feed)
        page.hide()
        feed.sync(False)
        window._asop_account = dict(ACCOUNT, token="asopd_y")
        feed.sync(False)
        assert feed.fetch.data is None

    def test_close_stops_reading(self, page, clock):
        feed, _w, request = make_feed(page, data("empty"))
        assert feed.stop_for_close(1000) is None
        page.show()
        feed.sync(True)
        feed.read()
        assert request.calls == []
        page.hide()


class TestPastTheRows:
    """Unread and Pending trades past the rows on screen get a note, and each
    panel's "+N more" goes to its own server's page."""

    G777 = "https://asop.f919.org/dashboard/servers/g777/marketplace"

    def raw(self):
        raw = json.loads(json.dumps(data("pending_unread")))
        for row in raw["outgoing"]:
            row["webUrl"] = self.G777
        return raw

    def fetch(self, raw):
        return t.TabFetch(data=t.parse_trades_tab(raw), loaded_at=NOW, tried_at=NOW)

    def test_hidden_counts(self):
        raw = self.raw()
        raw["unreadTotal"], raw["pendingIncoming"] = 7, 5
        tab = t.parse_trades_tab(raw)
        # Shown: t1 (2 unread, Pending), t2 (Pending), t3; t4 (1 unread), t5, t6.
        assert t.trades_hidden_counts(tab, 3, 3) == (7 - 3, 5 - 2)
        assert t.trades_hidden_counts(tab, 1, 0) == (7 - 2, 5 - 1)
        assert t.trades_hidden_counts(t.parse_trades_tab(data("pending_unread")), 3, 3) == (0, 0)
        assert t.trades_hidden_counts(None, 3, 3) == (0, 0)

    def test_the_note_under_the_first_panel_with_rows(self, page):
        raw = self.raw()
        raw["unreadTotal"], raw["pendingIncoming"] = 7, 5
        page.set_model(model(self.fetch(raw)))
        note = page.panels["incoming"].note
        assert not note.isHidden()
        assert note.text() == "3 more pending on ASOP · 4 more unread on ASOP"
        assert page.panels["outgoing"].note.isHidden()

    def test_unread_alone(self, page):
        raw = self.raw()
        raw["unreadTotal"] = 5
        page.set_model(model(self.fetch(raw)))
        assert page.panels["incoming"].note.text() == tr("tab_trades.note.unread_more", n=2)

    def test_the_note_goes_under_outgoing_when_incoming_is_empty(self, page):
        raw = self.raw()
        raw["incoming"], raw["pendingIncoming"], raw["unreadTotal"] = [], 2, 1
        page.set_model(model(self.fetch(raw)))
        assert page.panels["incoming"].note.isHidden()
        assert page.panels["outgoing"].note.text() == tr("tab_trades.note.pending_more", n=2)

    def test_no_note_when_everything_shows(self, page):
        page.set_model(model(loaded()))
        assert all(page.panels[k].note.isHidden() for k in tt.PANELS)

    def test_more_goes_to_each_panels_own_server(self, page):
        raw = self.raw()
        row = raw["outgoing"][0]
        raw["outgoing"] = [dict(row, tradeId=f"o{i}") for i in range(5)]
        raw["incoming"] = [dict(raw["incoming"][0], tradeId=f"i{i}") for i in range(5)]
        page.set_model(model(self.fetch(raw)))
        urls = capture(page.open_url)
        page.panels["incoming"].footer_action.emit()
        page.panels["outgoing"].footer_action.emit()
        assert urls == [(G919,), (self.G777,)]

    def test_a_panel_with_no_link_falls_back_to_the_tab_link(self):
        raw = self.raw()
        for r in raw["outgoing"]:
            r["webUrl"] = "https://elsewhere.example/x"
        m = model(self.fetch(raw))
        assert m.more_urls == {"incoming": G919, "outgoing": G919}


class TestClose:
    def test_a_read_still_running_is_handed_back(self, page, clock):
        import threading
        gate = threading.Event()

        def slow(method, path, token=None, **kw):
            gate.wait(5)
            return data("empty")

        feed = tt.TradesFeed(FakeWindow(), page, request=slow)
        feed.sync(False)
        feed.read()
        worker = feed._worker
        assert feed.stop_for_close(10) is worker and feed._worker is None
        gate.set()
        assert worker.wait(5000)


# ── The drawer ───────────────────────────────────────────────────────────────


def test_the_drawer_has_the_trades_section(qapp):
    from src.gui import sco_overlay
    drawer = sco_overlay.BlueprintDrawer()
    try:
        assert sco_overlay.section_available("trades")
        assert isinstance(drawer.trades_page, tt.TradesPage)
        assert "trades" in drawer.shown_sections()
        assert drawer.trades_page.focusPolicy() == Qt.FocusPolicy.NoFocus
    finally:
        drawer.deleteLater()
