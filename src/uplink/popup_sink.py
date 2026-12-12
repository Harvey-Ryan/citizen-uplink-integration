"""Toad Uplink's pop-ups over the game and LATEST POP-UPS, joined to the app.

``PopupController`` hears the running ``help`` and ``party`` modules (their
views come on the ``asop_calls`` thread and cross to the GUI thread through
queued signals), turns each new view into pop-ups (``popups.PopupFeed``),
keeps the last 20 for LATEST POP-UPS (``popups.NoteLog``, also while pop-ups
can't show) and shows each one in the pop-up window
(``src/gui/uplink_popup.py``) when the Overlay module is on. The window hears
the ``game_focus`` service (clicks go through it while the game is in front)
and the player's POP-UPS on stream choice.

Its buttons answer through the modules: ON MY WAY (``help.on_my_way``; the
caller's in-game name is copied once ASOP has it), JOIN and LET IN
(``party.answer``). Nothing here reads, polls or runs a timer of its own: the
only timer is the window's single shot while a pop-up shows.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, List, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from src.uplink.popups import NoteLog, Pop, PopupFeed

logger = logging.getLogger(__name__)

MODULE = "overlay"  # the Overlay module's switch covers pop-ups
MODEL = "latest"  # the Toad page's LATEST POP-UPS


class PopupController(QObject):
    """*note_path*: where LATEST POP-UPS is kept; *is_on(key)*: a module's
    switch; *show_on_stream()*: the player's POP-UPS choice; *make_window(on_action)*:
    the pop-up window, made when the first pop-up shows."""

    _help_seen = pyqtSignal(object)
    _party_seen = pyqtSignal(object)
    _front_seen = pyqtSignal(bool)

    def __init__(
        self,
        note_path: Optional[Path],
        is_on: Callable[[str], bool],
        show_on_stream: Callable[[], bool],
        copy_text: Optional[Callable[[str], None]] = None,
        make_window: Optional[Callable[[Callable[[Pop], None]], object]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._is_on = is_on
        self._show_on_stream = show_on_stream
        self._copy_text = copy_text or _copy_to_clipboard
        self._make_window = make_window or _popup_window
        self._feed = PopupFeed(self._popped)
        self._log = NoteLog(note_path)
        self._window = None
        self._page = None
        self._help = None
        self._party = None
        self._stops: List[Callable[[], None]] = []
        self._front = False
        self._help_seen.connect(self._feed.help_view)
        self._party_seen.connect(self._feed.party_view)
        self._front_seen.connect(self._front_changed)

    # ---- what the app tells it ----------------------------------------------------------

    def attach(self, help_calls, party, focus) -> None:
        """Hear these modules and the game_focus service (each may be None)."""
        self._unhook()
        self._help, self._party = help_calls, party
        if help_calls is not None:
            self._stops.append(help_calls.listen(self._help_seen.emit))
        if party is not None:
            self._stops.append(party.listen(self._party_seen.emit))
        if focus is not None:
            self._stops.append(focus.subscribe(self._front_seen.emit))
        else:
            self._front_changed(False)
        if help_calls is not None:
            self._feed.help_view(help_calls.view)
        if party is not None:
            self._feed.party_view(party.view)
        if self._window is not None and not self._is_on(MODULE):
            self._window.dismiss()

    def set_page(self, page) -> None:
        """The Toad page was built (or dropped: None): LATEST POP-UPS goes to it."""
        self._page = page
        self.push_latest()

    def push_latest(self) -> None:
        if self._page is not None:
            self._page.link.models.set(MODEL, self._log.model())

    def stream_changed(self, shown: bool) -> None:
        if self._window is not None:
            self._window.set_hide_on_stream(not shown)

    def close(self) -> None:
        self._unhook()
        self._page = None
        if self._window is not None:
            self._window.dismiss()
            self._window.close()
            self._window.deleteLater()
            self._window = None

    # ---- inside -------------------------------------------------------------------------

    def _unhook(self) -> None:
        for stop in self._stops:
            try:
                stop()
            except Exception:  # noqa: BLE001 - a module already gone
                logger.debug("pop-ups: stopping a listener failed", exc_info=True)
        self._stops = []

    def _popped(self, pop: Pop) -> None:
        self._log.add(pop)
        self.push_latest()
        if pop.copy:
            try:
                self._copy_text(pop.copy)
            except Exception:  # noqa: BLE001 - the pop-up still shows
                logger.debug("pop-ups: copying the in-game name failed", exc_info=True)
        if not self._is_on(MODULE):
            return
        if self._window is None:
            self._window = self._make_window(self._pressed)
            self._window.set_hide_on_stream(not self._show_on_stream())
            self._window.set_game_front(self._front)
        self._window.show_pop(pop)

    def _front_changed(self, front: bool) -> None:
        self._front = bool(front)
        if self._window is not None:
            self._window.set_game_front(self._front)

    def _pressed(self, pop: Pop) -> None:
        if pop.action == "onway" and self._help is not None:
            self._help.on_my_way(pop.target)
        elif pop.action in ("join", "letin") and self._party is not None:
            self._party.answer(pop.target, True)


def _popup_window(on_action):
    from src.gui.uplink_popup import PopupWindow

    return PopupWindow(on_action)


def _copy_to_clipboard(text: str) -> None:
    from PyQt6.QtGui import QGuiApplication

    QGuiApplication.clipboard().setText(text)


__all__ = ["PopupController", "MODEL", "MODULE"]
