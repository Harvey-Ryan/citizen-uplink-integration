"""The Login screen (docs/ui-redesign/03-spec.md §2, §5 "Login screen states").

The first screen when no ASOP sign-in is saved. One primary button in every
state. MainWindow owns the device-code sign-in (``_on_asop_sign_in``) and
drives this view through ``set_state``, ``show_code`` and ``set_signed_in``;
the view only asks, through its five signals.

The quiet button reads "Use offline tools" when nobody is signed in. When
the player is still signed in (they picked "Sign in again", or that sign-in
failed) it reads "Not now" and asks to go back Home.

Keyboard: Tab follows reading order, Enter on a focused button presses it,
Esc cancels while waiting. Focus goes to the primary button when the view
shows and when its state changes.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.gui.ui import qss
from src.gui.ui import tokens as t
from src.gui.ui.components import Button, StateMessage
from src.utils import asop_session as s
from src.utils.i18n import tr

# The column the screen's content sits in: wide enough for the code and both
# waiting buttons on one row, narrow enough to read at a glance.
COLUMN_W = 10 * t.XXXL

# Login state -> (StateMessage kind, title key, body key). Idle and waiting
# show no message.
_NOTES = {
    s.LOGIN_REFUSED: ("error", "login.refused_title", "login.refused_body"),
    s.LOGIN_CODE_EXPIRED: ("stale", "login.code_expired_title", "login.code_expired_body"),
    s.LOGIN_UNREACHABLE: ("error", "login.unreachable_title", "login.unreachable_body"),
    s.LOGIN_EXPIRED: ("expired", "login.expired_title", ""),
    s.LOGIN_NEEDS_SCOPE: ("needs_scope", "login.needs_scope_title", "login.needs_scope_body"),
}


def _text(text: str, role: str, parent: QWidget, muted: bool = False) -> QLabel:
    lab = QLabel(text, parent)
    lab.setProperty("type", role)
    lab.setProperty("muted", muted)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


class LoginView(QWidget):
    sign_in_requested = pyqtSignal()
    cancel_requested = pyqtSignal()
    open_page_requested = pyqtSignal()
    offline_requested = pyqtSignal()
    home_requested = pyqtSignal()

    def __init__(self, theme: str = "dark", parent=None):
        super().__init__(parent)
        self.setObjectName("uiPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.state = s.LOGIN_IDLE
        self.code = ""
        self.url = ""
        self.signed_in = False
        self.theme = theme

        outer = QVBoxLayout(self)
        outer.setContentsMargins(t.XL, t.XXXL, t.XL, t.XXXL)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        column = QWidget(self)
        column.setMaximumWidth(COLUMN_W)
        row.addWidget(column, 100)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(t.LG)
        self.title = _text(tr("login.title"), "display", column)
        self.intro = _text(tr("login.intro"), "body", column, muted=True)
        lay.addWidget(self.title)
        lay.addWidget(self.intro)

        # A note above the button: why the player is here again.
        self.note = StateMessage(False, column)
        self.note.setObjectName("uiLoginNote")
        lay.addWidget(self.note)

        # Waiting: the code, big, and what to do with it.
        self.waiting = QWidget(column)
        wl = QVBoxLayout(self.waiting)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(t.SM)
        self.code_caption = _text(tr("login.code_caption"), "caption", self.waiting, muted=True)
        self.code_label = _text("", "display", self.waiting)
        self.code_label.setObjectName("uiLoginCode")
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.waiting_label = _text(tr("login.waiting"), "label", self.waiting)
        self.waiting_hint = _text("", "body", self.waiting, muted=True)
        for w in (self.code_caption, self.code_label, self.waiting_label, self.waiting_hint):
            wl.addWidget(w)
        lay.addWidget(self.waiting)

        self.sign_in_btn = Button(tr("login.sign_in"), "primary", parent=column)
        self.sign_in_btn.clicked.connect(self.sign_in_requested)
        lay.addWidget(self.sign_in_btn, 0, Qt.AlignmentFlag.AlignLeft)

        self.waiting_buttons = QWidget(column)
        bl = QHBoxLayout(self.waiting_buttons)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(t.SM)
        self.open_btn = Button(tr("login.open_again"), "primary", parent=self.waiting_buttons)
        self.open_btn.clicked.connect(self.open_page_requested)
        self.cancel_btn = Button(tr("login.cancel"), "secondary", parent=self.waiting_buttons)
        self.cancel_btn.clicked.connect(self.cancel_requested)
        bl.addWidget(self.open_btn)
        bl.addWidget(self.cancel_btn)
        bl.addStretch(1)
        lay.addWidget(self.waiting_buttons)

        self.offline_btn = Button(tr("login.offline"), "quiet", parent=column)
        self.offline_btn.clicked.connect(self._on_quiet)
        lay.addWidget(self.offline_btn, 0, Qt.AlignmentFlag.AlignLeft)

        # Reading order. Hidden buttons are skipped by Qt.
        QWidget.setTabOrder(self.sign_in_btn, self.open_btn)
        QWidget.setTabOrder(self.open_btn, self.cancel_btn)
        QWidget.setTabOrder(self.cancel_btn, self.offline_btn)

        self.apply_theme(theme)
        self.set_state(s.LOGIN_IDLE)

    # ── Driven by MainWindow ────────────────────────────────────────────────

    def apply_theme(self, theme: str) -> None:
        self.theme = theme
        self.setStyleSheet(qss.stylesheet(t.palette_for_theme(theme)))
        self._fit_buttons()

    def _fit_buttons(self) -> None:
        # The focus ring's border takes room the size hint does not count,
        # which clipped the focused button's last letter.
        for btn in (self.sign_in_btn, self.open_btn, self.cancel_btn, self.offline_btn):
            btn.setMinimumWidth(0)
            btn.ensurePolished()
            btn.setMinimumWidth(btn.sizeHint().width() + 2 * t.FOCUS_RING)

    def retranslate_ui(self) -> None:
        """Apply tr() to every text, after a language switch."""
        self.title.setText(tr("login.title"))
        self.intro.setText(tr("login.intro"))
        self.code_caption.setText(tr("login.code_caption"))
        self.waiting_label.setText(tr("login.waiting"))
        self.sign_in_btn.setText(tr("login.sign_in"))
        self.open_btn.setText(tr("login.open_again"))
        self.cancel_btn.setText(tr("login.cancel"))
        self._word_quiet()
        note = _NOTES.get(self.state)
        if note:
            kind, title, body = note
            self.note.show_state(kind, tr(title), tr(body) if body else "")
        self._show_code()
        self._fit_buttons()

    def set_signed_in(self, signed_in: bool) -> None:
        """Whether a sign-in still works while this screen shows (the quiet
        button then goes back Home instead of to the offline tools)."""
        self.signed_in = signed_in
        self._word_quiet()
        self._fit_buttons()

    def _word_quiet(self) -> None:
        self.offline_btn.setText(tr("login.not_now") if self.signed_in else tr("login.offline"))

    def _on_quiet(self) -> None:
        (self.home_requested if self.signed_in else self.offline_requested).emit()

    def set_state(self, state: str) -> None:
        """Show *state* (asop_session.LOGIN_STATES). Waiting keeps the code
        it was given; any other state forgets it."""
        assert state in s.LOGIN_STATES, state
        self.state = state
        waiting = state == s.LOGIN_WAITING
        if not waiting:
            self.code = self.url = ""
        note = _NOTES.get(state)
        if note:
            kind, title, body = note
            self.note.show_state(kind, tr(title), tr(body) if body else "")
        self.note.setVisible(bool(note))
        self.waiting.setVisible(waiting)
        self.waiting_buttons.setVisible(waiting)
        self.sign_in_btn.setVisible(not waiting)
        self._show_code()
        self._focus_primary()

    def show_code(self, code: str, url: str) -> None:
        """Waiting, with the code ASOP gave and the page to approve it on."""
        self.set_state(s.LOGIN_WAITING)
        self.code, self.url = code, url
        self._show_code()
        self._focus_primary()

    def primary_button(self) -> Button:
        """The one primary button this state shows."""
        return self.open_btn if self.state == s.LOGIN_WAITING else self.sign_in_btn

    # ── Inside ──────────────────────────────────────────────────────────────

    def _show_code(self) -> None:
        has = bool(self.code)
        self.code_caption.setVisible(has)
        self.code_label.setText(self.code)
        self.code_label.setVisible(has)
        self.code_label.setAccessibleName(tr("login.code_caption") + " " + self.code if has else "")
        self.waiting_hint.setText(tr("login.waiting_hint") if has else tr("login.getting_code"))
        self.open_btn.setEnabled(has)

    def _focus_primary(self) -> None:
        if not self.isVisible():
            return
        btn = self.primary_button()
        target = btn if btn.isEnabled() else self.cancel_btn
        # Keyboard-only users start here, so the ring shows (spec §7, WCAG
        # 2.4.7). Marked directly as well: a button that already has focus
        # gets no focus-in to read the reason from. A mouse click elsewhere
        # still shows none.
        target.setFocus(Qt.FocusReason.TabFocusReason)
        target._keyboard_focus = True
        target.update()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._focus_primary()

    def keyPressEvent(self, event):  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_Escape and self.state == s.LOGIN_WAITING:
            self.cancel_requested.emit()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focused = self.focusWidget()
            if isinstance(focused, Button) and focused.isVisible() and focused.isEnabled():
                focused.click()
                return
        super().keyPressEvent(event)
