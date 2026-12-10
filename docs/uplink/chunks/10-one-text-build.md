# Chunk 10: One text build

**Goal.** One build and one apply for all game text: Smart Citizen's
enhancements, then Anty's extras, then Game words.

**Today.** Toad Uplink's `textbuilder/` runs a copy of Smart Citizen 3.0.1,
then `uplink_tags.py` (Take again, Ships to expect, hauling titles, illegal
goods, torpedo short names) and `uplink_text.py` (Game words), and
`uplink_watch.py`/`textwatch.py` watch for patches.

**Design.** Anty's extras become enhancement categories in
`scripts/generate_enhancements_ini.py`, each with its own switch on the
Enhancements tab, built from the same local Data.p4k extraction (no extra
unpacking). Game words is a last layer with four switches: flavour text,
division tags, op marks, help hint; it rebuilds when ASOP events change or the
game patches, never while the game runs. The patch-watch DM stays.

**Done when.** The built `global.ini` matches Toad Uplink pack 30's output key
for key with every switch on (a fixture diff test), and each switch removes
exactly its keys.

**Status.** Not started (needs chunk 1).
