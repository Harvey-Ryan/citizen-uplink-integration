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

**How it is built.** Anty's extras add to values Smart Citizen's enhancements
already made (a title's route, a full name's tags), so they run as one layer
on the merged text at Apply (`src/uplink/text_extras.py`, called from
`_merge_for_apply`), after Smart Citizen's merge and before its stamps, exactly
where Toad's builder ran them. The record reads they need happen once per
generation (`EnhancementsGeneratorWorker` writes `uplink_text_extras.json`
beside the enhancement INIs), so Apply and its already-applied check only do
text work. One switch per part (`AppSettings.get_uplink_text_part`, on by
default as in Toad); keys in user.ini are never touched; a part that fails is
left out and the rest still goes in.

**Status.**
- Part 1 (PR 29): hauling titles and missile short names, with their
  switches (no Enhancements tab boxes yet: they come with Game words' four).
- Part 2: illegal goods (`lawsystem` and `entities/commodities` now kept by
  unforge), Take again and Ships to expect. unforge writes neither the Tag
  records nor ResourceType names, so the DataForge extraction reads both out
  of the Game2.dcb its working folder still holds (`src/uplink/dcb_reader.py`,
  Toad's reader) into `uplink_dcb_tables.json` in the cache. A cache
  extracted before this leaves those three parts out until the next
  extraction. The record rules are Toad's, unchanged
  (`src/uplink/text_records.py`).
- Part 2b (after the 12-12 click-through): a set or a cache made before
  these parts is out of date. With a part on that reads the facts, a set
  without `uplink_text_extras.json` (or with another version) fails
  `enhancements_built_from_current_dataforge` (`text_extras.data_missing`),
  so the startup check and Generate offer to make it. With illegal goods or
  contract details on, a cache without `uplink_dcb_tables.json` reads as
  outdated (`AppSettings.uplink_tables_missing`): the startup question asks
  to extract again in its own words, the Extract status says outdated, and
  Generate extracts first. An extraction that could read no tables (no
  Game2.dcb kept, or a read that failed) writes the file with none in it
  (`write_no_tables`), so nothing asks again at every start. Apply logs a
  part whose facts are not there yet at INFO (`NotGenerated`), not WARNING.
- Part 3: Game words (`src/uplink/game_words.py`, words from pack 30's
  `pack.json` in `src/uplink/words/game_words.json`): flavour lines, division
  tags, who-runs notes and ship marks, and the downed-screen help hint (the
  help key when the Help calls module is on, else "in Discord"; "press", as
  the app's hotkey is a press). Laid on last, after the extras.
- Part 3b: op marks (`src/uplink/op_marks.py`, switch `op_marks`): ASOP's
  events (the OPS list the app already keeps) mark their muster station on
  the star map and give the main menu line (today's ops, else the next,
  else "No ops this week"); ASOP's org notices add each server's notice to
  the menu and mark its hangout. Org notices are read with the events list,
  at most every 30 minutes and only while the switch is on (no timer of
  their own). Built at Apply, from what the app knew then; times in the
  PC's own zone.
- Part 3c: the Enhancements tab's "Toad Uplink text" box: one switch per
  part, saved when ticked, read at Apply (the Apply button re-checks at
  once). Words in every language (AI translations where no human one).
- Part 4: the key-for-key check against Toad pack 30's output (needs a
  pack 30 build from a real install).
