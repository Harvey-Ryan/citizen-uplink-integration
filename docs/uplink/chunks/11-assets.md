# Chunk 11: Pictures and 3D models on demand

**Goal.** Gear pictures (4,611 files, 80.7 MB) and ship/gear models (1,345
files, 216 MB) download only when first shown, then stay cached.

**Design.** Pictures from GitHub release assets (public). Models from a
Railway bucket behind ASOP sign-in: ASOP serves a manifest and short-lived
links; per-device hourly caps as Toad's today (models 300/h, pictures 600/h,
model list 12/h). The app keeps a size-capped cache in local app data and
serves it to the page through the virtual host mapping.

**Done when.** A cold start downloads nothing; opening a ship fetches its
model once; caps and expired links are handled with a clear message.

**Status.**
- Part 1, 3D models: ASOP v1.78.0 (`GET /api/desktop/models`, `GET
  /api/desktop/models/<kind>/<name>`, scope `models:read`, behind
  `DESKTOP_MODELS=on` and the `MODELS_*` bucket variables). The app side is
  `src/uplink/models_cache.py`: the page's `model` asks go to the party
  module's `ModelFetcher` on the `asop_calls` thread, which reads ASOP's list
  once per run (stale cached copies deleted), gets a 5-minute link, downloads
  from the bucket, checks first bytes, size and hash, and keeps the file in
  `%LOCALAPPDATA%\Smart Citizen\uplink-models` (mapped to
  `models.toad.local` while the party module is on; 512 MB cap, oldest first).
  Uploads: ASOP v1.79.0 (`POST /api/desktop/models/uploads`, `PUT
  /api/desktop/models/list`, scope `models:write`, only `MODELS_UPLOADERS`
  and platform admins) and `scripts/uplink/upload_models.py`, which Anty runs
  on the PC that has the models (guide: `docs/uplink/ANTY.md`). Waiting on:
  the bucket (Ryan), Anty's Discord id in `MODELS_UPLOADERS`, and his upload. The rig and gear models the posed figure loads are not asked
  for by the page yet.
- Part 2, pictures: not started.
