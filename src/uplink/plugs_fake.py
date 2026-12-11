"""Stand-ins for Anty's Telemetry and Radio feeds (``src/uplink/plugs.py``).

They follow the feed contract exactly, so they are both the tests' fakes and a
working example to copy: nothing happens until ``start()``, one thread makes
frames, ``stop()`` ends it before returning. ``FakeTelemetry`` makes up a
pilot whose oxygen and fuel run down; ``FakeRadioFeed`` steps through two
made-up stations' tracks. Nothing here touches the network or the game.
"""

from __future__ import annotations

import threading
from typing import Callable, List, Optional


class _FakeFeed:
    EVERY_S = 0.1

    def __init__(self):
        self._listeners: List[Callable[[dict], None]] = []
        self._lock = threading.Lock()
        self._latest: Optional[dict] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._n = 0

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=self.__class__.__name__, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        thread, self._thread = self._thread, None
        if thread is None:
            return
        self._stop.set()
        thread.join(1.0)

    def latest(self) -> Optional[dict]:
        with self._lock:
            return dict(self._latest) if self._latest is not None else None

    def listen(self, callback: Callable[[dict], None]) -> Callable[[], None]:
        with self._lock:
            self._listeners.append(callback)

        def unlisten() -> None:
            with self._lock:
                if callback in self._listeners:
                    self._listeners.remove(callback)

        return unlisten

    def _run(self) -> None:
        while not self._stop.wait(self.EVERY_S):
            self._n += 1
            frame = self._frame(self._n)
            with self._lock:
                self._latest = frame
                listeners = list(self._listeners)
            for cb in listeners:
                cb(dict(frame))

    def _frame(self, n: int) -> dict:  # pragma: no cover - overridden
        raise NotImplementedError


class FakeTelemetry(_FakeFeed):
    def _frame(self, n: int) -> dict:
        return {
            "t": n,
            "health": 100,
            "oxygen": max(0, 100 - n % 101),
            "fuel": max(0, 100 - (n // 2) % 101),
            "speed": 120.5 + n % 7,
            "seat": "pilot",
        }


class FakeRadioFeed(_FakeFeed):
    STATIONS = [{"id": "rockblock", "name": "Rock Block"}, {"id": "lou", "name": "Lily Pad Lou"}]

    def stations(self) -> list:
        return [dict(s) for s in self.STATIONS]

    def _frame(self, n: int) -> dict:
        station = self.STATIONS[n % 2]
        return {"station": station["id"], "title": f"Track {n}", "live": n % 10 == 0}
