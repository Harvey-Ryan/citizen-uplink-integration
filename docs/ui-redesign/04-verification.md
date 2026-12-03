# Verification: the redesign (after) against 3.0.1-asop.2 (before)

What was checked, how, the exact commands, and the results, so anyone can
run it again and get the same numbers. Before = `main` e312acc, captured
for `01-audit.md`. After = branch `ui/redesign`.

The evidence (every screenshot, manifest, audit report and test log) is on
the orphan branch **`ui/evidence`**, one commit, with an index in its
`README.md`:
<https://github.com/Harvey-Ryan/smart-citizen-ASOP/tree/ui/evidence>. Every
pull request that touches the UI also runs `.github/workflows/ui-evidence.yml`
and uploads the same kind of evidence as an artifact (see "CI" below).

## The substitutes, stated plainly

The app is PyQt6. Playwright and axe-core drive browser pages and cannot
attach to a Qt app. Each check below names the tool it stands in for and
what it does instead.

| Asked for | What runs instead | What it does | What it cannot do |
|---|---|---|---|
| Playwright screenshots | `tools/ui_audit/capture_redesign.py` (after), `capture_current.py` (before) | Builds the real `MainWindow` (`tests/gui_window.py`) and the real overlay `BlueprintDrawer`, feeds them the fixture JSON in `tests/fixtures/asop/home/` through the real parsers (`tools/ui_audit/home_fixtures.py`), and saves `QWidget.grab()` on Qt's offscreen platform at four screen profiles | Show the overlay over a running game. It is drawn over three backdrop colours instead (`tools/ui_audit/contrast.py`: space, hangar, sunlit snow) |
| axe-core | `tools/ui_audit/a11y_audit.py` | Reads each widget's accessible name and role the way Qt's accessibility layer works them out (what a screen reader hears), and the Tab order, and applies axe-style rules: `name`, `focusable`, `target-size`, `text-size`, `scrollable-region`, `focus-order`, `overlay-focus`, `duplicate-name`. Each finding is serious, moderate or minor | Run a real screen reader. PyQt6 6.12 has no `QAccessible` binding, so the name is computed by the same precedence Qt uses (accessibleName, text, buddy label, placeholder, tooltip) |
| axe color-contrast | `tools/ui_audit/contrast_audit.py` | Measures the pixels each text widget really draws in the screenshot: background = the commonest colour in its on-screen box, text = the pixel furthest from it in luminance, WCAG 2.x ratio. 4.5:1 for text, 3:1 at 24 px and up. Also every design-token pair (text 4.5:1, borders and focus ring 3:1) and the overlay surface over each backdrop | Judge text drawn over a picture (there is none on the new screens). Widgets scrolled mostly out of view are left out (counted in each report) |
| Keyboard-only test | `tests/test_ui_keyboard_walk.py` | Drives the real window with key presses only (`QTest.keyClick`) and records each step's focus | Press "Sign in" (it would start a real device-code sign-in); it checks the button is reachable and named |
| Playwright visual regression | `tests/test_ui_visual.py` | Draws each fixture state at a fixed size, DPR 1, font pinned to a bundled, renamed copy of Inter 4.0 (`tests/fixtures/fonts/`), and compares it with a baseline PNG in `tests/fixtures/ui_baselines/` (per channel 40 levels, at most 0.3% of pixels beyond). A failure writes the new picture and a diff | Compare on Windows: the baselines are Linux-rendered, so the test runs on Linux only (CI: ubuntu). Windows screenshots are captured for people to look at |
| Permission matrix | `tests/test_permission_matrix.py` | Every tier (manager, creator, viewer, member, outsider) against every panel and action, from the fixture `me_*.json` | |

Fonts: the captures map Segoe UI to an installed Inter (`fonts-inter` in CI).
The visual test doesn't rely on that: it loads Inter 4.0 from
`tests/fixtures/fonts/`, renamed "Inter UI Test" so no installed Inter of
another version (Ubuntu's is 4.1, which moved enough glyph edges to fail
every picture) can take its place, and substitutes it for every family.
Text rendering is pinned too: `tests/fixtures/fonts/fonts.conf` (set as
`FONTCONFIG_FILE` by `tests/conftest.py` and the CI job) draws text unhinted
and in grayscale. Ubuntu's defaults hint slightly and use RGB subpixels,
which alone failed every picture on CI. The few symbols Inter lacks (the
state glyphs ⏱ ⏻ ▣ and five others) come from a bundled subset of GNU
Unifont (OFL 1.1, renamed "UI Test Symbols"), not from whichever fallback
font a machine has. Windows draws
with Segoe UI; the Windows CI job's captures show that.

Profiles (`tools/ui_audit/profiles.py`): 1080p at 100%, 1440p at 125%, 4K at
150%, 4K at 150% maximised. "Physical px" below is the logical size times
the profile's scale, what that screen shows.

## Commands

From the repository root, on Linux (the `shims` folder stands in for
`winreg`; on Windows leave `PYTHONPATH` out):

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH=tools/ui_audit/shims
pip install -r requirements-dev.txt numpy pillow      # numpy/Pillow: the audit tools only

