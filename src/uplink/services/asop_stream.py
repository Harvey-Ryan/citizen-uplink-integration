"""One ASOP live stream for every ASOP module (shared service ``asop_stream``).

Today Smart Citizen opens ASOP's notice stream for the overlay, polls alerts
every 60 s, and each tab fetches on its own; Toad Uplink polls its own server.
This service keeps the one stream open while any ASOP module is on:

* A notice ("something changed, fetch again") goes to every subscriber, once
  per burst: notices arriving within ``coalesce_s`` of each other are one.
* Subscribers hear whether the stream is up, so each module runs its slow
  safety fetch only while it is down (``LIVE_SAFETY_S`` in the plan, 60 s).
* A dropped connection is opened again after ``retry_s``; one ASOP refused
  (busy, no permission) after ``refused_retry_s``. A token that stopped working
  ends the stream and tells subscribers ``signed_out``.
* Not signed in: nothing is opened; ``token_changed()`` after sign-in starts it.

A module can subscribe for some kinds only (``kinds={"loot"}``): since ASOP
1.72.0 each notice names the kinds that changed, and a notice that names none
(older ASOP) goes to everyone.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, FrozenSet, Iterable, List, Optional, Set, Tuple

log = logging.getLogger(__name__)


def stored_token() -> Optional[str]:
    """The signed-in device token, from the app's DPAPI store (None when signed out)."""
    from src.utils.asop_link import TokenStore
    from src.utils.settings import AppSettings

    account = TokenStore(AppSettings.get_asop_token_path()).load()
    return account.get("token") if account else None


def notice_stream(token: str):
    from src.utils.asop_link import NoticeStream

    return NoticeStream(token)


class AsopStream:
    def __init__(
        self,
        token_fn: Callable[[], Optional[str]] = stored_token,
        stream_fn: Callable[[str], object] = notice_stream,
        *,
        retry_s: float = 15.0,
        refused_retry_s: float = 300.0,
        coalesce_s: float = 0.5,
    ):
        self._token_fn = token_fn
        self._stream_fn = stream_fn
        self._retry_s = retry_s
        self._refused_retry_s = refused_retry_s
        self._coalesce_s = coalesce_s
        self._notice: List[Tuple[Callable[[], None], Optional[FrozenSet[str]]]] = []
        self._burst_kinds: Set[str] = set()
        self._burst_all = False
        self._state: List[Callable[[str], None]] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._stream = None
        self._pending: Optional[threading.Timer] = None
        self.state = "off"  # off | connecting | up | down | signed_out

    # ---- what modules call ---------------------------------------------------------------

    def subscribe(
        self,
        on_notice: Callable[[], None],
        on_state: Optional[Callable[[str], None]] = None,
        kinds: Optional[Iterable[str]] = None,
    ) -> Callable[[], None]:
        """Hear notices (only those naming one of *kinds*, when given), and the
        stream's state, at once and on every change."""
        entry = (on_notice, frozenset(kinds) if kinds is not None else None)
        with self._lock:
            self._notice.append(entry)
            if on_state is not None:
                self._state.append(on_state)
            now = self.state
        if on_state is not None:
            _safe(on_state, now)

        def unsubscribe() -> None:
            with self._lock:
                if entry in self._notice:
                    self._notice.remove(entry)
                if on_state is not None and on_state in self._state:
                    self._state.remove(on_state)

        return unsubscribe

    def token_changed(self) -> None:
        """Signed in or out: drop the current connection and look at the token again."""
        self._end_stream()
        self._wake.set()

    # ---- the service manager calls these -------------------------------------------------

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="uplink-asop-stream", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self._end_stream()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        with self._lock:
            if self._pending is not None:
                self._pending.cancel()
                self._pending = None
        self._set_state("off")

    # ---- the connection ------------------------------------------------------------------

    def _run(self) -> None:
        from src.utils.asop_link import AsopSignedOut

        while not self._stop.is_set():
            token = self._token_fn()
            if not token:
                self._set_state("off")
                self._sleep(None)  # until token_changed() or stop()
                continue
            self._set_state("connecting")
            stream = self._stream_fn(token)
            with self._lock:
                self._stream = stream
            delay = self._retry_s
            try:
                if not self._stop.is_set():
                    stream.listen(
                        self._on_raw_notice, on_ready=self._on_up, on_kinds=self._on_raw_notice
                    )
            except AsopSignedOut:
                log.info("ASOP: live updates stopped, the token no longer works")
                self._set_state("signed_out")
                self._sleep(None)
                continue
            except Exception as exc:  # noqa: BLE001 - try again later
                log.info("ASOP: live updates not connected, modules fetch slowly: %s", exc)
                if getattr(exc, "status", 0) not in (0, None):
                    delay = self._refused_retry_s
            finally:
                with self._lock:
                    self._stream = None
            if self._stop.is_set():
                break
            self._set_state("down")
            self._sleep(delay)

    def _on_up(self) -> None:
        self._set_state("up")

    def _on_raw_notice(self, kinds: tuple = ()) -> None:
        if self.state != "up":
            self._set_state("up")  # a notice proves the stream is up
        with self._lock:
            if kinds:
                self._burst_kinds.update(kinds)
            else:
                self._burst_all = True
            if self._pending is not None:
                return  # already one on its way for this burst
            self._pending = threading.Timer(self._coalesce_s, self._fire)
            self._pending.daemon = True
            self._pending.start()

    def _fire(self) -> None:
        with self._lock:
            self._pending = None
            subs = list(self._notice)
            changed, everything = self._burst_kinds, self._burst_all
            self._burst_kinds, self._burst_all = set(), False
        for cb, wants in subs:
            if wants is None or everything or wants & changed:
                _safe(cb)

    def _sleep(self, seconds: Optional[float]) -> None:
        self._wake.wait(seconds)
        self._wake.clear()

    def _end_stream(self) -> None:
        with self._lock:
            stream = self._stream
        if stream is not None:
            try:
                stream.stop()
            except Exception:  # noqa: BLE001 - closing a dead connection
                pass

    def _set_state(self, state: str) -> None:
        if state == self.state:
            return
        self.state = state
        with self._lock:
            subs = list(self._state)
        for cb in subs:
            _safe(cb, state)


def _safe(cb, *args) -> None:
    try:
        cb(*args)
    except Exception:
        log.warning("an asop_stream subscriber failed", exc_info=True)
