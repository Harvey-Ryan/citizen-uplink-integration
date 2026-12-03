"""The base of every overlay tab page (docs/overlay-tabs/spec.md §4).

BASE-BRANCH CONTRACT (``tabs/base``). The tab branches build their pages on
``TabPage`` and ``ConfirmRow``; their public names, arguments, signals and
methods below are what they rely on.

A page is its panels in order, one ``Panel`` per question group, built only
from the redesign components (``src/gui/ui/components.py``: Panel, ListRow,
Badge, StateMessage, FreshnessLine, Skeleton, Button) in compact density
with ``in_overlay=True``, so nothing takes the keyboard (#523) and every
size and colour comes from the tokens through the stylesheet.

- Only the first panel shows its FreshnessLine (spec §4: "a FreshnessLine
  under its first panel title").
- A panel shows at most ``asop_home.MAX_ROWS[density]`` rows (3 compact);
  the rest are a "+N more" footer that opens ASOP (``open_url``).
- Each panel's state is an ``asop_home.PanelState`` (``asop_tabs.
  tab_panel_state``), drawn in the redesign §5 vocabulary.
- A write never goes out from a key alone or a single click: the write
  button asks ``ask_confirm``, whose ``ConfirmRow`` names the target, offers
  Confirm (primary) and Cancel, lapses after ``CONFIRM_LAPSE_MS`` and never
  takes focus by itself. ``write_confirmed(panel, payload)`` is the one
  place a tab sends its write from.
- A tab that writes (``WRITES = True``: Loot, Jobs) has a result slot at
  its top: ``show_result`` puts one ListRow there ("Sending…", "Taken. Ref
  7KQ2", a refusal in words) for ``RESULT_MS``. The slot keeps one row's
  height while it is empty, so the rows below never move under the cursor
  when a result comes or goes (spec §10: no toast component).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from src.gui.ui import tokens as t
from src.gui.ui.components import Button, ListRow, Panel
from src.utils import asop_home as h
from src.utils.i18n import tr

# A confirm row stands this long, then lapses (holding F first takes time).
CONFIRM_LAPSE_MS = 10_000
# How long a write's result line ("Taken. Ref 7KQ2") stays.
RESULT_MS = 8_000
# The result line's glyph per kind: plain text, never colour alone (§5).
RESULT_GLYPH = {"ok": t.GLYPH["ok"], "refused": t.GLYPH["error"], "sending": t.GLYPH["loading"],
                "needs_scope": t.GLYPH["needs_scope"]}

# Action keys sent with action_requested(panel, key).
ACT_SIGN_IN = "sign_in"
ACT_SIGN_IN_AGAIN = "sign_in_again"
ACT_RETRY = "retry"
ACT_REFRESH = "refresh"
ACT_OPEN_ASOP = "open_asop"
ACT_OPEN_SERVER = "open_server:"  # + guild id


# A compact row with this many badges shows its time in the secondary text
# (``TabPage._make_row``).
FOLD_META_BADGES = 2


@dataclass(frozen=True)
class RowSpec:
    """One row a tab draws: ListRow's texts, its glyph and badges (a str or
    ``(text, tone)``), and the action key its click sends, "" for none."""

    primary: str
    secondary: str = ""
    meta: str = ""
    glyph: Optional[str] = None
    badges: tuple = ()
    action: str = ""


class ConfirmRow(QFrame):
    """"Take *Haul to Area18* for Fleet 919?" with Confirm and Cancel.

    Emits ``confirmed`` or ``cancelled`` once; after ``lapse_ms`` it emits
    ``lapsed`` and then ``cancelled``. It never takes focus on its own: in
    game the drawer never has the keyboard, so it is clicked; where it has
    focus (the player clicked into it) Enter confirms and Esc cancels, but
    a held or repeated key does nothing."""

    confirmed = pyqtSignal()
    cancelled = pyqtSignal()
    lapsed = pyqtSignal()

    def __init__(self, question: str, confirm_text: str = "", cancel_text: str = "",
                 in_overlay: bool = True, lapse_ms: int = CONFIRM_LAPSE_MS, parent=None):
        super().__init__(parent)
        self.setObjectName("uiConfirmRow")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(question)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(t.XS)
        self.question = ListRow(question, density="compact", in_overlay=in_overlay, parent=self)
        lay.addWidget(self.question)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(t.MD, 0, t.MD, 0)
        buttons.setSpacing(t.SM)
        self.confirm = Button(confirm_text or tr("tabs.confirm.confirm"), "primary",
                              in_overlay, self)
        self.cancel = Button(cancel_text or tr("tabs.confirm.cancel"), "secondary",
                             in_overlay, self)
        self.confirm.setAccessibleName(f"{self.confirm.text()}, {question}")
        self.cancel.setAccessibleName(f"{self.cancel.text()}, {question}")
        buttons.addWidget(self.confirm)
        buttons.addWidget(self.cancel)
        buttons.addStretch(1)
        lay.addLayout(buttons)
        self.confirm.clicked.connect(self._confirm)
        self.cancel.clicked.connect(self._cancel)
        self.done = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(lapse_ms)
        self._timer.timeout.connect(self._lapse)
        self._timer.start()

    def _finish(self) -> bool:
        if self.done:
            return False
        self.done = True
        self._timer.stop()
        self.confirm.setEnabled(False)
        self.cancel.setEnabled(False)
        return True

    def _confirm(self) -> None:
        if self._finish():
            self.confirmed.emit()

    def _cancel(self) -> None:
        if self._finish():
            self.cancelled.emit()

    def _lapse(self) -> None:
        if self._finish():
            self.lapsed.emit()
            self.cancelled.emit()

    def keyPressEvent(self, event):  # noqa: N802 (Qt's name)
        if not event.isAutoRepeat():
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._confirm()
                return
            if event.key() == Qt.Key.Key_Escape:
                self._cancel()
                return
        super().keyPressEvent(event)


class TabPage(QWidget):
    """An overlay tab: *panels* is ``[(key, title), ...]`` in reading order.

    Signals: ``action_requested(panel, key)`` for a state button, a footer or
    a row (keys ``ACT_*`` or the row's own), ``open_url(url)`` for "+N more"
    and "Open on ASOP", ``write_confirmed(panel, payload)`` and
    ``write_cancelled(panel, payload)`` from ``ask_confirm``."""

    action_requested = pyqtSignal(str, str)
    open_url = pyqtSignal(str)
    write_confirmed = pyqtSignal(str, object)
    write_cancelled = pyqtSignal(str, object)

    # A tab that writes gets the result slot (``show_result``).
    WRITES = False
    # The result line's accessible name, before its text.
    RESULT_NAME_KEY = "tabs.result_name"
    # A compact row with FOLD_META_BADGES badges or more shows its time in
    # the secondary text (``_make_row``). Events keeps the next op's
    # countdown on its own: it is the answer to the tab's first question.
    FOLD_META = True

    def __init__(self, tab: str, panels: Sequence[tuple[str, str]], density: str = "compact",
                 in_overlay: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("uiTabPage")
        self.tab, self.density, self.in_overlay = tab, density, in_overlay
        if in_overlay:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(tr(f"tabs.section.{tab}"))
        self.web_url = ""
        self.confirm_row: Optional[ConfirmRow] = None
        self._state_key: dict[str, str] = {}
        self._footer_key: dict[str, str] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(scroll)
        body = QWidget()
        body.setAutoFillBackground(False)
        self._box = QVBoxLayout(body)
        self._box.setContentsMargins(t.SM, t.SM, t.SM, t.SM)
        self._box.setSpacing(t.MD)
        scroll.setWidget(body)
        body.setAutoFillBackground(False)

        self.result_row: Optional[ListRow] = None
        self.result_kind = ""
        self._result_slot: Optional[QWidget] = None
        self._result_timer = QTimer(self)
        self._result_timer.setSingleShot(True)
        self._result_timer.timeout.connect(self.clear_result)
        if self.WRITES:
            slot = self._result_slot = QWidget(body)
            slot.setObjectName("uiTabResultSlot")
            slot_lay = QVBoxLayout(slot)
            slot_lay.setContentsMargins(0, 0, 0, 0)
            # A hidden row that keeps its size while no result shows, styled
            # like the real one: the slot is always one row tall.
            self._result_spacer = ListRow("…", glyph=RESULT_GLYPH["ok"], density=density,
                                          in_overlay=in_overlay, parent=slot)
            self._result_spacer.setAccessibleName("")
            self._spacer_keeps_size(True)
            self._result_spacer.hide()
            slot_lay.addWidget(self._result_spacer)
            self._box.addWidget(slot)

        self.panels: dict[str, Panel] = {}
        for i, (key, title) in enumerate(panels):
            panel = Panel(title, density, in_overlay, body)
            panel.setProperty("panel", key)
            # One FreshnessLine per tab, under the first panel's title.
            panel.freshness.setVisible(i == 0)
            panel.state_action.connect(lambda _kind, k=key: self._on_state_action(k))
            panel.footer_action.connect(lambda k=key: self._on_footer(k))
            self._box.addWidget(panel, 0, Qt.AlignmentFlag.AlignTop)
            self.panels[key] = panel
        self.open_asop = Button(tr("tabs.action.open_asop"), "quiet", in_overlay, body)
        self.open_asop.clicked.connect(lambda: self.web_url and self.open_url.emit(self.web_url))
        self.open_asop.setProperty("onSurface", True)
        self.open_asop.hide()
        self._box.addWidget(self.open_asop, 0, Qt.AlignmentFlag.AlignLeft)
        self._box.addStretch(1)

    # ── Drawing ──────────────────────────────────────────────────────────

    def first_panel(self) -> str:
        return next(iter(self.panels))

    def top_index(self) -> int:
        """Where a line that belongs above the panels goes: below the
        result slot (``WRITES``), else at the very top."""
        return 0 if self._result_slot is None else self._box.indexOf(self._result_slot) + 1

    # ── The result line (WRITES tabs) ────────────────────────────────────

    def _spacer_keeps_size(self, keep: bool) -> None:
        policy = self._result_spacer.sizePolicy()
        policy.setRetainSizeWhenHidden(keep)
        self._result_spacer.setSizePolicy(policy)

    def show_result(self, kind: str, text: str, action: str = "", timed: bool = True) -> None:
        """One line in the result slot: *kind*'s glyph (``RESULT_GLYPH``:
        ok, refused, sending, needs_scope) and *text*, for ``RESULT_MS``
        (until the next one when not *timed*, e.g. "Sending…"). With
        *action* (``ACT_*``) a click sends it as ``action_requested``."""
        if self._result_slot is None:
            raise RuntimeError(f"{type(self).__name__} has no result slot (WRITES = False)")
        self.clear_result()
        # A success names its audit ref ("Picked. Ref LP-20261203-7KQ2…"): cut
        # in the middle when the drawer is too narrow, so the ref's distinct
        # end stays in view; the whole line is the tooltip and accessible name.
        elide = Qt.TextElideMode.ElideMiddle if kind == "ok" else Qt.TextElideMode.ElideRight
        row = ListRow(text, glyph=RESULT_GLYPH[kind], actionable=bool(action),
                      density=self.density, in_overlay=self.in_overlay)
        row.primary.elide = elide
        row.setAccessibleName(f"{tr(self.RESULT_NAME_KEY)}: {text}")
        row.setProperty("result", kind)
        if action:
            row.activated.connect(lambda a=action: self.action_requested.emit(
                self.first_panel(), a))
        self._spacer_keeps_size(False)
        self._result_slot.layout().addWidget(row)
        row.show()
        self.result_row, self.result_kind = row, kind
        if timed:
            self._result_timer.start(RESULT_MS)

    def clear_result(self) -> None:
        self._result_timer.stop()
        row, self.result_row, self.result_kind = self.result_row, None, ""
        if row is not None:
            row.hide()
            self._result_slot.layout().removeWidget(row)
            row.deleteLater()
            self._spacer_keeps_size(True)

    def set_web_url(self, url: str) -> None:
        """The tab's quiet "Open on ASOP" link (and the default for "+N more")."""
        self.web_url = url or ""
        self.open_asop.setVisible(bool(self.web_url))

    def row_limit(self) -> int:
        return h.MAX_ROWS.get(self.density, h.MAX_ROWS["compact"])

    def show_panel(self, key: str, state: h.PanelState, rows: Sequence[RowSpec] = (), *,
                   empty: str = "", empty_body: str = "", more_url: str = "") -> None:
        """Draw panel *key* from *state* (``asop_tabs.tab_panel_state``) and
        its *rows*, at most ``row_limit()`` of them. *empty* is the panel's
        own empty line; *more_url* where "+N more" goes (the tab's web URL
        when empty)."""
        panel = self.panels[key]
        if key == self.first_panel():
            self._draw_freshness(panel, state)
        limit = self.row_limit()
        shown = list(rows)[:limit]
        # tab_panel_state already capped and counted its rows: never add the
        # two counts (a full list passed with that state would count twice).
        more = max(state.more, len(rows) - limit, 0)
        self._footer_key[key] = ""
        panel.set_footer("")
        if state.kind == h.LOADING:
            panel.show_loading()
            self._state_key[key] = ""
            return
        if shown and state.kind in (h.READY, h.STALE, h.EMPTY):
            panel.show_rows([self._make_row(key, r, dim=state.kind == h.STALE) for r in shown],
                            self._note(state))
            self._state_key[key] = ""
            url = more_url or self.web_url
            if more and url:
                panel.set_footer(tr("tabs.more", n=more))
                self._footer_key[key] = "url:" + url
            elif state.kind == h.STALE:
                panel.set_footer(tr("tabs.action.refresh"))
                self._footer_key[key] = ACT_REFRESH
            return
        kind, title, body, action, act = self._message(state, empty, empty_body)
        panel.show_state(kind, title, body, action)
        self._state_key[key] = act

    def _draw_freshness(self, panel: Panel, state: h.PanelState) -> None:
        if state.loaded_at is None or state.age_s is None:
            panel.freshness.set_text("")
            return
        offline_at = state.loaded_at.astimezone().strftime("%H:%M") if state.offline else ""
        panel.freshness.set_age(state.age_s, state.kind == h.STALE, offline_at)

    def _make_row(self, key: str, spec: RowSpec, dim: bool) -> ListRow:
        secondary, meta = spec.secondary, spec.meta
        if (self.FOLD_META and self.density == "compact" and meta
                and len(spec.badges) >= FOLD_META_BADGES):
            # A compact row with two badges or more has no room left for its
            # time beside them in the drawer: the time joins the secondary
            # text, which ends in "…" when short of room, so the row never
            # grows past the drawer's width and cuts off its right side.
            secondary, meta = " · ".join(x for x in (meta, secondary) if x), ""
        row = ListRow(spec.primary, secondary, meta, spec.glyph, tuple(spec.badges),
                      actionable=bool(spec.action), density=self.density,
                      in_overlay=self.in_overlay)
        if dim:
            row.primary.setProperty("muted", True)
            row.setProperty("stale", True)
        if spec.action:
            row.activated.connect(lambda a=spec.action: self.action_requested.emit(key, a))
        return row

    def _note(self, state: h.PanelState) -> str:
        parts = []
        if state.note_locked:
            parts.append(tr("tabs.note.locked", n=state.note_locked))
        # The hidden count includes the servers the note above names as
        # needing a role; only the rest are counted again (as on Home).
        others = state.hidden - state.note_locked
        if others > 0 and state.rows:
            parts.append(tr("tabs.note.hidden", n=others))
        if state.servers_unavailable and not state.discord_busy:
            parts.append(tr("tabs.note.servers_unavailable"))
        return " · ".join(parts)

    def _message(self, state: h.PanelState, empty: str,
                 empty_body: str) -> tuple[str, str, str, str, str]:
        """(StateMessage kind, title, body, action text, action key)."""
        k = state.kind
        if k == h.SIGNED_OUT:
            return ("signed_out", tr("tabs.state.signed_out"), "", tr("tabs.action.sign_in"),
                    ACT_SIGN_IN)
        if k == h.EXPIRED:
            return ("expired", tr("tabs.state.expired"), tr("tabs.state.expired_body"),
                    tr("tabs.action.sign_in"), ACT_SIGN_IN)
        if k == h.NEEDS_SCOPE:
            return ("needs_scope", tr(f"tabs.needs_scope.{self.tab}"), "",
                    tr("tabs.action.sign_in_again"), ACT_SIGN_IN_AGAIN)
        if k == h.LOCKED:
            if state.outsider or not state.locked:
                return ("locked", tr("tabs.state.outsider"), "", tr("tabs.action.open_asop"),
                        ACT_OPEN_ASOP)
            first = state.locked[0]
            return ("locked", tr("tabs.state.locked", server=first.name,
                                 role=tr(f"tabs.role.{h.UNLOCKED_BY['events']}")), "",
                    tr("tabs.action.open_server"), ACT_OPEN_SERVER + first.guild_id)
        if k == h.ERROR:
            title = tr("tabs.state.discord_busy" if state.discord_busy else "tabs.state.error")
            return ("error", title, "", tr("tabs.action.retry"), ACT_RETRY)
        if k == h.STALE:
            return ("stale", empty or tr("tabs.state.empty"), "", tr("tabs.action.refresh"),
                    ACT_REFRESH)
        body = empty_body or (tr("tabs.note.hidden", n=state.hidden) if state.hidden else "")
        return ("empty", empty or tr("tabs.state.empty"), body, "", "")

    # ── Confirm rows (spec §3) ───────────────────────────────────────────

    def ask_confirm(self, key: str, question: str, payload=None, confirm_text: str = "",
                    lapse_ms: int = CONFIRM_LAPSE_MS) -> ConfirmRow:
        """Put a ConfirmRow naming the target under panel *key*'s rows. One
        at a time: a new one cancels the last. Nothing gets focus."""
        self.drop_confirm()
        panel = self.panels[key]
        row = ConfirmRow(question, confirm_text, in_overlay=self.in_overlay, lapse_ms=lapse_ms,
                         parent=panel)
        lay = panel.layout()
        lay.insertWidget(lay.indexOf(panel.note), row)
        row.confirmed.connect(lambda: self._confirm_done(row, key, payload, True))
        row.cancelled.connect(lambda: self._confirm_done(row, key, payload, False))
        self.confirm_row = row
        row.show()
        return row

    def drop_confirm(self) -> None:
        """Cancel and remove the confirm row showing, if any."""
        row = self.confirm_row
        if row is not None and not row.done:
            row._cancel()
        self._remove_confirm()

    def _remove_confirm(self) -> None:
        row, self.confirm_row = self.confirm_row, None
        if row is not None:
            row.hide()
            row.deleteLater()

    def _confirm_done(self, row: ConfirmRow, key: str, payload, ok: bool) -> None:
        if row is self.confirm_row:
            self._remove_confirm()
        (self.write_confirmed if ok else self.write_cancelled).emit(key, payload)

    # ── Actions ──────────────────────────────────────────────────────────

    def _on_state_action(self, key: str) -> None:
        act = self._state_key.get(key)
        if act:
            self.action_requested.emit(key, act)

    def _on_footer(self, key: str) -> None:
        act = self._footer_key.get(key, "")
        if act.startswith("url:"):
            self.open_url.emit(act[4:])
        elif act:
            self.action_requested.emit(key, act)

    def retranslate_ui(self) -> None:
        self.setAccessibleName(tr(f"tabs.section.{self.tab}"))
        self.open_asop.setText(tr("tabs.action.open_asop"))
