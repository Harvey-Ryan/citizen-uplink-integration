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
Part 2 (parties) done: `src/uplink/party.py` (module `party`: new, join,
leave, end, private, squads, squad leads, the lead, take out, invites and
requests answered, callouts, emotes; the 10 s beat only while in a party),
`utils/asop_party.py`, the page's SOCIAL models (`page_models/party.py`,
`party_sink.py`). Members reach the page as an opaque `ref`, never their
Discord id. Not ported: friends and inviting from a list, blocking and
reporting, the game's own party, ship states, places per member (ASOP's
party doesn't hold them); crew calls have a client call but no page key.
