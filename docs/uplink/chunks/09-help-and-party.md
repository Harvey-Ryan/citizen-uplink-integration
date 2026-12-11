# Chunk 9: Help calls and parties in the app

**Goal.** Ctrl+Alt+H help calls, On my way, the caller strip, parties, squads,
callouts and crew calls, on ASOP instead of the gaming PC.

**Design.** Hotkey from `Hotkeys`; place, ship and server from `GameLogTail`
events; health/oxygen/fuel from `Telemetry` only while a call or party is
live; updates from `AsopStream`. No 5 s poll in the page.

**Done when.** Two test clients see each other's call and party changes
within 5 s through a fake ASOP; nothing about a call is kept after it closes.

**Status.** Part 1 (help calls) done: `src/uplink/help_calls.py` (module
`help`, Ctrl+Alt+H, On my way, moves sent to an open call), `where.py`
(place, ship, game server from Game.log), `utils/asop_help.py`, the page's
HELP CALLS (`page_models/help.py`, `help_sink.py`) and the shared service
`asop_calls` (one thread for every module's ASOP requests; reads only on a
live notice, a 60 s safety read only while the stream is down). Vitals wait
for the telemetry service (chunk 12); SEND TO and POP-UPS are not ported.
Part 2 (parties, squads, callouts, crew calls, the 10 s beat) next.
