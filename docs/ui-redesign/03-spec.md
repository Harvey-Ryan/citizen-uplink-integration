# Spec: ASOP Overlay, glanceable redesign

Status: v1, 2026-12-03. Source of truth for the build branches and the
reviewer. Anything a branch does that this spec does not say is a deviation
and goes through Ryan's rule (stop, second agent corroborates, then Ryan).

## 1. Users, permission tiers and top tasks

### 1.1 Where permissions really come from (ASOP_Terminal, checked in code)
ASOP decides access **per Discord server**, from Discord, not from
`GuildMember.role` (that column is read by no permission check):

| Check | Source | File |
|---|---|---|
| Manager | Discord `MANAGE_GUILD` on that server | `apps/api/src/lib/assertGuildManager.ts` |
| Event creator ("organizer") | holds a role in `GuildSettings.eventCreatorRoles` | `assertEventCreator.ts` |
| Viewer | holds a role in `GuildSettings.viewerRoles` (or is creator/manager). **False when no viewer or creator roles are configured.** | `assertEventViewer.ts` |
| Module switch | `eventBotEnabled`, `lootEnabled` per server | `assertModuleEnabled.ts` |
| Desktop scope | the token's scopes (`DESKTOP_SCOPES`) | `packages/shared/src/desktop.ts` |

### 1.2 Tiers the app shows (per server; a player's highest tier names them)

| Tier | Who | Sees on Home |
|---|---|---|
| T0 Signed out | no token | Login screen only (offline tools link) |
| T1 Outsider | signed in, ASOP knows none of their servers | Each panel: "None of your Discord servers use ASOP yet." |
| T2 Member (lower rank) | in an ASOP server, but no viewer/creator/manager role there | Each panel: locked state naming the server and what role unlocks it. Their own sign-ups still show (ASOP's rule). |
| T3 Viewer | viewer role | Events, loot rolls, players in game for that server |
| T4 Organizer | event-creator role | As T3, plus their hosted ops show fill (`3/4`) and gaps first |
| T5 Officer | `MANAGE_GUILD` | As T4, plus loot rows show undelivered items |

"Not delivered" shows on every loot row whose `delivered` is `false`: ASOP sends it only to the host server's event creators and managers (T4 and T5 there), `null` to everyone else.

A module switched off on a server hides that server from the panel and is
counted in "N servers hidden" (same as the Events tab's `hiddenGuilds`).
A token missing a scope the panel needs (`loot:read`, `presence:read`) is the
**needs-scope** state: "Sign in again to show loot rolls."

### 1.3 Top tasks (the usability script measures these)
- **Everyone (T3+):** 1) When and where is my next op? 2) Did I win anything
  in the last loot roll? 3) Who from my org is in game right now?
- **Organizer (T4):** 4) Is my op full, and who can I ping to fill a gap?
- **Officer (T5):** 5) Is any loot still undelivered?
- **T0 to T2:** sign in; understand why something is locked.

## 2. Information architecture (one page)

```
Login ─┬─ (approved) ──────────────▶ Home
       └─ Use offline tools ──────▶ Tools
Left rail (after login, always visible, 56 px collapsed / 200 px labelled at ≥1200 px):
  Home        Events · Loot rolls · In game now   (landing screen)
  Tools       the existing tabbed app, unchanged inside
  Overlay     jumps to Tools ▸ Overlay tab; shows a dot while the overlay runs
  ─────────
  Account     name, server tiers, "Show me as in game" switch, Sign out
  Help        jumps to Tools ▸ About/FAQ/Legal
In game (overlay drawer): Home is the FIRST section (compact density),
  then Blueprints, Minerals, Crafting, Events (unchanged).
```

Home layout: one column per panel at ≥1200 logical px (Events | Loot | In
game), stacked below that. Each panel: header (title, freshness line),
body (≤ 5 rows comfortable, ≤ 3 rows compact), one footer action.

Order inside panels:
- **Events:** ACTIVE first (live dot), then upcoming by start. Row: name,
  relative start ("in 20 min" / "now"), my status glyph. Organizer: fill `3/4`.
- **Loot rolls:** newest first, last 7 days. Row: item, winner, roll value,
  age. My wins first within the newest session and marked "You". Officer:
  "Not delivered" marker.
- **In game now:** players whose heartbeat is fresh, those in my next op first.
  Row: name, server tag, "for 1 h 20". Empty when I share nothing: shows the
  opt-in switch.

## 3. Design tokens

