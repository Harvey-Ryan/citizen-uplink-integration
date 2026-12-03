"""Home: Events, Loot rolls, In game now (docs/ui-redesign/03-spec.md §2, §5).

BASE-BRANCH CONTRACT, owned by the Home branch. The Navigation branch builds
the drawer's Home section with ``HomeView(density="compact", in_overlay=True)``
and hands it to ``MainWindow._register_home_view``; that is all it relies on:
the constructor, ``set_model`` and the two signals.
"""
from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget


class HomeView(QWidget):
    """``density``: "comfortable" (main window) | "compact" (overlay drawer)."""

    open_event = pyqtSignal(str, str)   # (guild id, event id)
    action_requested = pyqtSignal(str, str)  # (panel: events|loot|players, action key)

    def __init__(self, density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiHome")
        self.density, self.in_overlay = density, in_overlay

    def set_model(self, model) -> None:
        """Draw *model* (an ``asop_home.HomeModel``)."""
