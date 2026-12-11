# Chunk 2: Shared services

**Goal.** One reader per outside source, started only while a module needs it.

**Today, and the replacement.**

| Service | Smart Citizen today | Toad Uplink today | Shared service |
|---|---|---|---|
| Game process | checks while overlay runs | 250 ms main loop, scheduled task | `GameWatcher`: finds the game with one cheap check every 5 s only while some module needs it and the game is closed; once found, waits on the process handle (no polling) |
| Game.log | `LiveBlueprintLogWorker` polls every 3 s | `toadlink.ps1` reads it in its own process | `GameLogTail`: waits for Windows to report the file changed (`ReadDirectoryChangesW` on its folder), reads only new bytes, parses each line once and hands typed events (blueprint, contract, death, location…) to subscribers |
| ASOP | notice stream + alerts poll 60 s + per-tab fetches | gaming-PC server polls, Discord scrape | `AsopStream`: one stream for every ASOP module; topics per module; 60 s safety fetch only while the stream is down; fetches only for topics an on module wants |
| Hotkeys | `GlobalHotkey` (drawer) | Ctrl+Alt+H etc. in PowerShell | `Hotkeys`: one `RegisterHotKey` window, modules register their keys |
| Foreground window | overlay focus check every 250 ms | lock timers | `GameFocus`: `SetWinEventHook(EVENT_SYSTEM_FOREGROUND)`, no timer |
| Telemetry | — | `toadlink.ps1` gRPC `TelemetryStream` | `Telemetry` (chunk 12, Anty) |

**Design rules.** No service polls faster than 5 s; any that must poll says
why in its doc string. Services run on one worker thread each, or on the Qt
main loop with Windows events; never a thread per subscriber. Each service has
a fake for tests (feed it lines/events).

**Done when.** Each service has tests with its fake; the overlay and Blueprint
Tracker use `GameLogTail` and `GameFocus` instead of their own timers; the perf
check shows no wake-ups from a module that is off.

**Status.** In progress.
- `game_log` built: `src/uplink/services/game_log.py` (one reader thread, subscribers by
  pattern), `linetail.py` (new lines only, rotation, split characters), `change_wait.py`
  (Windows folder-change wait with a 2 s safety read). Tests: `tests/uplink/test_game_log.py`.
- Checked on Windows (Ryan's PC, 2026-12-10): real Game.log lines reach the reader 1.1 s
  after their stamp (median; 1.9 s worst over 41 lines). The folder notice missed 4 of 5
  appends to a file held open in the synthetic test, so the safety read is 2 s (the one
  exception to the 5 s rule: it caps how late a line can be, and costs one size check).
  Hotkey seen in game and on the desktop; reader + focus hook + hotkeys idle at 0.13 % of
  one core, 13 MB.
- Focus fix (same night): alt-tabbing back into the game, Windows 11's alt-tab switcher
  sends a late foreground notice for its own hidden window after the game is already in
  front, so the game looked hidden while Ryan played. `game_focus` now ignores the
  notice's window, reads the real foreground window on each notice (and skips the empty
  moment mid-switch), then re-reads it every 200 ms for one second. Re-run on Ryan's PC:
  3 of 3 alt-tabs stayed "in front", hotkey read as in game.
- `game_watch` built: `src/uplink/services/game_watch.py` (one process-list look every 5 s
  while the game is closed; once found, waits on the process handle). Tests:
  `tests/uplink/test_game_watch.py`.
- `asop_stream` built: `src/uplink/services/asop_stream.py`. One stream while any ASOP
  module is on; bursts of notices coalesced (0.5 s) into one refetch; state (`off`,
  `connecting`, `up`, `down`, `signed_out`) told to subscribers so each module runs its
  60 s safety fetch only while the stream is down; no reconnect loop against a dead token.
  `NoticeStream.listen` gained `on_ready` (called once ASOP accepted the stream).
  Tests: `tests/uplink/test_asop_stream.py`.
- **Notice kinds (ASOP 1.72.0, ASOP_Terminal PR 152):** each notice names the kinds that
  changed (`{"refetch":true,"kinds":["loot"]}`), and a module subscribes with
  `kinds={"loot"}` so it refetches only for its own changes. A notice naming none (older
  ASOP) goes to everyone. `NoticeStream.listen` gained `on_kinds`; `notice_kinds()` reads it.
  After PR 152 merges, copy ASOP's `desktop.json` into `docs/api/` (contract-drift check).
- `game_focus` built: `src/uplink/services/game_focus.py`. `SetWinEventHook`
  (`EVENT_SYSTEM_FOREGROUND`) on its own message loop (`winmsg.py`), no timer. Our own
  windows count as "not the game", so alt-tabbing to the app is the game leaving the front.
- `hotkeys` built: `src/uplink/services/hotkeys.py`. One `RegisterHotKey` window for every
  module's keys. Star Citizen blocks `RegisterHotKey` while it has focus (Smart Citizen
  #523), so while the game is in front, and only while some hotkey is registered, it checks
  the keys every 50 ms (`GetAsyncKeyState`); the two paths never fire the same press twice.
  It needs `game_focus` (services can now need services: `NEEDS` + `bind()` in the manager).
- `winproc.py`: one process-list reader (toolhelp snapshot) and per-process usage, shared
  by `game_watch` and the perf script.
- **Windows check (Ryan's PC):** `python scripts/uplink/windows_check.py [--game-log <path>]`
  checks how fast Game.log's folder wakes the reader while the file is held open, then
  watches the game process, the foreground hook and Ctrl+Alt+H in and out of the game.
  Its JSON (`uplink-windows-check.json`) sets `game_log`'s safety time and confirms the
  hotkey fallback.
- Next: move the Blueprint watch (`LiveBlueprintLogWorker`, 3 s poll) onto `game_log` and the
  overlay's focus timer onto `game_focus` in chunk 3.
