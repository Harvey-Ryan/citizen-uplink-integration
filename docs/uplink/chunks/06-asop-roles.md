# Chunk 6: ASOP sign-in with Discord roles

**Goal.** One sign-in (ASOP's device code, already in Smart Citizen) that also
tells the app the person's Discord roles, so features map to roles instead of
Toad Uplink's `/link` codes.

**Design.** ASOP side (ASOP_Terminal repo): `GET /api/desktop/me` gains a
`roles` field per server (role ids and names the bot can see), behind a new
scope `roles:read`, added to the OpenAPI contract in the same pull request.
App side: a role map (`src/uplink/roles.py`) from org role names to app
permissions (e.g. officer → can post org notices), read from ASOP on sign-in
and on the stream's change notice, never stored beyond the session. The pinned
contract copy in `docs/api/` follows ASOP's.

**Done when.** ASOP contract test and the app's contract-drift check pass; a
test maps sample roles to permissions; a person without the role never sees
the officer buttons.

**Status.**
- ASOP side done: v1.73.0 (ASOP_Terminal PR 153) added `GET /api/desktop/roles`
  (scope `roles:read`) as its own route rather than a field on `/me`, so `/me`
  answers stay the same for older apps and roles are asked for only when needed.
  The pinned `docs/api/desktop.json` follows it.
- App side: `src/uplink/roles.py` reads the answer (`fetch_roles`, memory only)
  and maps it with ASOP's tiers to `Permissions` (`can_use`, `officer`,
  `officer_in`, each server's org). Toad Uplink's rule is kept: a member role
  makes a member, an ally role (which wins) a guest named after its org, and
  officers are ASOP's event creators and managers. Which roles count is data
  (`RoleRules.from_json`, by role name or id), never code; with no rules,
  everyone ASOP lists in a server counts as its member.
- Next: load the org's rules and call `fetch_roles` on sign-in and on the
  stream's change notice (with chunk 7's wiring), and hide officer buttons in
  the page from `Permissions.officer`.
