"""The overlay's Trades tab (docs/overlay-tabs/spec.md §1, §4, §6 ``tabs/trades``).

Read only. It answers, in this order: does anyone want to buy what I
listed (Requests on your listings, Pending first, an unread badge), did
anyone reply (the unread badges), and what happened to the trades I asked
for (Your requests, a status badge). Accepting, declining and messages stay
on the website: nothing here writes (spec §3, W3-W6 not approved).

``TradesPage`` draws one ``TradesTab`` answer (``asop_tabs.parse_trades_tab``)
on ``TabPage``; ``TradesFeed`` reads ``/api/desktop/trades`` every 60 s while
the page shows (``asop_tabs.tab_due``) and keeps the tab's ``TabFetch``.
Trades has no locked state: ASOP shows a trade to its buyer and seller only,
with no role or module check, so the panels are never locked.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import QEvent, QObject, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices

from src.gui.home_view import ago
from src.gui.tab_page import (
    ACT_OPEN_ASOP, ACT_REFRESH, ACT_RETRY, ACT_SIGN_IN, ACT_SIGN_IN_AGAIN, RowSpec, TabPage,
)
from src.utils import asop_events, asop_home, asop_tabs
from src.utils.asop_signatures import ASOP_BASE_URL
from src.utils.i18n import tr

logger = logging.getLogger(__name__)

TAB = "trades"
INCOMING, OUTGOING = "incoming", "outgoing"
PANELS = (INCOMING, OUTGOING)  # spec §1 order: requests on my listings, then mine
# Where "Open trades on ASOP" goes when no trade carries a link of its own.
DASHBOARD_URL = ASOP_BASE_URL + "/dashboard"
# A row's click: ACT_TRADE + trade id (opens that trade's link).
ACT_TRADE = "trade:"
# Status glyph beside the status word (never colour alone, spec §4).
STATUS_GLYPH = {"PENDING": "…", "ACCEPTED": "✓", "DECLINED": "✕", "CANCELLED": "–"}
TICK_MS = 5_000


def _qty(quantity: float) -> str:
    return f"{quantity:g}"


def status_word(status: str) -> str:
    return tr(f"tab_trades.status.{status.lower()}")


def trade_row(trade: asop_tabs.Trade, now: datetime) -> RowSpec:
    """One trade as a compact row: item, how much and who, when it last
    moved, the status glyph, and badges for the status word and unread
    messages."""
    moved = max(trade.updated_at, trade.last_message_at or trade.updated_at)
    minutes = max(0, int((now - moved).total_seconds()) // 60)
    badges = [status_word(trade.status)]
    if trade.unread:
        badges.append(tr("tab_trades.badge.unread", n=trade.unread))
    return RowSpec(
        primary=trade.item_name,
        secondary=tr("tab_trades.row.detail", qty=_qty(trade.quantity), name=trade.other_name),
        meta=ago(minutes),
        glyph=STATUS_GLYPH.get(trade.status, ""),
        badges=tuple(badges),
        action=ACT_TRADE + trade.trade_id,
    )


@dataclass(frozen=True)
class TradesModel:
    """What the page draws: each panel's state and rows, and the tab's link."""

    incoming: asop_home.PanelState
    incoming_rows: tuple[RowSpec, ...]
    outgoing: asop_home.PanelState
    outgoing_rows: tuple[RowSpec, ...]
    web_url: str
    urls: dict  # trade id -> its link (or the tab's)
    more_urls: dict  # panel -> where its "+N more" goes (its own server's page)
    note: str = ""  # unread or Pending trades no row on screen shows


def hidden_note(unread: int, pending: int) -> str:
    """The note for trades past the rows on screen ("2 more unread on ASOP")."""
    parts = []
    if pending:
        parts.append(tr("tab_trades.note.pending_more", n=pending))
    if unread:
        parts.append(tr("tab_trades.note.unread_more", n=unread))
    return " · ".join(parts)


def build_model(account, fetch: asop_tabs.TabFetch, now: datetime) -> TradesModel:
    """The Trades tab from *fetch* (its ``TabFetch``) for *account* at *now*."""
    tab: Optional[asop_tabs.TradesTab] = fetch.data
    unavailable = bool(tab is not None and tab.servers_unavailable)
    web_url = asop_tabs.trades_web_url(tab, DASHBOARD_URL)
    out, more_urls = {}, {}
    for panel, trades in ((INCOMING, asop_tabs.trades_incoming(tab)),
                          (OUTGOING, asop_tabs.trades_outgoing(tab))):
        more_urls[panel] = asop_tabs.trades_panel_url(trades, web_url)
        rows = [trade_row(x, now) for x in trades]
        state = asop_tabs.tab_panel_state(
            TAB, account=account, access=None, fetch=fetch, rows=rows, now=now, panel=panel,
            unavailable_by_server=unavailable)
        # The state holds the rows already capped to the density, with the
        # rest counted in ``more``: the page draws those, so "+N more"
        # counts the rest once.
        out[panel] = (state, tuple(state.rows))
    urls = {x.trade_id: x.web_url or web_url
            for x in (tab.incoming + tab.outgoing if tab is not None else ())}
    unread, pending = asop_tabs.trades_hidden_counts(
        tab, len(out[INCOMING][1]), len(out[OUTGOING][1]))
    return TradesModel(out[INCOMING][0], out[INCOMING][1], out[OUTGOING][0], out[OUTGOING][1],
                       web_url, urls, more_urls, hidden_note(unread, pending))


class TradesPage(TabPage):
    """The Trades tab's page in the drawer. Rows open their trade on ASOP;
    the footer "Open trades on ASOP" opens the tab's link."""

    def __init__(self, in_overlay: bool = True, parent=None):
        super().__init__(TAB, [(INCOMING, tr("tab_trades.incoming.title")),
                               (OUTGOING, tr("tab_trades.outgoing.title"))],
                         in_overlay=in_overlay, parent=parent)
        self._urls: dict = {}
        self.model: Optional[TradesModel] = None
        self.open_asop.setText(tr("tab_trades.open"))
        self.action_requested.connect(self._on_row)

    def set_model(self, model: TradesModel) -> None:
        self.model = model
        self._urls = dict(model.urls)
        self.set_web_url(model.web_url)
        self.show_panel(INCOMING, model.incoming, model.incoming_rows,
                        empty=tr("tab_trades.incoming.empty"),
                        more_url=model.more_urls.get(INCOMING, ""))
        self.show_panel(OUTGOING, model.outgoing, model.outgoing_rows,
                        empty=tr("tab_trades.outgoing.empty"),
                        more_url=model.more_urls.get(OUTGOING, ""))
        self._add_note(model.note)

    def _add_note(self, note: str) -> None:
        """Put *note* under the first panel showing rows, after its own note."""
        if not note:
            return
        panel = next((self.panels[k] for k in PANELS if self.panels[k].rows), None)
        if panel is None:
            return
        text = " · ".join(x for x in (panel.note.text(), note) if x)
        panel.note.setText(text)
        panel.note.setVisible(True)

    def _on_row(self, _panel: str, key: str) -> None:
        if key.startswith(ACT_TRADE):
            url = self._urls.get(key[len(ACT_TRADE):]) or self.web_url
            if url:
                self.open_url.emit(url)

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        self.open_asop.setText(tr("tab_trades.open"))
        for key in PANELS:
            title = tr(f"tab_trades.{key}.title")
            self.panels[key].title.setText(title)
            self.panels[key].title.setAccessibleName(title)
        if self.model is not None:
            self.set_model(self.model)


