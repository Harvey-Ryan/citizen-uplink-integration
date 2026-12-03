"""Home: Events, Loot rolls, In game now (docs/ui-redesign/03-spec.md §2, §5).

BASE-BRANCH CONTRACT, owned by the Home branch. The Navigation branch builds
the drawer's Home section with ``HomeView(density="compact", in_overlay=True)``
and hands it to ``MainWindow._register_home_view``; that is all it relies on:
the constructor, ``set_model`` and the two signals.

The view only draws: ``asop_home.build_home`` works out every panel's state
and rows (``PanelState``), and ``home_workers.HomeFeed`` calls ``set_model``.
Each button and row says what it wants through ``action_requested(panel,
key)`` or ``open_event(guild id, event id)``; the keys are the ``ACT_*``
names below.

Comfortable (main window): one column per panel at ``COLUMNS_MIN_W`` logical
px and wider, stacked below that, up to 5 rows a panel. Compact (overlay
drawer, ``in_overlay=True``): always stacked, up to 3 rows a panel, and
nothing in it takes keyboard focus (src/gui/CLAUDE.md, #523).
"""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QBoxLayout, QFrame, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from src.gui.ui import tokens as t
from src.gui.ui.components import ListRow, Panel
from src.utils import asop_home as h
from src.utils.i18n import tr

# Action keys sent with action_requested(panel, key).
ACT_SIGN_IN = "sign_in"
ACT_SIGN_IN_AGAIN = "sign_in_again"
ACT_RETRY = "retry"
ACT_REFRESH = "refresh"
ACT_OPEN_LOOT = "open_loot"
ACT_OPEN_ASOP = "open_asop"
ACT_OPEN_SERVER = "open_server:"  # + guild id
ACT_SHARE = "share"

# Comfortable Home puts the panels side by side from this window width (spec §2),
# the same width the rail shows its labels from.
COLUMNS_MIN_W = t.RAIL_LABEL_MIN_WINDOW

# Status glyph and word for the player's own sign-up (glyph + word, spec §3.1).
_MINE_GLYPH = {"yes": "✓", "maybe": "?", "waitlist": "…"}


def _status(event) -> str:
    if event.mine.status in ("yes", "maybe"):
        return event.mine.status
    return "waitlist" if event.mine.waitlist_role else ""


def _starts(start: datetime, now: datetime) -> str:
    """When an op starts, as a date in the player's own zone ("Today 8:00 PM",
    "Tomorrow 8:00 PM", "Sat 8:00 PM"), worded as the drawer's Events page
    words it. Ryan: show the date, not "in 2 d"."""
    from src.gui.sco_events_page import format_day_time
    return format_day_time(start, now)


