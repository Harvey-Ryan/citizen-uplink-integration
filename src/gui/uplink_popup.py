"""Toad Uplink's pop-up over the game (Toad's ``ToadNote`` window).

A small always-on-top card at the right of the primary screen, a fifth of the
way down: its colour line and band (HELP CALL, PARTY, CREW CALL, EMOTE,
CALLOUT), the heading in capitals, the words, an in-game name when a help call
carries one, and a button (ON MY WAY, JOIN, LET IN) with NOT NOW beside it.
As in Toad: while the game is in front every click goes through the card to
the game, and its buttons work once you Alt+Tab out; a pop-up with a button
waits while you are out of the game (until 4 s after you are back). It is
hidden from screen captures and streams unless the player says otherwise
(SETTINGS > POP-UPS).

One widget, made once, hidden between pop-ups; one single-shot timer while a
pop-up shows. Nothing runs while nothing shows.
"""

from __future__ import annotations

import logging
import sys
from typing import Callable, Optional

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.uplink.popups import Pop

log = logging.getLogger(__name__)

STATE_COLOURS = {
    "red": "#ff3b30",
    "amber": "#f2b134",
    "green": "#8fd14f",
    "grey": "#9fb0bd",
}
BG, TEXT, HI, SOFT = "#06121f", "#c4d0da", "#e6edf3", "#9fb0bd"
FONTS = "'Bahnschrift', 'Segoe UI', sans-serif"
WIDTH = 500
OPACITY = 0.95
# a pop-up with a button stays this long once you're back in the game
WAIT_AFTER_BACK_S = 4
ACTION_WORDS = {"onway": "ON MY WAY", "join": "JOIN", "letin": "LET IN"}

WDA_NONE, WDA_EXCLUDEFROMCAPTURE = 0x0, 0x11
GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED = -20, 0x20, 0x80000


