"""One Game.log reader for every module (shared service ``game_log``).

Today Smart Citizen's Blueprint watch polls Game.log every 3 s and Toad
Uplink's helper reads it again in its own process. This service reads it once:
it sleeps until Windows says the log's folder changed (``ChangeWaiter``),
reads only the new lines (``LineTail``) and hands each line to the modules
whose pattern matches it.

Callbacks run on the service's own thread. A Qt module passes the line on to
its widgets with a queued signal, never by touching them here. A callback
that raises is logged and doesn't stop the others.

Reading starts at the log's end, so a module switched on mid-session doesn't
replay hours of log. A module that keeps this game's story (Contracts) asks
for the ``backlog``: once, on the reader's thread, it is handed the current
log's earlier lines that match its pattern, read in chunks and never held
whole. ``on_top`` tells it when the lines start again from a log's first line
(that replay, a new game's log, or another channel's), so it can forget the
last game.
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Callable, List, Optional, Pattern

from src.uplink.services.change_wait import ChangeWaiter
from src.uplink.services.linetail import READ_CHUNK, LineTail

log = logging.getLogger(__name__)

LineCallback = Callable[[str], None]


class _Sub:
    __slots__ = ("pattern", "callback", "on_top", "backlog")

    def __init__(self, pattern, callback, on_top, backlog):
        self.pattern: Optional[Pattern[str]] = pattern
        self.callback: LineCallback = callback
        self.on_top: Optional[Callable[[], None]] = on_top
        self.backlog: bool = backlog


def live_game_log() -> Optional[Path]:
    """The active channel's Game.log, from the app's settings (None when not set up)."""
    from src.utils.settings import AppSettings

    channel_path = AppSettings.get_channel_install_path()
    return Path(channel_path) / "Game.log" if channel_path else None


class GameLog:
    SAFETY_S = 2.0  # see change_wait.py: the folder notice misses some appends

    def __init__(
        self,
        path_fn: Callable[[], Optional[Path]] = live_game_log,
        *,
        safety_s: float = SAFETY_S,
        waiter_fn: Callable[[Path, float], ChangeWaiter] = ChangeWaiter,
    ):
        self._path_fn = path_fn
        self._safety_s = safety_s
        self._waiter_fn = waiter_fn
        self._subs: List[_Sub] = []
        self._replays: List[_Sub] = []  # backlog subscribers not handed it yet
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._waiter: Optional[ChangeWaiter] = None
        self._stopping = threading.Event()

    # ---- what modules call ---------------------------------------------------------------

    def subscribe(
        self,
        callback: LineCallback,
        pattern: Optional[str] = None,
        *,
        backlog: bool = False,
        on_top: Optional[Callable[[], None]] = None,
    ) -> Callable[[], None]:
        """Call *callback* with every new line matching *pattern* (every line when None).

        *backlog*: first hand it the current log's earlier matching lines (once, and
        again for another channel's log). *on_top()*: the lines start again from a
        log's first line. Returns a function that unsubscribes.
        """
        entry = _Sub(re.compile(pattern) if pattern else None, callback, on_top, backlog)
        with self._lock:
            self._subs.append(entry)
            if backlog:
                self._replays.append(entry)

        def unsubscribe() -> None:
            with self._lock:
                if entry in self._subs:
                    self._subs.remove(entry)
                if entry in self._replays:
                    self._replays.remove(entry)

        return unsubscribe

    # ---- the service manager calls these -------------------------------------------------

    def start(self) -> None:
        self._stopping.clear()
        self._thread = threading.Thread(target=self._run, name="uplink-game-log", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._waiter is not None:
            self._waiter.stop()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    # ---- the reader -----------------------------------------------------------------------

    def _run(self) -> None:
        tail: Optional[LineTail] = None
        while not self._stopping.is_set():
            path = self._path_fn()
            if path is None:
                if self._stopping.wait(self._safety_s * 6):  # not set up: look again later
                    return
                continue
            if tail is None or tail.path != path:
                if tail is not None:  # another channel's log: its backlog too
                    with self._lock:
                        self._replays = [e for e in self._subs if e.backlog]
                tail = LineTail(path, from_end=True)
                if self._waiter is not None:
                    self._waiter.close()
                self._waiter = self._waiter_fn(path.parent, self._safety_s)
                if self._stopping.is_set():
                    self._waiter.stop()
            try:
                self._replay(tail)
                lines = tail.read()
                if tail.restarted:
                    with self._lock:
                        subs = list(self._subs)
                    self._tell_top(subs)
                self._dispatch(lines)
            except OSError:
                log.debug("Game.log read failed; trying again on the next change", exc_info=True)
            if not self._waiter.wait():
                break
        if self._waiter is not None:
            self._waiter.close()
            self._waiter = None

    def _replay(self, tail: LineTail) -> None:
        """Hand the backlog subscribers the log's lines before where the tail reads on."""
        with self._lock:
            subs, self._replays = self._replays, []
        if not subs:
            return
        end = tail.mark()
        self._tell_top(subs)
        if end <= 0:
            return
        partial = b""
        left = end
        with open(tail.path, "rb") as f:
            while left > 0 and not self._stopping.is_set():
                chunk = f.read(min(READ_CHUNK, left))
                if not chunk:
                    break
                left -= len(chunk)
                *whole, partial = (partial + chunk).split(b"\n")
                self._dispatch(
                    [w.rstrip(b"\r").decode("utf-8", "replace") for w in whole], subs
                )

    @staticmethod
    def _tell_top(subs: List[_Sub]) -> None:
        for entry in subs:
            if entry.on_top is not None:
                try:
                    entry.on_top()
                except Exception:
                    log.warning("a Game.log subscriber failed", exc_info=True)

    def _dispatch(self, lines: List[str], subs: Optional[List[_Sub]] = None) -> None:
        if not lines:
            return
        if subs is None:
            with self._lock:
                subs = list(self._subs)
        for line in lines:
            for entry in subs:
                if entry.pattern is None or entry.pattern.search(line):
                    try:
                        entry.callback(line)
                    except Exception:
                        log.warning("a Game.log subscriber failed", exc_info=True)
