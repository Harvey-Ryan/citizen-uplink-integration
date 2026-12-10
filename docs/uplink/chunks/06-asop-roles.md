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

**Status.** Not started.
