"""A Windows message loop on its own thread, for services that Windows talks to
through messages (focus events, hotkeys). Not Windows: the thread just waits
for stop(), so services built on it are inert and tests can drive their logic.

``on_start`` runs on the loop's thread before it waits (hooks and hotkeys must
be set up on the thread that receives them); ``on_message(msg, wparam, lparam)``
gets each thread message; ``on_idle`` runs every ``idle_ms`` while that is set
(None = wait for messages only, no wake-ups); ``call(fn)`` runs fn on the loop's
thread; ``stop()`` ends the loop and runs ``on_stop`` there.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
from typing import Callable, Optional

log = logging.getLogger(__name__)

WM_QUIT = 0x0012
WM_APP_CALL = 0x8000 + 0x51  # WM_APP + n: "run the queued calls"


class MessageLoop:
    def __init__(
        self,
        name: str,
        on_start: Callable[[], None] = lambda: None,
        on_message: Callable[[int, int, int], None] = lambda m, w, lp: None,
        on_stop: Callable[[], None] = lambda: None,
    ):
        self.name = name
        self._on_start, self._on_message, self._on_stop = on_start, on_message, on_stop
        self._calls: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._tid = 0
        self._ready = threading.Event()
        self._stop = threading.Event()
        self.on_idle: Optional[Callable[[], None]] = None
        self.idle_ms: Optional[int] = None

    def start(self) -> None:
        self._stop.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name=self.name, daemon=True)
        self._thread.start()
        self._ready.wait(5)

    def stop(self) -> None:
        self._stop.set()
        self._post(WM_QUIT)
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def call(self, fn: Callable[[], None]) -> None:
        """Run *fn* on the loop's thread (soon, in order)."""
        self._calls.put(fn)
        self._post(WM_APP_CALL)

    def set_idle(self, fn: Optional[Callable[[], None]], every_ms: Optional[int]) -> None:
        """Run *fn* every *every_ms* while set; None stops it (no wake-ups at all)."""
        self.on_idle, self.idle_ms = fn, every_ms
        self._post(WM_APP_CALL)  # wake the wait so the new timeout counts

    # ---- the loop ----------------------------------------------------------------------

    def _run_calls(self) -> None:
        while True:
            try:
                fn = self._calls.get_nowait()
            except queue.Empty:
                return
            try:
                fn()
            except Exception:
                log.warning("%s: a queued call failed", self.name, exc_info=True)

    def _run(self) -> None:
        if sys.platform == "win32":  # pragma: no cover - Windows only
            self._run_windows()
        else:
            self._run_portable()

    def _run_portable(self) -> None:
        self._safe(self._on_start)
        self._ready.set()
        while not self._stop.is_set():
            timeout = self.idle_ms / 1000 if self.on_idle and self.idle_ms else 0.05
            self._stop.wait(timeout)
            self._run_calls()
            if self.on_idle and self.idle_ms:
                self._safe(self.on_idle)
        self._safe(self._on_stop)

    def _run_windows(self) -> None:  # pragma: no cover - Windows only
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        msg = wintypes.MSG()
        # Make sure this thread has a message queue before anyone posts to it.
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._tid = kernel32.GetCurrentThreadId()
        self._safe(self._on_start)
        self._ready.set()
        QS_ALLINPUT, WAIT_TIMEOUT, PM_REMOVE, INFINITE = 0x04FF, 0x102, 0x1, 0xFFFFFFFF
        while not self._stop.is_set():
            wait = self.idle_ms if (self.on_idle and self.idle_ms) else INFINITE
            r = user32.MsgWaitForMultipleObjects(0, None, False, wait, QS_ALLINPUT)
            if r == WAIT_TIMEOUT:
                if self.on_idle:
                    self._safe(self.on_idle)
                continue
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_QUIT:
                    self._stop.set()
                    break
                if msg.message == WM_APP_CALL:
                    self._run_calls()
                    continue
                self._safe(self._on_message, msg.message, msg.wParam, msg.lParam)
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))  # runs WinEvent hook callbacks
        self._run_calls()
        self._safe(self._on_stop)

    def _post(self, message: int) -> None:
        if sys.platform == "win32" and self._tid:  # pragma: no cover - Windows only
            import ctypes

            ctypes.WinDLL("user32").PostThreadMessageW(self._tid, message, 0, 0)
        elif message == WM_QUIT:
            self._stop.set()

    def _safe(self, fn, *args) -> None:
        try:
            fn(*args)
        except Exception:
            log.warning("%s: handler failed", self.name, exc_info=True)
