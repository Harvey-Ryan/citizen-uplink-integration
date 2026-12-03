# Spec: in-game overlay tabs (Events, Loot, Trades, Jobs)

Status: v1, 2026-12-03. Source of truth for the tab branches, the ASOP server
PRs and the reviewer agent. Anything a branch does that this spec does not say
is a deviation: stop, a second agent corroborates, then Ryan (standing rule).
Builds on `docs/ui-redesign/03-spec.md` (tokens, 8 components, §5 states,
tiers); that spec still holds where this one is silent.

Discovery and write approval: Ryan's doc "Overlay tabs: discovery and write
list" (https://claude.ai/artifact/BZJXux9124RqpwL9mHpbRT). Evidence: every
request to asop.f919.org 2026-11-26..12-03 (68 sessions: Events 45, Loot 31,
Marketplace 6, Jobs 4). Marketplace ships as **Trades**.

## 1. Questions each tab answers (and nothing else)

| Tab | Questions (order = order on screen) |
|---|---|
| Events | 1 When is my next op, has it started? 2 Am I in, as what (role, maybe, waitlist place)? 3 Where do we meet, what is the objective? 4 Which roles have room? |
| Loot | 1 Is it my turn to pick, what is left? 2 Did I win anything this week? 3 What dropped in my op, who got it? 4 Officers: what is not delivered, to whom? |
| Trades | 1 Does anyone want to buy what I listed? 2 Did anyone reply? 3 What happened to the trades I asked for? |
| Jobs | 1 What open jobs can I take now? 2 Posters: who took my job, is it full? 3 Which jobs am I crewing, still on? |

Everything else is one quiet "Open on ASOP" link per tab (webUrl). Cut:
DKP, auctions, loot admin/rolls, listing browse/search, inventory, UEX,
job posting/editing, event creation/templates/shares/AAR, trade messages.

## 2. Contract (one read per area, shared with the website)

Canonical file: ASOP_Terminal `packages/shared/openapi/desktop-tabs.json`
(JSON, so neither side needs a YAML parser). A pinned copy lives here at
`docs/overlay-tabs/desktop-tabs.json`
with its examples in `tests/fixtures/asop/tabs/*.json` (copied from
ASOP_Terminal `packages/shared/openapi/examples/`, which its own tests
validate against the schema). `tests/test_tabs_contract.py` validates the
examples against the pinned schema and parses each through the app's parser.

| Tab | Overlay GET | Website GET | Scope | App parser |
|---|---|---|---|---|
| Events | `/api/desktop/events` (exists, schema `EventsTab`) | website's own list (same `desktopEventsFor` rules, already tested) | `events:read` | `asop_events.parse_events` (exists) |
| Loot | `/api/desktop/loot` | `/api/me/glance/loot` | `loot:read` | `asop_tabs.parse_loot_tab` |
| Trades | `/api/desktop/trades` | `/api/me/glance/trades` | `market:read` (new) | `asop_tabs.parse_trades_tab` |
| Jobs | `/api/desktop/jobs` | `/api/me/glance/jobs` | `jobs:read` (new) | `asop_tabs.parse_jobs_tab` |

"Used by both web and overlay" means one server function per area that
both clients' data comes from, as Events already does (`desktopEventsFor`,
tested against the website's list in `desktopEvents.test.ts`). For Loot,
Trades and Jobs the glance is built in `apps/api/src/lib/desktopTabs/<area>.ts`;
the website routes that answer the same questions (`loot/my-picks` snake
part, the trade pending/unread counts, jobs `view=mine`) are refactored to
call the same functions, and API tests assert their overlapping fields are
equal for every tier fixture. Website behaviour and badge numbers do not
change. The `/api/me/glance/<area>` mount serves the identical body to the
cookie session; the API test calls both mounts and asserts byte-equal JSON.

Access per area (the website's own rules, not new ones): Loot rows follow
the website's event-loot rule (loot viewers, the current picker, confirmed
attendees; `loot.ts` GET event loot) plus `lootEnabled`; Trades = buyer or
seller only, signed in, no role or module check (as `marketplace.ts`), so
Trades has no locked state; Jobs = `assertEventViewer` + `jobsEnabled` per
server, `jobVisibleTo`. `GET /me` `access[].modules` gains `jobs` and
`market` (additive) so the app can show "Job Board is off in Fleet 919".

