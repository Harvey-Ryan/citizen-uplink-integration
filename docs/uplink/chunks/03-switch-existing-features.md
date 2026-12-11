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
- Next: the app-wide `ModuleHost` in `MainWindow` and the Modules page in Settings.
