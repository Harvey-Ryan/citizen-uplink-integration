# Chunk 4: Web host and bridge

**Goal.** Show Toad Uplink's page inside the app, in Microsoft's WebView2
(already on Windows 10/11), fed by Python instead of `toad-uplink.ps1`.

**Today.** `toad-uplink.ps1` hosts WebView2 through WinForms and .NET
(`member/webview2/*.dll`), builds the page's data in PowerShell, posts it with
`PostWebMessageAsJson` (`Send-WebModels`), and handles the page's actions
(`send('btn' | 'page' | 'sel' | …)` from `screen/app.js`) on a 10 ms timer.
It suspends WebView2 and lowers its memory when hidden.

**Design.**
- Host WebView2 without .NET: the WebView2 loader is called through its COM
  interface from Python (`ctypes`), parented to a `QWidget`'s window handle.
  No Chromium bundled (QtWebEngine adds ~150 MB) and no .NET runtime loaded.
  A spike decides between our own ctypes binding and a small vetted package;
  the decision and its numbers go in this doc.
- Page files are served from the install folder through
  `SetVirtualHostNameToFolderMapping` (`app.toad.local` as today), so the page
  needs no web server.
- **Bridge:** a `ModelStore` keeps each model the page draws (`ops`, `social`,
  `personal`, `callouts`, `person`, `latest`, …) and sends only models that
  changed, coalesced into one message per frame (at most every 50 ms). Page
  actions arrive as messages and go to the module that owns them through a
  routing table; an action for a module that is off is refused.
- **Sleep:** hidden or minimised → `TrySuspendAsync` and
  `MemoryUsageTargetLevel = Low`; models keep updating in Python and are sent
  in one batch on wake.
- WebView2 starts only when the page is first opened (or at start-up if the
  page is the home screen), never for tray-only use.

**Done when.** The page opens in the app on Windows with DEMO data and matches
Toad Uplink's `-Shot` pictures; a test proves models are coalesced and only
changed ones sent; memory when hidden is within budget.

**Why it matters most (baseline, 2026-12-10, Ryan's PC).** In the tray Toad Uplink
uses 22 % of one core and 721 MB private memory across 12 processes, and its memory
kept rising (673 → 763 MB in 5 minutes). Nearly all of the CPU and 286 MB is the
PowerShell behind the window (`toad-uplink.ps1`), busy while minimised; the main app
(0.5 %, 138 MB), Radio (0.8 %, 98 MB) and the WebView2 processes (about 1 %, 175 MB)
are small. The host here must do nothing while the page is hidden (WebView2
`TrySuspend`, no timers), and its memory must stay flat over a long session.

**Status.** Not started (needs chunk 1).
