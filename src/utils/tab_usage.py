"""Opt-in, local counts of how the overlay tabs are used.

Spec: docs/overlay-tabs/spec.md §5. Off by default (the Overlay tab's switch,
``AppSettings.get_tab_usage_enabled``). One JSON line per event in
``AppSettings.get_logs_dir() / FILE_NAME`` (``{user_data_root}\\logs``):

- ``tab_open {tab, via, game_foreground}``: via is hotkey, click or
  drawer_hotkey; game_foreground whether Star Citizen was in front.
- ``tab_close {tab, seconds}``.
- ``write {action, result}``: a tab's write, by kind only.
- ``game_focus_lost {}``: the game was in front and stopped being (an alt-tab).
- ``session {minutes_in_game, tabs_enabled}``: at the end of an overlay run.

Nothing is sent anywhere, and no ids or names are stored: every value is
checked against a short list or a short lowercase word before it is written.
``export_csv`` writes the per-day summary the task script asks members to
attach. Qt-free; the game's foreground state is handed in
(``sco_overlay.game_in_front``), so this runs and tests anywhere.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from src.utils.asop_tabs import TAB_ORDER

logger = logging.getLogger(__name__)

FILE_NAME = "tab_usage.jsonl"
CSV_NAME = "tab_usage_summary.csv"

TAB_OPEN, TAB_CLOSE, WRITE = "tab_open", "tab_close", "write"
GAME_FOCUS_LOST, SESSION = "game_focus_lost", "session"
EVENTS = (TAB_OPEN, TAB_CLOSE, WRITE, GAME_FOCUS_LOST, SESSION)
VIA_HOTKEY, VIA_CLICK, VIA_DRAWER_HOTKEY = "hotkey", "click", "drawer_hotkey"
VIAS = (VIA_HOTKEY, VIA_CLICK, VIA_DRAWER_HOTKEY)
# An open while the game was in front, with no alt-tab this soon after it,
# is an alt-tab avoided.
AVOIDED_WINDOW_S = 60
# A write's action and result are kinds ("take", "refused"), never ids or names.
_WORD = re.compile(r"^[a-z_]{1,24}$")


def _stamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class TabUsage:
    """Appends events to *path*. *clock* gives seconds (``time.time``);
    *game_foreground* says whether the game is in front now (None: never)."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time,
                 game_foreground: Optional[Callable[[], bool]] = None,
                 tabs_enabled: bool = True):
        self.path = Path(path)
        self._clock = clock
        self._game_foreground = game_foreground
        self.tabs_enabled = tabs_enabled
        self._opened: dict[str, float] = {}
        self._in_front = False
        self._last_tick: Optional[float] = None
        self._game_s = 0.0

    def _write(self, event: str, **fields) -> None:
        line = {"t": _stamp(self._clock()), "event": event, **fields}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(line, separators=(",", ":")) + "\n")
        except OSError as exc:
            logger.warning("Tab usage: could not write %s: %s", self.path, exc)

    def tab_open(self, tab: str, via: str) -> None:
        if tab not in TAB_ORDER or via not in VIAS:
            return
        front = bool(self._game_foreground()) if self._game_foreground else False
        self._opened[tab] = self._clock()
        self._write(TAB_OPEN, tab=tab, via=via, game_foreground=front)

    def tab_close(self, tab: str) -> None:
        opened = self._opened.pop(tab, None)
        if opened is None:
            return
        self._write(TAB_CLOSE, tab=tab, seconds=max(0, round(self._clock() - opened)))

    def write(self, action: str, result: str) -> None:
        if not (_WORD.match(action or "") and _WORD.match(result or "")):
            return
        self._write(WRITE, action=action, result=result)

    def note_foreground(self, in_front: bool) -> None:
        """The game is (or is not) in front now: counts the time in game, and
        writes ``game_focus_lost`` when it stops being in front."""
        now = self._clock()
        if self._in_front and self._last_tick is not None:
            self._game_s += max(0.0, now - self._last_tick)
        if self._in_front and not in_front:
            self._write(GAME_FOCUS_LOST)
        self._in_front, self._last_tick = bool(in_front), now

    def end_session(self) -> None:
        """The overlay stopped: ``session`` with the minutes the game was in
        front, when there were any, then start counting again."""
        if self._in_front and self._last_tick is not None:   # a stop is no alt-tab
            self._game_s += max(0.0, self._clock() - self._last_tick)
        minutes = round(self._game_s / 60)
        if self._game_s > 0:
            self._write(SESSION, minutes_in_game=minutes, tabs_enabled=self.tabs_enabled)
        self._game_s, self._last_tick, self._in_front = 0.0, None, False


# ── The summary ──────────────────────────────────────────────────────────────


def read_events(path: Path) -> list[dict]:
    """The events in *path*, oldest first; a line that is not one is skipped."""
    out = []
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        try:
            item = json.loads(raw)
            when = datetime.strptime(item["t"], "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=timezone.utc)
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(item, dict) and item.get("event") in EVENTS:
            item["_when"] = when
            out.append(item)
    out.sort(key=lambda e: e["_when"])
    return out


def columns() -> list[str]:
    cols = ["date_utc", "opens"]
    cols += [f"opens_{tab}_{via}" for tab in TAB_ORDER for via in VIAS]
    cols += ["opens_game_in_front", "alt_tabs_avoided", "alt_tabs", "minutes_in_game",
             "alt_tabs_per_hour", "writes", "tabs_enabled"]
    return cols


def summarize(events: list[dict]) -> list[dict]:
    """One row per UTC day (``columns()``)."""
    lost = [e["_when"] for e in events if e["event"] == GAME_FOCUS_LOST]
    days: dict[str, dict] = defaultdict(lambda: {c: 0 for c in columns()[1:]})
    for e in events:
        row = days[e["_when"].date().isoformat()]
        kind = e["event"]
        if kind == TAB_OPEN and e.get("tab") in TAB_ORDER and e.get("via") in VIAS:
            row["opens"] += 1
            row[f"opens_{e['tab']}_{e['via']}"] += 1
            if e.get("game_foreground") is True:
                row["opens_game_in_front"] += 1
                if not any(0 <= (t - e["_when"]).total_seconds() <= AVOIDED_WINDOW_S
                           for t in lost):
                    row["alt_tabs_avoided"] += 1
        elif kind == GAME_FOCUS_LOST:
            row["alt_tabs"] += 1
        elif kind == SESSION:
            minutes = e.get("minutes_in_game")
            if isinstance(minutes, int) and not isinstance(minutes, bool) and minutes >= 0:
                row["minutes_in_game"] += minutes
            if e.get("tabs_enabled") is True:
                row["tabs_enabled"] = 1
        elif kind == WRITE:
            row["writes"] += 1
    out = []
    for day in sorted(days):
        row = {"date_utc": day, **days[day]}
        minutes = row["minutes_in_game"]
        row["alt_tabs_per_hour"] = round(row["alt_tabs"] * 60 / minutes, 2) if minutes else ""
        out.append(row)
    return out


def export_csv(source: Path, target: Path) -> int:
    """Write *source*'s per-day summary to *target* as CSV; returns the rows."""
    rows = summarize(read_events(source))
    with open(target, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns())
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