def ago(minutes: int) -> str:
    """*minutes* ago in words ("just now", "20 min ago", "3 h ago", "2 d ago")."""
    if minutes < 1:
        return tr("home.time.just_now")
    if minutes < 60:
        return tr("home.time.min_ago", n=minutes)
    if minutes < 24 * 60:
        return tr("home.time.h_ago", n=minutes // 60)
    return tr("home.time.d_ago", n=minutes // (24 * 60))


def _for(minutes: int) -> str:
    if minutes < 60:
        return tr("home.time.for_min", n=max(1, minutes))
    return tr("home.time.for_h", h=minutes // 60, m=f"{minutes % 60:02d}")


def _count(key: str, n: int) -> str:
    return tr(f"home.{key}_one" if n == 1 else f"home.{key}_many", n=n)


def freshness_text(state: h.PanelState) -> tuple[str, bool]:
    """(text, stale form) for a panel's FreshnessLine (spec §4.7)."""
    if state.loaded_at is None or state.age_s is None:
        return "", False
    if state.offline:
        local = state.loaded_at.astimezone()
        return tr("home.fresh.offline", time=local.strftime("%H:%M")), True
    since = ago(state.age_s // 60)
    if state.kind == h.STALE:
        return tr("home.fresh.stale", ago=since), True
    return tr("home.fresh.updated", ago=since), False


class HomeView(QWidget):
    """``density``: "comfortable" (main window) | "compact" (overlay drawer)."""

    open_event = pyqtSignal(str, str)   # (guild id, event id)
    action_requested = pyqtSignal(str, str)  # (panel: events|loot|players, action key)

    def __init__(self, density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiHome")
        self.density, self.in_overlay = density, in_overlay
        self.compact = density == "compact"
        if in_overlay:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.model: h.HomeModel | None = None
        # What each panel's state button and footer ask for, per panel.
        self._state_key: dict[str, str] = {}
        self._footer_key: dict[str, str] = {}
        # What each panel last drew, so a redraw with nothing new leaves the
        # rows (and the keyboard focus on one) alone.
        self._drawn: dict[str, tuple] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("uiHomeScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._scroll.setAccessibleName(tr("shell.home"))
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(self._scroll)
        body = QWidget()
        body.setObjectName("uiHomeBody")
        body.setAutoFillBackground(False)
        self._box = QBoxLayout(QBoxLayout.Direction.TopToBottom, body)
        pad = t.SM if self.compact else t.XL
        self._box.setContentsMargins(pad, pad, pad, pad)
        self._box.setSpacing(t.MD if self.compact else t.XL)
        self._scroll.setWidget(body)
        # setWidget turns the body's background on; the page's shows through.
        body.setAutoFillBackground(False)

        self.panels: dict[str, Panel] = {}
        for name in h.PANELS:
            panel = Panel(tr(f"home.{name}.title"), density, in_overlay, body)
            panel.setObjectName("uiPanel")
            panel.setProperty("panel", name)
            panel.state_action.connect(lambda _kind, n=name: self._on_state_action(n))
            panel.footer_action.connect(lambda n=name: self._on_footer(n))
            self._box.addWidget(panel, 1, Qt.AlignmentFlag.AlignTop)
            self.panels[name] = panel
        self._box.addStretch(0)
        self._reflow()

    # ── Layout ───────────────────────────────────────────────────────────

    def columns(self) -> bool:
        """Side by side when the window is COLUMNS_MIN_W wide (spec §2 measures
        the window, as the rail's labels do)."""
        return not self.compact and self.window().width() >= COLUMNS_MIN_W

    def _reflow(self) -> None:
        cols = self.columns()
        self._box.setDirection(QBoxLayout.Direction.LeftToRight if cols
                               else QBoxLayout.Direction.TopToBottom)
        # Columns share the width; stacked panels sit at the top.
        for i in range(len(h.PANELS)):
            self._box.setStretch(i, 1 if cols else 0)
        self._box.setStretch(len(h.PANELS), 0 if cols else 1)

    def resizeEvent(self, event):  # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        self._reflow()

    # ── Drawing ──────────────────────────────────────────────────────────

    def set_model(self, model) -> None:
        """Draw *model* (an ``asop_home.HomeModel``)."""
        self.model = model
        if model is None:
            return
        for name in h.PANELS:
            self._draw_panel(name, model.panel(name), model)
        self._order_tabs()

    def _order_tabs(self) -> None:
        """Tab follows reading order: each panel's rows, its state button,
        then its footer, panel by panel. New rows join the end of the
        window's focus chain, after the footers made with the panels."""
        if self.in_overlay:
            return
        chain = []
        for name in h.PANELS:
            panel = self.panels[name]
            chain += [w for w in (*panel.rows, panel.state.action, panel.footer)
                      if w.focusPolicy() != Qt.FocusPolicy.NoFocus]
        for before, after in zip(chain, chain[1:]):
            QWidget.setTabOrder(before, after)
        # With nothing to Tab to (every panel loading), the scroll area takes
        # focus itself, so the arrow keys can still scroll a stacked Home.
        reachable = any(w.isVisibleTo(self) for w in chain)
        self._scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus if reachable
                                    else Qt.FocusPolicy.StrongFocus)

    def retranslate_ui(self) -> None:
        for name, panel in self.panels.items():
            panel.title.setText(tr(f"home.{name}.title"))
            panel.title.setAccessibleName(panel.title.text())
        self._drawn.clear()
        self.set_model(self.model)

    def _draw_panel(self, name: str, state: h.PanelState, model) -> None:
        panel = self.panels[name]
        fresh, stale = freshness_text(state)
        panel.freshness.set_text(fresh, stale)
        panel.freshness.setVisible(bool(fresh))
        rows = [self._row_spec(name, r, model.now) for r in state.rows]
        footer, footer_key = self._footer(name, state, model)
        signature = (state.kind, tuple(rows), footer, self._note(state),
                     self._message(name, state))
        if self._drawn.get(name) == signature:
            return
        self._drawn[name] = signature
        focused = next((i for i, r in enumerate(panel.rows) if r.hasFocus()), None)
        # Focus the keyboard put on a row keeps its ring on the new row.
        reason = (Qt.FocusReason.TabFocusReason
                  if focused is not None and getattr(panel.rows[focused], "_keyboard_focus", False)
                  else Qt.FocusReason.OtherFocusReason)
        self._footer_key[name] = footer_key
        panel.set_footer(footer)
        if state.kind == h.LOADING:
            panel.show_loading()
            self._state_key[name] = ""
            return
        if rows:
            widgets = []
            for spec in rows:
                widgets.append(self._make_row(name, spec, dim=state.kind == h.STALE))
            panel.show_rows(widgets, self._note(state))
            if focused is not None and widgets:
                widgets[min(focused, len(widgets) - 1)].setFocus(reason)
            self._state_key[name] = ""
            return
        kind, title, body, action, key = self._message(name, state)
        panel.show_state(kind, title, body, action)
        note = self._note(state)  # with no rows, only "Discord is busy: …"
        panel.note.setText(note)
        panel.note.setVisible(bool(note))
        self._state_key[name] = key

    def _note(self, state: h.PanelState) -> str:
        parts = []
        if state.note_locked:
            parts.append(_count("note.locked", state.note_locked))
        # ASOP's hidden count includes the servers that need a role, which
        # the note above already names: only the rest are "hidden" (it said
        # the same server twice: "1 server hidden: needs a role · 1 server hidden").
        others = state.hidden - state.note_locked
        if others > 0 and state.rows:
            parts.append(_count("note.hidden", others))
        if state.more:
            parts.append(tr("home.note.more", n=state.more))
        if state.servers_unavailable and not state.discord_busy:
            parts.append(tr("home.note.servers_unavailable"))
        return " · ".join(parts)

    def _footer(self, name: str, state: h.PanelState, model) -> tuple[str, str]:
        if state.kind == h.STALE:
            # With no rows the state message has its own Refresh: one is enough.
            return (tr("home.action.refresh"), ACT_REFRESH) if state.rows else ("", "")
        if state.kind != h.READY:
            return "", ""
        if name == "events":
            # ASOP's website has no calendar page: its dashboard lists the ops.
            return tr("home.action.open_asop"), ACT_OPEN_ASOP
        if name == "loot":
            return tr("home.action.open_loot"), ACT_OPEN_LOOT
        if state.offer_sharing:
            return tr("home.action.share"), ACT_SHARE
        return "", ""

    def _message(self, name: str, state: h.PanelState) -> tuple[str, str, str, str, str]:
        """(StateMessage kind, title, body, action text, action key)."""
        k = state.kind
        if k == h.SIGNED_OUT:
            return ("signed_out", tr("home.state.signed_out"), tr("home.state.signed_out_body"),
                    tr("home.action.sign_in"), ACT_SIGN_IN)
        if k == h.EXPIRED:
            return ("expired", tr("home.state.expired"), tr("home.state.expired_body"),
                    tr("home.action.sign_in"), ACT_SIGN_IN)
        if k == h.NEEDS_SCOPE:
            return ("needs_scope", tr(f"home.{name}.needs_scope"), "",
                    tr("home.action.sign_in_again"), ACT_SIGN_IN_AGAIN)
        if k == h.LOCKED:
            if state.outsider or not state.locked:
                return ("locked", tr("home.state.outsider"), tr("home.state.outsider_body"),
                        tr("home.action.open_asop"), ACT_OPEN_ASOP)
            first = state.locked[0]
            role = tr(f"home.role.{h.UNLOCKED_BY[name]}")
            title = tr(f"home.{name}.locked", server=first.name, role=role)
            others = len(state.locked) - 1
            body = (_count("state.locked_more", others) if others
                    else tr("home.state.locked_body"))
            return ("locked", title, body, tr("home.action.open_server"),
                    ACT_OPEN_SERVER + first.guild_id)
        if k == h.ERROR and state.discord_busy:
            return ("error", tr("home.state.discord_busy"), tr("home.state.discord_busy_body"),
                    tr("home.action.retry"), ACT_RETRY)
        if k == h.ERROR:
            return ("error", tr("home.state.error"), tr("home.state.error_body"),
                    tr("home.action.retry"), ACT_RETRY)
        if k == h.STALE:  # stale with nothing cached to show
            fresh, _ = freshness_text(state)
            return ("stale", tr(f"home.{name}.empty"), fresh, tr("home.action.refresh"),
                    ACT_REFRESH)
        # EMPTY
        body = _count("note.hidden", state.hidden) if state.hidden else ""
        if name == "events":
            return ("empty", tr("home.events.empty"), body, tr("home.action.open_asop"),
                    ACT_OPEN_ASOP)
        if name == "players" and state.offer_sharing:
            return ("empty", tr("home.players.empty"), tr("home.players.empty_share_body"),
                    tr("home.action.share"), ACT_SHARE)
        return ("empty", tr(f"home.{name}.empty"), body, "", "")

    def _row_spec(self, name: str, row, now: datetime) -> tuple:
        """(primary, secondary, meta, glyph, badges, event ids or None). Events
        always have a glyph column ("" when not signed up) so their rows line
        up; loot and players have none (None)."""
        if name == "events":
            e = row.event
            status = _status(e)
            badges = []
            if row.live:
                badges.append((tr("home.badge.live"), "accent"))
            # No sign-up count here (Ryan): the row says when. The start sits
            # in the trailing column, which a long op name can't push out of
            # the row the way it can the secondary text.
            when = tr("home.time.now") if row.live else _starts(e.start, now)
            mine = tr(f"home.events.mine_{status}") if status else ""
            secondary = " · ".join(x for x in (mine, e.host_tag) if x)
            return (e.name, secondary, when, _MINE_GLYPH.get(status, ""), tuple(badges),
                    (e.guild_id, e.id))
        if name == "loot":
            r = row.roll
            item = r.item_name if r.quantity <= 1 else tr(
                "home.loot.quantity", item=r.item_name, n=r.quantity)
            bits = [r.winner_name]
            if r.roll_value is not None:
                bits.append(tr("home.loot.roll", value=f"{r.roll_value:g}"))
            if r.guild_tag:
                bits.append(r.guild_tag)
            badges = []
            if row.you:
                badges.append(tr("home.badge.you"))
            if row.not_delivered:
                badges.append(tr("home.badge.not_delivered"))
            return (item, " · ".join(bits), ago(row.age_minutes), None, tuple(badges), None)
        p = row.player
        secondary = " · ".join(x for x in (row.tag, p.rsi_handle) if x)
        badges = (tr("home.badge.your_op"),) if row.in_my_op else ()
        return (p.username, secondary, _for(row.minutes), None, badges, None)

    def _make_row(self, name: str, spec: tuple, dim: bool) -> ListRow:
        primary, secondary, meta, glyph, badges, ids = spec
        row = ListRow(primary, secondary, meta, glyph, badges, actionable=ids is not None,
                      density=self.density, in_overlay=self.in_overlay)
        if name == "events":
            # The date never shrinks: a long op name (or Windows' wider font)
            # cuts the name instead, which keeps its tooltip.
            row.meta.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        if dim:
            row.primary.setProperty("muted", True)
            row.setProperty("stale", True)
        if ids is not None:
            row.activated.connect(lambda g=ids[0], e=ids[1]: self.open_event.emit(g, e))
        return row

    # ── Actions ──────────────────────────────────────────────────────────

    def _on_state_action(self, name: str) -> None:
        key = self._state_key.get(name)
        if key:
            self.action_requested.emit(name, key)

    def _on_footer(self, name: str) -> None:
        key = self._footer_key.get(name)
        if key:
            self.action_requested.emit(name, key)
