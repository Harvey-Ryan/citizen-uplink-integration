"""The overlay's ASOP alert banner.

A click-through, always-on-top strip at the top centre of the primary
screen, in the overlay's ODW colours, that shows one ASOP alert (see
``src/utils/asop_alerts.py``) for ``SHOW_S`` seconds, then the next one
waiting. It never takes focus or clicks, so it can't take the game's mouse.
``shown`` carries each alert's id once it has been on screen, for the ack.
"""

from __future__ import annotations

from PyQt6.QtCore import QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.gui.sco_overlay import _OVERLAY_FLAGS, ODW_OVERLAY_COLORS
from src.utils.asop_alerts import SHOW_S, AlertQueue, OverlayAlert
# ASOP's time, so a wrong PC clock can't expire alerts early.
from src.utils.asop_events import CLOCK

# Distance from the top of the screen, as a share of its height: under the
# game's own top-centre notices, above the scanner readout.
TOP_SHARE = 0.12
WIDTH = 460


class AlertBanner(QWidget):
    shown = pyqtSignal(str)

    def __init__(self, queue: AlertQueue | None = None):
        super().__init__(
            None,
            _OVERLAY_FLAGS
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.queue = queue or AlertQueue()
        self.current: OverlayAlert | None = None
        c = ODW_OVERLAY_COLORS
        box = QWidget(self)
        box.setObjectName("asopBanner")
        box.setStyleSheet(
            f"#asopBanner {{ background: rgba(26, 31, 46, 225); border: 2px solid {c.accent};"
            f" border-radius: 8px; }} QLabel {{ color: {c.text}; background: transparent; }}"
        )
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 8, 14, 10)
        self._title = QLabel()
        self._title.setStyleSheet(f"color: {c.accent}; font-weight: bold; font-size: 15px;")
        self._body = QLabel()
        self._body.setWordWrap(True)
        self._body.setStyleSheet("font-size: 13px;")
        for w in (self._title, self._body):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(w)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        self.setFixedWidth(WIDTH)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SHOW_S * 1000)
        self._timer.timeout.connect(self._next)

    def offer(self, alerts) -> None:
        """Queue new alerts and show the first if nothing is showing."""
        self.queue.offer(alerts, CLOCK.now())
        if self.current is None:
            self._next()

    def stop(self) -> None:
        """Hide the banner and drop what waits (the overlay stopped, the
        switch went off or the player signed out)."""
        self._timer.stop()
        self.queue.clear()
        self.current = None
        self.hide()

    def _next(self) -> None:
        self.current = self.queue.take(CLOCK.now())
        if self.current is None:
            self.hide()
            return
        self._title.setText(self.current.title)
        self._body.setText(self.current.body)
        self._body.setVisible(bool(self.current.body))
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            g = screen.geometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + int(g.height() * TOP_SHARE))
        self.show()
        self.raise_()
        self.shown.emit(self.current.id)
        self._timer.start()
