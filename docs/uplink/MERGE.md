# The merge: Smart Citizen + Toad Uplink → one app

This is the map for iteration 1. Each chunk has its own doc in
[`chunks/`](chunks/), written before its code and updated when it lands. Read
[`RULES.md`](RULES.md) first.

The plan these chunks deliver (scope, modules, budget, proof):
"Smart Citizen + Toad Uplink: first iteration plan" (Ryan's plan doc).

## What exists today

| | Smart Citizen 3.0.0 | Toad Uplink pack 30 |
|---|---|---|
| Language | Python 3, PyQt6 | PowerShell (WinForms) + one web page (HTML/JS, three.js) in WebView2 |
| Size | 52.7k lines in `src/` (`main_window.py` alone 10k) | 19.2k lines `toad-uplink.ps1`, 6.4k `toadlink.ps1`, 2.2k `spacetoads-pack.ps1`, ~8k JS/CSS page |
| Processes | 1 | 1 app + a PowerShell child per job (`toadlink.ps1 -…`, up to 9 kinds) + 3 scheduled tasks (Pack, Radio, Link) |
| Server | ASOP (`/api/desktop`, device-code sign-in) | AntyChrist's gaming PC (`pack_api.py` over Tailscale), `/link` codes, Discord scrape |
| Background, always | ASOP notice stream; alerts poll every 60 s; Game.log poll every 3 s while the game runs | 250 ms main poll (events, jobs, notes); files re-read on timers; tasks every 15 min |
| Background, view open | overlay focus check 250 ms, pass-through 15 ms while handing input back, tab countdowns 5 s | page timers: help calls 5 s, radio now-playing 5 s, holo rest 5 s, model sweep 15 s, `requestAnimationFrame` in 3D views; MFD press 0.4 s |
| Game text | builds `global.ini` from local Data.p4k | runs Smart Citizen 3.0.1's source (`textbuilder/`), then its own extras and Game words |

## Where the weight is, and the fix

1. **Many processes → one.** Every PowerShell child, helper and scheduled task
   becomes a function inside the one app.
2. **Polls → events.** One ASOP live stream for every ASOP module; Game.log
   read when Windows says it grew; the game found once and then waited on, not
   polled; overlay focus from a Windows event hook, not a 250 ms timer.
3. **One reader per source.** Game.log, ASOP, the game process, hotkeys and
   Telemetry each get one shared service that fans out to the modules that
   asked. Today Smart Citizen and Toad Uplink each read Game.log on their own.
4. **Nothing runs for a switched-off module.** Its Python isn't imported, its
   services aren't asked for, its page tab isn't drawn.
5. **The web page sleeps when hidden.** WebView2 suspended and set to low
   memory; page timers only while their view shows.
6. **Assets on demand.** Ship models and gear pictures download when first
   shown, then stay cached.
7. **Measured.** A perf check in CI fails a change that breaks the budget.

## Chunks

Order matters: each builds on the ones above it. Chunks marked ‖ can run side
by side once their inputs are in.

| # | Chunk | Section | Depends on | Doc |
|---|---|---|---|---|
| 0 | Baseline and perf check | core | — | [00](chunks/00-baseline-and-perf-check.md) |
| 1 | Module registry and service manager | core | — | [01](chunks/01-module-registry.md) |
| 2 | Shared services | core | 1 | [02](chunks/02-shared-services.md) |
| 3 | Today's features behind switches | app | 1, 2 | [03](chunks/03-switch-existing-features.md) |
| 4 | Web host and bridge (WebView2 in the app) | core | 1 | [04](chunks/04-web-host-and-bridge.md) |
| 5 | Toad Uplink page, carried over | app | 4 | [05](chunks/05-page-port.md) |
| 6 | ASOP sign-in with Discord roles | core + ASOP | 1 | [06](chunks/06-asop-roles.md) |
| 7 ‖ | Ops, Crew Board, Loot, Trades, Presence in the page | app | 3, 5, 6 | [07](chunks/07-asop-data-in-page.md) |
| 8 ‖ | ASOP: help calls, parties, org notices | ASOP repo | 6 | [08](chunks/08-asop-new-modules.md) |
| 9 | Help calls and parties in the app | app | 2, 5, 8 | [09](chunks/09-help-and-party.md) |
| 10 ‖ | One text build: Smart Citizen + Anty's extras + Game words | app | 1 | [10](chunks/10-one-text-build.md) |
| 11 ‖ | Assets: pictures and 3D models on demand | core + ASOP | 4, 6 | [11](chunks/11-assets.md) |
| 12 | Cockpit (Telemetry), as-is | cockpit | 2, 5 | [12](chunks/12-cockpit.md) |
| 13 | Radio, as-is | radio | 2, 5 | [13](chunks/13-radio.md) |
| 14 | Launcher tab | app | 1 | [14](chunks/14-launcher-tab.md) |
| 15 | Installer and moving people over | core | all | [15](chunks/15-install-and-move.md) |

Chunks 12 and 13 are AntyChrist's: he delivers their API and routing; the app
side only gives them a home (a module, the shared services, the page).

## Doc template for a chunk

Every chunk doc has: **Goal**, **Today** (what each app does, with its cost),
**Design** (what runs, when, and why it's light), **Interfaces** (what other
chunks call), **Done when** (tests and proof), **Out of scope**, **Status**.
