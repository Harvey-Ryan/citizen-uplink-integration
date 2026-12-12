"""Read the lines appended to a growing log file, and only those.

Generalises ``blueprint_log_scanner.GameLogTail``'s byte handling for every
Game.log reader: bytes are read from the last offset, a trailing partial line
is kept for next time (as bytes, so a multi-byte character split across two
reads is never garbled), and a rotated or truncated file starts again from the
top. The first read of a file can start at its end (``from_end``) so a module
switched on mid-session doesn't replay hours of log.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

READ_CHUNK = 1 << 20  # never hold more than this much of a large log at once


class LineTail:
    def __init__(self, path, *, from_end: bool = True):
        self.path = Path(path)
        self._from_end = from_end
        self._offset: Optional[int] = None  # None: not opened yet
        self._file_id: Optional[tuple] = None
        self._partial = b""
        self.restarted = False  # the last read() started on a file from its first line

    def mark(self) -> int:
        """Open the file as read() would (at its end, with ``from_end``) without reading
        it, and say where the next read() starts: everything before is old to it. 0 when
        the next read() starts from the top anyway (no file yet, or a new one)."""
        try:
            st = self.path.stat()
        except FileNotFoundError:
            return 0
        if self._offset is None:
            self._offset = st.st_size if self._from_end else 0
            self._file_id = self._identity(st)
        elif self._identity(st) != self._file_id or st.st_size < self._offset:
            return 0  # rotated or truncated: read() hands every line from the top
        return self._offset

    def _identity(self, st: os.stat_result) -> tuple:
        # The file index tells a rotated log from the same one growing. Where the file
        # system gives none (st_ino 0), Windows' creation time does (st_ctime there; on
        # Linux st_ctime changes on every write, so it is only the fallback).
        if st.st_ino:
            return (st.st_ino,)
        return (getattr(st, "st_birthtime", None) or st.st_ctime,)

    def read(self) -> List[str]:
        """The complete lines added since the last call ([] when none, or no file yet)."""
        self.restarted = False
        try:
            st = self.path.stat()
        except FileNotFoundError:
            self._offset, self._file_id, self._partial = 0, None, b""
            self._from_end = False  # a file that appears later is new: read it whole
            return []
        ident = self._identity(st)
        if self._offset is None:
            self._offset = st.st_size if self._from_end else 0
            self._file_id = ident
            self.restarted = self._offset == 0
        elif ident != self._file_id or st.st_size < self._offset:
            self._offset, self._file_id, self._partial = 0, ident, b""  # rotated or truncated
            self.restarted = True
        if st.st_size == self._offset:
            return []
        lines: List[str] = []
        with open(self.path, "rb") as f:
            f.seek(self._offset)
            while True:
                chunk = f.read(READ_CHUNK)
                if not chunk:
                    break
                self._offset += len(chunk)
                data = self._partial + chunk
                *whole, self._partial = data.split(b"\n")
                lines.extend(w.rstrip(b"\r").decode("utf-8", "replace") for w in whole)
        return lines
