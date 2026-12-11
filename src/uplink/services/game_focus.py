"""Is the game the window in front? (shared service ``game_focus``)

Smart Citizen's overlay asks Windows every 250 ms today. This service lets
Windows say it instead: ``SetWinEventHook(EVENT_SYSTEM_FOREGROUND)`` calls us
when the foreground window changes, and costs nothing in between. Subscribers
hear ``True`` when the game comes to the front and ``False`` when it leaves,
on the service's thread.
"""

from __future__ import annotations

import logging
import sys
import threading
from typing import Callable, List, Optional

from src.uplink.services.game_watch import GAME_EXE
from src.uplink.services.winmsg import MessageLoop

log = logging.getLogger(__name__)

EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000

Listener = Callable[[bool], None]


def exe_of_window(hwnd: int) -> Optional[str]:  # pragma: no cover - Windows only
    """The lower-case file name of the program that owns *hwnd*, or None."""
    if sys.platform != "win32" or not hwnd:
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    kernel32.OpenProcess.restype = wintypes.HANDLE
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return None
        return buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(h)


def foreground_window() -> int:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return 0
    import ctypes

    return int(ctypes.WinDLL("user32").GetForegroundWindow() or 0)


class GameFocus:
    def __init__(
        self,
        exe_of: Callable[[int], Optional[str]] = exe_of_window,
        current: Callable[[], int] = foreground_window,
    ):
        self._exe_of = exe_of
        self._current = current
        self._listeners: List[Listener] = []
        self._lock = threading.Lock()
        self._loop = MessageLoop("uplink-game-focus", self._hook, on_stop=self._unhook)
        self._hook_handle = None
        self._proc = None  # keeps the ctypes callback alive while hooked
        self.in_front = False
        self.hwnd = 0

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Hear every change; called once at once with the current state."""
        with self._lock:
            self._listeners.append(listener)
            now = self.in_front
        _safe(listener, now)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def start(self) -> None:
        self._loop.start()

    def stop(self) -> None:
        self._loop.stop()

    # ---- logic (tested on any OS) ------------------------------------------------------

    def foreground_changed(self, hwnd: int) -> None:
        exe = None
        try:
            exe = self._exe_of(hwnd)
        except Exception:
            log.debug("could not read the foreground window's program", exc_info=True)
        in_front = exe == GAME_EXE
        self.hwnd = hwnd if in_front else 0
        if in_front == self.in_front:
            return
        self.in_front = in_front
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            _safe(listener, in_front)

    # ---- Windows plumbing (on the loop's thread) ----------------------------------------

    def _hook(self) -> None:
        self.foreground_changed(self._current())
        if sys.platform != "win32":
            return
        import ctypes  # pragma: no cover - Windows only
        from ctypes import wintypes

        proc_type = ctypes.WINFUNCTYPE(
            None,
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.HWND,
            wintypes.LONG,
            wintypes.LONG,
            wintypes.DWORD,
            wintypes.DWORD,
        )

        def on_event(_hook, _event, hwnd, _obj, _child, _thread, _time):
            self.foreground_changed(int(hwnd or 0))

        self._proc = proc_type(on_event)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SetWinEventHook.restype = wintypes.HANDLE
        self._hook_handle = user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            None,
            self._proc,
            0,
            0,
            WINEVENT_OUTOFCONTEXT,  # our own windows too: alt-tab to the app means the game left
        )
        if not self._hook_handle:
            log.warning("game_focus: SetWinEventHook failed (%s)", ctypes.get_last_error())

    def _unhook(self) -> None:
        if self._hook_handle and sys.platform == "win32":  # pragma: no cover - Windows only
            import ctypes

            ctypes.WinDLL("user32").UnhookWinEvent(self._hook_handle)
        self._hook_handle = None
        self._proc = None
        self.in_front = False


def _safe(cb, *args) -> None:
    try:
        cb(*args)
    except Exception:
        log.warning("a game_focus listener failed", exc_info=True)
