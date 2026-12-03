"""The SCO drawer's Events section: the next op, its roles, and signing up.

Built on the overlay tab frame (``tab_page.TabPage``, docs/overlay-tabs/spec.md
§1 and §4) from the redesign components only, compact and ``in_overlay``.
Three panels, in the order of the questions they answer:

1. **Next op**: when it is and whether it started (countdown), my place on
   it (a badge, glyph and word), the muster point and the objective. ‹ and ›
   step through the other events, so any of them can be signed up for.
2. **Roles with room**: the picked event's roles, the player's own first,
   then open ones, each with its fill ("2/4") and a glyph-and-word badge,
   three at a time with earlier/later steppers ("Roles 4–6 of 8") so every
   role stays pickable; a click asks for the role (``role_change``: a free
   role signs up, a full one joins its waitlist, another server's role is
   off).
3. **Sign-up actions**: Sign up, Maybe, Leave, Leave waitlist and the
   thread and briefing links, as before.

Everything shown comes from ASOP (``src/utils/asop_events.py``); this page
only draws it and asks for changes through ``change_requested``, which
MainWindow sends to ASOP and answers with a fresh list. The panel states are
``asop_tabs.tab_panel_state("events", ...)`` (the redesign §5 vocabulary),
with the one FreshnessLine under the first panel's title. Times are worked
out on ASOP's corrected clock (``asop_events.CLOCK``) and shown in the
player's own time zone. Only the first panel offers Refresh: in its footer,
or beside the steppers when the footer holds "+N more". Hiding the page
forgets the pick, so it reopens on the next op. Like the rest of the drawer, nothing here takes the
keyboard: every control is ``NoFocus`` and works with a click (#523).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Optional
from urllib.parse import quote

from PyQt6.QtCore import QDateTime, QLocale, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from src.gui.tab_page import (
    ACT_OPEN_ASOP,
    ACT_OPEN_SERVER,
    ACT_REFRESH,
    ACT_RETRY,
    ACT_SIGN_IN,
    ACT_SIGN_IN_AGAIN,
    RowSpec,
    TabPage,
)
from src.gui.ui import tokens as t
from src.gui.ui.components import Button
from src.utils import asop_events as ev
from src.utils import asop_home as h
from src.utils import asop_tabs
from src.utils.asop_signatures import ASOP_BASE_URL
from src.utils.i18n import tr

# How often the countdowns are redrawn while the page shows.
TICK_MS = 15_000

# Panels, top to bottom (docs/overlay-tabs/spec.md §1 order).
PANEL_NEXT, PANEL_ROLES, PANEL_ACTIONS = "next", "roles", "actions"
PANELS = (PANEL_NEXT, PANEL_ROLES, PANEL_ACTIONS)

# A role row's action key: ROLE_ACTION + the role's key.
ROLE_ACTION = "role:"

DASHBOARD_URL = ASOP_BASE_URL + "/dashboard"

# Status glyphs, always beside a word (never colour alone, spec §4).
GLYPH_YES = "✓"  # ✓
GLYPH_MAYBE = "?"
GLYPH_WAITING = "◔"  # ◔
GLYPH_NONE = "–"  # –
GLYPH_FULL = "■"  # ■
GLYPH_OPEN = "□"  # □
GLYPH_MUSTER = "⌖"  # ⌖
GLYPH_OBJECTIVE = "»"  # »
GLYPH_ENDED = "×"  # ×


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
    # For the panel states (asop_tabs.tab_panel_state). None with a state
    # other than signed out reads as a sign-in with no scope list.
    account: Optional[dict] = None
    access: Optional[h.Access] = None  # /me, from Home's feed; None while unknown
    failed: bool = False  # the last read did not reach ASOP
    expired: bool = False  # ASOP answered 401: the session ended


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


def mine_badges(e: ev.OverlayEvent) -> tuple[str, ...]:
    """The player's place as glyph-and-word badges: "✓ In: Pilot",
    "? Maybe", "◔ Waitlist #2", or "– Not signed up"."""
    m, out = e.mine, []
    if m.status == "yes":
        role = m.role_name or tr("sco.events_unassigned")
        out.append(f"{GLYPH_YES} " + tr("tab_events.status_yes", role=role))
    elif m.status == "maybe":
        out.append(f"{GLYPH_MAYBE} " + tr("tab_events.status_maybe"))
    if m.waitlist_role:
        place = m.waitlist_place or "?"
        out.append(f"{GLYPH_WAITING} " + tr("tab_events.status_waitlist", place=place))
    if not out:
        out.append(f"{GLYPH_NONE} " + tr("tab_events.status_none"))
    return tuple(out)


def role_change(e: ev.OverlayEvent, r: ev.EventRole) -> Optional[str]:
    """What a click on role *r* asks for, or None when it can't change anything."""
    if not e.can_change or not r.for_me or e.mine.role == r.key and e.mine.status == "yes":
        return None
    if r.full:
        return None if e.mine.waitlist_role == r.key else ev.WAITLIST
    return ev.YES


