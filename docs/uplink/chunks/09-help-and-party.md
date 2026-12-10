# Chunk 9: Help calls and parties in the app

**Goal.** Ctrl+Alt+H help calls, On my way, the caller strip, parties, squads,
callouts and crew calls, on ASOP instead of the gaming PC.

**Design.** Hotkey from `Hotkeys`; place, ship and server from `GameLogTail`
events; health/oxygen/fuel from `Telemetry` only while a call or party is
live; updates from `AsopStream`. No 5 s poll in the page.

**Done when.** Two test clients see each other's call and party changes
within 5 s through a fake ASOP; nothing about a call is kept after it closes.

**Status.** Not started (needs chunks 2, 5, 8).