# Captures, one process per profile (Qt reads the screen at start)
python tools/ui_audit/run_capture.py evidence/after capture_redesign.py
# (before: on main e312acc) python tools/ui_audit/run_capture.py evidence/before

# Audits
python tools/ui_audit/a11y_audit.py evidence/after evidence/reports/a11y --label after
python tools/ui_audit/a11y_audit.py evidence/before evidence/reports/a11y --label before
python tools/ui_audit/contrast_audit.py evidence/after evidence/reports/contrast
python tools/ui_audit/metrics.py evidence/after > evidence/reports/metrics/metrics-after.json

# Tests
python -m pytest -q tests/test_ui_tokens.py tests/test_ui_components.py tests/test_ui_a11y.py \
  tests/test_ui_visual.py tests/test_permission_matrix.py tests/test_login_view.py \
  tests/test_login_flow.py tests/test_shell_navigation.py tests/test_home_view.py \
  tests/test_home_model.py tests/test_home_feed.py
UI_FOCUS_LOG=evidence/reports/keyboard-walk.txt python -m pytest -q tests/test_ui_keyboard_walk.py
UPDATE_UI_BASELINES=1 python -m pytest -q tests/test_ui_visual.py   # only to accept a new look
python -m pytest -q -n 4 -rfE tests/                                 # the full suite
```

## Results

### Accessibility (axe-core substitute): zero serious on the new screens

Serious / moderate / minor findings over the whole capture set. After has
123 captures per profile (every Login, Home, Account and drawer state, in
Dark and Light, key screens in SCLE, and every Tools tab); before had 47.

| Profile | Set | Captures | New screens | Overlay drawer Home | Pre-existing (Tools, status bar, drawer tabs, dialogs) |
|---|---|---:|---|---|---|
| 1080p | before | 47 | (did not exist) | (did not exist) | 512 / 1292 / 20 |
| 1080p | after | 123 | **0** / 0 / 40 | **0** / 0 / 0 | 291 / 869 / 12 |
| 1440p | after | 123 | **0** / 0 / 40 | **0** / 0 / 0 | 291 / 869 / 12 |
| 4K | after | 123 | **0** / 0 / 40 | **0** / 0 / 0 | 288 / 869 / 12 |
| 4K max | after | 123 | **0** / 0 / 40 | **0** / 0 / 0 | 288 / 869 / 12 |

(Before is the same at every profile.) The 40 minor findings are one rule,
`duplicate-name`: on Tools captures the rail's "Overlay" and "Help" share
their names with the old toolbar's Overlay and Help buttons. The
pre-existing count falls because the after set has fewer Tools captures
(no Simple view) and the old Events page (3 `overlay-focus` serious) is gone
from the drawer's first section. Tools itself is unchanged inside, like for
like (Dark, 1080p, serious / moderate / minor):

| Tab | Before | After |
|---|---|---|
| String Editor | 24 / 38 / 0 | 27 / 37 / 2 |
| Config | 26 / 64 / 2 | 26 / 62 / 4 |
| Enhancements | 46 / 106 / 4 | 45 / 106 / 6 |
| Blueprint Tracker | 6 / 25 / 0 | 6 / 25 / 2 |
| Overlay | 21 / 54 / 0 | 20 / 55 / 3 |
| Log | 5 / 22 / 0 | 5 / 21 / 2 |
| About, FAQ, Legal | 1 / 16 / 0 each | 1 / 16 / 2 each |

(The String Editor's three extra serious findings: its table's filter header
row is drawn in the after capture and has no name and takes no focus (2),
and one Tab step goes from "Copy Filtered" into the String Editor panel out
of reading order (1). Its two filter combo boxes are small targets in both;
they now have names. The extra minor findings are the duplicate names above.
`filter_header.py` and `string_table_model.py` are unchanged since e312acc.)

The same rules run as tests on the live window (`tests/test_ui_a11y.py`,
46 tests): every Login state, every Home state of spec §5, every Account
state, the collapsed rail and the drawer's Home in every state must have
no serious finding. The rules are tested on hand-made rows first, so a rule
that stopped finding anything fails too.

### Text size, targets and names

| Profile | Group | Smallest text, physical px | Targets under 24 px | Unnamed controls |
|---|---|---:|---:|---:|
| 1080p | before, whole app | 10.0 | 389 | 87 |
| 1080p | after, new screens | 13.0 | 0 | 0 |
| 1080p | after, drawer Home | 13.0 | 0 | 0 |
| 1080p | after, pre-existing | 10.0 | 224 | 49 |
| 1440p | before, whole app | 12.5 | 389 | 87 |
| 1440p | after, new screens and drawer Home | 16.2 | 0 | 0 |
| 4K | before, whole app | 15.0 | 389 | 87 |
| 4K | after, new screens and drawer Home | 19.5 | 0 | 0 |

### WCAG AA contrast

Rendered pixels (after), text widgets measured / below their minimum / lowest ratio:

| Profile | New screens | Overlay drawer Home (over space, hangar and snow) | Pre-existing |
|---|---|---|---|
| 1080p | 1629 / **0** / 5.31 | 969 / **0** / 4.76 | 526 / 94 / 1.26 |
| 1440p | 1645 / **0** / 5.31 | 981 / **0** / 4.76 | 593 / 107 / 1.26 |
| 4K | 1653 / **0** / 5.31 | 981 / **0** / 4.76 | 607 / 110 / 1.26 |
| 4K max | 1653 / **0** / 5.31 | 981 / **0** / 4.76 | 629 / 115 / 1.26 |

Design tokens: 50 pairs, 0 below their minimum (`contrast-tokens.txt`),
including the overlay surface at 90% over each backdrop. Every pair below
its minimum is listed by widget in `contrast-after-<profile>.txt`; all of
them are in the pre-existing Tools tabs. The before set's manifests have no
widget positions, so its contrast was measured on the overlay backdrops only
(`before/contrast-overlay.txt`, from the audit).

### Keyboard only

`tests/test_ui_keyboard_walk.py`, 11 tests. Its focus log is
`reports/keyboard-walk.txt` in the evidence. It shows:

- Signed out, the window opens on Login with focus on "Sign in with ASOP",
  its focus ring showing before any key is pressed (and again on "Open
  ASOP again" once a code shows); a mouse click shows no ring.
  Tab reaches "Use offline tools" and comes back round. Enter on it opens
  Tools.
- Ctrl+1..4 open Home, Tools, Overlay (Tools on its Overlay tab) and
  Account, and focus always lands on a named control. Up and Down walk the
  rail (stopping at the ends), and Enter opens the item.
- On Home (T5 officer) Tab goes rail, then each panel's rows, then its
  action, in reading order: all 11 stops, each named and each showing the
  focus ring. Tab and Shift+Tab both come back round, Shift+Tab exactly in
  reverse, so there is no trap.
- Esc on Login while waiting cancels the sign-in. Esc elsewhere changes no
  page, and Ctrl+1..4 are off on Login.
- Signed in, the window opens on Home.

A control proves the ring check sees no ring where none is drawn.

### Visual regression

`tests/test_ui_visual.py`: 8 Login states plus Light idle, 15 Home states
plus Light T5, and 11 drawer Home states plus Light T5. That is 37
baselines (1.6 MB), plus a control proving a changed patch fails and writes
its diff.

### Test results

| Run | Result |
|---|---|
| UI tests (tokens, components, a11y, visual, permission matrix, login view and flow, shell, home view, model and feed) | 505 passed |
| Keyboard walk | 11 passed |
| `tests/test_permission_matrix.py` alone | 87 passed |
| Full suite, `ui/redesign` | 4717 passed, 349 skipped, 277 failed, 700 errors |
| Full suite, `ui/redesign-base` | 4211 passed, 349 skipped, 277 failed, 700 errors |
| Failing or erroring tests in `ui/redesign` that pass on `ui/redesign-base` | **none** (the 977 failing and erroring test IDs are the same set in both) |

The full suite runs on Linux here. Many of its Windows-only tests (the
registry, the installer, junctions) fail or error on Linux in both
branches alike, which is why the comparison is by test ID.
`reports/tests/full-suite-compare.txt` lists both sets.

## Fixed during verification

All small, inside the new UI files:

- Home's Tab order put each panel's footer before its rows: it now follows
  reading order (`home_view._order_tabs`).
- Each panel's action and footer said only "Open ASOP" or "Refresh"; they
  now name their panel ("Open ASOP, Events").
- A stale Home with no rows showed two Refresh buttons.
- A loading Home stacked below 1200 px could not be scrolled from the
  keyboard: the scroll area takes focus while nothing inside can.
- After Ctrl+4 to a page with nothing to focus, focus sat on the page's
  unnamed frame. The current rail item now takes it (`AppShell._keep_focus_named`).
- The focus Login puts on its primary button when it opens (and after each
  state change) showed no ring until the first Tab. It now shows the ring
  at once, as spec §7 and WCAG 2.4.7 ask; a mouse click still shows none
  (`LoginView._focus_primary`).

## Known limits and open points

- No real screen reader was run. The names are what Qt would expose; the
  Windows run should be checked once with Narrator.
- The overlay is checked over three backdrop colours, not a running game.
- Visual baselines are Linux-rendered. A Windows-only look change is caught
  by people looking at the Windows captures, not by the test.
- Before and after are not the same screen sets (the old app had no Login,
  Home or Account), so the before figures are for the whole old app.

## CI

`.github/workflows/ui-evidence.yml` runs on every pull request that touches
`src/gui/**`, `languages/**`, `tools/ui_audit/**` or `tests/test_ui_*`:

- **ubuntu** (pinned to 24.04, where the baselines were drawn: Qt uses the
  system FreeType, and 26.04's draws glyph edges differently) runs the UI tests and the keyboard walk with `fonts-inter`,
  then the capture, a11y and contrast audits. It uploads
  `ui-evidence-linux-<sha>`: visual diffs on failure, the focus log, test
  logs, captures and reports.
- **windows-latest** captures every profile with Windows fonts and uploads
  `ui-evidence-windows-<sha>`. It does no baseline comparison.

The existing workflows are untouched.
