"""The overlay's Loot tab (docs/overlay-tabs/spec.md, branch ``tabs/loot``).

Four panels, in the order of the tab's questions (spec §1, §4):

1. Your turn: the drafts waiting on me, my turn first ("Your turn"), the
   items left, and Pick per item (W2) behind a confirm row.
2. Your wins (7 days).
3. Last op: item, winner, "You".
4. Not delivered: only when ASOP says the reader may see it
   (``canSeeUndelivered``).

``LootPage`` draws a ``asop_tabs.LootTab`` with ``TabPage`` (only the
redesign components, compact, ``in_overlay``). ``LootFeed`` reads ``/loot``
while the tab shows (30 s near my turn, else 120 s; ``asop_tabs.poll_s``),
sends a confirmed pick and shows its result: ASOP's ``auditRef`` ("Picked.
Ref 7KQ2") or the refusal in words, then the tab as it is now.

A pick goes out only from ``TabPage.write_confirmed``: a click on Pick, then
a click on Confirm (the drawer never takes keyboard focus, so no key confirms
it, spec §3). No hotkey reaches it, and each confirm gets a fresh
Idempotency-Key. A pick ASOP did not answer may have landed: Pick rows stay
off until a read succeeds, the tab reads at once, and "Try again" resends
that pick with the same key, which ASOP answers with its stored result.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import QEvent, QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices

from src.gui.home_view import ago
from src.gui.tab_page import (
    ACT_OPEN_ASOP, ACT_OPEN_SERVER, ACT_REFRESH, ACT_RETRY, ACT_SIGN_IN, ACT_SIGN_IN_AGAIN,
    RowSpec, TabPage,
)
from src.gui.ui import tokens as t
from src.utils import asop_events, asop_home, asop_tabs
from src.utils.asop_tabs import (LootDraft, LootItem, LootPickResult, LootTab, TabFetch,
                                 refusal_words)
from src.utils.i18n import tr

logger = logging.getLogger(__name__)

TAB = "loot"
# Row action of a Pick: "pick:<session id>:<item id>".
ACT_PICK = "pick:"
# Row action of "Try again" for a pick ASOP did not answer (same key).
ACT_PICK_AGAIN = "pick_again"
# The usage log's name for a pick (tab_usage.TabUsage.write).
USAGE_ACTION = "loot_pick"
# The pick's result stays this long at the top of the tab.
# The feed's tick while the tab shows (each tick reads only when due).
TICK_MS = 5_000

# Status glyphs: every status word comes with its glyph (spec §4: glyph +
# word, never colour alone). Text, never an emoji font.
GLYPH = {
    "your_turn": "▶",      # ▶
    "waiting": "…",        # …
    "pick": "+",
    "you": "★",            # ★
    "delivered": "✓",      # ✓
    "not_delivered": "○",  # ○
    "again": "↻",          # ↻
}


def badge(key: str, **kw) -> str:
    """A status badge: its glyph and its word."""
    glyph = GLYPH["waiting"] if key == "picks_before" else GLYPH[key]
    return f"{glyph} {tr(f'tab_loot.badge.{key}', **kw)}"


def _amount(name: str, quantity: int) -> str:
    return f"{name} {tr('tab_loot.quantity', n=quantity)}" if quantity > 1 else name


def _minutes_ago(at: Optional[datetime], now: datetime) -> str:
    if at is None:
        return ""
    return ago(max(0, int((now - at).total_seconds()) // 60))


def _event(name: str) -> str:
    return name or tr("tab_loot.unnamed")


def pick_action(draft: LootDraft, item: LootItem) -> str:
    return f"{ACT_PICK}{draft.session_id}:{item.item_id}"


# ── Rows (one function per panel, Qt-free but for the texts) ────────────────


def turn_rows(tab: LootTab, can_pick: bool, busy: bool = False,
              unsure: Optional[tuple] = None, writes_off: bool = False) -> list[RowSpec]:
    """Your turn: each draft waiting on me (my turn first). Under a draft on
    my turn, its items left, each a Pick (none while a pick is sent or one
    went unanswered, and none without ``loot:write``: then a row asks to
    sign in again). *writes_off* (ASOP refused a pick as ``not_enabled``:
    DESKTOP_WRITES off) drops Pick too, with one quiet line saying picking
    from the overlay is switched off, never "Sign in again". *unsure*
    (``LootFeed.unsure``: draft, item id, key, name) puts "Try again" for
    that pick first."""
    rows = []
    if unsure is not None and can_pick:
        rows.append(RowSpec(tr("tab_loot.again", item=unsure[3]), tr("tab_loot.again_body"),
                            badges=(badge("again"),), action=ACT_PICK_AGAIN))
    for d in asop_tabs.loot_drafts(tab):
        line = tr("tab_loot.draft_line", tag=d.guild_tag, round=d.round, total=d.total_rounds,
                  n=d.items_left_count)
        if not d.my_turn:
            word = (badge("picks_before", n=d.picks_before_me) if d.picks_before_me
                    else badge("waiting"))
            rows.append(RowSpec(_event(d.event_name), line, badges=(word,)))
            continue
        rows.append(RowSpec(_event(d.event_name), line, badges=(badge("your_turn"),)))
        if d.items_left and writes_off:
            rows.append(RowSpec(tr("tab_loot.writes_off"), glyph=t.GLYPH["locked"]))
        elif d.items_left and not can_pick:
            rows.append(RowSpec(tr("tab_loot.write_scope"), glyph=t.GLYPH["needs_scope"],
                                action=ACT_SIGN_IN_AGAIN))
        for item in d.items_left:
            bits = [tr("tab_loot.quantity", n=item.quantity)] if item.quantity > 1 else []
            if item.quality is not None:
                bits.append(tr("tab_loot.quality", q=item.quality))
            act = pick_action(d, item) if can_pick and not busy else ""
            rows.append(RowSpec(item.name, " · ".join(bits),
                                badges=(badge("pick"),) if act else (), action=act))
    return rows


def _status_badges(mine: bool, delivered: Optional[bool]) -> tuple:
    out = []
    if mine:
        out.append(badge("you"))
    if delivered is False:
        out.append(badge("not_delivered"))
    elif delivered is True:
        out.append(badge("delivered"))
    return tuple(out)


def win_rows(tab: LootTab, now: datetime) -> list[RowSpec]:
    """Your wins: newest first, with where and when."""
    return [RowSpec(_amount(w.item_name, w.quantity),
                    " · ".join(x for x in (w.guild_tag, w.event_name) if x),
                    _minutes_ago(w.assigned_at, now), badges=_status_badges(False, w.delivered))
            for w in asop_tabs.loot_wins(tab, now)]


def op_rows(tab: LootTab, now: datetime) -> list[RowSpec]:
    """Last op: item, winner ("You" for mine), not delivered where ASOP says."""
    return [RowSpec(_amount(r.item_name, r.quantity), r.winner_name or tr("tab_loot.not_picked"),
                    _minutes_ago(r.assigned_at, now), badges=_status_badges(r.mine, r.delivered))
            for r in asop_tabs.loot_op_rows(tab)]


def undelivered_rows(tab: LootTab, now: datetime) -> list[RowSpec]:
    """Not delivered: oldest first, to whom, from which op."""
    return [RowSpec(_amount(u.item_name, u.quantity),
                    " · ".join(x for x in (u.winner_name, u.guild_tag, u.event_name) if x),
                    _minutes_ago(u.assigned_at, now), badges=(badge("not_delivered"),))
            for u in asop_tabs.loot_undelivered(tab)]


def server_url(guild_id: str) -> str:
    from src.gui.home_workers import server_url as url
    return url(guild_id)


def dashboard_url() -> str:
    from src.gui.home_workers import DASHBOARD_URL
    return DASHBOARD_URL


def loot_url(guild_id: str, session_id: str, event_id: str = "") -> str:
    """The website's loot page for a draft or an op (``asop_tabs.loot_web_path``)."""
    return dashboard_url() + asop_tabs.loot_web_path(guild_id, session_id, event_id)


