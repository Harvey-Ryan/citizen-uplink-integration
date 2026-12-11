"""The Toad page's HELP CALLS from the running ``help`` module (merge chunk 9).

``HelpSink`` joins the page (``web.page_host.ToadPage``) to the module's
``help_calls.HelpCalls`` while both exist: each new view (heard on the
``asop_calls`` thread) crosses to the GUI thread through a queued signal and
becomes the page's ``calls`` model and its HELP keys (``S.ui.keys``). The
page's presses come back: On my way (act ``onway``, with the call's id) and
the HELP keys (act ``key``: ``call``, ``onmyway`` or a HELP KIND). On my way
also copies the caller's in-game name, as Toad Uplink did, so they can be
added as a friend in the game.

The sink adds no reader, timer or thread: everything it shows comes from the
module, which reads ASOP only when told something changed.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from src.uplink.page_models import help as hm

logger = logging.getLogger(__name__)

MODULE = "help"
MODEL = "calls"


class HelpSink(QObject):
    _view_changed = pyqtSignal(object)

    def __init__(
        self,
        page,
        help_calls,
        is_on: Callable[[str], bool],
        copy_text: Optional[Callable[[str], None]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._page = page
        self._help = help_calls
        self._is_on = is_on
        self._copy_text = copy_text or _copy_to_clipboard
        self._stop_listening = help_calls.listen(self._view_changed.emit) if help_calls else None
        self._view_changed.connect(self.push)
        page.link.router.register("onway", MODULE, self.on_my_way)
        page.link.router.register("key", MODULE, self.on_key)
        self.push(help_calls.view if help_calls else None)

    def close(self) -> None:
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None
        self._page.link.router.unregister_module(MODULE)

    def push(self, view=None) -> None:
        if view is None and self._help is not None:
            view = self._help.view
        on = self._help is not None and self._is_on(MODULE)
        model = hm.calls_model(view, on=on)
        self._page.link.models.set(MODEL, model)
        self._page.link.models.set("beacons", model)  # the SOCIAL page's HELP CALLS
        self._page.link.set_ui(keys=hm.keys_ui(view, on=on))

    # ---- the page's presses ---------------------------------------------------------------

    def on_my_way(self, msg) -> dict:
        call_id = (msg or {}).get("arg")
        if not isinstance(call_id, str) or self._help is None:
            return {"ok": False, "why": "gone"}
        return self._answer(call_id)

    def on_key(self, msg) -> dict:
        key = (msg or {}).get("arg")
        if self._help is None:
            return {"ok": False, "why": "off"}
        if key == "call":
            self._help.press()
            return {}
        if key == "onmyway":
            call_id = self._help.newest_call()
            return self._answer(call_id) if call_id else {"ok": False, "why": "none"}
        return {"kind": self._help.set_kind(key if isinstance(key, str) else "")}

    def _answer(self, call_id: str) -> dict:
        call = next((c for c in self._help.view.calls if c.id == call_id), None)
        if call is None or not self._help.on_my_way(call_id):
            return {"ok": False, "why": "gone"}
        if call.handle:
            try:
                self._copy_text(call.handle)
            except Exception:  # noqa: BLE001 - the answer still goes
                logger.debug("help calls: copying the in-game name failed", exc_info=True)
        return {"copied": bool(call.handle)}


def _copy_to_clipboard(text: str) -> None:
    from PyQt6.QtGui import QGuiApplication

    QGuiApplication.clipboard().setText(text)


__all__ = ["HelpSink", "MODEL", "MODULE"]
