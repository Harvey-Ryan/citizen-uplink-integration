# Chunk 13: Radio, as-is

**Owner.** AntyChrist (media stays on his media server). Section: radio.

**Goal.** Lily Pad Lou's lines, live calls and stations as in pack 30.

**Design.** The player runs in the page (as today); now-playing comes as a push
instead of a 5 s poll where Anty's feed allows; stations list loads when Radio
opens. Stream Deck plugin keeps working against the app instead of the
PowerShell task. Anty's media host is added to the allowed hosts by the
maintainer.

**Done when.** Radio says and plays the same as pack 30.

**Status.** Socket ready (`src/uplink/plugs.py`, guide in `docs/uplink/ANTY.md`): the app looks for `src/uplink/radio/feed.py` (`RadioFeed`) and `src/uplink/radio/module.py` (`start`). Waiting on Anty's code.
