"""Starts a shared service on its first user and stops it on its last.

A service is any object with ``start()`` and ``stop()``. Each one is made from
its factory the first time it is needed, and the same object is handed to
every module that asks for it while it runs. Nothing here makes a thread or a
timer: a service that needs one owns it, between its own start() and stop().

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import importlib
import logging
from typing import Callable, Dict, Optional, Set

log = logging.getLogger(__name__)

Factory = Callable[[], object]


def load_factory(path: str) -> Factory:
    """``"package.module:Name"`` → the object it names, imported only now."""
    mod_name, _, attr = path.partition(":")
    if not mod_name or not attr:
        raise ValueError(f"not a 'module:name' path: {path!r}")
    return getattr(importlib.import_module(mod_name), attr)


class ServiceError(RuntimeError):
    """A service is unknown, not built yet, or failed to start."""


class ServiceManager:
    """One instance per service, counted by the modules using it."""

    def __init__(self, factories: Dict[str, Optional[object]]):
        # name -> a callable, a "module:name" path (imported on first use), or None (not built yet)
        self._factories = dict(factories)
        self._running: Dict[str, object] = {}
        self._owners: Dict[str, Set[str]] = {}
        self._needs: Dict[str, tuple] = {}

    def known(self, name: str) -> bool:
        return name in self._factories

    def available(self, name: str) -> bool:
        """Known, built, and (for a "module:name" path) its code is there."""
        factory = self._factories.get(name)
        if factory is None:
            return False
        if isinstance(factory, str):
            from src.uplink.plugs import installed  # no import cycle at load time

            return installed(factory)
        return True

    def running(self) -> Dict[str, Set[str]]:
        """Each running service and who holds it (a copy)."""
        return {name: set(owners) for name, owners in self._owners.items() if owners}

    def get(self, name: str) -> object:
        """The running instance; only valid while someone holds it."""
        try:
            return self._running[name]
        except KeyError:
            raise ServiceError(f"service {name!r} is not running") from None

    def acquire(self, name: str, owner: str) -> object:
        """Hold *name* for *owner*, starting it if nobody held it. Idempotent per owner."""
        if name not in self._factories:
            raise ServiceError(f"unknown service {name!r}")
        owners = self._owners.setdefault(name, set())
        if name in self._running:
            owners.add(owner)
            return self._running[name]
        factory = self._factories[name]
        if factory is None:
            raise ServiceError(f"service {name!r} is not built yet")
        if isinstance(factory, str):
            factory = load_factory(factory)
        # A service may need others (NEEDS): they start first, held in its name, and are
        # handed to its bind() before it starts.
        needs = tuple(getattr(factory, "NEEDS", ()))
        dep_owner = f"service:{name}"
        deps = {}
        try:
            for dep in needs:
                deps[dep] = self.acquire(dep, dep_owner)
            service = factory()
            if needs:
                service.bind(deps)
            service.start()
        except Exception as exc:
            for dep in deps:
                self.release(dep, dep_owner)
            if isinstance(exc, ServiceError):
                raise
            raise ServiceError(f"service {name!r} failed to start: {exc}") from exc
        self._needs[name] = needs
        self._running[name] = service
        owners.add(owner)
        log.info("service %s started (for %s)", name, owner)
        return service

    def release(self, name: str, owner: str) -> None:
        """Let go of *name* for *owner*; the last one out stops it. Idempotent."""
        owners = self._owners.get(name)
        if not owners or owner not in owners:
            return
        owners.discard(owner)
        if owners:
            return
        service = self._running.pop(name, None)
        if service is None:
            return
        try:
            service.stop()
        except Exception:
            log.warning("service %s failed to stop cleanly", name, exc_info=True)
        log.info("service %s stopped (last user %s)", name, owner)
        for dep in self._needs.pop(name, ()):
            self.release(dep, f"service:{name}")

    def release_all(self, owner: str) -> None:
        for name in [n for n, o in self._owners.items() if owner in o]:
            self.release(name, owner)

    def stop_everything(self) -> None:
        """App closing: stop every service whoever holds it."""
        for name, owners in list(self._owners.items()):
            for owner in list(owners):
                self.release(name, owner)
