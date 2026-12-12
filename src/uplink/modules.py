"""Every module of the app, whether it is on, and what it needs in the background.

The rule this file enforces: a module that is off costs nothing. Its code is
never imported, it holds no shared service, and it starts no thread, timer,
connection or file reader. See docs/uplink/chunks/01-module-registry.md.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from src.uplink.plugs import installed
from src.uplink.services.manager import ServiceError, ServiceManager, load_factory

log = logging.getLogger(__name__)

# The shared services (chunk 2). None = not built yet: a module that needs one
# can't be switched on until it is.
SERVICES: Dict[str, Optional[str]] = {
    "game_watch": "src.uplink.services.game_watch:GameWatch",  # is the game running
    "game_log": "src.uplink.services.game_log:GameLog",  # one Game.log reader for every module
    "game_focus": "src.uplink.services.game_focus:GameFocus",  # game in front? (event hook)
    "asop_stream": "src.uplink.services.asop_stream:AsopStream",  # one ASOP live stream
    "hotkeys": "src.uplink.services.hotkeys:Hotkeys",  # one RegisterHotKey listener
    "asop_calls": "src.uplink.services.asop_calls:AsopCalls",  # one thread for ASOP requests
    # Anty's two feeds (src/uplink/plugs.py, docs/uplink/ANTY.md): "not built yet"
    # until his file is there.
    "telemetry": "src.uplink.cockpit.telemetry:Telemetry",  # the game's TelemetryStream (cockpit)
    "radio_feed": "src.uplink.radio.feed:RadioFeed",  # Radio from Anty's media server (radio)
}


@dataclass(frozen=True)
class Module:
    key: str
    label: str
    default_on: bool
    summary: str
    services: Tuple[str, ...] = ()
    # "package.module:start" -> start(ctx) returns an object with stop(), or None.
    # None here = not built yet (listed, but can't be switched on).
    entry: Optional[str] = None
    low_power_off: bool = False  # switched off by the low-power preset
    section: str = "app"  # who owns its code (.github/scope.json)


# The plan's Modules table, in the order the Modules page lists them.
MODULES: Tuple[Module, ...] = (
    Module("game_text", "Game text", True, "String editor, enhancements, Tag Builder, languages"),
    Module(
        "game_words",
        "Game words",
        True,
        "Org words on top of the game text, with flavour text on its own switch",
    ),
    Module(
        "overlay",
        "Overlay",
        True,
        "In-game overlay and drawer, pop-ups, alert strip",
        ("game_watch", "game_focus"),
    ),
    Module(
        "events",
        "Events",
        True,
        "Ops calendar, sign-ups and waitlists, event alerts",
        ("asop_stream",),
    ),
    Module("jobs", "Crew Board", True, "ASOP jobs and the crew board", ("asop_stream",)),
    Module("loot", "Loot", True, "Loot rolls, picks, recent loot", ("asop_stream",)),
    Module("trades", "Trades", False, "ASOP trades, commodities of the day", ("asop_stream",)),
    Module(
        "presence",
        "Presence",
        False,
        "Who's in game (opt-in)",
        ("game_watch", "asop_stream"),
        low_power_off=True,
    ),
    Module(
        "help",
        "Help calls",
        True,
        "Ctrl+Alt+H calls, On my way, the caller's strip",
        ("hotkeys", "game_log", "asop_stream", "asop_calls"),
        entry="src.uplink.help_calls:start",
    ),
    Module(
        "party",
        "Party",
        True,
        "Parties, squads, leads, callouts, crew calls",
        ("asop_stream", "asop_calls"),
        entry="src.uplink.party:start",
    ),
    Module(
        "blueprints", "Blueprints", True, "Blueprint Tracker, log scan, ASOP upload", ("game_log",)
    ),
    Module(
        "mining",
        "Mining scanner",
        False,
        "Signature reader, minerals and crafting search",
        ("game_watch", "game_focus"),
        low_power_off=True,
    ),
    Module(
        "contracts",
        "Contracts",
        True,
        "Your contracts this game, from Game.log (only while the game runs)",
        ("game_log", "game_watch"),
        entry="src.uplink.contracts:start",
    ),
    Module(
        "cockpit",
        "Cockpit",
        False,
        "Cockpit, flight, on-foot and MFD screens, 3D holograms",
        ("game_watch", "telemetry"),
        entry="src.uplink.cockpit.module:start",
        low_power_off=True,
        section="cockpit",
    ),
    Module(
        "radio",
        "Radio",
        False,
        "Lily Pad Lou's lines and live calls",
        ("radio_feed",),
        entry="src.uplink.radio.module:start",
        low_power_off=True,
        section="radio",
    ),
    Module(
        "launcher",
        "Launcher tab",
        False,
        "The SPACETOADS tab in the RSI Launcher",
        low_power_off=True,
    ),
)

BY_KEY: Dict[str, Module] = {m.key: m for m in MODULES}
SETTING_PREFIX = "module_"


def setting_key(key: str) -> str:
    return SETTING_PREFIX + key


class ModuleSwitches:
    """Each module's on/off switch, kept in the app's settings.

    *store* is anything with QSettings' ``value(key, default, type=bool)``,
    ``setValue`` and ``sync`` (``AppSettings.settings()`` in the app, a fake in
    tests). Looked up only when first used, so importing this costs nothing.
    """

    def __init__(self, store=None, modules: Iterable[Module] = MODULES):
        self._store = store
        self._modules = {m.key: m for m in modules}

    def _settings(self):
        if self._store is None:
            from src.utils.settings import AppSettings  # the app's own store, registry or portable

            self._store = AppSettings.settings()
        return self._store

    def is_on(self, key: str) -> bool:
        module = self._modules[key]
        return bool(self._settings().value(setting_key(key), module.default_on, type=bool))

    def set(self, key: str, on: bool) -> None:
        if key not in self._modules:
            raise KeyError(key)
        store = self._settings()
        store.setValue(setting_key(key), bool(on))
        store.sync()

    def wanted(self) -> List[str]:
        return [k for k in self._modules if self.is_on(k)]

    def low_power(self) -> List[str]:
        """Switch off every module the low-power preset covers; returns those it changed."""
        changed = [m.key for m in self._modules.values() if m.low_power_off and self.is_on(m.key)]
        for key in changed:
            self.set(key, False)
        return changed


class ModuleContext:
    """What a running module may use: only the services it declared."""

    def __init__(self, module: Module, services: Dict[str, object]):
        self.module = module
        self._services = services

    def service(self, name: str) -> object:
        if name not in self._services:
            raise ServiceError(f"module {self.module.key!r} didn't declare service {name!r}")
        return self._services[name]


@dataclass
class _Running:
    handle: object
    services: Tuple[str, ...]


@dataclass
class ApplyResult:
    started: List[str] = field(default_factory=list)
    stopped: List[str] = field(default_factory=list)
    failed: Dict[str, str] = field(default_factory=dict)  # key -> why (shown on the Modules page)
    not_built: List[str] = field(default_factory=list)


class ModuleHost:
    """Runs exactly the modules that are switched on.

    ``apply()`` is called at start-up and after every switch change. A module
    switched on is imported (the first time), given its services and started;
    one switched off is stopped and its services released. Python can't unload
    a module once imported, so a module switched off at run time keeps its code
    in memory until the app restarts, but runs nothing.
    """

    def __init__(
        self,
        switches: ModuleSwitches,
        services: ServiceManager,
        modules: Iterable[Module] = MODULES,
        loader: Callable[[str], Callable] = load_factory,
    ):
        self._switches = switches
        self._services = services
        self._modules = {m.key: m for m in modules}
        self._loader = loader
        self._running: Dict[str, _Running] = {}

    def running(self) -> List[str]:
        return list(self._running)

    def handle(self, key: str) -> Optional[object]:
        """What a running module's entry point returned (None while it is off)."""
        running = self._running.get(key)
        return running.handle if running is not None else None

    def running_service(self, name: str) -> Optional[object]:
        """A shared service some module holds now (None when nobody holds it)."""
        if name not in self._services.running():
            return None
        return self._services.get(name)

    def apply(self) -> ApplyResult:
        result = ApplyResult()
        wanted = set(self._switches.wanted())
        for key in [k for k in self._running if k not in wanted]:
            self._stop(key)
            result.stopped.append(key)
        for key, module in self._modules.items():
            if key not in wanted or key in self._running:
                continue
            if module.entry is None or any(self._services_missing(module)):
                result.not_built.append(key)
                continue
            why = self._start(module)
            if why:
                result.failed[key] = why
            else:
                result.started.append(key)
        return result

    def stop_all(self) -> None:
        for key in list(self._running):
            self._stop(key)

    def _services_missing(self, module: Module) -> List[str]:
        """Services not built yet, and the module's own code when it isn't there
        (Anty's plug-ins before he adds them: src/uplink/plugs.py)."""
        missing = [s for s in module.services if not self._services.available(s)]
        if module.entry and not installed(module.entry):
            missing.append(module.entry)
        return missing

    def _start(self, module: Module) -> Optional[str]:
        held: List[str] = []
        try:
            for name in module.services:
                self._services.acquire(name, module.key)
                held.append(name)
            start = self._loader(module.entry)
            handle = start(ModuleContext(module, {n: self._services.get(n) for n in held}))
        except Exception as exc:
            for name in held:
                self._services.release(name, module.key)
            log.warning("module %s failed to start", module.key, exc_info=True)
            return str(exc) or exc.__class__.__name__
        self._running[module.key] = _Running(handle, tuple(held))
        log.info("module %s started", module.key)
        return None

    def _stop(self, key: str) -> None:
        running = self._running.pop(key)
        stop = getattr(running.handle, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                log.warning("module %s failed to stop cleanly", key, exc_info=True)
        for name in running.services:
            self._services.release(name, key)
        log.info("module %s stopped", key)


def entry_module(module: Module) -> Optional[str]:
    """The Python module a Module's entry point lives in (for the 'not imported' check)."""
    return module.entry.partition(":")[0] if module.entry else None


def imported_while_off(switches: ModuleSwitches, modules: Iterable[Module] = MODULES) -> List[str]:
    """Modules that are off but whose code is loaded anyway (should be empty at start-up)."""
    return [
        m.key
        for m in modules
        if not switches.is_on(m.key) and entry_module(m) and entry_module(m) in sys.modules
    ]
