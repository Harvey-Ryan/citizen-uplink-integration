"""The Toad page's Crew Board as one more page of the overlay's Jobs feed.

``tab_jobs.JobsFeed`` already reads ASOP's jobs (only while a page of it
shows) and sends Take. ``CrewSink`` stands in for a ``JobsPage``: the feed
registers it like one, draws it through ``set_model`` (which pushes the
page's ``crew`` model) and polls only while ``isVisible()`` says the Toad page
shows with the Jobs module on. So the Crew Board adds no reader, timer or
thread of its own. The page's Join (act ``lfg``) becomes a Take.
"""

from __future__ import annotations

import logging
from typing import Callable

from PyQt6.QtCore import QEvent, QObject, QTimer, pyqtSignal

from src.uplink.page_models import crew
from src.utils import asop_tabs as at

logger = logging.getLogger(__name__)

MODEL = "crew"


class CrewSink(QObject):
    """A ``JobsPage`` stand-in for ``JobsFeed.register``."""

    action_requested = pyqtSignal(str, str)
    open_url = pyqtSignal(str)
    write_requested = pyqtSignal(str, str, str, str)

    density = "comfortable"

    def __init__(self, page, feed, is_on: Callable[[str], bool], parent=None):
        super().__init__(parent)
        self._page = page            # the ToadPage widget (QWidget, .link)
        self._feed = feed
        self._is_on = is_on
        self.busy = False
        self.last_key = ""
        page.installEventFilter(self)
        page.link.router.register("lfg", "jobs", self.on_join)
        feed.register(self)

    # ── What JobsFeed calls ───────────────────────────────────────────────

    def isVisible(self) -> bool:  # noqa: N802 (JobsPage's Qt name)
        try:
            return bool(self._is_on("jobs") and self._page.isVisible())
        except RuntimeError:     # the page was dropped
            return False

    def set_web_url(self, url: str) -> None:
        pass  # the page has no "open ASOP" link of its own

    def set_model(self, states: dict, access=None, can_write: bool = True,
                  scope_missing: bool = False, more_urls=None) -> bool:
        self.push(states["open"].kind, access, can_write)
        return True

    def write_done(self, action: str, ok: bool, detail: str, text: str = "") -> None:
        self.busy = False
        if not ok:
            logger.info("ASOP: the Crew Board's Join was refused (%s)", detail)

    # ── The page ──────────────────────────────────────────────────────────

    def push(self, state: str, access=None, can_write: bool = True) -> None:
        model = crew.crew_model(self._feed.fetch.data, state, access, can_write,
                                on=self._is_on("jobs"))
        self._page.link.models.set(MODEL, model)

    def on_join(self, msg) -> dict:
        """The page's Join: take the job on ASOP (the feed reads again after)."""
        if self.busy:
            return {"ok": False, "why": "busy"}
        hit = crew.join_request(self._feed.fetch.data, (msg or {}).get("arg"))
        if hit is None:
            return {"ok": False, "why": "gone"}
        self.busy = True
        self.last_key = at.new_idempotency_key()
        self.write_requested.emit(at.JOB_TAKE, hit[0], hit[1], self.last_key)
        return {"ok": True}

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if obj is self._page and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            QTimer.singleShot(0, lambda: self._feed.refresh(fetch=True))
        return False


__all__ = ["CrewSink", "MODEL"]