Server flag: `DESKTOP_TABS=on`; otherwise those three routes (and both
mounts) answer 404 `{code:"not_enabled"}`. The app then **hides** that tab
(no new state) and asks again on the next `/me` refresh (600 s).

Polling (only while the tab or its drawer section is visible; paused
otherwise, as Home): Loot 30 s while a draft has `myTurn` or
`picksBeforeMe <= 2`, else 120 s; Trades 60 s; Jobs 120 s; Events 60 s
(existing). Alert logic and the alerts stream are not touched.

## 3. Writes (approved by Ryan 2026-12-03: W1, W2, audit log)

| # | Action | Route | Scope |
|---|---|---|---|
| W1 | Take / leave a job | `POST /api/desktop/guilds/{g}/jobs/{id}/take`, `/leave` | `jobs:write` |
| W2 | Pick an item for myself on my snake-draft turn | `POST /api/desktop/guilds/{g}/loot/sessions/{s}/pick {itemId}` | `loot:write` |
| A | Audit row for every desktop write attempt | `DesktopActionLog` (server) | n/a |

Also approved: the existing `events:write` sign-up routes write audit rows
(no behaviour change).

Rules (server): each desktop write route goes through
`apps/api/src/lib/desktopWrites.ts`, which calls the shared write function
and maps its result to the contract's `code`s (the website's handlers answer
plain 403/409 without codes). W1 uses the website's take/leave code with the
job row held. W2 does NOT reuse the website's assign handler as it is: that
handler never checks that `itemId` belongs to the session or is still
unassigned, so a picker on their turn can take an item someone already won
(`loot.ts` POST .../assign, both event and standalone; pre-existing website
bug). W2 uses a new `assignDraftPick(sessionId, itemId, userId)` that holds
the session row (`FOR UPDATE`) and checks: OPEN SNAKE_DRAFT, the reader is
the current picker, the item is in this session and unassigned; the website
handlers are changed to call the same checks for non-managers (separate,
flagged fix PR, see §6). `Idempotency-Key` header required, a repeat
within 24 h answers the stored result; at most 10 writes a minute per token
(429 `rate_limited`); one `DesktopActionLog` row per attempt (discordId,
tokenId, action, targetType, targetId, guildId, result, httpStatus, ref,
idempotencyKey, storedResponse, createdAt; unique on tokenId +
idempotencyKey), kept 90 days, in Your data export and delete, listed on the
Desktop apps page ("Recent actions from your apps"). Account delete removes
the person's rows (they hold nothing others rely on); `myData.test.ts`
covers both. Writes are not behind
`DESKTOP_TABS` alone: also `DESKTOP_WRITES=on` (default off).

