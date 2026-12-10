"""Measure what a running app costs: CPU, memory, threads and handles, every second.

Chunk 0 (docs/uplink/chunks/00-baseline-and-perf-check.md). Windows only, standard
library only. Counts each named program and every process started under it
(WebView2 helpers, PowerShell children), so a helper doesn't hide its cost.

  python scripts/perf/measure.py --label "SC alone, tray" --name SmartCitizen.exe --seconds 300
  python scripts/perf/measure.py --label "Toad alone, tray" --pid 12345 --seconds 300
  python scripts/perf/measure.py --label "both, game open" --name SmartCitizen.exe --pid 12345

Results go to docs/uplink/perf/<date>-<label>.json (averages, peaks, and the samples),
with no user names or paths in them. Close other heavy programs first, and don't use the
PC while it measures.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.uplink.services.winproc import processes, tree, usage  # noqa: E402


def pick(names, pids):
    procs = processes()
    names = {n.lower() for n in names}
    roots = [p.pid for p in procs if p.exe in names] + list(pids)
    return tree(roots, procs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label", required=True, help='what this run is, e.g. "SC alone, tray"')
    ap.add_argument("--name", action="append", default=[], help="program file name (repeatable)")
    ap.add_argument("--pid", action="append", type=int, default=[], help="process id (repeatable)")
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--out", default=str(ROOT / "docs" / "uplink" / "perf"))
    a = ap.parse_args(argv)
    if sys.platform != "win32":
        print("Windows only.")
        return 2
    if not a.name and not a.pid:
        ap.error("give --name or --pid")

    cores = os.cpu_count() or 1
    samples, last = [], {}
    t_end = time.monotonic() + a.seconds
    prev_t = time.monotonic()
    print(f"Measuring {a.label!r} for {a.seconds} s. Leave the PC alone…")
    while time.monotonic() < t_end:
        time.sleep(1)
        now = time.monotonic()
        dt = now - prev_t
        prev_t = now
        procs = pick(a.name, a.pid)
        cpu = private = ws = handles = 0.0
        threads = 0
        for p in procs:
            u = usage(p.pid)
            if u is None:
                continue
            if p.pid in last:
                cpu += max(u.cpu_s - last[p.pid], 0.0)
            last[p.pid] = u.cpu_s
            private += u.private_mb
            ws += u.working_set_mb
            handles += u.handles
            threads += p.threads
        samples.append(
            {
                "procs": len(procs),
                "cpu_pct_one_core": round(100 * cpu / dt, 3),
                "cpu_pct_all_cores": round(100 * cpu / dt / cores, 3),
                "private_mb": round(private, 1),
                "working_set_mb": round(ws, 1),
                "threads": threads,
                "handles": int(handles),
            }
        )
        if len(samples) % 30 == 0:
            print(f"  {len(samples)} s: {samples[-1]}")
    body = samples[1:] or samples  # the first second has no CPU baseline

    def avg(k):
        return round(sum(s[k] for s in body) / len(body), 3) if body else None

    def peak(k):
        return max((s[k] for s in body), default=None)

    keys = [
        "cpu_pct_one_core",
        "cpu_pct_all_cores",
        "private_mb",
        "working_set_mb",
        "threads",
        "handles",
        "procs",
    ]
    result = {
        "label": a.label,
        "when": datetime.now().astimezone().isoformat(timespec="seconds"),
        "programs": sorted({n.lower() for n in a.name}) + [f"pid:{p}" for p in a.pid],
        "seconds": len(samples),
        "pc": {
            "cpu": platform.processor(),
            "cores": cores,
            "windows": platform.version(),
        },
        "average": {k: avg(k) for k in keys},
        "peak": {k: peak(k) for k in keys},
        "samples": samples,
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", a.label.lower()).strip("-")
    path = out / f"{datetime.now():%Y-%m-%d}-{slug}.json"
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print("\nAverage:", result["average"])
    print("Peak:   ", result["peak"])
    print(f"Saved {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
