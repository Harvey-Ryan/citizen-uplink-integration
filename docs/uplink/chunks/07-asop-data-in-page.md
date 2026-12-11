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

**Status.** Done (Ops, Crew Board, In game now).
- OPS (`src/uplink/page_models/ops.py`): `ops_model` turns the Events list Smart Citizen
  already reads into the page's `ops` model (the next 7 days by day, each op's row and
  card, the player's own times; the reason when signed out, missing the scope, loading or
  offline). While the page is open with the Events module on, the list is read and kept
  fresh as for the drawer (`_asop_events_wanted` includes `_toad_ops_wanted`; the notice
  stream comes with it), and every read pushes the model (`_push_toad_ops`). Presses:
  `rsvp` GOING / MAYBE / CAN'T go through the events worker as yes / maybe / leave (the
  answer already given takes it back; `answer_change`), `asop` opens the op's ASOP page
  signed in. ASOP's list has no names, so the card shows the counts. JOIN THE PARTY
  stays off until parties (chunk 9).
- CREW BOARD (`src/uplink/page_models/crew.py`, `src/uplink/crew_sink.py`): ASOP's open
  jobs as the page's `crew` posts (jobs the player can take first, with Join; then the
  ones they crew, JOINED; then their own, YOURS; closed jobs never show). `CrewSink` is
  one more page of the overlay's `JobsFeed`: the feed reads (only while the Toad page
  shows with the Jobs module on), draws it, and sends the page's Join (`lfg`) as a Take
  with a fresh Idempotency-Key. No reader, timer or thread of its own. Leaving and posting
  stay on ASOP's website for now. The page's empty text comes from the model (`empty`).
- IN GAME NOW (`src/uplink/page_models/players.py`, `src/uplink/players_sink.py`): the
  page's FRIENDS ONLINE card shows ASOP's presence (players sharing, in the reader's
  servers, the reader left out, longest in game first; tag, RSI handle, time in game).
  `PlayersSink` is one more view of Home's `HomeFeed`, which reads only while the Toad page
  shows with the Presence module on. ASOP has no friends list, parties or blocking yet, so
  the card has no Invite or player tools. The page's empty text comes from the model.
- Loot and Trades: Toad's page has no Loot or Trades view, so they stay in the overlay
  drawer's tabs (UI kept as-is). Chunk 7 is done for iteration 1.