Rules (app): **confirmation step.** A write button becomes a confirm row
naming the target ("Take *Haul to Area18* for Fleet 919?" / "Pick *P4-AR
Rifle*?") with Confirm (primary) and Cancel. The drawer never takes keyboard
focus (#523), so in the overlay a confirm row is click-only: no key confirms
or cancels it (tested). It lapses after 10 s (holding F first takes time). A confirm row never
gets initial focus, and no tab opens with focus on Take or Pick. In game, where the drawer
never takes keyboard focus, the player clicks (hold F, as for every drawer
control). Result: success shows the server's `auditRef` in the toast
("Taken. Ref 7KQ2"); a refusal shows the server's error in words, then the
tab refetches. Writes go out with a fresh Idempotency-Key per confirm.

Never: a write without its scope (needs-scope state names it: "Sign in again
to take jobs from the overlay"), a write fired by a hotkey alone, or any
write in W3-W6 (mark delivered, accept/decline trades, trade messages, close
job), which stay on the website.

## 4. Design (redesign design system, unchanged tokens)

Every tab is a drawer section (`SECTION_ICONS`: home, events, loot, trades,
jobs, then blueprints, minerals, crafting). v1 tabs live in the drawer only;
the main window's Home keeps its three panels. Each tab page = one `Panel` per question group,
built only from §4 components (Panel, ListRow, Badge, StateMessage,
FreshnessLine, Skeleton, Button), compact density, `in_overlay=True`.

Glanceable rules: the first question's answer is the top row, readable in
under 2 s; ≤3 rows per panel (compact), "+N more" opens ASOP; status by
glyph + word ("Your turn", "You", "Not delivered", "2/4", "Pending"), never by
colour alone; times relative ("in 20 min", "3 h ago").

| Tab | Panels (top to bottom) |
|---|---|
| Events | Existing EventsPage rebuilt on §4 components: Next op card (countdown, my status badge, muster point, objective), Roles with room, Sign-up actions (existing logic, unchanged). |
| Loot | Your turn (drafts; myTurn first with "Your turn" badge; items left; W2 Pick per item behind confirm) · Your wins (7 days) · Last op (rows: item, winner, "You") · Not delivered (only when canSeeUndelivered). |
| Trades | Requests on your listings (Pending first, unread badge) · Your requests (status badge). Footer: Open trades on ASOP. |
| Jobs | Open jobs you can take (kind glyph, title, reward, where, "1/3"; W1 Take behind confirm) · Your jobs (crew names, fill) · Crewing (W1 Leave behind confirm). |

States: exactly the redesign §5 vocabulary (`asop_home` states), per panel:
loading, empty (tab-specific line), error, stale (Loot 5 min, Trades 5 min,
Jobs 10 min, Events 5 min), expired, locked (T1/T2: names the role that
unlocks it), needs_scope, offline (FreshnessLine "Offline: showing 18:51"
when the last fetch failed and a cached answer exists). Every tab shows a
FreshnessLine under its first panel title.

Hotkeys: each tab gets its own global hotkey, set on the Overlay tab
("Tab hotkeys"), stored as `sco/tab_hotkey/<tab>` (QKeySequence portable
text, "" = none). Defaults: none, like the drawer hotkey (Ctrl+Alt+digit is
AltGr+digit on many European layouts, which types @ and #, so a default
would swallow those characters everywhere). The Overlay tab offers each
unset tab hotkey with a "Set" button and suggests F-key-free chords. Pressing a tab's hotkey opens the
drawer on that tab, or closes the drawer if that tab is already open. They
use the same `GlobalHotkey` mechanism as the drawer hotkey (RegisterHotKey,
plus key checks while the game is in front; the game still receives the
keys). A clash with the drawer hotkey or another tab's is refused in the
setting. The drawer hotkey still opens the last tab.

Keyboard: drawer controls stay `NoFocus` (#523: the drawer must never take
the game's keyboard), so in game "works by keyboard" means the hotkeys open
and close every tab and every answer is readable with no further input.
Writes need a click (hold F) by design: no write from a key alone. In the
Overlay settings (main window) every new control is keyboard-operable with
visible focus.

## 5. Telemetry (opt-in, local; upload NOT approved)

Off by default; Overlay tab switch "Count how I use the overlay tabs (stays
on this PC)". Stored in `{user_data_root}\logs\tab_usage.jsonl`, one line per
event: `tab_open {tab, via: hotkey|click|drawer_hotkey, game_foreground}`,
`tab_close {tab, seconds}`, `write {action, result}` (no ids, no names),
`game_focus_lost {}` (StarCitizen.exe was foreground and stops being so:
an alt-tab), `session {minutes_in_game}`. Overlay tab button "Export usage
summary" writes a CSV of per-day counts: tab opens by tab and source, opens
while the game was in front, "alt-tabs avoided" = opens while the game was
in front with no `game_focus_lost` in the next 60 s, and alt-tabs per hour
in game (compare the first week with tabs off, `tabs_enabled=false`, against
later weeks). Nothing is sent anywhere; the task script asks members to
attach their CSV. Automatic upload of aggregate counts is an open question
for Ryan (it would be a new write).

## 6. Code seams (parallel branches must not collide)

| Branch | Owns |
|---|---|
| `tabs/base` | this spec, pinned OpenAPI + fixtures, `src/utils/asop_tabs.py` (Qt-free: parsers, tab rows, per-panel state via `asop_home.panel_state`, poll rules), `src/gui/tab_page.py` (TabPage base: panels, freshness, states, confirm row), `SECTION_ICONS` entries + icons for loot/trades/jobs, tab hotkeys (`settings.py` keys, `ScoOverlay.set_tab_hotkeys`, Overlay tab UI), `src/utils/tab_usage.py` telemetry, `tests/test_tabs_contract.py`, `tests/test_tab_page.py`, `tests/test_tab_hotkeys.py` |
| `tabs/loot` | `src/gui/tab_loot.py`, Loot rows/state in `asop_tabs.py` (`loot_*` functions only), W2 client, `tests/test_tab_loot*.py` |
| `tabs/trades` | `src/gui/tab_trades.py`, `trades_*` in `asop_tabs.py`, `tests/test_tab_trades*.py` |
| `tabs/jobs` | `src/gui/tab_jobs.py`, `jobs_*` in `asop_tabs.py`, W1 client, `tests/test_tab_jobs*.py` |
| `tabs/events` | `src/gui/sco_events_page.py` rebuilt on §4 components (behaviour, RSVP logic and `asop_events.py` unchanged), `tests/test_tab_events*.py` |
| ASOP `fix/loot-pick-guard` | website security fix: assign checks item in session + unassigned under the session lock; tests. Own PR (not flagged: it is a fix). |
| ASOP `feat/desktop-tabs-read` | OpenAPI file + examples, `lib/desktopTabs/*`, `/api/desktop/{loot,trades,jobs}`, `/api/me/glance/*`, scopes `market:read` `jobs:read`, `/me` modules jobs+market, `DESKTOP_TABS` flag, website refactor to shared functions, ajv devDependency, contract tests, feature note `docs/features/desktop/overlay-tabs.md`. Label `scope-override`. |
| ASOP `feat/desktop-tabs-writes` | W1, W2 routes, scopes `jobs:write` `loot:write`, `DesktopActionLog` model + idempotency, audit on `events:write`, Your data, `DESKTOP_WRITES` flag, Desktop apps page list. Labels `scope-override`. Based on the read branch. |
| `tabs/overlay` | integration: merges, `ui.json` translations, permission matrix, visual baselines, verification, evidence; the only branch with a PR |

UI strings: each branch adds one top-level block at the end of
`languages/english/ui.json`: `tabs` (base), `tab_loot`, `tab_trades`,
`tab_jobs`, `tab_events`.

Not touched (flag if a branch needs to): `app_updater.py`, `update_feed.py`,
release workflows, `asop_alerts.py` / `AlertBanner` behaviour, blueprint
sync, scan decoder, presence heartbeat.

## 7. Acceptance criteria (reviewer checks each branch)

- Answers only its §1 questions, in that order; top answer is the first row.
- Built only from §4 components and tokens (no raw colours/sizes; reviewer greps).
- Every §4 state reachable from fixtures; screenshot fixtures for each at
  1080p/1440p@125%/4K@150%, dark/light, over hangar/snow/space backdrops.
- Tier filtering per redesign §1.2 (T0..T5) with a permission-matrix test
  (tier x tab x scope x module switch x DESKTOP_TABS flag).
- Keyboard: tab hotkey opens it; focus order = reading order; Enter/Esc on
  confirm rows; every control named for accessibility.
- Writes (Loot, Jobs): confirm row, scope check, idempotency key, auditRef
  shown, refusal text shown, no write from a hotkey.
- `pytest tests/` passes; no new dependency in `requirements.txt`. Dev/test
  only: `jsonschema` in `requirements-dev.txt` (app) and `ajv` +
  `ajv-formats` as devDependencies (API) for the contract tests (flagged,
  corroborated in §10).

## 8. Verification (integration branch)

Permission-matrix and contract tests (both repos); Qt accessibility and
contrast checks (`tools/ui_audit`); fixture screenshot regression
(`tests/test_ui_visual.py` pattern, bundled fonts, Ubuntu 24.04 baselines);
frame-time: `tools/frametime/measure.ps1` (PresentMon) run on Ryan's Windows
PC with the game: overlay off / on with drawer closed / each tab open, 60 s
each, reporting mean and 99th percentile frame time. The cloud cannot run the
game; until Ryan's run, the evidence pack says so and reports the app's own
CPU per poll and paint time measured offscreen as the substitute.
Evidence pack: orphan branch `tabs/evidence` + `/mnt/project-files/overlay-tabs/`.

## 9. Validation

`docs/overlay-tabs/task-script.md`: an in-game task script for org members
(one question per tab, timed, "did you alt-tab?"), plus the telemetry export.

## 10. Spec review log

Second-agent review, 2026-12-03 (independent read of Ryan's ask, the usage
evidence and both codebases). Verdicts:
1. Marketplace ships as Trades: agreed. Evidence is thin on both sides (6 of
   68 sessions; badge polling shows open tabs, not interest), so Trades is the
   smallest tab and is built last; Ryan is told it is a rename.
2. Events "used by both": agreed via shared server rules, provided the
   contract carries the Events schema (now `EventsTab`) so contract tests run.
   Same pattern adopted for Loot/Trades/Jobs instead of repointing website
   pollers, which would have changed badge numbers.
3. Drawer only: agreed. "Works by keyboard" in game = hotkeys (drawer stays
   NoFocus per #523).
4. Telemetry local: agreed; upload goes to Ryan as an open question.
Also fixed from the review: W2 pick guard (pre-existing website bug), event
draft rounds (always 2), hotkey defaults (none; AltGr clash), Loot/Trades
access rules matched to the website, `/me` modules for jobs and market, error
code mapping layer, idempotency storage and Your data, alerts stream left
untouched, dev-only validator dependencies, ASOP_Terminal branch plan.

Tab reviews, 2026-12-03 (one reviewer agent per tab against §7). Agreed
deviations, now part of this spec:
- No toast component: a write result is a ListRow at the top of the tab for
  8 s ("Taken. Ref …"). Glyphs sit inside badge text ("▶ Your turn").
- The contract has no tab-wide webUrl: "Open on ASOP" and "+N more" use the
  panel's first row link (Trades: `/dashboard/servers/<g>/marketplace`;
  Loot: the event or session loot page), else the dashboard.
- App writes build their path from escaped ids and never follow a path the
  server sends (`pickPath` is checked equal in tests only).
- A tab ASOP answers 404 `not_enabled` for is hidden through one drawer call,
  `set_tab_server_off(tab, off)`; the settings cannot show it again.
- Events: other events reached with Earlier/Later under Next op ("Op n of N");
  roles paged three at a time with steppers (own role first, then open), so
  every role stays pickable in game; the tab reopens on the next op. Host and
  yes/maybe counts dropped (not in §1). Sign-ups keep one click (existing
  `events:write`; confirm rows are for W1/W2 only).
- Trades: unread or Pending beyond the rows shown is a note ("2 more unread
  on ASOP"), since the summary counts aren't rows.
- Jobs: "Open jobs you can take" lists only jobs with `canTake` (ASOP sends
  only those). A write refused as not enabled (`DESKTOP_WRITES` off) drops
  the Take/Leave actions like a missing write scope.
- Refusals with no `code` show ASOP's own words (4xx); a timeout says it is
  checking again, since the write may have landed.

Verification pass, 2026-12-03 (§8; evidence pack `overlay-tabs/`). Changes
made, each inside the design system's tokens:
- Compact rows with two or more badges fold their meta text into the start
  of the secondary line (`TabPage.FOLD_META`), so a row fits the 320 px
  drawer in English (Loot, Trades and Jobs rows were up to 87 px wider).
  Events keeps its meta (the countdown) where it was.
- The result line and the quiet "Open on ASOP" footer sit outside the
  panels, straight on the see-through drawer; they now take the panel
  surface and border (`qss.py`), since in the Light theme their text fell
  to 1.05–2.39:1 and the Dark accent over snow to 3.47:1.
- Loot: a pick refused as `not_enabled` drops Pick until the next `/me`
  read or a new sign-in and says "Picking from the overlay is switched off
  on ASOP" (not "Sign in again"), as Jobs already did.
Fixed after the verification pass (`f1a6a86`): translations and the
Windows font were wider than the drawer in some states (Russian up to
47 px). Rows, buttons and badges now cut their text with "…" and a tooltip
instead of widening the drawer; every state fits with type 35% larger
(`test_every_tab_state_fits_the_drawer_in_a_wider_font`), and no state
overflows in German, Russian, Turkish, French or Japanese.
Open findings for Ryan (not changed: each needs a design call):
- The tab hotkey boxes (`HotkeyEdit`, shared with the drawer hotkey since
  #523) take a bare Tab as a key, so Tab cannot leave them (WCAG 2.1.2).
  A bare Tab is never a valid hotkey; letting it move focus changes #523's
  behaviour, so it is a strict xfail in `tests/test_tabs_a11y.py`.
- The new Overlay tabs box in Tools > Overlay keeps the Tools tabs' style
  (23 px controls, 12 px text), under the redesign's 24/32 px targets, as
  does the drawer hotkey box beside it.
