"""The Toad page's FRIENDS ONLINE card as one more view of Home's feed.

``home_workers.HomeFeed`` already reads ASOP's presence (only while a view of
it shows). ``PlayersSink`` stands in for a ``HomeView``: the feed registers
it, draws it through ``set_model`` (which pushes the page's ``friends``
model) and reads only while ``isVisible()`` says the Toad page shows with the
Presence module on. No reader, timer or thread of its own.
"""

from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QEvent, QObject, QTimer, pyqtSignal

from src.uplink.page_models import players
from src.utils import asop_events
from src.utils import asop_home as h

MODEL = "friends"


class PlayersSink(QObject):
    """A ``HomeView`` stand-in for ``HomeFeed.register``."""

    open_event = pyqtSignal(str, str)
    action_requested = pyqtSignal(str, str)

    density = "comfortable"

    def __init__(self, page, feed, is_on: Callable[[str], bool], parent=None):
        super().__init__(parent)
        self._page = page            # the ToadPage widget (QWidget, .link)
        self._feed = feed
        self._is_on = is_on
        page.installEventFilter(self)
        feed.register(self)

    def isVisible(self) -> bool:  # noqa: N802 (HomeView's Qt name)
        try:
            return bool(self._is_on("presence") and self._page.isVisible())
        except RuntimeError:     # the page was dropped
            return False

    def set_model(self, model: "h.HomeModel") -> None:
        data = self._feed.players.data
        account = getattr(self._feed, "_account", lambda: None)() or {}
        rows = (h.player_rows(data.players, self._feed.access,
                              str(account.get("discordId") or ""), None,
                              asop_events.CLOCK.now())
                if data is not None else [])
        self._page.link.models.set(MODEL, players.players_model(
            rows, model.players.kind, on=self._is_on("presence"), sharing=model.sharing))

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if obj is self._page and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            QTimer.singleShot(0, self.poke)
        return False

    def poke(self) -> None:
        """Read now if the page shows, and start or stop Home's poll to match."""
        self._feed.refresh(fetch=True)
        self._feed._sync_timer()  # Home polls only while a view of it shows


__all__ = ["PlayersSink", "MODEL"]
