"""The "Show me as in game" heartbeat (Qt-free).

THIS IS THE APP'S ONE NEW ASOP DATABASE WRITE (spec §6, approved by Ryan
2026-12-03). It lives in this module only. ``PUT /api/desktop/presence``
with ``{inGame, sharing}`` (scope ``presence:write``) updates the player's
own ``DesktopPresence`` row on ASOP; nothing else in the app writes it.

When it is sent:

- every ``HEARTBEAT_S`` while the player is signed in, has the switch on
  (``AppSettings.get_asop_presence_sharing``, off by default) and
  ``StarCitizen.exe`` runs;
- once with ``inGame: false`` when the game stops, the switch goes off, the
  player signs out or the app closes, if the last heartbeat said in game.

Whether the game runs comes from ``shader_cache.is_star_citizen_running``, a
``tasklist`` call. It never opens, reads or touches the game process.

Nothing is sent while signed out or with the switch off (other than that
one final ``false``). ASOP shows a player only while their last heartbeat is
under 180 s old, so a missed final ``false`` (offline, a crash) clears
itself within three minutes.
"""

from __future__ import annotations

import logging
import threading

from src.utils import asop_events

logger = logging.getLogger(__name__)

HEARTBEAT_S = 60
PATH = "/presence"


def body(in_game: bool, sharing: bool) -> dict:
    return {"inGame": bool(in_game), "sharing": bool(sharing)}


class Heartbeat:
    """Decides what to send. ``step`` is asked every HEARTBEAT_S, and at once
    when something changes; it returns the body to PUT, or None."""

    def __init__(self):
        self.in_game_sent = False  # the last body sent said inGame: true

    def step(self, signed_in: bool, sharing: bool, running: bool) -> dict | None:
        if signed_in and sharing and running:
            self.in_game_sent = True
            return body(True, True)
        if self.in_game_sent:
            self.in_game_sent = False
            return body(False, signed_in and sharing)
        return None


def send(token: str, request, payload: dict) -> None:
    """``PUT /presence``. Raises as *request* does."""
    request("PUT", PATH, token=token, body=payload)


class HeartbeatLoop:
    """Runs the heartbeat on the caller's thread until ``stop()``.

    The window sets ``signed_in``/``sharing`` through ``update`` (from the
    GUI thread) and calls ``poke`` to have the next step now. ``stop`` makes
    one last step as signed out (the final ``false``) and ends the loop.

    *request* is ``asop_link.request_json``; *is_running* is
    ``shader_cache.is_star_citizen_running``; both are passed in for tests.
    ``on_signed_out`` and ``on_missing_scope`` are called (on the loop's
    thread) when ASOP answers 401 or 403 ``missing_scope``; the loop then
    ends, sending nothing more.
    """

    def __init__(self, token: str, request, is_running, interval: float = HEARTBEAT_S,
                 on_signed_out=None, on_missing_scope=None, on_sent=None):
        self.token = token
        self._request = request
        self._is_running = is_running
        self._interval = interval
        self._on_signed_out = on_signed_out or (lambda: None)
        self._on_missing_scope = on_missing_scope or (lambda: None)
        self._on_sent = on_sent or (lambda payload: None)
        self._beat = Heartbeat()
        self._lock = threading.Lock()
        self._signed_in = True
        self._sharing = False
        self._wake = threading.Event()
        self._stopped = threading.Event()

    def update(self, signed_in: bool | None = None, sharing: bool | None = None) -> None:
        with self._lock:
            if signed_in is not None:
                self._signed_in = signed_in
            if sharing is not None:
                self._sharing = sharing
        self._wake.set()

    def poke(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        with self._lock:
            self._signed_in = False
        self._stopped.set()
        self._wake.set()

    @property
    def in_game_sent(self) -> bool:
        return self._beat.in_game_sent

    def _state(self) -> tuple[bool, bool]:
        with self._lock:
            return self._signed_in, self._sharing

    def tick(self) -> bool:
        """One step. False when the loop must end (401, missing scope)."""
        from src.utils import asop_link
        signed_in, sharing = self._state()
        # Only ask whether the game runs when it matters: tasklist is a process.
        running = bool(signed_in and sharing and self._is_running())
        payload = self._beat.step(signed_in, sharing, running)
        if payload is None:
            return True
        try:
            send(self.token, self._request, payload)
        except asop_link.AsopSignedOut:
            logger.info("ASOP: presence not sent, signed out")
            self._on_signed_out()
            return False
        except asop_link.AsopError as exc:
            if asop_events.is_missing_scope(exc):
                logger.info("ASOP: presence needs a new sign-in (missing scope)")
                self._on_missing_scope()
                return False
            logger.info("ASOP: presence not sent (%s): %s", exc.status, exc)
            # Not sent: try "in game" again next beat. A final false that
            # failed is left to ASOP's 180 s expiry.
            return True
        self._on_sent(payload)
        return True

    def run(self) -> None:
        while True:
            # A wake that came before this step is answered by it.
            self._wake.clear()
            if not self.tick():
                return
            if self._stopped.is_set():
                return
            self._wake.wait(self._interval)
            if self._stopped.is_set():
                self.tick()  # the final inGame:false, if one is owed
                return