def _is_mine(e: ev.OverlayEvent, r: ev.EventRole) -> bool:
    return (e.mine.status == "yes" and e.mine.role == r.key) or e.mine.waitlist_role == r.key


def roles_by_room(e: ev.OverlayEvent) -> list[ev.EventRole]:
    """The roles in the order the panel shows them: the player's own (role or
    waitlist) first, then open ones they can take, then full ones they can
    wait for, then other servers' roles. Stable within each group."""

    def rank(r: ev.EventRole) -> int:
        if _is_mine(e, r):
            return 0
        if r.for_me and not r.full:
            return 1
        return 2 if r.for_me else 3

    return sorted(e.roles, key=rank)


def role_badges(e: ev.OverlayEvent, r: ev.EventRole) -> tuple[str, ...]:
    if e.mine.status == "yes" and e.mine.role == r.key:
        return (f"{GLYPH_YES} " + tr("tab_events.role_you"),)
    if e.mine.waitlist_role == r.key:
        return (f"{GLYPH_WAITING} " + tr("tab_events.status_waitlist",
                                         place=e.mine.waitlist_place or "?"),)
    if r.full:
        return (f"{GLYPH_FULL} " + tr("tab_events.role_full"),)
    return (f"{GLYPH_OPEN} " + tr("tab_events.role_open", n=r.count - r.taken),)


