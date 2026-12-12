"""Toad Uplink's window state on the page (``S.ui``), as Toad's own window kept it.

Toad's PowerShell window (``toad-uplink.ps1``: ``Use-WebPage``, ``Use-WebAct``,
``Get-WebUi``) answered the header's presses and told the page what to draw
around its panels. Here ``WindowState`` does that for the merged app:

* the page keys (``page``): every tab, FLIGHT = ``ship``, CONTRACTS = the
  drawer, which SETTINGS never shows (so its key is not lit there either);
* COCKPIT LOCK (``tool`` BLock, ``unlock``, ``lockpress``);
* the four MFD screens (``mfd`` with a slot and a direction, ``mfdcfg``);
* EDIT PANELS on the live pages (``tool`` BEdit, ``hide``, ``show``, ``btn``
  BEditDone): the hidden panels per page;
* PIN and NEXT SCREEN (``tool`` BPin, BScreen) through the app's ``hooks``;
* the header lights, SETTINGS' groups of tiles and their presses (``btn``),
  which the app builds (``hooks.lights()``, ``hooks.settings()``,
  ``hooks.press(key)``), and the note a press leaves under the header.

What it keeps between runs (MFD screens, hidden panels, PIN) goes through
*store*: ``load() -> dict`` and ``save(dict)``. No Qt import, so this runs (and
is tested) anywhere.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger(__name__)

PAGES = (
    "cockpit",
    "onfoot",
    "ship",
    "ground",
    "mfd",
    "social",
    "ops",
    "calls",
    "settings",
)
PAGE_ALIASES = {"flight": "ship"}
LIGHTS = ("words", "discord", "live", "radio")
# EDIT PANELS works on these pages only (Toad's $LivePages; pages.js LIVE).
LIVE_PAGES = ("onfoot", "ship", "ground", "mfd")
MFD_SCREENS = ("self", "power", "config", "weapons", "diag")
MFD_DEFAULT = ("power", "config", "diag", "weapons")
MFD_CFGS = ("flight", "gunnery", "hud")
# The presses this file answers (PageLink sends them here, not to a module).
ACTS = frozenset(
    (
        "page",
        "light",
        "tool",
        "unlock",
        "lockpress",
        "mfd",
        "mfdcfg",
        "hide",
        "show",
        "btn",
        "note-x",
    )
)
# A note goes away by itself (Toad's NoteTimer): 20 s, 45 s for a red or long one.
NOTE_MS, NOTE_LONG_MS = 20000, 45000
EDIT_HINT = (
    "Press HIDE on a panel you do not need on this page: the others grow to fill the room. "
    "Press DONE when this page looks right."
)
EDIT_HINT_HIDDEN = (
    "Press HIDE on a panel you do not need, or SHOW to bring a hidden one back. "
    "Press DONE when this page looks right."
)


class NoHooks:
    """What the app adds; the defaults show nothing and do nothing."""

    def lights(self) -> List[dict]:
        return []

    def settings(self) -> List[dict]:
        return []

    def press(self, key: str) -> Optional[tuple]:
        """A SETTINGS tile was pressed: ``(note, state)`` to show, or None."""
        return None

    def pin(self, on: bool) -> bool:
        return False

    def screens(self) -> int:
        return 1

    def next_screen(self) -> bool:
        return False

    def header(self) -> dict:
        """More of ``S.ui`` for the header: ``version``, ``linked`` (signed in)."""
        return {}

    def auto_switch(self) -> Optional[bool]:
        """AUTO SWITCH (follow the game): None while nothing can tell the page."""
        return None


class MemoryStore:
    def __init__(self, data: Optional[dict] = None):
        self.data = dict(data or {})

    def load(self) -> dict:
        return dict(self.data)

    def save(self, data: dict) -> None:
        self.data = dict(data)


class WindowState:
    """The window's side of the page: *set_ui* is ``PageLink.set_ui``;
    *schedule(ms, fn)* runs fn once later (the note's timer)."""

    def __init__(
        self, set_ui: Callable[..., None], schedule: Callable, store=None, hooks=None
    ):
        self._set_ui = set_ui
        self._schedule = schedule
        self._store = store or MemoryStore()
        self.hooks = hooks or NoHooks()
        kept = _clean_kept(self._store.load())
        self._kept = kept
        self.page = "cockpit"
        self.drawer = False
        self.locked = False
        self.edit = False
        self._note_id = 0

    # ---- what the page reads ----------------------------------------------------------------

    def ui(self) -> Dict[str, Any]:
        """Everything this file puts in ``S.ui`` (the page's first message)."""
        return {
            "page": self.page,
            "drawer": self.drawer and self.page != "settings",
            "locked": self.locked,
            "mfd": {"slots": list(self._kept["mfd"]), "cfg": self._kept["cfg"]},
            **self._edit_ui(),
            **self._app_part(),
        }

    def set_hooks(self, hooks) -> None:
        """The app's part, once it is there (the page may already be showing)."""
        self.hooks = hooks or NoHooks()
        if self._kept["pin"]:
            self._safe(lambda: self.hooks.pin(True), False)
        self.refresh()

    def refresh(self) -> None:
        """The app's state changed (sign-in, a module, a setting): lights,
        tools and SETTINGS again."""
        self._set_ui(**self._app_part())

    def _app_part(self) -> dict:
        return {
            "tools": self.tools(),
            "lights": self._safe(self.hooks.lights, []),
            "settings": self._safe(self.hooks.settings, []),
            **self._safe(self.hooks.header, {}),
        }

    def tools(self) -> List[dict]:
        """The window keys (Toad's AUTO, PIN, LOCK, EDIT, POP OUT, SCREEN)."""
        auto = self._safe(self.hooks.auto_switch, None)
        live = self.page in LIVE_PAGES
        screens = self._safe(self.hooks.screens, 1)
        pin = bool(self._kept["pin"])
        return [
            _tool(
                "BAuto",
                "AUTO" if auto else "AUTO OFF",
                "green" if auto else "grey",
                off=auto is None,
                tip=(
                    "AUTO SWITCH: the page follows the game (in a seat, on foot). "
                    "It needs the Cockpit module's live data."
                    if auto is None
                    else ("Auto switch: on" if auto else "Auto switch: off")
                ),
            ),
            _tool(
                "BPin",
                "PINNED" if pin else "PIN",
                "green" if pin else "",
                tip=(
                    "Pin on top: on (press to let other windows cover it)"
                    if pin
                    else "Pin on top: off (press to keep this window over the others)"
                ),
            ),
            _tool(
                "BLock",
                "LOCKED" if self.locked else "LOCK",
                "amber" if self.locked else "",
                tip=(
                    "COCKPIT LOCK: on. Hold it for a second (or right-click it) to unlock."
                    if self.locked
                    else "COCKPIT LOCK: presses on the page do nothing until you unlock it"
                ),
            ),
            _tool(
                "BEdit",
                "EDITING" if self.edit else "EDIT",
                "amber" if self.edit else "",
                off=not live,
                tip=(
                    "Edit panels: hide the ones you don't need on this page"
                    if live
                    else "EDIT PANELS works on ON FOOT, FLIGHT, GROUND and MFD"
                ),
            ),
            _tool(
                "BPop",
                "POP OUT",
                "grey",
                off=True,
                tip="POP OUT (a card in a window of its own) isn't in this version yet",
            ),
            _tool(
                "BScreen",
                "SCREEN",
                "" if screens > 1 else "grey",
                off=screens < 2,
                tip=(
                    "Move to the next screen"
                    if screens > 1
                    else "Only one screen found"
                ),
            ),
        ]

    def _edit_ui(self) -> dict:
        hidden = self._hidden(self.page)
        return {
            "edit": self.edit and self.page in LIVE_PAGES,
            "hidden": hidden,
            "editText": EDIT_HINT_HIDDEN if hidden else EDIT_HINT,
        }

    # ---- the page's presses ------------------------------------------------------------------

    def act(self, act: str, arg: Any) -> None:
        if act == "unlock":
            if self.locked:
                self.locked = False
                self._set_ui(locked=False, tools=self.tools())
            return
        if act == "note-x":
            self.note("")
            return
        if self.locked:
            return  # (lockpress: the page already says how to unlock)
        if act == "page" and isinstance(arg, str):
            self._page(PAGE_ALIASES.get(arg, arg))
        elif act == "light" and arg in LIGHTS:
            self._show(page="settings")
        elif act == "tool":
            self._tool(arg)
        elif act == "mfd" and isinstance(arg, dict):
            self._step_mfd(arg.get("slot"), arg.get("dir"))
        elif act == "mfdcfg" and arg in MFD_CFGS:
            self._kept["cfg"] = arg
            self._save()
            self._set_ui(mfd={"slots": list(self._kept["mfd"]), "cfg": arg})
        elif act == "hide" and isinstance(arg, str):
            self._hide(arg)
        elif act == "show" and isinstance(arg, str):
            self._set_hidden(
                self.page, [h for h in self._hidden(self.page) if h != arg]
            )
        elif act == "btn" and isinstance(arg, str):
            self._btn(arg)

    def _page(self, page: str) -> None:
        if page == "contracts":
            # CONTRACTS is the drawer; from SETTINGS it opens on COCKPIT
            if self.page == "settings":
                self._show(page="cockpit", drawer=True)
            else:
                self._show(drawer=not self.drawer)
        elif page in PAGES:
            self._show(page=page)

    def _show(self, page: Optional[str] = None, drawer: Optional[bool] = None) -> None:
        if page is not None:
            self.page = page
            if page not in LIVE_PAGES:
                self.edit = False
        if drawer is not None:
            self.drawer = drawer
        values = {"page": self.page, "drawer": self.drawer and self.page != "settings"}
        if page is not None:
            # (and the lights and tiles again: one may have changed while another page showed)
            values.update(self._edit_ui(), **self._app_part())
        self._set_ui(**values)

    def _tool(self, key: Any) -> None:
        if key == "BLock":
            self.locked = True
            self._set_ui(locked=True, tools=self.tools())
        elif key == "BEdit":
            if self.page not in LIVE_PAGES:
                self.note(
                    "EDIT PANELS works on ON FOOT, FLIGHT, GROUND and MFD: "
                    "open one of those pages first.",
                    "amber",
                )
                return
            self._set_edit(not self.edit)
        elif key == "BPin":
            on = not self._kept["pin"]
            if not self._safe(lambda: self.hooks.pin(on), False):
                self.note("Could not pin the window on top.", "amber")
                return
            self._kept["pin"] = on
            self._save()
            self._set_ui(tools=self.tools())
        elif key == "BScreen":
            if self._safe(self.hooks.screens, 1) < 2:
                self.note(
                    "Only one screen found. Plug in another screen, then press SCREEN.",
                    "amber",
                )
            elif not self._safe(self.hooks.next_screen, False):
                self.note("Could not move the window.", "amber")
        elif key == "BAuto":
            if self._safe(self.hooks.auto_switch, None) is None:
                self.note(
                    "AUTO SWITCH follows the game once the Cockpit module (live data) is installed "
                    "and on.",
                    "amber",
                )
        elif key == "BPop":
            self.note("POP OUT isn't in this version yet.", "amber")

    def _set_edit(self, on: bool) -> None:
        self.edit = on
        self._set_ui(**self._edit_ui(), tools=self.tools())

    def _btn(self, key: str) -> None:
        if key == "BEditDone":
            if self.edit:
                self._set_edit(False)
            return
        done = self._safe(lambda: self.hooks.press(key), None)
        if done:
            self.note(*done)
        self.refresh()

    # ---- MFD screens and hidden panels (kept) -----------------------------------------------

    def _step_mfd(self, slot: Any, step: Any) -> None:
        if (
            slot not in (0, 1, 2, 3)
            or step not in (-1, 1)
            or isinstance(slot, bool)
            or isinstance(step, bool)
        ):
            return
        slots = list(self._kept["mfd"])
        at = MFD_SCREENS.index(slots[slot])
        slots[slot] = MFD_SCREENS[(at + step) % len(MFD_SCREENS)]
        self._kept["mfd"] = slots
        self._save()
        self._set_ui(mfd={"slots": slots, "cfg": self._kept["cfg"]})

    def _hidden(self, page: str) -> List[str]:
        return list(self._kept["hidden"].get(page, []))

    def _hide(self, panel: str) -> None:
        if self.page not in LIVE_PAGES or not _panel_id(panel):
            return
        hidden = self._hidden(self.page)
        if panel not in hidden:
            self._set_hidden(self.page, hidden + [panel])

    def _set_hidden(self, page: str, hidden: List[str]) -> None:
        if hidden:
            self._kept["hidden"][page] = hidden
        else:
            self._kept["hidden"].pop(page, None)
        self._save()
        if page == self.page:
            self._set_ui(**self._edit_ui())

    # ---- the note under the header ------------------------------------------------------------

    def note(self, text: str, state: str = "green") -> None:
        """A short note after a press, in its colour; it goes away by itself
        (a grey one says something is busy and stays until replaced)."""
        self._note_id += 1
        if not text:
            self._set_ui(note=None)
            return
        self._set_ui(note={"text": text, "state": state})
        if state != "grey":
            note_id = self._note_id
            wait = NOTE_LONG_MS if state == "red" or len(text) > 140 else NOTE_MS
            self._schedule(wait, lambda: self._note_id == note_id and self.note(""))

    # ---- helpers ------------------------------------------------------------------------------

    def _save(self) -> None:
        try:
            self._store.save(
                {
                    "mfd": list(self._kept["mfd"]),
                    "cfg": self._kept["cfg"],
                    "hidden": {k: list(v) for k, v in self._kept["hidden"].items()},
                    "pin": bool(self._kept["pin"]),
                }
            )
        except Exception:
            log.warning("Toad page: could not keep the window's state", exc_info=True)

    @staticmethod
    def _safe(fn: Callable, fallback):
        try:
            return fn()
        except Exception:
            log.warning("Toad page: the app's part of the window failed", exc_info=True)
            return fallback


def _tool(key: str, text: str, state: str, off: bool = False, tip: str = "") -> dict:
    return {
        "key": key,
        "text": text,
        "state": state,
        "on": state in ("green", "amber"),
        "off": off or state == "grey",
        "tip": tip,
    }


def _panel_id(panel: str) -> bool:
    return 0 < len(panel) <= 20 and all(c.isalnum() or c == "-" for c in panel)


def _clean_kept(data: Any) -> dict:
    """What the store held, with anything a newer or broken copy put there dropped."""
    data = data if isinstance(data, dict) else {}
    slots = data.get("mfd")
    slots = (
        list(slots)
        if isinstance(slots, list) and len(slots) == 4
        else list(MFD_DEFAULT)
    )
    slots = [s if s in MFD_SCREENS else MFD_DEFAULT[i] for i, s in enumerate(slots)]
    cfg = data.get("cfg") if data.get("cfg") in MFD_CFGS else "flight"
    hidden_in = data.get("hidden") if isinstance(data.get("hidden"), dict) else {}
    hidden = {
        page: [p for p in ids if isinstance(p, str) and _panel_id(p)][:20]
        for page, ids in hidden_in.items()
        if page in LIVE_PAGES and isinstance(ids, list)
    }
    return {
        "mfd": slots,
        "cfg": cfg,
        "hidden": {k: v for k, v in hidden.items() if v},
        "pin": data.get("pin") is True,
    }
