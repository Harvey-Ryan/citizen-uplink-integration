"""Python's side of the page (merge chunk 4): models out, actions in.

``ModelStore`` keeps each model the page draws (``ops``, ``social``, ``person``…).
Setting one that didn't change sends nothing; changes made close together go out
as one message (``{"t": "m", "m": {...}}``, Toad Uplink's own page message, which
the page merges into what it has) at most every
``frame_ms``; while the page sleeps nothing is sent, and everything that changed
goes in one message when it wakes. No timer runs while nothing changes.

``ActionRouter`` hands each page action (Toad Uplink's ``{"act": "...", "arg": ...}``,
or ``{"action": "...", "id": ...}`` for an action that wants an answer) to the
module that registered it, and refuses an action whose module is off, so a
switched-off module never runs because the page asked.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, Optional

log = logging.getLogger(__name__)

Send = Callable[[str], None]
Schedule = Callable[[int, Callable[[], None]], None]  # (ms, fn): run fn once, later


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class ModelStore:
    def __init__(self, send: Send, schedule: Schedule, frame_ms: int = 50):
        self._send = send
        self._schedule = schedule
        self._frame_ms = frame_ms
        self._sent: Dict[str, str] = {}  # what the page has, encoded
        self._pending: Dict[str, str] = {}
        self._flush_queued = False
        self.awake = True

    def set(self, name: str, value: Any) -> None:
        encoded = _encode(value)
        if self._sent.get(name) == encoded:
            self._pending.pop(name, None)  # back to what the page already shows
            return
        self._pending[name] = encoded
        self._queue_flush()

    def resend_all(self) -> None:
        """The page reloaded: everything it had is gone, so send every model again."""
        self._pending = {**self._sent, **self._pending}
        self._sent.clear()
        self._queue_flush()

    def send_all(self, **extra: Any) -> str:
        """The page (re)started: every model in one ``{"t": "all", "m": {...}}``,
        which replaces what it had, with *extra* keys beside ``m`` (``ui``)."""
        models = {**self._sent, **self._pending}
        body = ",".join(f"{json.dumps(k)}:{v}" for k, v in sorted(models.items()))
        rest = "".join(f",{json.dumps(k)}:{_encode(v)}" for k, v in sorted(extra.items()))
        message = '{"t":"all","m":{' + body + "}" + rest + "}"
        self._sent = models
        self._pending = {}
        self._send(message)
        return message

    def set_awake(self, awake: bool) -> None:
        self.awake = awake
        if awake and self._pending:
            self._queue_flush()

    def flush(self) -> Optional[str]:
        """Send what changed now (the scheduled call does this); returns what was sent."""
        self._flush_queued = False
        if not self.awake or not self._pending:
            return None
        body = ",".join(f"{json.dumps(k)}:{v}" for k, v in sorted(self._pending.items()))
        message = '{"t":"m","m":{' + body + "}}"
        self._sent.update(self._pending)
        self._pending.clear()
        self._send(message)
        return message

    def _queue_flush(self) -> None:
        if self._flush_queued or not self.awake:
            return
        self._flush_queued = True
        self._schedule(self._frame_ms, self.flush)


Handler = Callable[[dict], Optional[dict]]


class ActionRouter:
    """``register(action, module_key, handler)``; ``dispatch(json_text)`` runs it.

    *is_on(module_key)* says whether a module is switched on (``ModuleSwitches.is_on``).
    A handler's return value (a dict) is the answer sent back with the action's ``id``.
    """

    def __init__(self, is_on: Callable[[str], bool], reply: Send):
        self._is_on = is_on
        self._reply = reply
        self._routes: Dict[str, tuple] = {}

    def register(self, action: str, module_key: str, handler: Handler) -> None:
        if action in self._routes:
            raise ValueError(f"action {action!r} is already routed")
        self._routes[action] = (module_key, handler)

    def unregister(self, action: str) -> None:
        self._routes.pop(action, None)

    def unregister_module(self, module_key: str) -> None:
        self._routes = {a: r for a, r in self._routes.items() if r[0] != module_key}

    def dispatch(self, text: str) -> None:
        try:
            msg = json.loads(text)
        except ValueError:
            log.debug("page sent something that isn't JSON")
            return
        if not isinstance(msg, dict):
            return
        action, req_id = msg.get("action", msg.get("act")), msg.get("id")
        if not isinstance(action, str):
            return
        route = self._routes.get(action)
        if route is None:
            self._answer(req_id, {"ok": False, "error": "unknown_action"})
            return
        module_key, handler = route
        if not self._is_on(module_key):
            self._answer(req_id, {"ok": False, "error": "module_off", "module": module_key})
            return
        try:
            result = handler(msg) or {}
        except Exception:
            log.warning("page action %s failed", action, exc_info=True)
            self._answer(req_id, {"ok": False, "error": "failed"})
            return
        self._answer(req_id, {"ok": True, **result})

    def _answer(self, req_id, body: dict) -> None:
        if req_id is None:
            return
        self._reply(_encode({"type": "reply", "id": req_id, **body}))
