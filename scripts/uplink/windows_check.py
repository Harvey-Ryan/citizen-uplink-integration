"""Check chunk 2's shared services on a real Windows PC (about 3 minutes).

  python scripts/uplink/windows_check.py
  python scripts/uplink/windows_check.py --game-log "<Star Citizen>\\LIVE\\Game.log"

1. Game.log wake-up: writes to a test log the way the game does (file held open) and
   times how fast the reader wakes with no safety read. Says whether Windows reports
   appends promptly, which sets the reader's safety time.
2. Then, for --seconds (default 120), it prints, as they happen:
   - the game starting or stopping (game_watch),
   - the game coming to the front or leaving it (game_focus): alt-tab in and out,
   - Ctrl+Alt+H presses (hotkeys): press it on the desktop, then inside the game,
   - with --game-log, how late each new Game.log line reaches the reader.
3. It ends with a summary, including this script's own CPU use while it waited, and
   saves it to uplink-windows-check.json in the current folder (no names or paths).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.uplink.services.game_focus import GameFocus  # noqa: E402
from src.uplink.services.game_log import GameLog  # noqa: E402
from src.uplink.services.game_watch import GameWatch  # noqa: E402
from src.uplink.services.hotkeys import MOD_ALT, MOD_CONTROL, Hotkeys  # noqa: E402
from src.uplink.services.manager import ServiceManager  # noqa: E402
from src.uplink.services.winproc import usage  # noqa: E402

VK_H = 0x48
STAMP = re.compile(r"<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z>")


def say(text: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {text}", flush=True)


def wake_up_test(rounds: int = 5) -> dict:
    """Append to a file held open, like the game, and time the reader's wake-up."""
    folder = Path(tempfile.mkdtemp(prefix="uplink-check-"))
    log = folder / "Game.log"
    log.write_text("start\n", encoding="utf-8")
    got = []
    svc = GameLog(lambda: log, safety_s=30)  # only Windows' change notice can wake it in time
    svc.subscribe(lambda line: got.append((line, time.perf_counter())))
    svc.start()
    time.sleep(0.5)
    delays = []
    with open(log, "a", encoding="utf-8") as f:  # kept open the whole time, as the game does
        for i in range(rounds):
            sent = time.perf_counter()
            f.write(f"line {i}\n")
            f.flush()
            end = time.monotonic() + 10
            while time.monotonic() < end and not any(g[0] == f"line {i}" for g in got):
                time.sleep(0.01)
            hit = [t for line, t in got if line == f"line {i}"]
            delays.append(round(hit[0] - sent, 3) if hit else None)
            time.sleep(0.3)
    svc.stop()
    ok = [d for d in delays if d is not None]
    verdict = (
        "prompt (Windows reports appends to an open file)"
        if len(ok) == rounds and max(ok) < 1
        else "late or missing (the safety read carries it: keep it short)"
    )
    return {"delays_s": delays, "verdict": verdict}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--game-log", help="the game's Game.log, to time real lines while you play")
    a = ap.parse_args(argv)
    if sys.platform != "win32":
        print("Windows only.")
        return 2

    summary: dict = {"when": datetime.now().astimezone().isoformat(timespec="seconds")}
    say("1/2 Game.log wake-up test (about 5 s)…")
    summary["wake_up"] = wake_up_test()
    say(f"    delays: {summary['wake_up']['delays_s']} -> {summary['wake_up']['verdict']}")

    events: list = []
    lock = threading.Lock()

    def note(kind, text):
        with lock:
            events.append({"t": round(time.monotonic() - t0, 1), "kind": kind, "what": text})
        say(f"    {kind}: {text}")

    mgr = ServiceManager({"game_watch": GameWatch, "game_focus": GameFocus, "hotkeys": Hotkeys})
    t0 = time.monotonic()
    watch = mgr.acquire("game_watch", "check")
    focus = mgr.acquire("game_focus", "check")
    hot = mgr.acquire("hotkeys", "check")
    watch.subscribe(lambda on: note("game", "running" if on else "not running"))
    focus.subscribe(
        lambda front: note(
            "focus",
            "game in front" if front else f"game not in front ({focus.last_exe or 'unknown'})",
        )
    )
    hot.register(
        "help",
        MOD_CONTROL | MOD_ALT,
        VK_H,
        lambda: note(
            "hotkey", "Ctrl+Alt+H " + ("in game" if focus.in_front else "outside the game")
        ),
    )
    lines_late: list = []
    if a.game_log:
        log_svc = GameLog(lambda: Path(a.game_log))

        def on_line(line):
            m = STAMP.search(line)
            if m:
                stamp = datetime.fromisoformat(m.group(1)).replace(tzinfo=timezone.utc)
                lines_late.append((datetime.now(timezone.utc) - stamp).total_seconds())

        log_svc.subscribe(on_line)
        log_svc.start()

    say(
        f"2/2 Watching for {a.seconds} s. Start or close the game, alt-tab in and out of it, "
        "and press Ctrl+Alt+H on the desktop and in the game."
    )
    me = os.getpid()
    cpu0 = usage(me).cpu_s
    time.sleep(a.seconds)
    cpu1 = usage(me)
    if a.game_log:
        log_svc.stop()
    mgr.stop_everything()

    summary["events"] = events
    summary["script_cpu_pct_one_core_while_waiting"] = round(
        100 * (cpu1.cpu_s - cpu0) / a.seconds, 3
    )
    summary["script_private_mb"] = round(cpu1.private_mb, 1)
    if lines_late:
        s = sorted(lines_late)
        summary["game_log_line_delay_s"] = {
            "lines": len(s),
            "median": round(s[len(s) // 2], 2),
            "worst": round(s[-1], 2),
        }
    hk = [e for e in events if e["kind"] == "hotkey"]
    summary["hotkey_seen"] = {
        "outside_game": any("outside" in e["what"] for e in hk),
        "in_game": any("in game" in e["what"] for e in hk),
    }
    Path("uplink-windows-check.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    say("Done. Summary:")
    print(json.dumps({k: v for k, v in summary.items() if k != "events"}, indent=1))
    print("Saved uplink-windows-check.json: paste it in the thread.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
