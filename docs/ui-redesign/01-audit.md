# UI audit: ASOP Overlay 3.0.1-asop.2 (before)

Scope: every top-level screen and every ASOP state of the app at `main` e312acc,
captured from the running code with fixture data. Judged for one job: **a
player in game, glancing at a second monitor or the overlay for 1 to 3
seconds.**

## How the evidence was made (read this first)

- The app is PyQt6. Playwright and axe-core drive browser pages and cannot
  attach to it (corroborated by a second reviewer). The substitute:
  `tools/ui_audit/capture_current.py` builds the real widgets (the real
  `MainWindow` via `tests/gui_window.py`, the real `BlueprintDrawer`,
  `EventsPage`, `ScanLabelWindow`, `AlertBanner`, `AsopSignInDialog`) and
  saves `QWidget.grab()` on Qt's offscreen platform.
- Profiles (`tools/ui_audit/profiles.py`): 1080p at 100%, 1440p at 125%,
  4K at 150%, and 4K at 150% maximised. Each sets the screen size and the
  device pixel ratio Windows would.
- **Limits, stated plainly.** The cloud captures run on Linux with an
  in-memory `winreg` stand-in (`tools/ui_audit/shims/winreg.py`), so fonts are
  the Linux fallbacks, not Segoe UI. The overlay is captured as its own
  windows, not composited over a running game: no Star Citizen in the cloud.
  Contrast over the game is computed against three measured-style backdrops
  (`tools/ui_audit/contrast.py`: space, hangar, sunlit snow) instead. The
  `ui-evidence` CI job re-runs the same script on `windows-latest` for
  Windows-font captures.
- Counts below come from `metrics.json` (`tools/ui_audit/metrics.py` over each
  capture's widget tree in `manifest.json`), not from eyeballing.

Screens captured per profile: 47 (Simple view; 9 Advanced tabs x 3 themes;
Overlay tab signed in x 3 themes; drawer closed + 4 sections; Events section in
8 states; scan label normal and watched; alert banner; sign-in dialog).

## Findings, by severity

Severity: **S1** blocks the in-game job, **S2** slows it, **S3** polish.
Each cites a capture in `evidence/before/<profile>/`.

### S1. There is no "at a glance" screen
- The app opens on a localization editor (`main-string-editor-scle.png`) or the
  Simple view's two buttons (`main-simple-scle.png`). Nothing about the org is
  visible until the player starts the overlay and opens the drawer's 4th tab.
- Events live only in the overlay drawer. Loot results and who is online are
  not in the app at all (ASOP has a loot API for the website only, and no
  presence data).
- Heuristic: *match between system and the real world*, *recognition rather
  than recall*.

### S1. Signing in is buried and has no home
- Sign-in is a button in the 4th group of the Overlay tab, below 215 words of
  settings (`main-overlay-scle.png`, `words: 215`). A player who wants ASOP has
  to know it is there.
- The device-code dialog (`dialog-asop-sign-in.png`) is good: one code, one
  action. Keep its flow; give it a front door.

### S1. Overlay text fails contrast over bright scenes
The drawer paints `#0d1826` at alpha 184/255 over the game. Over sunlit snow:

| Text | Ratio over snow | AA (4.5:1) |
|---|---|---|
| Body `#d8e8f0` | 5.93 | pass |
| Secondary `#6FB5D0` (counts, placeholders, "Not updated since") | 3.26 | **fail** |
| Accent `#4FD7E8` (titles, buttons) | 4.33 | **fail** for text under 18.66 px bold |

Over space and hangar all pass (see `evidence/before/contrast-overlay.txt`).

### S2. Dense, small, equal-weight text in the overlay
- Events ready (`overlay-events-ready.png`): the card, the list and the
  details all use the same 12 px text; the details repeat the card; three rows
  of buttons sit at the bottom far from the event they act on. 46 words to
  answer "when is my op and where do I go".
- 8 of 9 controls in that view are under 24 logical px tall (WCAG 2.5.8 target
  size). Across the main window, 168 controls per profile are under 24 px.
- Smallest text: 10 physical px at 1080p (Config, Enhancements, Log tabs);
  15 px at 4K/150%. Nothing scales the overlay for a 4K monitor beyond
  Windows' own factor.

### S2. Empty, error and stale states are weak signals
- Signed out / needs permission / offline (`overlay-events-signed_out.png`,
  `...needs_permission.png`, `...offline.png`): one line of body text in the
  middle of a 756 px panel, its only button 280 px away at the bottom.
  Nothing tells them apart at a glance (same colour, same weight, no icon).
- Stale (`overlay-events-stale.png`): "Not updated since 18:51." in the small
  secondary colour, the one that fails contrast over snow. The data under it
  looks as current as fresh data.
- Loading (`overlay-events-loading.png`): three words, no progress shape.

### S2. Too many accents, no hierarchy in the main window
- Five filled buttons in four colours on one toolbar (Apply red, Editor/Help/
  Tutorial/Overlay cyan, More grey) (`main-string-editor-scle.png`). The red
  reads as an error, not "apply".
- Nine tabs of equal weight; About, FAQ and Legal sit beside the work tabs.
- Four themes (SCLE, ODW, Dark, Light) with different accents; the Light
  theme's tagline is 4.46:1 (fails AA by a hair) and its title 3.43:1.
- Donation and studio logos take 70 px of every screen
  (`main-overlay-scle.png` footer).

### S3. Keyboard and names
- The drawer is deliberately `NoFocus` (in game, F is held to move the mouse
  and a focused field filled with "ffff", #523). That is right for the
  overlay and is kept. The main window, which has no such constraint, has
  1 to 8 interactive widgets per screen with no accessible name, visible text
  or tooltip (`unnamed` in `metrics.json`: String Editor 6, Enhancements 8,
  Overlay 5).
- Tab order follows build order; nothing marks a "start here" control.

### Kept on purpose (works well today)
- Click-through and pass-through while aiming, `NoFocus` drawer, hotkey via
  `RegisterHotKey` only: the anti-cheat and focus rules in `src/gui/CLAUDE.md`.
- The alert banner (`overlay-alert-banner.png`): one line, large, centred,
  8 s. Its logic is not touched by the redesign.
- The device-code sign-in.

## Counts by profile

| Profile | Captures | Smallest text (physical px) | Controls under 24 px (SCLE + overlay) |
|---|---|---|---|
| 1080p 100% | 47 | 10.0 | 168 |
| 1440p 125% | 47 | 12.5 | 168 |
| 4K 150% | 47 | 15.0 | 168 |
| 4K 150% max | 47 | 15.0 | 168 |
