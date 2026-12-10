# Chunk 8: ASOP help calls, parties, org notices

**Goal.** Move what only Toad Uplink's server does today into ASOP, following
ASOP's rules: a desktop scope per action, the website's permission checks, a
live topic per change, the OpenAPI contract and Your data.

**Design.** Help calls (`help:read/write`), parties (`party:read/write`) and
org notices (`events:read`), as sketched in the plan. Health, oxygen and fuel
are held only while a call or party is live and wiped on close (Ryan's
2026-12-10 OK). Visibility follows server membership and alliances.

**Done when.** ASOP's tests, contract test and Your data tests pass; behind a
server switch until chunk 9 ships.

**Status.** Not started. Lives in ASOP_Terminal, not this repo.
