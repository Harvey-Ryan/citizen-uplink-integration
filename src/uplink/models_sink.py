"""The Toad page's 3D models from the running ``party`` module (merge chunk 11).

The page asks for a model it can't load (act ``model``); the party module's
``ModelFetcher`` fetches it on the ``asop_calls`` thread, and when it is in
the cache this sink tells the page on the GUI thread (``{"t": "model"}``), so
the page draws it. No reader, timer or thread of its own.
"""

from __future__ import annotations

import json

from PyQt6.QtCore import QObject, pyqtSignal

from src.uplink.models_cache import ARRIVED

MODULE = "party"  # the party's ships and the pilot are its holograms


class ModelsSink(QObject):
    _arrived = pyqtSignal(str)

    def __init__(self, page, fetcher, parent=None):
        super().__init__(parent)
        self._page = page
        self._fetcher = fetcher
        self._arrived.connect(self._tell_page)
        page.link.router.register("model", MODULE, self.on_model)

    def close(self) -> None:
        self._page.link.router.unregister("model")

    def on_model(self, msg) -> dict:
        key = (msg or {}).get("arg")
        if self._fetcher is None or not self._fetcher.want(key, self._done):
            return {"ok": False}
        return {"ok": True}

    def _done(self, key: str, outcome: str) -> None:  # the asop_calls thread
        if outcome == ARRIVED:
            self._arrived.emit(key)

    def _tell_page(self, key: str) -> None:
        self._page.host.post_json(json.dumps({"t": "model", "key": key}))
