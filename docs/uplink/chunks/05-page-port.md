# Chunk 5: Toad Uplink page, carried over

**Goal.** Toad Uplink's look in the app, unchanged, with data from the new
bridge.

**Design.** Copy `member/screen/` as it stands into `src/uplink/web/` (radio,
MFD, flight numbers, vitals and hurt files are in the radio and cockpit
sections). Change only: where data comes from (bridge models instead of the
gaming-PC server), page timers that only run while their view shows (help
calls 5 s and radio now-playing 5 s become pushes from the bridge; the 15 s
model sweep and 5 s holo rest only while a 3D view is open), and module
switches hiding tabs. three.js stays vendored; 3D views load their code only
when opened.

**Done when.** Every page renders with DEMO data and matches pack 30's `-Shot`
pictures; a UI test clicks every button and link with each module on.

**Status.** Not started (needs chunk 4).