class PopupWindow(QWidget):
    """*on_action(pop)*: the pop-up's button was pressed."""

    def __init__(self, on_action: Callable[[Pop], None]):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # Toad's 0.95; it also makes the window layered, which click-through needs
        self.setWindowOpacity(OPACITY)
        self.setObjectName("toadPop")
        self.setFixedWidth(WIDTH)
        self._on_action = on_action
        self.pop: Optional[Pop] = None
        self._game_front = False
        self._click_through: Optional[bool] = None
        self._hide_on_stream = True

        self._band = QLabel()
        self._head = QLabel()
        self._body = QLabel()
        self._body.setWordWrap(True)
        self._who = QLabel()
        self._hint = QLabel()
        self._hint.setWordWrap(True)
        self._act = QPushButton()
        self._alt = QPushButton("NOT NOW")
        self._shut = QPushButton("✕")
        self._shut.setFixedSize(28, 28)
        for button in (self._act, self._alt, self._shut):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._act.clicked.connect(self._pressed)
        self._alt.clicked.connect(self.dismiss)
        self._shut.clicked.connect(self.dismiss)

        top = QHBoxLayout()
        top.addWidget(self._band, 1)
        top.addWidget(self._shut)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self._act, 1)
        buttons.addWidget(self._alt, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 12, 18, 14)
        lay.setSpacing(6)
        lay.addLayout(top)
        lay.addWidget(self._head)
        lay.addWidget(self._body)
        lay.addWidget(self._who)
        lay.addLayout(buttons)
        lay.addWidget(self._hint)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._time_up)

    # ---- what the app tells it ----------------------------------------------------------

    def show_pop(self, pop: Pop) -> None:
        self.pop = pop
        self._fill(pop)
        self._place()
        if not self.isVisible():
            self.show()
        self._apply_capture()
        self._apply_click_through()
        self.raise_()
        self._timer.start(max(1, pop.secs) * 1000)

    def set_game_front(self, front: bool) -> None:
        """The game came to the front or left it (game_focus)."""
        self._game_front = bool(front)
        self._apply_click_through()
        if self.pop is not None and self.pop.action and not front:
            self._timer.stop()  # a pop-up with a button waits for you
        elif (
            self.pop is not None
            and self.pop.action
            and front
            and not self._timer.isActive()
        ):
            self._timer.start(WAIT_AFTER_BACK_S * 1000)

    def set_hide_on_stream(self, hide: bool) -> None:
        self._hide_on_stream = bool(hide)
        self._apply_capture()

    def dismiss(self) -> None:
        self._timer.stop()
        self.pop = None
        self.hide()

    # ---- inside --------------------------------------------------------------------------

    def _pressed(self) -> None:
        pop = self.pop
        self.dismiss()
        if pop is not None and pop.action:
            self._on_action(pop)

    def _time_up(self) -> None:
        if self.pop is not None and self.pop.action and not self._game_front:
            return  # (out of the game: it waits)
        self.dismiss()

    def _fill(self, pop: Pop) -> None:
        colour = STATE_COLOURS.get(pop.state, STATE_COLOURS["green"])
        self.setStyleSheet(
            f"#toadPop {{ background: {BG}; border: 2px solid {colour}; }}"
            f" QLabel {{ background: transparent; font-family: {FONTS}; }}"
            f" QPushButton {{ font-family: {FONTS}; font-weight: 700; letter-spacing: 2px;"
            f" padding: 8px; border-radius: 2px; }}"
        )
        self._band.setText(pop.band.upper())
        self._band.setStyleSheet(
            f"color: {colour}; font-size: 13px; font-weight: 700; letter-spacing: 3px;"
        )
        self._head.setText(pop.head.upper())
        self._head.setStyleSheet(
            f"color: {colour}; font-size: 30px; font-weight: 700; letter-spacing: 1px;"
        )
        self._body.setText(pop.body)
        self._body.setStyleSheet(f"color: {TEXT}; font-size: 17px;")
        self._who.setVisible(bool(pop.who))
        self._who.setText(
            f"<span style='color:{SOFT};font-size:13px;letter-spacing:2px'>IN-GAME NAME</span>"
            f"&nbsp;&nbsp;<span style='color:{HI};font-size:20px;font-weight:700'>"
            f"{_esc(pop.who)}</span>"
        )
        words = ACTION_WORDS.get(pop.action, "")
        self._act.setVisible(bool(words))
        self._alt.setVisible(bool(words))
        self._act.setText(words)
        self._act.setStyleSheet(f"background: {colour}; color: {BG}; border: none;")
        self._alt.setStyleSheet(
            f"background: {BG}; color: {SOFT}; border: 1px solid {colour};"
        )
        self._shut.setStyleSheet(
            f"background: transparent; color: {SOFT}; border: none; font-size: 16px;"
        )
        self._hint.setVisible(bool(pop.hint))
        self._hint.setText(pop.hint)
        self._hint.setStyleSheet(f"color: {SOFT}; font-size: 15px;")
        self.adjustSize()

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.geometry()
        self.move(
            area.right() - self.width() - 28, area.top() + int(area.height() * 0.2)
        )

    # ---- Windows: clicks through while the game is in front, hidden from captures -------

    def _hwnd(self) -> int:
        return int(self.winId()) if sys.platform == "win32" else 0

    def _apply_click_through(self) -> None:
        through = self._game_front
        if through == self._click_through or not self.isVisible():
            return
        self._click_through = through
        for button in (self._act, self._alt, self._shut):
            button.setEnabled(not through)
        hwnd = self._hwnd()
        if not hwnd:
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (
                (style | WS_EX_TRANSPARENT | WS_EX_LAYERED)
                if through
                else (style & ~WS_EX_TRANSPARENT)
            )
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        except (
            Exception
        ):  # noqa: BLE001 - the pop-up still shows; only the clicks differ
            log.debug("pop-up: could not change its click-through", exc_info=True)

    def _apply_capture(self) -> None:
        hwnd = self._hwnd()
        if not hwnd or not self.isVisible():
            return
        try:
            import ctypes

            ctypes.windll.user32.SetWindowDisplayAffinity(
                hwnd, WDA_EXCLUDEFROMCAPTURE if self._hide_on_stream else WDA_NONE
            )
        except Exception:  # noqa: BLE001 - older Windows: shown on streams
            log.debug("pop-up: could not hide it from captures", exc_info=True)


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


__all__ = ["PopupWindow", "STATE_COLOURS", "ACTION_WORDS"]
