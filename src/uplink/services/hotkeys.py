"""One hotkey listener for every module (shared service ``hotkeys``).

Windows' ``RegisterHotKey`` delivers a combination without a keyboard hook,
but Star Citizen switches other programs' hotkeys off while it has focus
(raw input with ``RIDEV_NOHOTKEYS``; found in Smart Citizen #523). So:

* game not in front: ``RegisterHotKey`` only, no timer at all;
* game in front: a key check every ``CHECK_MS`` (50 ms) reads only the
  registered keys' state (``GetAsyncKeyState``), the same approach Smart
  Citizen's drawer hotkey uses today. It runs only while the game is in front
  and at least one hotkey is registered, and the game still gets the keys.

A press seen both ways within ``SAME_PRESS_S`` fires once. Callbacks run on
the service's thread. This service needs ``game_focus`` (the manager starts it
first and passes it to ``bind``).
"""

from __future__ import annotations

import itertools
import logging
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from src.uplink.services.winmsg import MessageLoop

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
MODIFIER_KEYS = (
    (MOD_SHIFT, (0x10,)),
    (MOD_CONTROL, (0x11,)),
    (MOD_ALT, (0x12,)),
    (MOD_WIN, (0x5B, 0x5C)),
)
CHECK_MS = 50
SAME_PRESS_S = 0.3


def key_down(vk: int) -> bool:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.WinDLL("user32").GetAsyncKeyState(vk) & 0x8000)


@dataclass
class _Hotkey:
    id: int
    name: str
    mods: int
    vk: int
    callback: Callable[[], None]
    registered: bool = False  # with Windows
    held: bool = field(default=False)  # seen down by the last key check
    last_fired: float = field(default=-1e9)


class Hotkeys:
    NEEDS = ("game_focus",)

    def __init__(
        self,
        key_down: Callable[[int], bool] = key_down,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._key_down = key_down
        self._clock = clock
        self._keys: Dict[int, _Hotkey] = {}
        self._ids = itertools.count(0xB000)
        self._lock = threading.Lock()
        self._loop = MessageLoop("uplink-hotkeys", on_message=self._message, on_stop=self._drop_all)
        self._focus = None
        self._unsub_focus: Optional[Callable[[], None]] = None
        self.game_in_front = False

    # ---- what modules call ---------------------------------------------------------------

    def register(
        self, name: str, mods: int, vk: int, callback: Callable[[], None]
    ) -> Callable[[], None]:
        """Call *callback* when *mods*+*vk* is pressed. Returns a function that unregisters."""
        hk = _Hotkey(next(self._ids), name, mods, vk, callback)
        with self._lock:
            self._keys[hk.id] = hk
        self._loop.call(lambda: self._register_with_windows(hk))
        self._update_checks()

        def unregister() -> None:
            with self._lock:
                gone = self._keys.pop(hk.id, None)
            if gone is not None:
                self._loop.call(lambda: self._unregister_with_windows(gone))
            self._update_checks()

        return unregister

    # ---- the service manager calls these -------------------------------------------------

    def bind(self, deps: dict) -> None:
        self._focus = deps.get("game_focus")

    def start(self) -> None:
        self._loop.start()
        if self._focus is not None:
            self._unsub_focus = self._focus.subscribe(self.focus_changed)

    def stop(self) -> None:
        if self._unsub_focus is not None:
            self._unsub_focus()
            self._unsub_focus = None
        self._loop.set_idle(None, None)
        self._loop.stop()

    # ---- logic (tested on any OS) ------------------------------------------------------

    def focus_changed(self, in_front: bool) -> None:
        self.game_in_front = in_front
        self._update_checks()

    def checking(self) -> bool:
        with self._lock:
            return self.game_in_front and bool(self._keys)

    def hotkey_message(self, hotkey_id: int) -> None:
        with self._lock:
            hk = self._keys.get(hotkey_id)
        if hk is not None:
            self._fire(hk)

    def check_keys(self) -> None:
        with self._lock:
            keys = list(self._keys.values())
        for hk in keys:
            down = self._key_down(hk.vk) and self._mods_held(hk.mods)
            if down and not hk.held:
                self._fire(hk)
            hk.held = down

    def _mods_held(self, mods: int) -> bool:
        for flag, vks in MODIFIER_KEYS:
            if mods & flag and not any(self._key_down(vk) for vk in vks):
                return False
        return True

    def _fire(self, hk: _Hotkey) -> None:
        now = self._clock()
        if now - hk.last_fired < SAME_PRESS_S:
            return  # the same press, seen both ways
        hk.last_fired = now
        try:
            hk.callback()
        except Exception:
            log.warning("hotkey %s: callback failed", hk.name, exc_info=True)

    def _update_checks(self) -> None:
        if self.checking():
            self._loop.set_idle(self.check_keys, CHECK_MS)
        else:
            self._loop.set_idle(None, None)

    # ---- Windows plumbing (on the loop's thread) ----------------------------------------

    def _message(self, message: int, wparam: int, _lparam: int) -> None:
        if message == WM_HOTKEY:
            self.hotkey_message(int(wparam))

    def _register_with_windows(self, hk: _Hotkey) -> None:
        if sys.platform != "win32":
            return
        import ctypes  # pragma: no cover - Windows only

        ok = ctypes.WinDLL("user32").RegisterHotKey(None, hk.id, hk.mods | MOD_NOREPEAT, hk.vk)
        hk.registered = bool(ok)
        if not ok:
            log.info(
                "hotkey %s is taken by another program; key checks still work in game", hk.name
            )

    def _unregister_with_windows(self, hk: _Hotkey) -> None:
        if hk.registered and sys.platform == "win32":  # pragma: no cover - Windows only
            import ctypes

            ctypes.WinDLL("user32").UnregisterHotKey(None, hk.id)
        hk.registered = False

    def _drop_all(self) -> None:
        with self._lock:
            keys = list(self._keys.values())
        for hk in keys:
            self._unregister_with_windows(hk)
