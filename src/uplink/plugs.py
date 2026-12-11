"""The sockets Radio and Cockpit plug into (merge chunks 12 and 13).

Anty (antychryst) owns Radio and Cockpit. Their code lives only in his
sections, ``src/uplink/radio/`` and ``src/uplink/cockpit/``, and plugs into
the app at four fixed places, named in ``modules.py``:

=====================  ==========================================  =========
What                   Where his code goes                         Kind
=====================  ==========================================  =========
Telemetry service      ``src/uplink/cockpit/telemetry.py``         ``Telemetry``
Cockpit module         ``src/uplink/cockpit/module.py``            ``start(ctx)``
Radio feed service     ``src/uplink/radio/feed.py``                ``RadioFeed``
Radio module           ``src/uplink/radio/module.py``              ``start(ctx)``
=====================  ==========================================  =========

Until a file is there, its module shows as "not built yet" on the Modules page
and nothing of it runs. See ``docs/uplink/ANTY.md`` for the whole guide.

**A feed** (``Telemetry``, ``RadioFeed``) is a shared service: made with no
arguments, started on its first user and stopped on its last by the service
manager. It must:

* do nothing in ``__init__`` (no thread, socket, timer or file opened);
* do its work only between ``start()`` and ``stop()``; ``stop()`` ends every
  thread it made before it returns (at most ``STOP_WITHIN_S``) and may be
  called twice;
* give ``latest()``: the newest frame (a dict that ``json.dumps`` takes, str
  keys) or None before the first;
* give ``listen(callback) -> unlisten``: the callback gets each new frame, on
  the feed's own thread (the app crosses to the GUI thread itself);
* log nothing personal (no tokens, Discord ids, RSI handles, addresses).

``RadioFeed`` also gives ``stations()``: a list of ``{"id", "name"}`` dicts.

Telemetry's ``health``, ``oxygen`` and ``fuel``, when a frame has them, are
whole per cent (0-100): help calls and parties send exactly those to ASOP.

**A module's** ``start(ctx)`` gets its declared services through
``ctx.service(name)`` and returns a handle with ``stop()``. The handle may
also have ``attach_page(page) -> close``: called when the Toad Uplink page is
built (``page.link.models.set(name, model)`` pushes to the page,
``page.link.router.register(action, module_key, handler)`` takes its presses);
``close()`` is called when the page goes. ``check_feed`` and
``check_module`` below are the contract; ``scripts/uplink/check_plug.py`` runs
them against his code, and the tests run them in CI.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import re
import threading
import time
from typing import Callable, List, Optional

STOP_WITHIN_S = 2.0
FEEDS = {
    "telemetry": "src.uplink.cockpit.telemetry:Telemetry",
    "radio_feed": "src.uplink.radio.feed:RadioFeed",
}
ENTRIES = {
    "cockpit": "src.uplink.cockpit.module:start",
    "radio": "src.uplink.radio.module:start",
}
VITALS = ("health", "oxygen", "fuel")
# What must never show in a log line: a desktop token, a Discord id, an address.
_PERSONAL = re.compile(r"asopd_|asopdc_|\b\d{17,20}\b|https?://(?!127\.0\.0\.1|localhost)[^\s/]+")


def installed(path: str) -> bool:
    """Whether the module a ``"pkg.mod:Name"`` path names exists, without importing it."""
    mod = path.partition(":")[0]
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


class _Catch(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines: List[str] = []

    def emit(self, record):
        try:
            self.lines.append(record.getMessage())
        except Exception:  # noqa: BLE001 - a bad log call is its own problem
            self.lines.append(str(record.msg))


def _threads() -> set:
    return {t for t in threading.enumerate() if t.is_alive()}


def _frame_problems(frame, kind: str) -> List[str]:
    if frame is None:
        return []
    if not isinstance(frame, dict) or not all(isinstance(k, str) for k in frame):
        return [f"{kind}: a frame must be a dict with str keys"]
    try:
        json.dumps(frame)
    except (TypeError, ValueError):
        return [f"{kind}: a frame must be JSON (json.dumps failed)"]
    out = []
    if kind == "telemetry":
        for key in VITALS:
            v = frame.get(key)
            if v is not None and (
                not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 100
            ):
                out.append(f"telemetry: {key} must be a whole per cent 0-100, got {v!r}")
    return out


def check_feed(factory: Callable[[], object], kind: str, run_s: float = 0.5) -> List[str]:
    """Run one feed through its life and list what breaks the contract ([] = fine)."""
    problems: List[str] = []
    catch = _Catch()
    root = logging.getLogger()
    root.addHandler(catch)
    old_level = root.level
    root.setLevel(logging.DEBUG)
    before = _threads()
    try:
        feed = factory()
        if _threads() - before:
            problems.append(f"{kind}: __init__ started a thread (start nothing before start())")
        for name in ("start", "stop", "latest", "listen") + (
            ("stations",) if kind == "radio_feed" else ()
        ):
            if not callable(getattr(feed, name, None)):
                problems.append(f"{kind}: no {name}()")
        if problems:
            return problems
        heard: list = []
        unlisten = feed.listen(heard.append)
        if not callable(unlisten):
            problems.append(f"{kind}: listen() must return a function that stops listening")
        feed.start()
        time.sleep(run_s)
        problems += _frame_problems(feed.latest(), kind)
        for frame in heard[:20]:
            problems += _frame_problems(frame, kind)
        if kind == "radio_feed":
            stations = feed.stations()
            if not isinstance(stations, list) or not all(
                isinstance(s, dict)
                and isinstance(s.get("id"), str)
                and isinstance(s.get("name"), str)
                for s in stations
            ):
                problems.append("radio_feed: stations() must be a list of {'id': str, 'name': str}")
        if callable(unlisten):
            unlisten()
        feed.stop()
        feed.stop()  # twice is fine
        deadline = time.monotonic() + STOP_WITHIN_S
        while _threads() - before and time.monotonic() < deadline:
            time.sleep(0.05)
        left = [t.name for t in _threads() - before]
        if left:
            problems.append(f"{kind}: threads still running after stop(): {left}")
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        problems.append(f"{kind}: raised {exc.__class__.__name__}: {exc}")
    finally:
        root.removeHandler(catch)
        root.setLevel(old_level)
    for line in catch.lines:
        if _PERSONAL.search(line):
            problems.append(f"{kind}: a log line looks personal or names an address: {line[:80]!r}")
            break
    return problems


class _Ctx:
    def __init__(self, services: dict):
        self._services = services

    def service(self, name: str):
        if name not in self._services:
            raise KeyError(f"service {name!r} was not declared")
        return self._services[name]


class _Page:
    """A stand-in Toad page: records models and registered actions."""

    class _Models:
        def __init__(self):
            self.set_calls: list = []

        def set(self, name, model):
            self.set_calls.append((name, model))

    class _Router:
        def __init__(self):
            self.actions: dict = {}

        def register(self, action, module, handler):
            self.actions[action] = (module, handler)

        def unregister(self, action):
            self.actions.pop(action, None)

        def unregister_module(self, module):
            for a in [a for a, (m, _h) in self.actions.items() if m == module]:
                del self.actions[a]

    def __init__(self):
        self.link = type("Link", (), {})()
        self.link.models = self._Models()
        self.link.router = self._Router()


def check_module(start: Callable, services: dict, key: str) -> List[str]:
    """Start a module with *services*, attach and close a stand-in page, stop it."""
    problems: List[str] = []
    before = _threads()
    try:
        handle = start(_Ctx(services))
        if not callable(getattr(handle, "stop", None)):
            return [f"{key}: start(ctx) must return a handle with stop()"]
        attach = getattr(handle, "attach_page", None)
        if attach is not None:
            page = _Page()
            close = attach(page)
            if not callable(close):
                problems.append(f"{key}: attach_page(page) must return close()")
            else:
                close()
            stray = [a for a, (m, _h) in page.link.router.actions.items() if m == key]
            if stray:
                problems.append(f"{key}: actions left on the page after close(): {stray}")
            wrong = [a for a, (m, _h) in page.link.router.actions.items() if m != key]
            if wrong:
                problems.append(f"{key}: register page actions under module {key!r}: {wrong}")
        handle.stop()
        deadline = time.monotonic() + STOP_WITHIN_S
        while _threads() - before and time.monotonic() < deadline:
            time.sleep(0.05)
        left = [t.name for t in _threads() - before]
        if left:
            problems.append(f"{key}: threads still running after stop(): {left}")
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        problems.append(f"{key}: raised {exc.__class__.__name__}: {exc}")
    return problems


def page_closers(handles: dict, page) -> List[Callable[[], None]]:
    """Attach the page to each running plug-in module that wants it; their close()s.

    *handles*: module key -> its running handle (None when off). A module that
    fails to attach is logged and left out: the rest of the page still works."""
    out = []
    for key in ENTRIES:
        attach = getattr(handles.get(key), "attach_page", None)
        if attach is None:
            continue
        try:
            close = attach(page)
        except Exception:  # noqa: BLE001 - one module's page part must not break the page
            logging.getLogger(__name__).warning(
                "module %s could not attach to the page", key, exc_info=True
            )
            continue
        if callable(close):
            out.append(close)
    return out


def close_all(closers: Optional[List[Callable[[], None]]]) -> None:
    for close in closers or ():
        try:
            close()
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).warning("a page part did not close cleanly", exc_info=True)
