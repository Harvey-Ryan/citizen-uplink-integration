"""The Toad page's CONTRACTS from the running ``contracts`` module.

``ContractsSink`` joins the page (``web.page_host.ToadPage``) to the module's
``contracts.Contracts`` while both exist. The module says "changed" on the
Game.log reader's thread (at most once until the view is read again); the sink
crosses to the GUI thread through a queued signal, reads the view and sets the
page's ``contracts`` model (the drawer, the COCKPIT card and the tab's number).

The sink adds no reader, timer or thread.
"""

from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QObject, pyqtSignal

from src.uplink.page_models import contracts as cm

MODULE = "contracts"
MODEL = "contracts"


class ContractsSink(QObject):
    _changed = pyqtSignal()

    def __init__(self, page, contracts, is_on: Callable[[str], bool], parent=None):
        super().__init__(parent)
        self._page = page
        self._contracts = contracts
        self._is_on = is_on
        self._stop_listening = contracts.listen(self._changed.emit) if contracts else None
        self._changed.connect(self.push)
        self.push()

    def close(self) -> None:
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None

    def push(self) -> None:
        on = self._contracts is not None and self._is_on(MODULE)
        view = self._contracts.view if on else None
        self._page.link.models.set(MODEL, cm.contracts_model(view, on=on))


__all__ = ["ContractsSink", "MODEL", "MODULE"]