# ── The page ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class LootView:
    """What the page draws: the sign-in, ``/me`` access, the tab's fetch and
    ASOP's time; *can_pick* (``loot:write``, and ASOP not refusing picks as
    ``not_enabled``), *busy* (a pick is being sent, or one went unanswered),
    *unsure* (that pick: draft, item id, key, name), *writes_off* (ASOP
    refused a pick as ``not_enabled``: no Pick, a quiet line says why)."""

    account: object
    access: Optional[asop_home.Access]
    fetch: TabFetch
    now: datetime
    can_pick: bool = False
    busy: bool = False
    unsure: Optional[tuple] = None
    writes_off: bool = False


class LootPage(TabPage):
    """The Loot tab. ``pick_requested(draft, item_id, idempotency_key,
    item_name)`` fires once per confirmed pick, with a key made at that
    confirm; every other action goes out as ``action_requested``."""

    pick_requested = pyqtSignal(object, str, str, str)
    WRITES = True
    RESULT_NAME_KEY = "tab_loot.result_name"

    def __init__(self, density: str = "compact", in_overlay: bool = True, parent=None):
        super().__init__(TAB, [(key, tr(f"tab_loot.panel.{key}"))
                               for key in asop_tabs.LOOT_PANELS], density, in_overlay, parent)
        self.view: Optional[LootView] = None
        self._confirm_payload = None
        self.action_requested.connect(self._on_action)
        self.write_confirmed.connect(self._on_confirmed)
        self.set_web_url(dashboard_url())
        self.panels["undelivered"].hide()

    # ── Drawing ──────────────────────────────────────────────────────────

    def _tab(self) -> Optional[LootTab]:
        data = self.view.fetch.data if self.view is not None else None
        return data if isinstance(data, LootTab) else None

    def set_view(self, view: LootView) -> None:
        self.view = view
        tab = self._tab()
        shown = asop_tabs.loot_panels(tab)
        self.panels["undelivered"].setVisible("undelivered" in shown)
        rows = {"turn": [], "wins": [], "last_op": [], "undelivered": []}
        if tab is not None:
            rows = {"turn": turn_rows(tab, view.can_pick, view.busy, view.unsure,
                                      view.writes_off),
                    "wins": win_rows(tab, view.now),
                    "last_op": op_rows(tab, view.now),
                    "undelivered": undelivered_rows(tab, view.now)}
        op = tab.last_op if tab is not None else None
        self.panels["last_op"].title.setText(
            tr("tab_loot.panel.last_op_named", event=_event(op.event_name)) if op is not None
            else tr("tab_loot.panel.last_op"))
        first = asop_tabs.loot_turn_draft(tab) or (
            asop_tabs.loot_drafts(tab)[0] if tab is not None and tab.drafts else None)
        more_urls = {
            "turn": loot_url(first.guild_id, first.session_id, first.event_id) if first else "",
            "last_op": loot_url(op.guild_id, op.session_id, op.event_id) if op else ""}
        for key in shown:
            state = asop_tabs.tab_panel_state(
                TAB, account=view.account, access=view.access, fetch=view.fetch,
                rows=rows[key], now=view.now, panel=key, density=self.density,
                hidden_by_server=tab.hidden_guilds if tab is not None else 0,
                unavailable_by_server=bool(tab is not None and tab.servers_unavailable))
            extra = asop_tabs.loot_overflow(tab, key)
            if extra:   # ASOP's own overflow joins the page's "+N more"
                state = replace(state, more=state.more + extra)
            self.show_panel(key, state, state.rows, empty=tr(f"tab_loot.empty.{key}"),
                            more_url=more_urls.get(key, ""))
        if self.confirm_row is not None and not self._confirm_still_valid():
            self.drop_confirm()

    def _confirm_still_valid(self) -> bool:
        """A confirm row stays only while its item can still be picked (a
        "Try again" while that pick is still unanswered)."""
        payload = self._confirm_payload
        tab = self._tab()
        if payload is None or tab is None or self.view is None or not self.view.can_pick:
            return False
        if payload[0] == ACT_PICK_AGAIN:
            return self.view.unsure is not None and self.view.unsure[2] == payload[3]
        if self.view.busy:
            return False
        draft, item = payload
        return any(d.session_id == draft.session_id and d.my_turn
                   and any(i.item_id == item.item_id for i in d.items_left)
                   for d in tab.drafts)

    # ── The pick (W2) ────────────────────────────────────────────────────

    def _find(self, key: str):
        tab = self._tab()
        session, _, item_id = key[len(ACT_PICK):].partition(":")
        for d in (tab.drafts if tab is not None else ()):
            if d.session_id == session and d.my_turn:
                item = next((i for i in d.items_left if i.item_id == item_id), None)
                if item is not None:
                    return d, item
        return None

    def _on_action(self, panel: str, key: str) -> None:
        if key == ACT_PICK_AGAIN:
            unsure = self.view.unsure if self.view is not None else None
            if unsure is None or not self.view.can_pick:
                return
            payload = (ACT_PICK_AGAIN, *unsure)
            self._confirm_payload = payload
            self.ask_confirm("turn", tr("tab_loot.confirm_again", item=unsure[3]), payload,
                             confirm_text=tr("tab_loot.confirm_button"))
            return
        if not key.startswith(ACT_PICK):
            return
        if self.view is None or not self.view.can_pick or self.view.busy:
            return
        hit = self._find(key)
        if hit is None:
            return
        self._confirm_payload = hit
        self.ask_confirm("turn", tr("tab_loot.confirm", item=hit[1].name), hit,
                         confirm_text=tr("tab_loot.confirm_button"))

    def _on_confirmed(self, panel: str, payload) -> None:
        self._confirm_payload = None
        if panel != "turn" or not isinstance(payload, tuple):
            return
        if self.view is None or not self.view.can_pick:
            self.show_result("refused", tr("tab_loot.writes_off") if self.view is not None
                             and self.view.writes_off else tr("tab_loot.write_scope"))
            return
        if len(payload) == 5 and payload[0] == ACT_PICK_AGAIN:
            # The unanswered pick again, with its own key: if the first one
            # landed, ASOP answers with the stored result and picks nothing.
            _, draft, item_id, key, name = payload
        elif len(payload) == 2:
            draft, item = payload
            # A fresh key for this confirm: a new confirm is a new pick.
            item_id, key, name = item.item_id, asop_tabs.new_idempotency_key(), item.name
        else:
            return
        # Stays until the answer replaces it (no timer).
        self.show_result("sending", tr("tab_loot.sending", item=name), timed=False)
        self.pick_requested.emit(draft, item_id, key, name)

    def show_pick_result(self, result: Optional[LootPickResult]) -> None:
        """The answer to a pick: ASOP's ref, or the refusal in words."""
        if result is None:
            return
        self.show_result("ok" if result.ok else "refused", pick_result_text(result))

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        for key, panel in self.panels.items():
            panel.title.setText(tr(f"tab_loot.panel.{key}"))
        if self.view is not None:
            self.set_view(self.view)


