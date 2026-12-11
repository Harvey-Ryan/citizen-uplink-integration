"""Sleep until a file's folder changes, instead of re-reading on a timer.

On Windows this waits on ``FindFirstChangeNotificationW`` for the folder (size
and last-write changes), together with a stop event, so a quiet log costs no
CPU. NTFS can report an appended file's size late while the writer keeps it
open, so every wait also ends after ``safety_s`` and the caller reads anyway:
the reader is woken by the change when Windows reports it, and never misses
more than ``safety_s`` when it doesn't. Elsewhere (tests, Linux) it is a plain
wait with the same timeout.

Checked on Windows (2026-12-10, scripts/uplink/windows_check.py): real game lines
reached the reader 1.1 s after their stamp (median, 1.9 s worst), but the folder
missed 4 of 5 appends to a file held open in the synthetic test. So the notice can't
be relied on alone, and Game.log's safety read is 2 s (``GameLog.SAFETY_S``): it is
faster than the 5 s rule because it caps how late a line can be, and each read costs
one size check of one file.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path


class ChangeWaiter:
    """``wait()`` returns True on a change or timeout, False once ``stop()`` was called."""

    def __init__(self, folder, safety_s: float = 5.0):
        self.folder = Path(folder)
        self.safety_s = safety_s
        self._stop = threading.Event()
        self._win = None
        if sys.platform == "win32":
            try:
                self._win = _WinChange(self.folder)
            except OSError:
                self._win = None  # folder missing or refused: fall back to the timeout

    def wait(self) -> bool:
        if self._stop.is_set():
            return False
        if self._win is not None:
            return self._win.wait(self.safety_s, self._stop) and not self._stop.is_set()
        return not self._stop.wait(self.safety_s)

    def stop(self) -> None:
        self._stop.set()
        if self._win is not None:
            self._win.wake()

    def close(self) -> None:
        if self._win is not None:
            self._win.close()
            self._win = None


class _WinChange:  # pragma: no cover - Windows only
    FILE_NOTIFY_CHANGE_SIZE = 0x08
    FILE_NOTIFY_CHANGE_LAST_WRITE = 0x10
    WAIT_OBJECT_0 = 0
    INFINITE_STEP_MS = 0xFFFFFFFF

    def __init__(self, folder: Path):
        import ctypes
        from ctypes import wintypes

        self._k = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k.FindFirstChangeNotificationW.restype = wintypes.HANDLE
        self._k.CreateEventW.restype = wintypes.HANDLE
        invalid = wintypes.HANDLE(-1).value
        h = self._k.FindFirstChangeNotificationW(
            str(folder), False, self.FILE_NOTIFY_CHANGE_SIZE | self.FILE_NOTIFY_CHANGE_LAST_WRITE
        )
        if not h or h == invalid:
            raise OSError(ctypes.get_last_error(), "FindFirstChangeNotificationW failed")
        self._change = h
        self._wake = self._k.CreateEventW(None, True, False, None)
        self._handles = (wintypes.HANDLE * 2)(self._change, self._wake)

    def wait(self, timeout_s: float, stop: threading.Event) -> bool:
        r = self._k.WaitForMultipleObjects(2, self._handles, False, int(timeout_s * 1000))
        if r == self.WAIT_OBJECT_0:
            self._k.FindNextChangeNotification(self._change)  # re-arm for the next change
        return not stop.is_set()

    def wake(self) -> None:
        self._k.SetEvent(self._wake)

    def close(self) -> None:
        self._k.FindCloseChangeNotification(self._change)
        self._k.CloseHandle(self._wake)
