# Chunk 7: Ops, Crew Board, Loot, Trades, Presence in the page

**Goal.** The page's Ops, Crew Board, Loot, Trades and "who's in game" views
show ASOP data, using the ASOP clients Smart Citizen already has
(`asop_events.py`, `asop_tabs.py`, `asop_home.py`, `asop_presence.py`).

**Design.** Each module turns ASOP answers into the page's model shape in one
adapter function (tested against fixtures from both sides). Refresh comes from
`AsopStream` topics only. ASOP Jobs are shown as "Crew Board"; the
#looking-for-crew scrape is gone. Writes (sign up, take a job, pick loot) go
through the existing workers.

**Done when.** A change in ASOP shows in the page within 5 s with the stream
up and 60 s with it down (test with a fake stream); every button works.

**Status.** Not started (needs chunks 3, 5, 6).
