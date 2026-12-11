"""One Game.log reader for every module (shared service ``game_log``).

Today Smart Citizen's Blueprint watch polls Game.log every 3 s and Toad
Uplink's helper reads it again in its own process. This service reads it once:
it sleeps until Windows says the log's folder changed (``ChangeWaiter``),
reads only the new lines (``LineTail``) and hands each line to the modules
whose pattern matches it.

Callbacks run on the service's own thread. A Qt module passes the line on to
its widgets with a queued signal, never by touching them here. A callback
that raises is logged and doesn't stop the others.
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Callable, List, Optional, Pattern, Tuple

from src.uplink.services.change_wait import ChangeWaiter
from src.uplink.services.linetail import LineTail

log = logging.getLogger(__name__)

LineCallback = Callable[[str], None]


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
        self._subs: List[Tuple[Optional[Pattern[str]], LineCallback]] = []
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._waiter: Optional[ChangeWaiter] = None
        self._stopping = threading.Event()

    # ---- what modules call ---------------------------------------------------------------

    def subscribe(
        self, callback: LineCallback, pattern: Optional[str] = None
    ) -> Callable[[], None]:
        """Call *callback* with every new line matching *pattern* (every line when None).

        Returns a function that unsubscribes.
        """
        entry = (re.compile(pattern) if pattern else None, callback)
        with self._lock:
            self._subs.append(entry)

        def unsubscribe() -> None:
            with self._lock:
                if entry in self._subs:
                    self._subs.remove(entry)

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
                tail = LineTail(path, from_end=True)
                if self._waiter is not None:
                    self._waiter.close()
                self._waiter = self._waiter_fn(path.parent, self._safety_s)
                if self._stopping.is_set():
                    self._waiter.stop()
            try:
                self._dispatch(tail.read())
            except OSError:
                log.debug("Game.log read failed; trying again on the next change", exc_info=True)
            if not self._waiter.wait():
                break
        if self._waiter is not None:
            self._waiter.close()
            self._waiter = None

    def _dispatch(self, lines: List[str]) -> None:
        if not lines:
            return
        with self._lock:
            subs = list(self._subs)
        for line in lines:
            for pattern, callback in subs:
                if pattern is None or pattern.search(line):
                    try:
                        callback(line)
                    except Exception:
                        log.warning("a Game.log subscriber failed", exc_info=True)
