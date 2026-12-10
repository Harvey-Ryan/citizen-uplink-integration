# Chunk 15: Installer and moving people over

**Goal.** One installer replaces both apps.

**Design.** Smart Citizen's Inno Setup installer gains: removing Toad Uplink's
three scheduled tasks (`Spacetoads Pack`, `… Radio`, `… Link`) and files,
keeping each person's settings (mapped to module switches and AppSettings),
and Spacetoads/Fleet 919 defaults. Tester builds through `build-installer`.

**Done when.** Installing over pack 30 leaves no old tasks or processes, keeps
settings, and the game text matches.

**Status.** Not started (needs everything).
