"""The SCO drawer's Events section: the next op, the list, and signing up.

Everything shown comes from ASOP (``src/utils/asop_events.py``); this page
only draws it and asks for changes through ``change_requested``, which
MainWindow sends to ASOP and answers with a fresh list. Times are worked out
on ASOP's corrected clock (``asop_events.CLOCK``) and shown in the player's
own time zone. Like the rest of the drawer, nothing here takes the keyboard:
every control is ``NoFocus`` and works with a click (#523).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from PyQt6.QtCore import QDateTime, QLocale, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.utils import asop_events as ev
from src.utils.i18n import tr

# How often the countdowns are redrawn while the page shows.
TICK_MS = 15_000


@dataclass
class EventsView:
    """What MainWindow knows, handed to the page in one piece."""

    state: str = ev.SIGNED_OUT  # asop_events.view_state
    events: Optional[ev.EventList] = None
    loaded_at: Optional[datetime] = None  # on the corrected clock
    busy: bool = False  # a change is being sent
    error: str = ""  # the last change ASOP refused, in its words
    moved: ev.MovedTracker = field(default_factory=ev.MovedTracker)
    clock_off: bool = False


def _local(dt: datetime) -> QDateTime:
    return QDateTime.fromSecsSinceEpoch(int(dt.timestamp()))


def format_time(dt: datetime) -> str:
    """The time alone, in the player's own zone and format."""
    return QLocale().toString(_local(dt).time(), QLocale.FormatType.ShortFormat)


def format_day_time(dt: datetime, now: datetime) -> str:
    """ "Today 8:00 PM", "Tomorrow 8:00 PM", "Sat 8:00 PM" within a week,
    else the short date and time, all in the player's own zone."""
    local, today = _local(dt).date(), _local(now).date()
    days = today.daysTo(local)
    time = format_time(dt)
    if days == 0:
        return tr("sco.events_today", time=time)
    if days == 1:
        return tr("sco.events_tomorrow", time=time)
    if 1 < days < 7:
        day = QLocale().dayName(local.dayOfWeek(), QLocale.FormatType.ShortFormat)
        return f"{day} {time}"
    return QLocale().toString(_local(dt), QLocale.FormatType.ShortFormat)


def format_countdown(start: datetime, now: datetime) -> str:
    days, hours, minutes = ev.countdown(start, now)
    if days:
        return tr("sco.events_in_days", days=days, hours=hours)
    if hours:
        return tr("sco.events_in_hours", hours=hours, minutes=minutes)
    return tr("sco.events_in_minutes", minutes=minutes)


def mine_text(e: ev.OverlayEvent) -> str:
    """The player's own place on the roster, or ""."""
    parts = []
    m = e.mine
    if m.status == "yes":
        parts.append(tr("sco.events_mine_yes", role=m.role_name or tr("sco.events_unassigned")))
    elif m.status == "maybe":
        parts.append(tr("sco.events_mine_maybe"))
    if m.waitlist_role:
        parts.append(
            tr(
                "sco.events_mine_waiting",
                role=m.waitlist_role_name or "?",
                place=m.waitlist_place or "?",
            )
        )
    return " · ".join(parts)


def role_text(r: ev.EventRole) -> str:
    text = f"{r.name} {r.taken}/{r.count}"
    if r.waiting:
        text += " · " + tr("sco.events_role_waiting", count=r.waiting)
    return text


def role_change(e: ev.OverlayEvent, r: ev.EventRole) -> Optional[str]:
    """What a click on role *r* asks for, or None when it can't change anything."""
    if not e.can_change or not r.for_me or e.mine.role == r.key and e.mine.status == "yes":
        return None
    if r.full:
        return None if e.mine.waitlist_role == r.key else ev.WAITLIST
    return ev.YES


def _no_focus(widget: QWidget) -> QWidget:
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return widget


