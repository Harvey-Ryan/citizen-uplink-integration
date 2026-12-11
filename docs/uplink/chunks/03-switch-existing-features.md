# Chunk 3: Today's features behind switches

**Goal.** Smart Citizen's existing features become modules: Game text, Overlay,
Events, Loot, Trades, Jobs (Crew Board), Blueprints, Mining scanner, Presence.

**Design.** Each feature's start-up code moves out of `MainWindow.__init__`
into its module's `start(ctx)`; its timers become service subscriptions
(chunk 2); its imports move behind the entry point. `main_window.py` keeps the
window and asks `ModuleHost` what to show. A Modules page in Settings lists the
switches with the low-power preset button.

**Done when.** With every module off, the app starts with no ASOP connection,
no Game.log reader, no overlay window and none of those modules imported; the
existing test suite still passes; one test per module switches it on and off
at run time.

**Status.** In progress.
- Blueprint watch (`LiveBlueprintLogWorker`): no fixed 3 s poll any more. It waits on
  Game.log's folder (`ChangeWaiter`) with the 2 s safety read, and a stop ends the wait at
  once. It keeps its own reader for now, because it must read the log from the start (the
  blueprints earned before the overlay started); moving it onto the shared `game_log`
  service waits until that service can hand a new subscriber the lines it already read.
- Modules tab (`src/gui/modules_tab.py`, after Blueprint Tracker): one switch per module,
  the low-power button, and a note per module ("always on", "takes effect at once",
  "coming later", or why it failed to start). `MainWindow` owns one `ModuleSwitches` and one
  `ModuleHost` (with the `SERVICES` manager), applies it at start-up and after every switch,
  and stops it on close. Modules with no entry point yet run nothing.
- Today's features follow their module through `src/uplink/module_gates.py`: `MainWindow`
  reads every overlay and ASOP switch through `main_window._sco_option` (`gated_option`), so Overlay off
  refuses to start the overlay (and stops a running one), Events, Loot, Trades and Jobs off
  hide their drawer section and stop their reads, Blueprints off hides the Blueprint Tracker
  tab and stops the live watch, auto-scan and upload, and Mining off stops the scan decoder,
  its sections and the signature fetch. The player's own switches are kept and come back
  when the module is switched on. Game text can't be switched off yet.
- Left for this chunk: Home's ASOP panels and the sign-in still run with every module off;
  moving each feature's start-up code behind its own `entry` (so it is not imported while
  off) comes with the page work in chunks 5 and 7.