def usage_result(result: LootPickResult) -> str:
    """A pick's result for the usage log: a kind, never an id or a name."""
    if result.ok:
        return "ok"
    if result.status == 0:
        return "no_answer"
    if result.status == 401:
        return "signed_out"
    return result.code or "refused"


def pick_result_text(result: LootPickResult) -> str:
    """"Picked. Ref 7KQ2", or why ASOP refused, in words: each contract code
    its own line, anything else ASOP's message; 400 ``bad_request`` (e.g. an
    Idempotency-Key reused for another change) ASOP's own words when it sent
    some; no answer at all says so, and a 401 says the session ended."""
    if result.ok:
        return (tr("tab_loot.picked", ref=result.audit_ref) if result.audit_ref
                else tr("tab_loot.picked_no_ref"))
    if result.status == 401:
        return f"{tr('tabs.state.expired')}. {tr('tabs.state.expired_body')}"
    if result.code == "bad_request" and refusal_words(result.message):
        return refusal_words(result.message)
    if result.code:
        return tr(f"tab_loot.refused.{result.code}")
    if result.status == 0:
        return tr("tab_loot.not_sent")
    return tr("tab_loot.refused.other", message=result.message or "?")


# ── The feed: reads, the pick, actions ──────────────────────────────────────


class LootFeed(QObject):
    """The Loot tab's ASOP traffic, owned by MainWindow.

    *window* is the MainWindow: the feed reads ``_asop_account``,
    ``_close_committed`` and Home's ``/me`` access (``_home_feed().access``),
    and calls ``_asop_signed_out_remotely``, ``_on_asop_sign_in``,
    ``_on_session_changed`` and ``_reap_worker``. *wanted* says whether the
    tab may be read at all (signed in, overlay running, section on)."""

    def __init__(self, window, page: LootPage, wanted=None, request=None):
        super().__init__(window)
        self._w, self.page = window, page
        self._wanted = wanted or (lambda: True)
        self._request = request
        self.fetch = TabFetch()
        self.write_missing = False
        # ASOP refused a pick as not enabled (DESKTOP_WRITES off): no Pick
        # until the next /me interval or a new sign-in (as Jobs does).
        self.writes_off_at: Optional[datetime] = None
        self._token = None
        self._worker = None
        self._pending_pick = None
        # A pick ASOP did not answer: (draft, item id, key, name) until a
        # read succeeds. Picks stay off meanwhile; "Try again" reuses the key.
        self.unsure: Optional[tuple] = None
        self._names: dict[str, str] = {}   # idempotency key -> item name
        self._again = False
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        page.installEventFilter(self)
        page.action_requested.connect(self.on_action)
        page.open_url.connect(self._open)
        page.pick_requested.connect(self.pick)

    # ── State ────────────────────────────────────────────────────────────

    def _account(self):
        return getattr(self._w, "_asop_account", None)

    def _access(self):
        feed = getattr(self._w, "__dict__", {}).get("_home_feed_obj")
        return getattr(feed, "access", None)

    def visible(self) -> bool:
        return self.page.isVisible()

    def busy(self) -> bool:
        return (self._pending_pick is not None or self.unsure is not None
                or getattr(self._worker, "pick", None) is not None)

    def writes_off(self) -> bool:
        """ASOP refused a pick as ``not_enabled`` less than one ``/me``
        interval ago (``asop_home.POLL_S["me"]``)."""
        if self.writes_off_at is None:
            return False
        age = (asop_events.CLOCK.now() - self.writes_off_at).total_seconds()
        if age >= asop_home.POLL_S["me"]:
            self.writes_off_at = None
            return False
        return True

    def can_pick(self) -> bool:
        account = self._account()
        return (account is not None and not self.write_missing and not self.writes_off()
                and asop_tabs.loot_can_pick(account))

    def view(self) -> LootView:
        return LootView(self._account(), self._access(), self.fetch, asop_events.CLOCK.now(),
                        self.can_pick(), self.busy(), self.unsure,
                        self._account() is not None and self.writes_off())

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if obj is self.page and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            QTimer.singleShot(0, self.refresh)
        return False

    def refresh(self, fetch: bool = False) -> None:
        """Redraw, keep the timer, and read when due (or now, *fetch*). A new
        or forgotten sign-in starts the tab again, and a new one reads once
        so a tab ASOP switched off is hidden before anyone opens it."""
        if self._closed:
            return
        account = self._account()
        token = None if account is None else account.get("token")
        if token != self._token:
            self._token = token
            self.fetch, self.write_missing, self.writes_off_at = TabFetch(), False, None
            self._pending_pick, self._again, self.unsure = None, False, None
            self._names.clear()
            self.page.drop_confirm()
            self.page.clear_result()
            fetch = fetch or token is not None
        wanted = token is not None and self._wanted()
        if wanted and (self.visible() or self.fetch.not_enabled):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self._set_server_off(self.fetch.not_enabled)
        if wanted and fetch:
            self._read()
        elif wanted:
            self._read_if_due()
        self._draw()

    def _draw(self) -> None:
        self.page.set_view(self.view())

    def _tick(self) -> None:
        if not (self._token and self._wanted()):
            self._timer.stop()
            return
        if not self.visible() and not self.fetch.not_enabled:
            self._timer.stop()
        self._read_if_due()
        self._draw()

    def _read_if_due(self) -> None:
        if asop_tabs.tab_due(TAB, self.fetch, asop_events.CLOCK.now(), self.visible()):
            self._read()

    # ── ASOP ─────────────────────────────────────────────────────────────

    def _read(self, pick=None) -> None:
        if self._closed or self._token is None or getattr(self._w, "_close_committed", False):
            return
        if self._worker is not None:
            if pick is not None:
                self._pending_pick = pick
            else:
                self._again = True
            return
        from src.gui.workers import AsopLootWorker
        worker = AsopLootWorker(self._token, pick, **({"request": self._request}
                                                      if self._request else {}))
        worker.token, worker.pick = self._token, pick
        worker.picked.connect(lambda result, w=worker: self._on_picked(w, result))
        worker.finished.connect(
            lambda outcome, tab, result, w=worker: self._on_finished(w, outcome, tab, result))
        self._worker = worker
        self.fetch.in_flight = True
        worker.start()

    def pick(self, draft, item_id: str, key: str, item_name: str = "") -> None:
        """Send one confirmed pick (the page's ``pick_requested``). Only a
        signed-in token with ``loot:write`` sends; never a key alone."""
        if not self.can_pick():
            self.page.show_result("refused", tr("tab_loot.writes_off") if self.writes_off()
                                  else tr("tab_loot.write_scope"))
            return
        logger.info("ASOP: loot pick confirmed")
        self._names[key] = item_name
        self._read(pick=(draft, item_id, key))
        self._draw()

    def _on_picked(self, worker, result) -> None:
        """The pick's answer, before the read that follows it."""
        if worker is not self._worker or self._closed or worker.token != self._token:
            return
        draft, item_id, key = worker.pick
        name = self._names.pop(key, "")
        usage = getattr(getattr(self._w, "_sco_overlay", None), "usage", None)
        if usage is not None:
            usage.write(USAGE_ACTION, usage_result(result))
        if result.code == "missing_scope":
            self.write_missing = True
        if result.code == "not_enabled":
            self.writes_off_at = asop_events.CLOCK.now()
        # No answer: the pick may have landed. Keep it, to resend with the
        # same key, and keep Pick off until a read says what is true.
        self.unsure = (draft, item_id, key, name) if result.status == 0 else None
        if self.unsure is not None:
            self._names[key] = name
        self.page.show_pick_result(result)
        self._draw()

    def _on_finished(self, worker, outcome: str, tab, result) -> None:
        if worker is not self._worker:
            return
        self._worker = None
        reap = getattr(self._w, "_reap_worker", None)
        if reap is not None:
            reap(worker)
        if self._closed or worker.token != self._token:
            return
        self.fetch = asop_tabs.record(self.fetch, outcome, tab, asop_events.CLOCK.now())
        if outcome == asop_tabs.OK:
            self.unsure = None   # the tab says now whether that pick landed
        if outcome == asop_tabs.SIGNED_OUT_OUTCOME:
            signed_out = getattr(self._w, "_asop_signed_out_remotely", None)
            if signed_out is not None:
                signed_out()
            return
        pick, self._pending_pick = self._pending_pick, None
        again, self._again = self._again, False
        if pick is not None or again:
            self._read(pick)
        self.refresh()

    def _drawer(self):
        return getattr(getattr(self._w, "_sco_overlay", None), "drawer", None)

    def _set_server_off(self, off: bool) -> None:
        """ASOP switched the tabs off (404 not_enabled) or on again: the
        drawer's one switch for it (``set_tab_server_off``), which the
        settings cannot undo."""
        drawer = self._drawer()
        if drawer is not None and drawer.tab_server_off(TAB) != off:
            drawer.set_tab_server_off(TAB, off)

    # ── Actions ──────────────────────────────────────────────────────────

    def on_action(self, panel: str, key: str) -> None:
        if key in (ACT_RETRY, ACT_REFRESH):
            self._read()
        elif key == ACT_SIGN_IN_AGAIN:
            from src.utils import asop_session
            changed = getattr(self._w, "_on_session_changed", None)
            if changed is not None:
                changed(asop_session.REASON_NEEDS_SCOPE)
        elif key == ACT_SIGN_IN:
            sign_in = getattr(self._w, "_on_asop_sign_in", None)
            if sign_in is not None:
                sign_in()
        elif key == ACT_OPEN_ASOP:
            self._open(dashboard_url())
        elif key.startswith(ACT_OPEN_SERVER):
            self._open(server_url(key[len(ACT_OPEN_SERVER):]))
        self._draw()

    def _open(self, url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def stop_for_close(self, wait_ms: int) -> None:
        """At close: stop polling and wait up to *wait_ms* (MainWindow's
        ``ASOP_FETCH_CLOSE_WAIT_MS``) for a running read or pick to end. A
        worker still running after that stays referenced by the feed, so Qt
        never destroys a live thread."""
        self._closed = True
        self._timer.stop()
        worker = self._worker
        if worker is not None and not worker.wait(wait_ms):
            logger.warning("ASOP: the loot tab's read still running at exit")
