# Chunk 1: Module registry and service manager

**Goal.** One place that says which modules exist, whether each is on, and
what each needs in the background, so a switched-off module costs nothing.

**Today.** Smart Citizen imports every screen at start (`main_window.py`
imports the overlay, all tabs and all workers) and starts its timers in
`MainWindow.__init__`; switches exist only per overlay option
(`AppSettings.SCO_OPTION_SETTING`). Toad Uplink has page switches in its
settings JSON, but its 250 ms main loop runs whatever is switched on.

**Design.**
- `src/uplink/modules.py` (core): a `Module` record per module: `key`, label,
  default (on/off), `services` it needs, the dotted path of its entry point
  (imported only when on), whether it is in the low-power preset, and the
  ASOP scopes or Discord roles it needs. The list follows the plan's Modules
  table.
- `ModuleSwitches` reads and writes the on/off state through `AppSettings`
  (one key per module, `module_<key>`), so registry and portable builds both
  work.
- `src/uplink/services/manager.py` (core): `ServiceManager` holds one
  instance per service, counted by who needs it. `acquire(service, owner)`
  starts it on the first owner; `release` stops it on the last. A service is a
  small class with `start()` / `stop()` and Qt signals; it never starts its own
  timer or thread outside the manager's control.
- `ModuleHost`: on start-up and on every switch change, imports the entry point
  of each module that is on (`importlib`, so off = never imported), calls its
  `start(ctx)`, and acquires its services; switching off calls `stop()` and
  releases them. `ctx` gives a module only the services it declared.
- **Low-power preset:** one call that switches off every module marked for it.
- A test checks that every module's services exist, every entry point imports,
  and that with a module off its Python module is absent from `sys.modules`.

**Interfaces.** `MODULES`, `ModuleSwitches.is_on/set`, `ServiceManager.acquire
/release`, `ModuleHost.apply()`, `low_power()`. Chunk 2 adds services; chunk 3
moves today's features onto modules; the Modules page (Qt now, web page in
chunk 5) calls `ModuleSwitches.set` then `ModuleHost.apply()`.

**Done when.** Unit tests for the registry, the reference counting (start on
first, stop on last, idempotent), switching on/off at run time, and the
"not imported when off" check, all passing on Linux and Windows.

**Out of scope.** Moving existing features (chunk 3); the Modules page UI
(chunk 3 for Qt, chunk 5 in the web page).

**Status.** Code in: `src/uplink/modules.py`, `src/uplink/services/manager.py`, tests in `tests/uplink/test_modules.py` (16). The real registry starts nothing yet: every service is "not built" until chunk 2.
