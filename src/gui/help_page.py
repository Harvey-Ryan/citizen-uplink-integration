"""The Help page (docs/ui-redesign/06-app-layout.md): the rail's Help item.

One place for everything about using the app: the guide (HELP.md), the FAQ,
the Log, About and Legal, each a tab, and a button that starts the guided
tour. They used to be tabs among the Tools tabs, reached from the rail by a
jump that did nothing visible in Simple mode, with the guide in a side panel
and the tour on the toolbar.

MainWindow builds the tab pages (it renders the documents) and hands them to
``add_tab``; it also retranslates this page.
"""
from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from src.gui.theme import get_button_color, get_button_text_color
from src.utils.i18n import tr


class HelpPage(QWidget):
    tour_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("helpPage")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: bold; font-size: 16px;")
        head.addWidget(self.title)
        head.addStretch()
        self.tour_btn = QPushButton()
        self.tour_btn.clicked.connect(self.tour_requested)
        head.addWidget(self.tour_btn)
        lay.addLayout(head)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._tab_keys: list[str] = []
        self.refresh_styles()
        self.retranslate_ui()

    def add_tab(self, widget: QWidget, key: str) -> int:
        """Add *widget* as a tab titled ``tr(key)``; returns its index."""
        self._tab_keys.append(key)
        return self.tabs.addTab(widget, tr(key))

    def refresh_styles(self) -> None:
        self.tour_btn.setStyleSheet(
            f"background-color: {get_button_color('open')}; "
            f"color: {get_button_text_color()}; font-weight: bold; padding: 6px;")

    def retranslate_ui(self) -> None:
        self.title.setText(tr("help_page.title"))
        self.tour_btn.setText(tr("help_page.tour"))
        self.tour_btn.setToolTip(tr("toolbar.tutorial_tooltip"))
        for i, key in enumerate(self._tab_keys):
            self.tabs.setTabText(i, tr(key))


__all__ = ["HelpPage"]