class TradesFeed(QObject):
    """The Trades tab's reads and state, owned by MainWindow.

    ``sync(wanted)`` turns it on (signed in, the overlay running, the
    drawer and its Trades section switched on) or off. While on, a tick
    every ``TICK_MS`` reads ``/trades`` when ``asop_tabs.tab_due`` says so:
    every 60 s while the page shows, never while it is hidden, and after
    ASOP said the tab is off (404 ``not_enabled``) once per ``/me``
    interval, page shown or not. When ASOP turns the tab off or on again
    the feed hides or shows it through the drawer's one switch,
    ``set_tab_server_off`` (a new or forgotten sign-in shows it again).

    *window* is the MainWindow: the feed reads ``_asop_account`` and
    ``_close_committed`` and calls ``_asop_signed_out_remotely()``,
    ``_on_asop_sign_in()``, ``_on_session_changed(reason)`` and
    ``_reap_worker(worker)``."""

    def __init__(self, window, page: TradesPage, request=None):
        super().__init__(page)
        self._w = window
        self.page = page
        self._request = request
        self.fetch = asop_tabs.TabFetch()
        self._token: Optional[str] = None
        self._worker = None
        self._again = False
        self._closed = False
        self.wanted = False
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        page.installEventFilter(self)
        page.action_requested.connect(self.on_action)
        page.open_url.connect(self._open)
        self.redraw()

    # ── State ────────────────────────────────────────────────────────────

    def _account(self):
        return getattr(self._w, "_asop_account", None)

    @property
    def shown(self) -> bool:
        return asop_tabs.tab_visible(TAB, self.fetch)

    def sync(self, wanted: bool) -> None:
        """Turn reading on or off, and notice a new or forgotten sign-in."""
        if self._closed:
            return
        account = self._account()
        token = None if account is None else account.get("token")
        if token != self._token:
            expired = self.fetch.expired
            self._token = token
            # A 401 forgot the account: the panels say the session ended.
            self.fetch = asop_tabs.TabFetch(expired=expired and token is None)
            self._again = False
            self._apply_server_off()
        self.wanted = bool(wanted and token)
        if self.wanted:
            if not self._timer.isActive():
                self._timer.start()
            self._tick()
        else:
            self._timer.stop()
        self.redraw()

    def _apply_server_off(self) -> None:
        """Hide the drawer's Trades tab while ASOP says 404 not_enabled, and
        show it again once it doesn't (``set_tab_server_off``)."""
        drawer = getattr(getattr(self._w, "_sco_overlay", None), "drawer", None)
        if drawer is not None and drawer.tab_server_off(TAB) != (not self.shown):
            drawer.set_tab_server_off(TAB, not self.shown)

    def redraw(self) -> None:
        self.page.set_model(build_model(self._account(), self.fetch,
                                        asop_events.CLOCK.now()))

    # ── Reading ──────────────────────────────────────────────────────────

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if obj is self.page and event.type() == QEvent.Type.Show and self.wanted:
            QTimer.singleShot(0, self._tick)  # opening the tab reads it when due
        return False

    def _tick(self) -> None:
        if not self.wanted or self._closed:
            return
        now = asop_events.CLOCK.now()
        if asop_tabs.tab_due(TAB, self.fetch, now, self.page.isVisible()):
            self.read()
        else:
            self.redraw()  # "Updated 2 min ago" and the stale state move on

    def read(self) -> None:
        """Read the tab now. One read at a time: one asked meanwhile runs next."""
        if self._token is None or self._closed or getattr(self._w, "_close_committed", False):
            return
        if self._worker is not None:
            self._again = True
            return
        from src.gui.workers import AsopTabFetchWorker
        worker = AsopTabFetchWorker(TAB, self._token, self._request)
        worker.token = self._token
        worker.finished.connect(lambda outcome, data, w=worker: self._on_read(w, outcome, data))
        self._worker = worker
        self.fetch.in_flight = True
        self.redraw()
        worker.start()

    def _on_read(self, worker, outcome: str, data) -> None:
        if worker is not self._worker:
            return
        self._worker = None
        self._w._reap_worker(worker)
        if self._closed or worker.token != self._token:
            return
        self.fetch = asop_tabs.record(self.fetch, outcome, data, asop_events.CLOCK.now())
        if outcome == asop_tabs.SIGNED_OUT_OUTCOME:
            self.redraw()
            self._w._asop_signed_out_remotely()
            return
        self._apply_server_off()
        again, self._again = self._again, False
        if again:
            self.read()
        else:
            self.redraw()

    # ── Actions (no writes: every one reads or opens ASOP) ───────────────

    def on_action(self, _panel: str, key: str) -> None:
        if key in (ACT_RETRY, ACT_REFRESH):
            self.read()
        elif key == ACT_SIGN_IN:
            self._w._on_asop_sign_in()
        elif key == ACT_SIGN_IN_AGAIN:
            from src.utils import asop_session
            self._w._on_session_changed(asop_session.REASON_NEEDS_SCOPE)
        elif key == ACT_OPEN_ASOP:
            self._open(self.page.web_url or DASHBOARD_URL)

    @staticmethod
    def _open(url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    # ── Close ────────────────────────────────────────────────────────────

    def stop_for_close(self, wait_ms: int):
        """Stop polling and wait up to *wait_ms* (MainWindow's
        ``ASOP_FETCH_CLOSE_WAIT_MS``) for a read still running (its own
        timeout bounds it). Returns a read still running after that, for
        the caller (MainWindow) to keep, so Qt never destroys a live thread
        whatever happens to the page; None when there is none."""
        self._timer.stop()
        self._closed = True
        worker, self._worker = self._worker, None
        if worker is None or worker.wait(wait_ms):
            return None
        logger.warning("ASOP: the trades read still running at exit")
        return worker


__all__ = ["ACT_TRADE", "DASHBOARD_URL", "INCOMING", "OUTGOING", "PANELS", "STATUS_GLYPH",
           "TradesFeed", "TradesModel", "TradesPage", "build_model", "status_word",
           "trade_row"]
