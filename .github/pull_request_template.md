## What this changes

<!-- One section only (core, app, radio or cockpit). Say which. -->
Section:

## Why

<!-- Link the issue this comes from. Out-of-scope work needs an approved issue first. -->
Issue:

## How it was tested

<!-- Tests run, what you clicked in the app, before/after numbers for anything that runs in the background. -->

## Checklist

- [ ] One section, at most 30 files (`python scripts/guardrails/check_scope.py --base origin/main` passes).
- [ ] No tests skipped, deleted or weakened.
- [ ] No new dependency, network host, background process or timer (or the approving issue is linked).
- [ ] A switched-off module still starts nothing.
- [ ] No secrets, personal paths, ids or game assets.
- [ ] If an AI agent wrote this: it read `docs/uplink/RULES.md`, and a person checked the diff.
