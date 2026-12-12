"""Help calls (merge chunk 9): Ctrl+Alt+H, On my way, the callers' list, on ASOP.

Toad Uplink sent help calls through its own server on the gaming PC
(``toadlink.ps1``: ``Invoke-HelpButton``) and read everyone's from a file its
helper rewrote every few seconds. Here ASOP holds the calls (v1.74.0,
``asop_help``) and this module, while switched on:

* registers Ctrl+Alt+H with the shared ``hotkeys`` service: a press opens the
  player's call with where they are (``where.Where``, fed by ``game_log``),
  a press while it is open closes it;
* reads the calls once when it starts, again whenever ASOP's live stream
  (``asop_stream``) says help calls changed, and every ``SAFETY_S`` only while
  that stream is down: no poll while it is up;
* sends a moved place, ship or game server to an open call (``UPDATE_DELAY_S``
  after the line, so a burst of lines is one update);
* answers On my way.

Every request runs on the shared ``asop_calls`` thread. ``on_change`` hears a
fresh ``HelpView`` after each change (on that thread). Nothing about a call is
kept after it closes: the view holds only what ASOP's last answer said.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional

from src.uplink.where import LINE_PATTERN, Where
from src.utils import asop_help as ah

log = logging.getLogger(__name__)

SAFETY_S = 60.0  # the plan's LIVE_SAFETY_S: a read while the live stream is down
UPDATE_DELAY_S = 5.0  # a moved place goes to an open call this long after the line
HOTKEY = ("help", 0x1 | 0x2, 0x48)  # Ctrl+Alt+H (MOD_ALT | MOD_CONTROL, 'H')
# Toad's ON MY WAY key: answers the newest help call you haven't answered, from the game
ONWAY_HOTKEY = ("onmyway", 0x1 | 0x2, 0x2D)  # Ctrl+Alt+Insert (VK_INSERT)

# HelpView.status
READY, LOADING, SIGNED_OUT, NEEDS_SIGN_IN, SERVER_OFF, OFFLINE = (
    "ready",
    "loading",
    "signed_out",
    "needs_sign_in",
    "server_off",
    "offline",
)


@dataclass(frozen=True)
class HelpView:
    status: str = LOADING
    mine: Optional[ah.Call] = None
    calls: tuple = ()  # other players' open calls
    kind: str = ""  # the player's HELP KIND ("" = any help)
    shard: str = ""  # the game server the player is on now
    busy: bool = False  # a press is on its way to ASOP
    note: str = ""  # what the last press did, for the page's pop-up


def _stored_token() -> Optional[str]:
    from src.uplink.services.asop_stream import stored_token

    return stored_token()


def _request(*args, **kwargs):
    from src.utils.asop_link import request_json

    return request_json(*args, **kwargs)


class HelpCalls:
    def __init__(
        self,
        calls,
        stream,
        game_log,
        hotkeys=None,
        *,
        request: Callable = _request,
        token_fn: Callable[[], Optional[str]] = _stored_token,
        names_fn: Callable[[], Dict[str, str]] = dict,
        kind: str = "",
        show_name: bool = True,
        on_change: Callable[[HelpView], None] = lambda view: None,
        on_kind: Callable[[str], None] = lambda kind: None,
    ):
        self._calls = calls
        self._stream = stream
        self._game_log = game_log
        self._hotkeys = hotkeys
        self._request = request
        self._token_fn = token_fn
        self._names_fn = names_fn
        self._names: Optional[Dict[str, str]] = None
        self._show_name = show_name
        self._listeners: List[Callable[[HelpView], None]] = [on_change]
        self._on_kind = on_kind
        self._lock = threading.Lock()
        self._view = HelpView(kind=kind if kind in ah.KINDS else "")
        self._where = Where()
        self._sent: dict = {}  # what the open call last said about where the player is
        self._unsubs: List[Callable[[], None]] = []
        self._stream_up = False
        self._key = f"help:{id(self)}"

    # ---- module life ----------------------------------------------------------------------

    def start(self) -> None:
        self._unsubs.append(self._game_log.subscribe(self._on_line, LINE_PATTERN))
        self._unsubs.append(self._stream.subscribe(self.refresh, self._on_stream, kinds={"help"}))
        if self._hotkeys is not None:
            self._unsubs.append(self._hotkeys.register(HOTKEY[0], HOTKEY[1], HOTKEY[2], self.press))
            self._unsubs.append(
                self._hotkeys.register(
                    ONWAY_HOTKEY[0], ONWAY_HOTKEY[1], ONWAY_HOTKEY[2], self.on_my_way_newest
                )
            )
        self.refresh()

    def stop(self) -> None:
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                log.debug("help calls: unsubscribe failed", exc_info=True)
        self._unsubs.clear()
        for suffix in (":safety", ":update"):
            self._calls.cancel(self._key + suffix)
        with self._lock:
            self._view = HelpView(kind=self._view.kind)

    @property
    def view(self) -> HelpView:
        with self._lock:
            return self._view

    # ---- what the page and the hotkey do --------------------------------------------------

    def refresh(self) -> None:
        self._calls.run(self._fetch)

    def press(self) -> None:
        """Ctrl+Alt+H or the page's HELP CALL key: open the player's call, or close it."""
        if not self._set(lambda v: None if v.busy else replace(v, busy=True)):
            return
        self._calls.run(self._toggle)

    def on_my_way(self, call_id: str) -> bool:
        call = next((c for c in self.view.calls if c.id == call_id), None)
        if call is None or call.on_it:
            return False
        self._calls.run(lambda: self._send_onit(call_id))
        return True

    def on_my_way_newest(self) -> bool:
        """Ctrl+Alt+Insert: On my way to the newest call not answered yet."""
        call_id = self.newest_call()
        return self.on_my_way(call_id) if call_id else False

    def newest_call(self) -> Optional[str]:
        """The newest call the player hasn't answered (the page's ON MY WAY key)."""
        open_calls = [c for c in self.view.calls if not c.on_it]
        return open_calls[-1].id if open_calls else None

    def set_kind(self, kind: str) -> str:
        """The HELP KIND keys: pressing the one already picked goes back to any help."""
        kind = "" if kind == self.view.kind or kind not in ah.KINDS else kind
        self._set(lambda v: replace(v, kind=kind))
        self._on_kind(kind)
        return kind

    def set_show_name(self, on: bool) -> None:
        """MY GAME NAME on help calls (Toad's SETTINGS tile): an open call shows
        or drops it at once, the next call follows it."""
        on = bool(on)
        if on == self._show_name:
            return
        self._show_name = on
        if self.view.mine is not None:
            self._calls.run(self._send_name)

    # ---- the requests (on the asop_calls thread) ------------------------------------------

    def _send_name(self) -> None:
        if self.view.mine is None:
            return
        handle = self._where.handle if self._show_name else ""
        if self._show_name and not handle:
            return  # (no name read from the game yet: the call never had one)
        try:
            self._call_asop(*ah.UPDATE, {"handle": handle})
        except Exception as exc:  # noqa: BLE001
            self._failed(exc)

    def _call_asop(self, method: str, path: str, body=None):
        token = self._token_fn()
        if not token:
            raise _NoToken()
        return self._request(method, path, token, body)

    def _fetch(self) -> None:
        try:
            data = self._call_asop(*ah.GET)
        except Exception as exc:  # noqa: BLE001 - every failure is a status
            self._failed(exc)
            return
        state = ah.parse(data)
        mine = state.mine if state.mine is not None and state.mine.open else None
        others = tuple(c for c in state.calls if c.open and not c.mine)
        self._set(
            lambda v: replace(v, status=READY, mine=mine, calls=others, shard=self._where.shard)
        )
        if mine is None:
            self._sent = {}
        self._schedule_safety()

    def _toggle(self) -> None:
        try:
            if self.view.mine is not None:
                self._call_asop(*ah.CANCEL)
                note = "Your help call is closed."
                self._sent = {}
            else:
                if self._names is None:
                    self._names = self._names_fn()
                where = self._where.now(self._names)
                body = ah.open_body(where, self.view.kind, self._where.handle, self._show_name)
                self._call_asop(*ah.OPEN, body)
                self._sent = where
                note = "Help call sent. Press Ctrl+Alt+H again to close it."
        except Exception as exc:  # noqa: BLE001
            self._set(lambda v: replace(v, busy=False))
            self._failed(exc, pressed=True)
            return
        self._set(lambda v: replace(v, busy=False, note=note))
        self._fetch()

    def _send_onit(self, call_id: str) -> None:
        try:
            self._call_asop("POST", ah.onit_path(call_id))
        except Exception as exc:  # noqa: BLE001
            self._failed(exc, pressed=True)
            return
        self._fetch()

    def _send_update(self) -> None:
        if self.view.mine is None or not self._sent:
            return
        if self._names is None:
            self._names = self._names_fn()
        now = self._where.now(self._names)
        moved = ah.changed_fields(self._sent, now)
        if not moved:
            return
        try:
            self._call_asop(*ah.UPDATE, moved)
        except Exception as exc:  # noqa: BLE001
            self._failed(exc)
            return
        self._sent = {**self._sent, **moved}

    # ---- what the services tell this ------------------------------------------------------

    def _on_line(self, line: str) -> None:
        self._where.feed(line)
        if self.view.mine is not None:
            self._calls.later(self._key + ":update", UPDATE_DELAY_S, self._send_update)

    def _on_stream(self, state: str) -> None:
        self._stream_up = state == "up"
        self._schedule_safety()

    def _schedule_safety(self) -> None:
        if self._stream_up or not self._unsubs:
            self._calls.cancel(self._key + ":safety")
        else:
            self._calls.later(self._key + ":safety", SAFETY_S, self._fetch)

    # ---- the view -------------------------------------------------------------------------

    def _failed(self, exc: Exception, pressed: bool = False) -> None:
        from src.utils.asop_link import AsopError, AsopSignedOut

        if isinstance(exc, (_NoToken, AsopSignedOut)):
            status = SIGNED_OUT
        elif isinstance(exc, AsopError) and exc.code == "not_enabled":
            status = SERVER_OFF
        elif isinstance(exc, AsopError) and exc.code == "missing_scope":
            status = NEEDS_SIGN_IN
        elif isinstance(exc, AsopError) and exc.status == 429:
            self._set(lambda v: replace(v, note="Wait a moment: one help call per 30 seconds."))
            return
        else:
            log.info("ASOP: help calls failed (%s)", getattr(exc, "status", exc.__class__.__name__))
            status = OFFLINE
        note = (
            "Your help call didn't go: ASOP can't be reached."
            if pressed and status == OFFLINE
            else ""
        )
        self._set(lambda v: replace(v, status=status, note=note or v.note))
        self._schedule_safety()

    def _set(self, change: Callable[[HelpView], Optional[HelpView]]) -> bool:
        with self._lock:
            new = change(self._view)
            if new is None:
                return False
            changed = new != self._view
            self._view = new
        if changed:
            for listener in list(self._listeners):
                try:
                    listener(new)
                except Exception:
                    log.warning("help calls: a listener failed", exc_info=True)
        return True

    def listen(self, listener: Callable[[HelpView], None]) -> Callable[[], None]:
        """Hear every new view (on the asop_calls thread). Returns a function that stops it."""
        self._listeners.append(listener)

        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop


class _NoToken(Exception):
    pass


def _english_names() -> Dict[str, str]:
    from src.uplink.where import read_names
    from src.utils.settings import AppSettings

    try:
        path = AppSettings.get_base_ini_leaf("english")
    except Exception:  # noqa: BLE001 - no names: classes made readable instead
        return {}
    return read_names(path if path.is_file() else None)


def start(ctx) -> HelpCalls:
    """The ``help`` module's entry point (``modules.MODULES``)."""
    from src.utils.settings import AppSettings

    help_calls = HelpCalls(
        ctx.service("asop_calls"),
        ctx.service("asop_stream"),
        ctx.service("game_log"),
        ctx.service("hotkeys"),
        names_fn=_english_names,
        kind=AppSettings.get_help_kind(),
        show_name=AppSettings.get_help_show_name(),
        on_kind=AppSettings.set_help_kind,
    )
    help_calls.start()
    return help_calls


__all__ = [
    "start",
    "HelpCalls",
    "HelpView",
    "HOTKEY",
    "ONWAY_HOTKEY",
    "SAFETY_S",
    "UPDATE_DELAY_S",
    "READY",
    "LOADING",
    "SIGNED_OUT",
    "NEEDS_SIGN_IN",
    "SERVER_OFF",
    "OFFLINE",
]