Dark is the default (the game is dark); Light follows the app's Light theme.
All values live in `src/gui/ui/tokens.py`; nothing in new code may use a raw
colour, size or font outside it (reviewer greps).

### 3.1 Colour (one accent; status by glyph + word, never by hue alone)
| Token | Dark | Light | Use |
|---|---|---|---|
| `bg` | `#0E1116` | `#F6F7F9` | window |
| `surface` | `#151A21` | `#FFFFFF` | panels |
| `surface_raised` | `#1C222B` | `#EEF1F4` | hover, selected row |
| `border` | `#2B3440` | `#D5DBE2` | dividers (decorative) |
| `border_strong` | `#6B7685` | `#7A8491` | control outlines, ≥3:1 on surface |
| `text` | `#E9EDF2` | `#14181F` | primary text |
| `text_muted` | `#A9B3C1` | `#4D5866` | secondary text |
| `accent` | `#6CB6FF` | `#0B63C4` | the one accent: primary action, focus ring, live dot, links |
| `on_accent` | `#0B1220` | `#FFFFFF` | text on accent |
| `overlay_alpha` | 0.90 | n/a | overlay surfaces (`surface` at this alpha) |

Measured (WCAG 2.x, `tools/ui_audit/contrast.py`): every text token ≥ 7:1 on
every surface in Dark; ≥ 5.1:1 in Light; overlay text over sunlit snow
≥ 6.2:1 (muted) at alpha 0.90. Tests pin these (§7).

### 3.2 Type
Family: `Segoe UI Variable Text`, `Segoe UI`, `Inter`, sans-serif.
| Token | px | Weight | Use |
|---|---|---|---|
| `caption` | 13 | 400 | freshness line, meta |
| `body` | 15 | 400 | rows, messages |
| `label` | 15 | 600 | row primary text, buttons |
| `title` | 18 | 600 | panel titles |
| `heading` | 24 | 600 | screen titles |
| `display` | 32 | 600 | next-op countdown, login title |
Nothing below 13 px logical. Line height 1.4.

### 3.3 Spacing, size, shape
Spacing scale (px): `xs 4, sm 8, md 12, lg 16, xl 24, xxl 32, xxxl 48`.
Panel padding `xl`; gap between panels `xl`; row height 44 (comfortable) /
36 (compact); button height 36, min target 32. Radius `sm 6`, `md 10`.
Focus ring: 2 px `accent`, 2 px offset. No shadows, gradients, glows or
images in new screens (the alert banner and scan label keep theirs).

## 4. Components (8)
All in `src/gui/ui/components.py`, styled only through `src/gui/ui/qss.py`.
Every interactive one: focusable in the main window (`StrongFocus`),
`NoFocus` when `in_overlay=True`, accessible name set, ≥32 px target.

1. **Button** (`variant`: primary | secondary | quiet). Primary = accent fill;
   one per view at most.
2. **NavRail**: vertical list of `NavItem`s (icon glyph + label), arrow keys
   move, Enter opens, current item marked by a 3 px accent bar + `aria-current`
   equivalent (`accessibleDescription="current"`).
3. **Panel**: titled section with a `FreshnessLine` under the title, a body
   slot that shows either rows or a `StateMessage`, and one footer action.
4. **ListRow**: primary text, secondary text, trailing meta, optional leading
   glyph; whole row clickable when it has an action.
