"""Check Radio or Cockpit code against the app's contract before a pull request.

    python scripts/uplink/check_plug.py radio      # src/uplink/radio/feed.py + module.py
    python scripts/uplink/check_plug.py cockpit    # src/uplink/cockpit/telemetry.py + module.py

Runs the same checks as ``tests/uplink/test_plugs.py`` (``src/uplink/plugs.py``):
the feed starts nothing before start(), its frames are JSON, its threads end
with stop(), its logs hold nothing personal; the module attaches to a
stand-in page and leaves nothing behind. Prints each problem; exit 1 if any.
``--run`` sets how many seconds the feed runs (default 3; telemetry needs the
game with LIVE DATA on to send frames, the check passes without them).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.uplink import plugs  # noqa: E402
from src.uplink.modules import BY_KEY  # noqa: E402
from src.uplink.services.manager import load_factory  # noqa: E402

FEED_OF = {"radio": "radio_feed", "cockpit": "telemetry"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check Radio or Cockpit against the plug-in contract.")
    ap.add_argument("module", choices=sorted(FEED_OF))
    ap.add_argument("--run", type=float, default=3.0, help="seconds the feed runs")
    args = ap.parse_args(argv)
    feed_kind = FEED_OF[args.module]
    feed_path, entry = plugs.FEEDS[feed_kind], plugs.ENTRIES[args.module]
    problems = []
    for path in (feed_path, entry):
        if not plugs.installed(path):
            problems.append(f"missing: {path.replace('.', '/').partition(':')[0]}.py")
    if not problems:
        problems += plugs.check_feed(load_factory(feed_path), feed_kind, run_s=args.run)
        feed = load_factory(feed_path)()
        feed.start()
        try:
            services = {
                name: (feed if name == feed_kind else object())
                for name in BY_KEY[args.module].services
            }
            problems += plugs.check_module(load_factory(entry), services, args.module)
        finally:
            feed.stop()
    for p in problems:
        print("PROBLEM:", p)
    print("OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
