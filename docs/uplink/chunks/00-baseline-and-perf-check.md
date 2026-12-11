# Chunk 0: Baseline and perf check

**Goal.** Know what today's two apps cost, and stop any change that makes the
merged app heavier than the budget.

**Today.** Nothing is measured. Toad Uplink has a `-Shot` screenshot mode;
Smart Citizen has `@timed` (`src/utils/perf.py`) for single functions.

**Design.**
- `scripts/perf/measure.py` (Windows): starts a program, waits, then samples
  its whole process tree once a second for a set time: CPU (one core),
  private memory, threads, handles, open connections, and wake-ups
  (context switches per second). Writes one JSON file. Standard library +
  `ctypes` only, so it runs on any player's PC without installs.
- **Baseline (Ryan, his PC):** Smart Citizen 3.0.0 alone, Toad Uplink pack 30
  alone, both together; each in tray with the game closed, and with the game
  open. Results go in `docs/uplink/perf/baseline-<date>.json` with the PC's
  specs (no user names or paths).
- **Budget file:** `src/uplink/budget.json`, one row per state from the plan
  (tray, game open, cockpit open, module off). Core file.
- **CI perf check** (windows-latest): starts the built app with every module
  on, then every module off, in a fixed state; fails when a state goes over
  budget. CI machines differ from players' PCs, so CI checks against its own
  recorded numbers with a margin, and the budget is checked on Ryan's PC
  before a release.

**Done when.** The baseline JSON is committed; CI runs the check on every pull
request and a test proves it fails on a deliberate 100 ms busy loop.

**Out of scope.** GPU use and in-game FPS (measured by hand once Cockpit lands).

**Status.** `scripts/perf/measure.py` built (attaches to running programs by
`--name` or `--pid`, counts their child processes too; CPU, private memory, working set,
threads, handles each second; writes `docs/uplink/perf/<date>-<label>.json`). Wake-up
and connection counts come later with the CI check. Baseline runs (Ryan's PC):

| Run | Command |
|---|---|
| SC alone, tray | `--label "SC alone, tray" --name SmartCitizen.exe` |
| Toad alone, tray | `--label "Toad alone, tray" --pid <PowerShell running toad-uplink.ps1>` |
| Both, tray | `--label "both, tray" --name SmartCitizen.exe --pid <…>` |
| Both, game open | `--label "both, game open" --name SmartCitizen.exe --pid <…>` |

Baseline recorded 2026-12-10 (`docs/uplink/perf/2026-12-10-*.json`, 300 s each):

| Run | CPU, one core (avg / peak) | Private memory | Processes |
|---|---|---|---|
| Smart Citizen alone, tray | 0.05 % / 6 % | 184 MB, flat | 1 |
| Toad Uplink alone, tray | 22 % / 30 % | 721 MB, rising | 12 |
| Both, tray | 23 % / 40 % | 898 MB | 13 |
| Both, game open | 19 % / 44 % | 902 MB | 13 |

Toad's cost is almost all its window script (see chunk 4). Target for the merged app:
tray close to Smart Citizen alone (under 1 % of a core, memory flat over time).

Budget file and the CI check: not started.