class EventsPage(TabPage):
    """The Events section. ``change_requested((guild, event, change, role))``
    asks MainWindow for a change; ``refresh_requested`` for the list again;
    ``sign_in_requested`` for the ASOP sign-in (signed out, an ended
    session, or a token from before the Events tab)."""

    change_requested = pyqtSignal(object)
    refresh_requested = pyqtSignal()
    sign_in_requested = pyqtSignal()
    FOLD_META = False  # the countdown stays beside the badges (TabPage.FOLD_META)

    def __init__(
        self,
        parent=None,
        now: Callable[[], datetime] = ev.CLOCK.now,
        open_url: Callable[[str], None] = None,
    ):
        super().__init__("events", [(p, "") for p in PANELS], "compact", True, parent)
        self._now = now
        self._open_url = open_url or (lambda url: QDesktopServices.openUrl(QUrl(url)))
        self._view = EventsView()
        self._selected: Optional[str] = None
        # The roles panel shows ROWS_PER_PAGE roles from _role_start on, for
        # the event _role_event (a new pick starts at the top again).
        self._role_start = 0
        self._role_event: Optional[str] = None
        self.open_url.connect(self._open_url)
        self.action_requested.connect(self._on_action)

        # ‹ and › under the next-op card: step through the other events.
        # Refresh sits beside them when the list is stale and the footer is
        # taken by "+N more" (the first panel always offers Refresh then).
        next_panel = self.panels[PANEL_NEXT]
        self._stepper = QWidget(next_panel)
        step = QHBoxLayout(self._stepper)
        step.setContentsMargins(t.MD, 0, t.MD, 0)
        step.setSpacing(t.SM)
        self._prev_btn = Button("", "quiet", True, self._stepper)
        self._next_btn = Button("", "quiet", True, self._stepper)
        self._prev_btn.clicked.connect(lambda: self._step(-1))
        self._next_btn.clicked.connect(lambda: self._step(1))
        self._refresh_btn = Button("", "quiet", True, self._stepper)
        self._refresh_btn.clicked.connect(self.refresh_requested)
        step.addWidget(self._prev_btn)
        step.addWidget(self._next_btn)
        step.addStretch(1)
        step.addWidget(self._refresh_btn)
        lay = next_panel.layout()
        lay.insertWidget(lay.indexOf(next_panel.note), self._stepper)

        # Earlier/later roles: every role stays pickable with 3 rows a page.
        roles_panel = self.panels[PANEL_ROLES]
        self._role_stepper = QWidget(roles_panel)
        rstep = QHBoxLayout(self._role_stepper)
        rstep.setContentsMargins(t.MD, 0, t.MD, 0)
        rstep.setSpacing(t.SM)
        self._roles_prev_btn = Button("", "quiet", True, self._role_stepper)
        self._roles_next_btn = Button("", "quiet", True, self._role_stepper)
        self._roles_prev_btn.clicked.connect(lambda: self._step_roles(-1))
        self._roles_next_btn.clicked.connect(lambda: self._step_roles(1))
        rstep.addWidget(self._roles_prev_btn)
        rstep.addWidget(self._roles_next_btn)
        rstep.addStretch(1)
        lay = roles_panel.layout()
        lay.insertWidget(lay.indexOf(roles_panel.note), self._role_stepper)

        # The sign-up actions and the event's links.
        actions_panel = self.panels[PANEL_ACTIONS]
        self._actions = QWidget(actions_panel)
        box = QVBoxLayout(self._actions)
        box.setContentsMargins(t.MD, 0, t.MD, 0)
        box.setSpacing(t.XS)
        self._signup_btn = Button("", "primary", True, self._actions)
        self._maybe_btn = Button("", "secondary", True, self._actions)
        self._leave_btn = Button("", "secondary", True, self._actions)
        self._leave_line_btn = Button("", "secondary", True, self._actions)
        self._signup_btn.clicked.connect(lambda: self._ask(ev.YES))
        self._maybe_btn.clicked.connect(lambda: self._ask(ev.MAYBE))
        self._leave_btn.clicked.connect(lambda: self._ask(ev.LEAVE))
        self._leave_line_btn.clicked.connect(lambda: self._ask(ev.LEAVE_WAITLIST))
        self._thread_btn = Button("", "quiet", True, self._actions)
        self._briefing_btn = Button("", "quiet", True, self._actions)
        self._thread_btn.clicked.connect(lambda: self._open(self._picked(), "thread_url"))
        self._briefing_btn.clicked.connect(lambda: self._open(self._picked(), "briefing_url"))
        for buttons in ((self._signup_btn, self._maybe_btn, self._leave_btn, self._leave_line_btn),
                        (self._thread_btn, self._briefing_btn)):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(t.SM)
            for b in buttons:
                row.addWidget(b)
            row.addStretch(1)
            box.addLayout(row)
        actions_panel.body.addWidget(self._actions)

        for w in (self, *self.findChildren(QWidget)):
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
        super().retranslate_ui()
        self.panels[PANEL_ACTIONS].title.setText(tr("tab_events.actions"))
        self._signup_btn.setText(tr("sco.events_sign_up"))
        self._maybe_btn.setText(tr("sco.events_maybe"))
        self._leave_btn.setText(tr("sco.events_leave"))
        self._leave_line_btn.setText(tr("sco.events_leave_waitlist"))
        self._thread_btn.setText(tr("sco.events_open_thread"))
        self._briefing_btn.setText(tr("sco.events_open_briefing"))
        self._prev_btn.setText("‹ " + tr("tab_events.earlier"))
        self._next_btn.setText(tr("tab_events.later") + " ›")
        self._refresh_btn.setText(tr("tabs.action.refresh"))
        self._roles_prev_btn.setText("‹ " + tr("tab_events.earlier_roles"))
        self._roles_next_btn.setText(tr("tab_events.later_roles") + " ›")
        self.render()

    def showEvent(self, event):  # noqa: N802 (Qt's name)
        super().showEvent(event)
        self._tick.start()
        self.render()

    def hideEvent(self, event):  # noqa: N802 (Qt's name)
        super().hideEvent(event)
        self._tick.stop()
        # Reopened, the page starts on the next op and its first roles again.
        self._selected = None
        self._role_start = 0
        self._role_event = None

    # ── State ────────────────────────────────────────────────────────────

    def _events(self) -> tuple:
        return self._view.events.events if self._view.events else ()

    def _picked(self) -> Optional[ev.OverlayEvent]:
        return next((e for e in self._events() if e.id == self._selected), None)

    def panel_state(self, panel: str, rows: list, now: datetime) -> h.PanelState:
        """*panel*'s state from the view, through ``asop_tabs.tab_panel_state``."""
        v = self._view
        account = v.account
        if account is None and v.state != ev.SIGNED_OUT:
            account = {}  # signed in, scopes unknown: ASOP's 403 says it
        fetch = asop_tabs.TabFetch(
            data=v.events,
            loaded_at=v.loaded_at if v.events is not None else None,
            # Offline with nothing loaded is an error; with a list, it is
            # shown stale ("Offline: showing 18:51").
            failed=v.failed or (v.state == ev.OFFLINE and v.events is None),
            missing_scope=v.state == ev.NEEDS_PERMISSION,
            expired=v.expired,
        )
        listed = v.events
        return asop_tabs.tab_panel_state(
            "events", account=account, access=v.access, fetch=fetch, rows=rows, now=now,
            panel=panel, density=self.density,
            hidden_by_server=listed.hidden_servers if listed else 0,
            unavailable_by_server=bool(listed and listed.servers_unavailable))

    # ── Drawing ──────────────────────────────────────────────────────────

    def render(self) -> None:
        now = self._now()
        events = self._events()
        if self._selected not in {e.id for e in events}:
            nxt = ev.next_op(events, now)
            self._selected = nxt.id if nxt else (events[0].id if events else None)
        e = self._picked()
        self.set_web_url((e.web_url if e is not None else None) or "")
        self._render_next(e, now)
        shown = self.panels[PANEL_NEXT].rows != [] and e is not None
        self._render_roles(e if shown else None, now)
        self._render_actions(e if shown else None, now)

    def _render_next(self, e: Optional[ev.OverlayEvent], now: datetime) -> None:
        v, panel = self._view, self.panels[PANEL_NEXT]
        events = self._events()
        nxt = ev.next_op(events, now)
        # "Next op" only ever names an op the player is in (next_op).
        if e is None or e is nxt:
            panel.title.setText(tr("tab_events.next_op"))
        else:
            panel.title.setText(tr("tab_events.op_of", n=events.index(e) + 1, total=len(events)))
        rows = self._card_rows(e, now) if e is not None else []
        state = self.panel_state(PANEL_NEXT, rows, now)
        if v.events is not None and v.events.more:
            state = replace(state, more=state.more + v.events.more)
        # state.rows: the rows capped, the rest counted in state.more.
        self.show_panel(PANEL_NEXT, state, state.rows, empty=tr("sco.events_none"),
                        more_url=DASHBOARD_URL)
        showing = bool(panel.rows)
        stepping = showing and len(events) > 1
        # Stale with "+N more" in the footer: Refresh moves up beside the steppers.
        refresh = (showing and state.kind == h.STALE
                   and self._footer_key.get(PANEL_NEXT) != ACT_REFRESH)
        self._prev_btn.setVisible(stepping)
        self._next_btn.setVisible(stepping)
        self._refresh_btn.setVisible(refresh)
        self._refresh_btn.setAccessibleName(tr("tabs.action.refresh"))
        self._stepper.setVisible(stepping or refresh)
        if showing:
            i = events.index(e)
            self._prev_btn.setEnabled(i > 0)
            self._next_btn.setEnabled(i < len(events) - 1)
            self._prev_btn.setAccessibleName(tr("tab_events.earlier_name"))
            self._next_btn.setAccessibleName(tr("tab_events.later_name"))
            notes = [panel.note.text()] if panel.note.text() else []
            notes += self._card_notes(e, nxt, now)
            panel.note.setText("\n".join(notes))
            panel.note.setVisible(bool(notes))

    def _card_rows(self, e: ev.OverlayEvent, now: datetime) -> list[RowSpec]:
        phase = e.phase_at(now)
        tag = f" [{e.host_tag}]" if e.host_tag else ""
        badges: list = []
        if phase == "live":
            badges.append((f"{t.GLYPH['live']} " + tr("sco.events_live"), "accent"))
            when, meta = tr("sco.events_live_now", time=format_time(e.start)), ""
        elif phase in ("ended", "cancelled"):
            badges.append(f"{GLYPH_ENDED} " + tr(f"sco.events_{phase}"))
            when, meta = format_day_time(e.start, now), ""
        else:
            when, meta = format_day_time(e.start, now), format_countdown(e.start, now)
        badges += mine_badges(e)
        rows = [RowSpec(e.name + tag, when, meta, badges=tuple(badges))]
        if e.muster_point:
            rows.append(RowSpec(tr("sco.events_muster", place=e.muster_point), glyph=GLYPH_MUSTER))
        if e.briefing_summary:
            rows.append(RowSpec(tr("tab_events.objective", text=e.briefing_summary),
                                glyph=GLYPH_OBJECTIVE))
        return rows

    def _card_notes(self, e: ev.OverlayEvent, nxt: Optional[ev.OverlayEvent],
                    now: datetime) -> list[str]:
        v, notes = self._view, []
        if nxt is None:
            notes.append(tr("sco.events_no_next_op"))
        was = v.moved.was(e.id)
        if was is not None:
            notes.append(tr("sco.events_moved", time=format_day_time(was, now)))
        phase = e.phase_at(now)
        starting = phase == "live" or (phase in ("upcoming", "soon")
                                       and e.start - now <= ev.STARTING)
        if starting and e.vc_names:
            notes.append(tr("sco.events_voice", channels=", ".join(e.vc_names)))
        if v.clock_off:
            notes.append(tr("sco.events_clock_off"))
        return notes

    def _render_roles(self, e: Optional[ev.OverlayEvent], now: datetime) -> None:
        panel = self.panels[PANEL_ROLES]
        if e is None or not e.roles:
            panel.hide()
            return
        busy = self._view.busy
        roles = roles_by_room(e)
        total, per = len(roles), self.row_limit()
        if e.id != self._role_event:
            self._role_event, self._role_start = e.id, 0
        self._role_start = max(0, min(self._role_start, (total - 1) // per * per))
        start = self._role_start
        page = roles[start:start + per]
        if total > per:
            panel.title.setText(tr("tab_events.roles_range", first=start + 1,
                                   last=start + len(page), total=total))
        else:
            panel.title.setText(tr("tab_events.roles"))
        rows = []
        for r in page:
            change = role_change(e, r)
            hint = []
            if not r.for_me:
                hint.append(tr("tab_events.role_other_server"))
            elif change == ev.WAITLIST:
                hint.append(tr("tab_events.role_join_waitlist"))
            if r.waiting:
                hint.append(tr("sco.events_role_waiting", count=r.waiting))
            glyph = GLYPH_YES if e.mine.status == "yes" and e.mine.role == r.key else (
                GLYPH_WAITING if e.mine.waitlist_role == r.key else "")
            action = ROLE_ACTION + r.key if change is not None and not busy else ""
            rows.append(RowSpec(r.name, " · ".join(hint), f"{r.taken}/{r.count}", glyph,
                                role_badges(e, r), action))
        state = self.panel_state(PANEL_ROLES, rows, now)
        self.show_panel(PANEL_ROLES, state, state.rows, more_url=e.web_url or DASHBOARD_URL)
        # Only the first panel offers Refresh.
        if self._footer_key.get(PANEL_ROLES) == ACT_REFRESH:
            self._footer_key[PANEL_ROLES] = ""
            panel.set_footer("")
        paging = total > per and bool(panel.rows)
        self._role_stepper.setVisible(paging)
        self._roles_prev_btn.setEnabled(start > 0)
        self._roles_next_btn.setEnabled(start + per < total)
        self._roles_prev_btn.setAccessibleName(tr("tab_events.earlier_roles_name"))
        self._roles_next_btn.setAccessibleName(tr("tab_events.later_roles_name"))
        panel.show()

    def _render_actions(self, e: Optional[ev.OverlayEvent], now: datetime) -> None:
        v, panel = self._view, self.panels[PANEL_ACTIONS]
        if e is None:
            panel.hide()
            return
        panel.show()
        can = e.can_change and not v.busy
        m = e.mine
        self._signup_btn.setVisible(not e.roles and m.status != "yes")
        self._maybe_btn.setVisible(m.status != "maybe")
        self._leave_btn.setVisible(m.status != "none")
        self._leave_line_btn.setVisible(m.waitlist_role is not None)
        for b in (self._signup_btn, self._maybe_btn, self._leave_btn, self._leave_line_btn):
            b.setEnabled(can)
            b.setAccessibleName(f"{b.text()}, {e.name}")
        self._thread_btn.setVisible(bool(e.thread_url))
        self._briefing_btn.setVisible(bool(e.briefing_url))
        for b in (self._thread_btn, self._briefing_btn):
            b.setAccessibleName(f"{b.text()}, {e.name}")
        lines = []
        if v.busy:
            lines.append(tr("sco.events_saving"))
        if v.error:
            lines.append(tr("sco.events_change_refused", reason=v.error))
        if not e.can_change and e.phase_at(now) not in ("ended", "cancelled"):
            lines.append(tr("sco.events_change_on_website"))
        panel.note.setText("\n".join(lines))
        panel.note.setVisible(bool(lines))

    # ── Output ───────────────────────────────────────────────────────────

    def _step(self, by: int) -> None:
        events = self._events()
        e = self._picked()
        if e is None:
            return
        i = events.index(e) + by
        if 0 <= i < len(events):
            self._selected = events[i].id
            self.render()

    def _step_roles(self, by: int) -> None:
        self._role_start = max(0, self._role_start + by * self.row_limit())
        self.render()

    def _on_action(self, panel: str, key: str) -> None:
        if key in (ACT_SIGN_IN, ACT_SIGN_IN_AGAIN):
            self.sign_in_requested.emit()
        elif key in (ACT_RETRY, ACT_REFRESH):
            self.refresh_requested.emit()
        elif key == ACT_OPEN_ASOP:
            self._open_url(DASHBOARD_URL)
        elif key.startswith(ACT_OPEN_SERVER):
            guild = key[len(ACT_OPEN_SERVER):]
            self._open_url(f"{DASHBOARD_URL}/servers/{quote(guild, safe='')}")
        elif key.startswith(ROLE_ACTION):
            e = self._picked()
            r = e.role(key[len(ROLE_ACTION):]) if e is not None else None
            if r is not None:
                self._ask(role_change(e, r), r.key)

    def _ask(self, change: Optional[str], role: Optional[str] = None) -> None:
        e = self._picked()
        if e is None or change is None or self._view.busy or not e.can_change:
            return
        self.change_requested.emit((e.guild_id, e.id, change, role))

    def _open(self, e: Optional[ev.OverlayEvent], attr: str) -> None:
        url = getattr(e, attr, None) if e is not None else None
        if url:
            self._open_url(url)


__all__ = [
    "EventsPage",
    "EventsView",
    "PANELS",
    "format_countdown",
    "format_day_time",
    "mine_badges",
    "role_badges",
    "role_change",
    "roles_by_room",
]
