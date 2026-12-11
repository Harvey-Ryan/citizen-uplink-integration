"""The Toad page's party (SOCIAL) from the running ``party`` module (merge chunk 9).

``PartySink`` joins the page (``web.page_host.ToadPage``) to the module's
``party.PartyModule`` while both exist: each new view (heard on the
``asop_calls`` thread) crosses to the GUI thread through a queued signal and
becomes the page's party models (``page_models.party``). The page's presses
come back as actions, under module ``party``:

* ``soc``: ``new``, ``join`` (with the typed ``code``), ``leave``, ``end``,
  ``private``, ``unask``, ``copy`` (the party code to the clipboard);
* ``sq``: the leader's tools on a picked member (``squad``, ``sqlead``,
  ``leader``, ``out``);
* ``ask``: Join / Let in / No on an invite or a request;
* ``sel``: a member picked on the list or the map; ``sayto``: who SAY goes to;
* ``emote`` (SAY's keys) and ``callout``.

Blocking and reporting players are not on ASOP: ``pblock`` answers so.
The sink adds no reader, timer or thread.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from src.uplink.page_models import party as pmod

logger = logging.getLogger(__name__)

MODULE = "party"
MODELS = ("partybar", "asks", "squads", "stage", "say", "callouts", "social")


class PartySink(QObject):
    _view_changed = pyqtSignal(object)

    def __init__(
        self,
        page,
        party,
        is_on: Callable[[str], bool],
        copy_text: Optional[Callable[[str], None]] = None,
        clock: Callable[[], float] = time.monotonic,
        parent=None,
    ):
        super().__init__(parent)
        self._page = page
        self._party = party
        self._is_on = is_on
        self._copy_text = copy_text or _copy_to_clipboard
        self._clock = clock
        self.ui = {"sel": "", "say_to": ""}
        self._stop_listening = party.listen(self._view_changed.emit) if party else None
        self._view_changed.connect(self.push)
        router = page.link.router
        for action, handler in (
            ("soc", self.on_soc),
            ("sq", self.on_sq),
            ("ask", self.on_ask),
            ("sel", self.on_sel),
            ("sayto", self.on_say_to),
            ("emote", self.on_emote),
            ("callout", self.on_callout),
            ("pblock", self.on_block),
        ):
            router.register(action, MODULE, handler)
        self.push()

    def close(self) -> None:
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None
        self._page.link.router.unregister_module(MODULE)

    def push(self, view=None) -> None:
        if view is None and self._party is not None:
            view = self._party.view
        on = self._party is not None and self._is_on(MODULE)
        for name, model in pmod.models(view, self.ui, on=on, now=self._clock()).items():
            self._page.link.models.set(name, model)

    # ---- the page's presses ---------------------------------------------------------------

    @staticmethod
    def _arg(msg) -> dict:
        arg = (msg or {}).get("arg")
        return arg if isinstance(arg, dict) else {}

    def on_soc(self, msg) -> dict:
        arg, p = self._arg(msg), self._party
        if p is None:
            return {"ok": False, "why": "off"}
        what = arg.get("act")
        view = p.view
        if what == "new":
            p.new_party()
        elif what == "join":
            if not p.join(str(arg.get("code") or "")):
                return {"ok": False, "why": "code"}
        elif what == "leave":
            p.leave()
        elif what == "end":
            p.end()
        elif what == "private" and view.party is not None:
            p.set_private(not view.party.private)
        elif what == "unask":
            p.cancel_ask()
        elif what == "copy" and view.party is not None:
            try:
                self._copy_text(view.party.code)
            except Exception:  # noqa: BLE001
                logger.debug("party: copying the code failed", exc_info=True)
            return {"copied": True}
        else:
            return {"ok": False, "why": "not_here"}  # invite, tools: no friends list on ASOP yet
        return {}

    def on_sq(self, msg) -> dict:
        arg, p = self._arg(msg), self._party
        ref = str(arg.get("ref") or "")
        if p is None or not ref:
            return {"ok": False}
        tool = arg.get("tool")
        if tool == "squad":
            p.set_squad(ref, str(arg.get("sq") or ""))
        elif tool == "sqlead":
            member = next(
                (m for m in (p.view.party.members if p.view.party else ()) if m.ref == ref), None
            )
            p.set_squad_lead(ref, not (member and member.squad_lead))
        elif tool == "leader":
            p.make_leader(ref)
        elif tool == "out":
            p.take_out(ref)
            if self.ui["sel"] == ref:
                self.ui["sel"] = ""
        else:
            return {"ok": False}
        return {}

    def on_ask(self, msg) -> dict:
        arg = self._arg(msg)
        ask_id = arg.get("askId")
        if self._party is None or not isinstance(ask_id, str):
            return {"ok": False}
        self._party.answer(ask_id, arg.get("ans") == "yes")
        return {}

    def on_sel(self, msg) -> dict:
        ref = (msg or {}).get("arg")
        ref = ref if isinstance(ref, str) else ""
        self.ui["sel"] = "" if ref == self.ui["sel"] else ref
        self.push()
        return {}

    def on_say_to(self, msg) -> dict:
        ref = (msg or {}).get("arg")
        self.ui["say_to"] = "" if not isinstance(ref, str) or ref == "party" else ref
        self.push()
        return {}

    def on_emote(self, msg) -> dict:
        arg = self._arg(msg)
        if self._party is None:
            return {"ok": False}
        self._party.emote(str(arg.get("emote") or ""), self.ui["say_to"])
        return {}

    def on_callout(self, msg) -> dict:
        arg = self._arg(msg)
        if self._party is None:
            return {"ok": False}
        self._party.callout(str(arg.get("what") or ""), str(arg.get("to") or "all"))
        return {}

    def on_block(self, msg) -> dict:
        return {"ok": False, "why": "Blocking players isn't in ASOP yet."}


def _copy_to_clipboard(text: str) -> None:
    from PyQt6.QtGui import QGuiApplication

    QGuiApplication.clipboard().setText(text)


__all__ = ["PartySink", "MODULE", "MODELS"]
