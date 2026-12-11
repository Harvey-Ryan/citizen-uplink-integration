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

**Status.** In progress.
- Step 1-2 (PRs 9, 10): three.js r187 and the Bangers font in `third_party/`, Toad's
  pictures in `src/uplink/web/img/`.
- Step 4 (PRs 11, 13): Cockpit's and Radio's page files, unchanged.
- Step 3: the rest of the page (`index.html`, `app.js` and the other views), with these
  changes only: the import map loads three.js from `https://three.toad.local` and the font
  from `https://fonts.toad.local` (both made-up names WebView2 maps to `third_party/`;
  allowed in `.github/scope.json`); the radio's old address is gone (`dev.js`'s default is
  empty, the CSP's `{{RADIO_ORIGIN}}` is filled when served by `csp_with_radio`), and the
  app hands the page the address as `ui.radio.base` only while the Radio module is on.
  The game-derived JSONs (crew-seats, gear-models, rig, seat-spots, stations) are left
  out: they go with the hosted models in chunk 11, and the page already copes without
  them. `src/uplink/web/page_host.py` is the page as a widget (`ToadPage`) and its
  bridge side (`PageLink`: `ready` gets every model and the window state in one
  `{"t": "all"}`, `vis` pauses sends while hidden, `error` is logged).
- Step 5: the page in the window. The rail has a **Toad Uplink** item (`app_shell`,
  page `uplink`) shown while any module on the page is on (`module_gates.PAGE_MODULES`:
  Help calls, Party, Crew Board, Cockpit, Radio, Launcher). `ToadPage` is built the first
  time the item is opened (`MainWindow._ensure_toad_page`) and WebView2 starts when it
  shows; switching every one of those modules off, or the Radio switch (the CSP names the
  radio when served), closes WebView2 and drops the page (`_drop_toad_page`), so no
  process is left. Closing the app drops it too. Its WebView2 data lives in
  `<data folder>\webview2`.
- Next: the look check against pack 30's pictures on a Windows PC, then the page's data
  (chunk 7).