5. **Badge**: small text pill for status words ("Live", "You", "Not
   delivered", "3/4"). Neutral outline; accent only for "Live".
6. **StateMessage**: glyph + one-line title + one-line body + optional
   action. Kinds: `loading`, `empty`, `error`, `stale`, `expired`, `locked`,
   `needs_scope`, `signed_out`. Each kind has a distinct glyph (§5).
7. **FreshnessLine**: "Updated 2 min ago" / "Stale: updated 14 min ago" /
   "Offline: showing 18:51" — the stale form adds the glyph ⏱ and full
   `text` colour so it is not lost.
8. **Skeleton**: 3 placeholder rows in `surface_raised`, no animation
   (calm; the main window may pulse opacity once per 1.2 s, overlay never).

## 5. States per panel (all three panels, both densities)

| State | Trigger | Glyph | Title (EN) | Action |
|---|---|---|---|---|
| loading | first fetch in flight, nothing cached | — | Skeleton rows | none |
| empty | ok, zero rows | ○ | "No ops in the next 7 days" / "No loot rolled this week" / "Nobody is in game" | Events: "Open ASOP" (web; ASOP's website has no calendar page); Players: opt-in switch if off |
| error | fetch failed, nothing cached | ! | "Can't reach ASOP" | "Try again" |
| stale | data older than 5 min (events, loot) / 2 min (players), or last fetch failed with data cached | ⏱ | FreshnessLine stale form; rows dimmed to `text_muted` | "Refresh" |
| expired | any 401 | ⏻ | "Your session ended" — the whole app returns to Login with this note | "Sign in" |
| locked (lower rank) | T1/T2 for every server in this panel | 🔒 (drawn, not emoji) | "Fleet 919 shows loot to its viewer role" | "Open server on ASOP" (web) |
| needs_scope | token lacks the panel's scope | ↻ | "Sign in again to show loot rolls" | "Sign in again" |

Partial lock: if some servers are visible and some locked, show rows and a
one-line note "1 server hidden: needs a role" under them.

Login screen states: idle, waiting for approval (code shown, "Waiting for
you to approve in your browser", Cancel), refused, code expired, ASOP
unreachable, expired session (note above the button). One primary button
in every state.

## 6. Data contracts (new, read-only except the presence heartbeat)

All under `/api/desktop`, bearer token, JSON `{success, data}`, `serverNow`
in every answer (the app's `AsopClock` learns from it).

- `GET /me` (existing) gains `access: [{guildId, name, tag, tier:
  "manager"|"creator"|"viewer"|"member", modules: {events: bool, loot: bool}}]`.
- `GET /loot/recent?days=7&limit=20` — scope `loot:read`. Per viewable server
  (website rule: `assertEventViewer` + `lootEnabled`): `{serverNow,
  hiddenGuilds, rolls: [{id, guildId, guildTag, sessionId, eventName,
  itemName, quantity, method, winner: {discordId, username}, rollValue,
  dkpSpent, assignedAt, delivered, mine}]}`. `delivered` only for
  creator/manager tiers, else null.
- `GET /presence` — scope `presence:read`. Players sharing presence whose
  heartbeat is under 180 s old, in servers where the reader is a viewer:
  `{serverNow, hiddenGuilds, me: {sharing, inGame}, players: [{discordId,
  username, rsiHandle, guildTags, since, lastSeen}]}`.
- `PUT /presence` — scope `presence:write`. **This is the one new DB write
  (flagged, approved by Ryan 2026-12-03).** Body `{inGame: bool, sharing:
  bool}`. Table `DesktopPresence(discordId @id, sharing, inGame, since,
  lastSeen, deviceId)`. Default `sharing=false`. The app sends it every 60 s
  while signed in, sharing is on and `StarCitizen.exe` runs
  (`shader_cache.is_star_citizen_running`, a `tasklist` check that never
  touches the game process), and once with `inGame:false` when the game
  stops, sharing turns off, the user signs out or the app closes.
- New scopes added to `DESKTOP_SCOPES`: `loot:read`, `presence:read`,
  `presence:write`. Old tokens get 403 `missing_scope` → needs-scope state.

## 7. Acceptance criteria (the reviewer checks each branch against these)

General: no change to `app_updater.py`, `update_feed.py`, release workflows,
`asop_alerts.py`/`AlertBanner` behaviour, blueprint sync writes, Events RSVP
logic, or scan decoder. New UI text goes through `tr()` with English in
`languages/english/ui.json` (other languages fall back). Tests pass on the
existing suite (`pytest tests/`, CI on windows-latest).

- **Design system:** tokens as §3; 8 components as §4; `qss.py` builds one
  stylesheet from tokens; a gallery script renders every component in every
  state for both themes; tests assert every text/surface pair meets AA
  (body ≥4.5, large ≥3, control outline ≥3) including overlay-over-snow.
- **Login and auth:** first screen when no token; one primary button;
  states in §5; expired token (any 401) returns here with the note; Cancel
  works; "Use offline tools" reaches Tools; keyboard: Tab reaches every
  control, Enter on the primary starts sign-in, Esc cancels waiting.
- **Home:** three panels × all §5 states × comfortable and compact
  densities; filtering by tier per §1.2 driven by fixtures; Qt-free parsing
  in `src/utils/asop_home.py` with unit tests; polling: events 60 s, loot
  120 s, presence 30 s while Home or the drawer Home section shows, else
  paused; presence heartbeat per §6 with an opt-in switch (default off).
- **Navigation:** rail per §2; Home is the landing screen after login;
  existing app reachable unchanged under Tools; drawer gains Home as first
  section (`drawer_home` switch, on by default) without changing the drawer's
  focus, click-through or hotkey code paths; keyboard: Ctrl+1..4 jump to
  rail items, arrow keys move in the rail, visible focus ring everywhere.
- **Verify (integration):** a11y check (every interactive widget named,
  focusable in the main window, tab order follows reading order), contrast
  tests, keyboard walk tests, visual regression against fixture states at
  1080p/1440p/4K, permission-matrix tests (tier × panel × scope).

## 8. Code seams (to keep parallel branches from colliding)
`MainWindow` gets five methods from the base branch; each has one owner:
- `_build_shell(tools_page)` → Navigation
- `_build_login_page()`, `_on_session_changed(reason)` → Login/auth
- `_build_home_page()`, `_refresh_home(fetch)` → Home
- `_show_page(key)` (keys `login`, `home`, `tools`, `account`, and jumps
  `overlay`, `help`) → Navigation
- `_register_home_view(view)` → Home

`setup_ui` and `_show_asop_account` call them; branches change only their own
methods and their own new files, plus additive edits elsewhere.

File ownership:
| Branch | Owns |
|---|---|
| Design system | `src/gui/ui/*`, `tools/ui_audit/gallery.py`, `tests/test_ui_components.py`, `tests/test_ui_tokens.py` |
| Login/auth | `src/gui/login_view.py`, `src/utils/asop_session.py`, 401/expired/needs-scope routing, sign-out → Login, "Use offline tools", `tests/test_login_*.py` |
| Home | `src/utils/asop_home.py` (loot, presence, `/me` access, tiers, panel states), `src/utils/asop_presence.py` (heartbeat), `src/gui/home_view.py`, `src/gui/account_view.py` (name, servers and tiers, presence switch, sign out button that calls `_on_asop_sign_out`), Home workers, `tests/test_home_*.py`, `tests/test_permission_matrix.py` |
| Navigation | `src/gui/app_shell.py` (rail + page stack), `_show_page`, Ctrl+1..4, drawer Home section in `sco_overlay.py` via `SECTION_ICONS`, `tests/test_shell_*.py` |
| ASOP server | ASOP_Terminal: `/api/desktop/loot/recent`, `/presence` GET/PUT, `/me` access, scopes, `DesktopPresence` model, Your-data coverage, tests, feature note |

UI strings: each branch adds ONE top-level block at the end of
`languages/english/ui.json`: `login`, `home`, `shell`, `ui_kit`. The
integration merge joins them.

## 9. Next phase: overlay tabs for Loot, Marketplace, Jobs, Events (not built now)
Ryan, 2026-12-03: after this redesign, the overlay gets tabs to browse Loot,
Marketplace, Jobs and Events without leaving the game. This build must take
them without rework:

- **Drawer sections are data, not code paths.** `SECTION_ICONS` stays the one
  list; a new section is a page widget plus an icon path. The Navigation
  branch adds Home through the same mechanism so the next four follow it.
- **Every section page is built from the §4 components** (Panel, ListRow,
  Badge, StateMessage, FreshnessLine, Skeleton) in compact density and
  `in_overlay=True` (NoFocus, click-through rules untouched). A section that
  needs anything else is a design-system change first.
- **One state vocabulary.** The §5 states and `asop_home.PanelState` are
  shared: a Loot or Jobs section reuses them as they are.
- **Scopes:** one read scope per area, so a token can be widened area by area
  and the needs-scope state already covers it.

Data and scope gaps found in ASOP_Terminal (website routes exist, no desktop
token routes):

| Tab | Website routes today | Desktop gap |
|---|---|---|
| Loot | `GET /:guildId/loot/recent`, `/loot/history`, `/loot/sessions` | This build adds `GET /api/desktop/loot/recent` (`loot:read`). Session lists, open sessions and draft queues need more routes; any "claim/roll" action is a write and needs its own scope. |
| Marketplace | `GET /marketplace/browse`, `/guilds/:id/marketplace/trades` (+ messages, accept/decline/cancel), `/:id/exchange/search`, `/exchange/inventory` | No desktop routes or scope. Read: `market:read` (browse, my trades). Trade actions and messages are writes: `market:write`, separate review. `trade.request` already exists as an overlay alert kind. |
| Jobs | `GET /:guildId/jobs`, `POST .../take`, `/leave`, `/close` | No desktop routes or scope. Read: `jobs:read`; take/leave are writes: `jobs:write`. |
| Events | covered by `/api/desktop/events` (`events:read/write`) | None. The existing Events section becomes the first tab built on §4 components. |

Session cookie routes cannot be reused by the desktop token directly
(`requireAuth` reads the cookie session); each needs a `requireDesktopToken`
twin that reuses the website's permission helpers, as `desktopEvents.ts` does.
