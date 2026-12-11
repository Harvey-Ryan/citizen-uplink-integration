"""One thread for every module's ASOP requests (shared service ``asop_calls``).

A module never makes its own thread or timer (RULES.md). Its requests to ASOP
(reads after a live notice, writes after a press) go here instead: ``run(fn)``
runs *fn* on this service's one thread, in order. ``later(key, seconds, fn)``
runs *fn* once after *seconds* (a slow safety read while the live stream is
down); a new ``later`` with the same key replaces the old one, ``cancel(key)``
drops it. Nothing is queued: the thread sleeps.

Callbacks run on this thread. A Qt module passes results to its widgets with a
queued signal, never by touching them here. A callback that raises is logged
and doesn't stop the others.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import heapq
import itertools
import logging
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)


class AsopCalls:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._heap: List[Tuple[float, int, Optional[str], Callable[[], None]]] = []
        self._keyed: Dict[str, int] = {}  # key -> the live entry's sequence number
        self._seq = itertools.count()
        self._thread: Optional[threading.Thread] = None
        self._stopping = False

    # ---- what modules call ---------------------------------------------------------------

    def run(self, fn: Callable[[], None]) -> None:
        self._push(0.0, None, fn)

    def later(self, key: str, seconds: float, fn: Callable[[], None]) -> None:
        self._push(max(0.0, seconds), key, fn)

    def cancel(self, key: str) -> None:
        with self._lock:
            self._keyed.pop(key, None)

    # ---- the service manager calls these -------------------------------------------------

    def start(self) -> None:
        with self._lock:
            self._stopping = False
        self._thread = threading.Thread(target=self._loop, name="uplink-asop-calls", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._stopping = True
            self._heap.clear()
            self._keyed.clear()
            self._wake.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    # ---- the thread -----------------------------------------------------------------------

    def _push(self, delay: float, key: Optional[str], fn: Callable[[], None]) -> None:
        with self._lock:
            if self._stopping:
                return
            seq = next(self._seq)
            if key is not None:
                self._keyed[key] = seq
            heapq.heappush(self._heap, (self._clock() + delay, seq, key, fn))
            self._wake.notify_all()

    def _next(self) -> Optional[Callable[[], None]]:
        with self._lock:
            while not self._stopping:
                while self._heap:
                    due, seq, key, fn = self._heap[0]
                    if key is not None and self._keyed.get(key) != seq:
                        heapq.heappop(self._heap)  # replaced or cancelled
                        continue
                    wait = due - self._clock()
                    if wait > 0:
                        break
                    heapq.heappop(self._heap)
                    if key is not None:
                        self._keyed.pop(key, None)
                    return fn
                self._wake.wait(
                    None if not self._heap else max(0.0, self._heap[0][0] - self._clock())
                )
            return None

    def _loop(self) -> None:
        while True:
            fn = self._next()
            if fn is None:
                return
            try:
                fn()
            except Exception:
                log.warning("an asop_calls job failed", exc_info=True)

    def drain(self) -> None:
        """Tests: run everything due now on the calling thread (the service not started)."""
        while True:
            with self._lock:
                if not self._heap:
                    return
                due, seq, key, fn = self._heap[0]
                if key is not None and self._keyed.get(key) != seq:
                    heapq.heappop(self._heap)
                    continue
                if due > self._clock():
                    return
                heapq.heappop(self._heap)
                if key is not None:
                    self._keyed.pop(key, None)
            fn()
