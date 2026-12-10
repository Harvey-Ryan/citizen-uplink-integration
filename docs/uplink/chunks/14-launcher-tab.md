# Chunk 14: Launcher tab

**Goal.** The SPACETOADS tab in the RSI Launcher, as Toad Uplink's `launcher/`
does today (needs admin once).

**Design.** Install and check only after a launcher update (file timestamp
check at app start), never on a timer. Its own module, off by default.

**Done when.** The tab appears after install and after a launcher update;
switching the module off removes it.

**Status.** Not started.