def _button(text: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return _no_focus(b)


class EventsPage(QWidget):
    """The Events section. ``change_requested((guild, event, change, role))``
    asks MainWindow for a change; ``refresh_requested`` for the list again;
    ``sign_in_requested`` for the ASOP sign-in (signed out, or a token from
    before the Events tab)."""

    change_requested = pyqtSignal(object)
    refresh_requested = pyqtSignal()
    sign_in_requested = pyqtSignal()

    def __init__(
        self,
        parent=None,
        now: Callable[[], datetime] = ev.CLOCK.now,
        open_url: Callable[[str], None] = None,
    ):
        super().__init__(parent)
        self._now = now
        self._open_url = open_url or (lambda url: QDesktopServices.openUrl(QUrl(url)))
        self._view = EventsView()
        self._selected: Optional[str] = None

        # Non-ready screens: a message and one button.
        self._message = QLabel(self)
        self._message.setWordWrap(True)
        self._message_btn = _button()
        self._message_btn.clicked.connect(self._on_message_button)

        # The status line: not updated, clock off, servers hidden, a refusal.
        self._status = QLabel(self)
        self._status.setWordWrap(True)
        self._status.setProperty("role", "secondary")
        self._refresh_btn = _button()
        self._refresh_btn.clicked.connect(self.refresh_requested)

        # The next op card.
        self._card = QFrame(self)
        self._card.setObjectName("scoEventCard")
        self._card_title = QLabel(self._card)
        self._card_title.setObjectName("scoEventTitle")
        self._card_title.setWordWrap(True)
        self._card_when = QLabel(self._card)
        self._card_when.setWordWrap(True)
        self._card_mine = QLabel(self._card)
        self._card_mine.setWordWrap(True)
        self._card_extra = QLabel(self._card)
        self._card_extra.setWordWrap(True)
        self._card_thread = _button()
        self._card_thread.clicked.connect(lambda: self._open(self._card_event, "thread_url"))
        card_buttons = QHBoxLayout()
        card_buttons.addWidget(self._card_thread)
        card_buttons.addStretch()
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(6, 4, 6, 6)
        card_layout.setSpacing(2)
        for w in (self._card_title, self._card_when, self._card_mine, self._card_extra):
            card_layout.addWidget(w)
        card_layout.addLayout(card_buttons)
        self._card_event: Optional[ev.OverlayEvent] = None

        # The list.
        self._list = _no_focus(QListWidget(self))
        self._list.setWordWrap(True)
        self._list.itemClicked.connect(self._on_row_clicked)

        # The picked event's roles and actions.
        self._details = QWidget(self)
        self._detail_title = QLabel(self._details)
        self._detail_title.setObjectName("scoEventTitle")
        self._detail_title.setWordWrap(True)
        self._detail_info = QLabel(self._details)
        self._detail_info.setWordWrap(True)
        self._roles = QGridLayout()
        self._roles.setSpacing(3)
        self._role_buttons: list[QPushButton] = []
        self._signup_btn = _button()
        self._signup_btn.clicked.connect(lambda: self._ask(ev.YES))
        self._maybe_btn = _button()
        self._maybe_btn.clicked.connect(lambda: self._ask(ev.MAYBE))
        self._leave_btn = _button()
        self._leave_btn.clicked.connect(lambda: self._ask(ev.LEAVE))
        self._leave_line_btn = _button()
        self._leave_line_btn.clicked.connect(lambda: self._ask(ev.LEAVE_WAITLIST))
        actions = QHBoxLayout()
        for b in (self._signup_btn, self._maybe_btn, self._leave_btn, self._leave_line_btn):
            actions.addWidget(b)
        actions.addStretch()
        self._thread_btn = _button()
        self._thread_btn.clicked.connect(lambda: self._open(self._picked(), "thread_url"))
        self._briefing_btn = _button()
        self._briefing_btn.clicked.connect(lambda: self._open(self._picked(), "briefing_url"))
        self._web_btn = _button()
        self._web_btn.clicked.connect(lambda: self._open(self._picked(), "web_url"))
        links = QHBoxLayout()
        for b in (self._thread_btn, self._briefing_btn, self._web_btn):
            links.addWidget(b)
        links.addStretch()
        details_layout = QVBoxLayout(self._details)
        details_layout.setContentsMargins(0, 4, 0, 0)
        details_layout.setSpacing(3)
        details_layout.addWidget(self._detail_title)
        details_layout.addWidget(self._detail_info)
        details_layout.addLayout(self._roles)
        details_layout.addLayout(actions)
        details_layout.addLayout(links)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self._details)
        scroll.setStyleSheet("background: transparent;")
        self._details_scroll = _no_focus(scroll)

        status_row = QHBoxLayout()
        status_row.addWidget(self._status, 1)
        status_row.addWidget(self._refresh_btn)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addWidget(self._message)
        layout.addWidget(self._message_btn, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(status_row)
        layout.addWidget(self._card)
        layout.addWidget(self._list, 2)
        layout.addWidget(self._details_scroll, 3)

        for w in self.findChildren(QWidget):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._tick = QTimer(self)
        self._tick.setInterval(TICK_MS)
        self._tick.timeout.connect(self.render)
        self.retranslate_ui()

    # ── Input ────────────────────────────────────────────────────────────

    def set_view(self, view: EventsView) -> None:
        self._view = view
        self.render()

    def retranslate_ui(self) -> None:
        self._refresh_btn.setText(tr("sco.events_refresh"))
        self._card_thread.setText(tr("sco.events_open_thread"))
        self._signup_btn.setText(tr("sco.events_sign_up"))
        self._maybe_btn.setText(tr("sco.events_maybe"))
        self._leave_btn.setText(tr("sco.events_leave"))
        self._leave_line_btn.setText(tr("sco.events_leave_waitlist"))
        self._thread_btn.setText(tr("sco.events_open_thread"))
        self._briefing_btn.setText(tr("sco.events_open_briefing"))
        self._web_btn.setText(tr("sco.events_open_asop"))
        self.render()

    def showEvent(self, event):  # noqa: N802 (Qt's name)
        super().showEvent(event)
        self._tick.start()
        self.render()

    def hideEvent(self, event):  # noqa: N802 (Qt's name)
        super().hideEvent(event)
        self._tick.stop()

    # ── Drawing ──────────────────────────────────────────────────────────

    def _events(self) -> tuple:
        return self._view.events.events if self._view.events else ()

    def _picked(self) -> Optional[ev.OverlayEvent]:
        return next((e for e in self._events() if e.id == self._selected), None)

    def render(self) -> None:
        v = self._view
        ready = v.state == ev.READY
        messages = {
            ev.SIGNED_OUT: ("sco.events_signed_out", "sco.events_sign_in"),
            ev.NEEDS_PERMISSION: ("sco.events_needs_permission", "sco.events_sign_in_again"),
            ev.LOADING: ("sco.events_loading", None),
            ev.OFFLINE: ("sco.events_offline", "sco.events_try_again"),
        }
        text_key, button_key = messages.get(v.state, (None, None))
        self._message.setVisible(text_key is not None)
        self._message.setText(tr(text_key) if text_key else "")
        self._message_btn.setVisible(button_key is not None)
        self._message_btn.setText(tr(button_key) if button_key else "")
        for w in (self._status, self._refresh_btn, self._card, self._list, self._details_scroll):
            w.setVisible(ready)
        if not ready:
            return
        now = self._now()
        self._render_status(now)
        self._render_card(now)
        self._render_list(now)
        self._render_details(now)

    def _render_status(self, now: datetime) -> None:
        v, lines = self._view, []
        if v.busy:
            lines.append(tr("sco.events_saving"))
        if v.error:
            lines.append(tr("sco.events_change_refused", reason=v.error))
        if ev.is_stale(v.loaded_at, now):
            lines.append(tr("sco.events_not_updated", time=format_time(v.loaded_at)))
        if v.clock_off:
            lines.append(tr("sco.events_clock_off"))
        if v.events and v.events.servers_unavailable:
            lines.append(tr("sco.events_servers_unavailable"))
        elif v.events and v.events.hidden_servers:
            lines.append(tr("sco.events_hidden_servers", count=v.events.hidden_servers))
        self._status.setText("\n".join(lines))
        self._refresh_btn.setEnabled(not v.busy)

    def _render_card(self, now: datetime) -> None:
        e = self._card_event = ev.next_op(self._events(), now)
        if e is None:
            self._card_title.setText(tr("sco.events_no_next_op"))
            for w in (self._card_when, self._card_mine, self._card_extra, self._card_thread):
                w.hide()
            return
        phase = e.phase_at(now)
        tag = f" [{e.host_tag}]" if e.host_tag else ""
        self._card_title.setText(e.name + tag)
        if phase == "live":
            when = tr("sco.events_live_now", time=format_time(e.start))
        else:
            when = f"{format_day_time(e.start, now)} · {format_countdown(e.start, now)}"
        self._card_when.setText(when)
        self._card_mine.setText(mine_text(e))
        extra = []
        starting = phase == "live" or e.start - now <= ev.STARTING
        was = self._view.moved.was(e.id)
        if was is not None:
            extra.append(tr("sco.events_moved", time=format_day_time(was, now)))
        if e.muster_point:
            extra.append(tr("sco.events_muster", place=e.muster_point))
        if starting and e.vc_names:
            extra.append(tr("sco.events_voice", channels=", ".join(e.vc_names)))
        self._card_extra.setText("\n".join(extra))
        self._card_when.show()
        self._card_mine.setVisible(bool(self._card_mine.text()))
        self._card_extra.setVisible(bool(extra))
        self._card_thread.setVisible(starting and bool(e.thread_url))
        self._card.setProperty("starting", starting)
        self._card.style().unpolish(self._card)
        self._card.style().polish(self._card)

    def _row_text(self, e: ev.OverlayEvent, now: datetime) -> str:
        phase = e.phase_at(now)
        if phase == "live":
            when = tr("sco.events_live")
        elif phase in ("ended", "cancelled"):
            when = tr(f"sco.events_{phase}")
        else:
            when = format_day_time(e.start, now)
        tag = f" [{e.host_tag}]" if e.host_tag else ""
        mark = "✓ " if e.mine.signed_up else ""
        text = f"{mark}{when} · {e.name}{tag}"
        if self._view.moved.was(e.id) is not None:
            text += " · " + tr("sco.events_moved_short")
        return text

    def _render_list(self, now: datetime) -> None:
        events = self._events()
        if self._selected not in {e.id for e in events}:
            nxt = ev.next_op(events, now)
            self._selected = nxt.id if nxt else (events[0].id if events else None)
        self._list.blockSignals(True)
        self._list.clear()
        for e in events:
            item = QListWidgetItem(self._row_text(e, now))
            item.setData(Qt.ItemDataRole.UserRole, e.id)
            if e.phase_at(now) in ("ended", "cancelled"):
                item.setForeground(self.palette().placeholderText())
            self._list.addItem(item)
            if e.id == self._selected:
                item.setSelected(True)
        if not events:
            empty = QListWidgetItem(tr("sco.events_none"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self._list.addItem(empty)
        if self._view.events and self._view.events.more:
            more = QListWidgetItem(tr("sco.events_more", count=self._view.events.more))
            more.setFlags(Qt.ItemFlag.NoItemFlags)
            self._list.addItem(more)
        self._list.blockSignals(False)

    def _on_row_clicked(self, item: QListWidgetItem) -> None:
        eid = item.data(Qt.ItemDataRole.UserRole)
        if eid:
            self._selected = eid
            self._render_details(self._now())

    def _render_details(self, now: datetime) -> None:
        e = self._picked()
        self._details.setVisible(e is not None)
        for b in self._role_buttons:
            self._roles.removeWidget(b)
            b.deleteLater()
        self._role_buttons = []
        if e is None:
            return
        tag = f" [{e.host_tag}]" if e.host_tag else ""
        self._detail_title.setText(e.name + tag)
        info = [
            (
                f"{format_day_time(e.start, now)} · {format_countdown(e.start, now)}"
                if e.phase_at(now) in ("upcoming", "soon")
                else self._row_text(e, now)
            )
        ]
        was = self._view.moved.was(e.id)
        if was is not None:
            info.append(tr("sco.events_moved", time=format_day_time(was, now)))
        if e.host_name:
            info.append(tr("sco.events_host", name=e.host_name))
        info.append(tr("sco.events_counts", yes=e.yes, maybe=e.maybe))
        mine = mine_text(e)
        if mine:
            info.append(mine)
        if e.muster_point:
            info.append(tr("sco.events_muster", place=e.muster_point))
        if e.briefing_summary:
            info.append(e.briefing_summary)
        if not e.can_change and e.phase_at(now) not in ("ended", "cancelled"):
            info.append(tr("sco.events_change_on_website"))
        self._detail_info.setText("\n".join(info))

        busy = self._view.busy
        for i, r in enumerate(e.roles):
            b = _button(role_text(r))
            change = role_change(e, r)
            mine_role = e.mine.status == "yes" and e.mine.role == r.key
            b.setCheckable(True)
            b.setChecked(mine_role or e.mine.waitlist_role == r.key)
            b.setEnabled(change is not None and not busy)
            if change == ev.WAITLIST:
                b.setToolTip(tr("sco.events_join_waitlist_tip"))
            elif not r.for_me:
                b.setToolTip(tr("sco.events_role_other_server"))
            b.clicked.connect(lambda _=False, key=r.key, c=change: self._ask(c, key))
            self._roles.addWidget(b, i // 2, i % 2)
            self._role_buttons.append(b)

        can = e.can_change and not busy
        m = e.mine
        self._signup_btn.setVisible(not e.roles and m.status != "yes")
        self._signup_btn.setEnabled(can)
        self._maybe_btn.setVisible(m.status != "maybe")
        self._maybe_btn.setEnabled(can)
        self._leave_btn.setVisible(m.status != "none")
        self._leave_btn.setEnabled(can)
        self._leave_line_btn.setVisible(m.waitlist_role is not None)
        self._leave_line_btn.setEnabled(can)
        self._thread_btn.setVisible(bool(e.thread_url))
        self._briefing_btn.setVisible(bool(e.briefing_url))
        self._web_btn.setVisible(bool(e.web_url))

    # ── Output ───────────────────────────────────────────────────────────

    def _ask(self, change: Optional[str], role: Optional[str] = None) -> None:
        e = self._picked()
        if e is None or change is None or self._view.busy or not e.can_change:
            return
        self.change_requested.emit((e.guild_id, e.id, change, role))

    def _open(self, e: Optional[ev.OverlayEvent], attr: str) -> None:
        url = getattr(e, attr, None) if e is not None else None
        if url:
            self._open_url(url)

    def _on_message_button(self) -> None:
        if self._view.state in (ev.SIGNED_OUT, ev.NEEDS_PERMISSION):
            self.sign_in_requested.emit()
        else:
            self.refresh_requested.emit()


__all__ = [
    "EventsPage",
    "EventsView",
    "format_countdown",
    "format_day_time",
    "role_change",
    "mine_text",
    "role_text",
]
