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

**Status.** Not started (needs chunks 4 and 6).
