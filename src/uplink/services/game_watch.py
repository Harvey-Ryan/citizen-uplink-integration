"""Is the game running? (shared service ``game_watch``)

While the game is closed it looks for ``StarCitizen.exe`` once every
``look_s`` seconds (one cheap process-list read). Once found it stops looking
and waits on the game's process handle, which costs nothing until the game
exits. Subscribers hear ``True`` when the game starts and ``False`` when it
stops, on the service's own thread.
"""

from __future__ import annotations

import logging
import sys
import threading
from typing import Callable, List, Optional

log = logging.getLogger(__name__)

GAME_EXE = "starcitizen.exe"
Listener = Callable[[bool], None]


def find_game_pid() -> Optional[int]:  # pragma: no cover - Windows only
    """The game's process id, or None. One snapshot of the process list."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return None
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == GAME_EXE:
                return int(entry.th32ProcessID)
            ok = k.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k.CloseHandle(snap)
    return None


def wait_for_exit(pid: int, stop: threading.Event) -> None:  # pragma: no cover - Windows only
    """Block until process *pid* exits or *stop* is set (checked every 2 s at most)."""
    if sys.platform != "win32":
        stop.wait()
        return
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return  # already gone, or refused: the next look decides
    try:
        while not stop.is_set():
            if k.WaitForSingleObject(h, 2000) == 0:  # WAIT_OBJECT_0: it exited
                return
    finally:
        k.CloseHandle(h)


class GameWatch:
    def __init__(
        self,
        finder: Callable[[], Optional[int]] = find_game_pid,
        waiter: Callable[[int, threading.Event], None] = wait_for_exit,
        look_s: float = 5.0,
    ):
        self._finder = finder
        self._waiter = waiter
        self._look_s = look_s
        self._listeners: List[Listener] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.running = False

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Hear every start/stop; called once at once with the current state."""
        with self._lock:
            self._listeners.append(listener)
            now = self.running
        self._call(listener, now)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="uplink-game-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            pid = None
            try:
                pid = self._finder()
            except Exception:
                log.debug("looking for the game failed", exc_info=True)
            if pid is None:
                self._stop.wait(self._look_s)
                continue
            self._set(True)
            self._waiter(pid, self._stop)
            if not self._stop.is_set():
                self._set(False)
        self.running = False

    def _set(self, running: bool) -> None:
        if running == self.running:
            return
        self.running = running
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            self._call(listener, running)

    @staticmethod
    def _call(listener: Listener, running: bool) -> None:
        try:
            listener(running)
        except Exception:
            log.warning("a game_watch listener failed", exc_info=True)
