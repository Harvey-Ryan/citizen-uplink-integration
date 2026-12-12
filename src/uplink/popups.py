"""Toad Uplink's pop-ups and LATEST POP-UPS, from the help and party modules.

Toad's helper (``toadlink.ps1``: ``Show-Note``, ``Save-Note``) put a small
window over the game when something happened to you or your org: a help call
(someone needs help, yours was sent, help is on the way, all clear), a party
invite or an ask to join (with JOIN / LET IN), a party note (let in, taken
out, ended), a callout from a lead, a crew call or an emote. It kept the last
20 in ``notes.json`` for the app's LATEST POP-UPS box, also while pop-ups
were switched off; the in-game name a call carries was shown, never kept.

Here ``PopupFeed`` turns each new view of the ``help`` and ``party`` modules
into those pop-ups (each thing once), and ``NoteLog`` keeps the last 20 for
LATEST POP-UPS. No Qt: the window is ``src/gui/uplink_popup.py``, the joining
up ``src/uplink/popup_sink.py``.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

log = logging.getLogger(__name__)

KEEP = 20  # LATEST POP-UPS (Toad's notes.json)
STATES = ("red", "amber", "green", "grey")
# Toad's help call headings ($HelpHeads) and "needs ..." words, by HELP KIND
HELP_HEADS = {
    "": "Help needed!",
    "medic": "Medic needed!",
    "backup": "Backup needed!",
    "fuel": "Fuel needed!",
    "mining": "Mining help needed!",
}
KIND_SAY = {
    "": "help",
    "medic": "a medic",
    "backup": "backup",
    "fuel": "fuel",
    "mining": "mining help",
}
# Toad's $PartyWords for crew calls and emotes: heading, sentence ({0} = who), colour
CALL_WORDS = {
    "form-up": ("Form up!", "{0}: form up on me.", "green"),
    "on-me": ("On me!", "{0}: on me, follow my lead.", "green"),
    "hold": ("Hold!", "{0}: hold position.", "amber"),
    "quantum": ("Quantum!", "{0}: get ready to quantum.", "green"),
    "weapons-free": ("Weapons free!", "{0}: weapons free.", "amber"),
    "pirates": ("Pirates!", "{0}: pirates!", "red"),
    "toad-down": ("Crew down!", "{0}: one of us is down, get to them!", "red"),
    "regroup": ("Regroup!", "{0}: regroup.", "green"),
    "head-home": ("Heading home", "{0}: we're heading home.", "green"),
    "gg": ("GG, crew!", "{0}: good game, crew!", "green"),
}
EMOTE_WORDS = {
    "o7": ("o7", "{0}: o7", "green"),
    "gg": ("GG", "{0}: GG!", "green"),
    "thanks": ("Thanks!", "{0} says thanks.", "green"),
    "hand": ("Need a hand!", "{0} could use a hand.", "red"),
}
EMOTE_TO_YOU = {
    "o7": "{0} to you: o7",
    "gg": "{0} to you: GG!",
    "thanks": "{0} says thanks to you.",
    "hand": "{0} could use a hand from you.",
}
ASK_WORDS = {
    "yes": ("{0} let you into the party.", "green"),
    "no": ("{0} didn't let you in this time.", "grey"),
    "out": ("{0} took you out of the party.", "grey"),
    "ended": ("{0} ended the party.", "grey"),
}
ONWAY_KEY_WORDS = "Ctrl+Alt+Insert"


@dataclass(frozen=True)
class Pop:
    """One pop-up. *who* and *copy* (an in-game name) are never kept; *action* is
    the pop-up's button: ``onway`` (a help call, *target* = its id), ``join``
    (a party invite) or ``letin`` (an ask to join; *target* = the ask's id)."""

    head: str
    body: str
    state: str = "green"
    band: str = "ASOP"
    secs: int = 8
    action: str = ""
    target: str = ""
    who: str = ""
    hint: str = ""
    keep: bool = True
    copy: str = ""  # put on the clipboard when it pops (the caller's in-game name)


def _where(place: str, system: str) -> str:
    if place and system and system not in place:
        return f"{place} ({system})"
    return place or system


class PopupFeed:
    """What pops up as the modules' views change. *emit(pop)* gets each one.
    One feed lives as long as the app, so a module switched off and on again
    doesn't pop the same call twice."""

    def __init__(self, emit: Callable[[Pop], None]):
        self._emit = emit
        self._popped_calls: Set[str] = set()
        self._open: Dict[str, object] = {}  # other players' open calls we popped
        self._answered: Set[str] = set()
        self._mine = None
        self._help_fed = False
        self._seen_asks: Set[str] = set()
        self._seen_heard: Set[int] = set()
        self._party_fed = False

    # ---- help calls --------------------------------------------------------------------

    def help_view(self, view) -> None:
        if getattr(view, "status", "") != "ready":
            return
        first = not self._help_fed
        self._help_fed = True
        calls = {c.id: c for c in view.calls}
        for cid, call in calls.items():
            if cid not in self._popped_calls and not call.on_it:
                self._popped_calls.add(cid)
                self._emit(self._call_pop(call, view.shard))
            if call.on_it and cid not in self._answered:
                self._answered.add(cid)
                if cid in self._open:
                    self._emit(self._onway_pop(call))
            self._open[cid] = call
        for cid in [c for c in self._open if c not in calls]:
            call = self._open.pop(cid)
            self._emit(
                Pop(
                    "All clear",
                    f"{call.username}'s help call is closed.",
                    "green",
                    "HELP CALL",
                    6,
                )
            )
        self._mine_changed(view.mine, first)

    def _mine_changed(self, mine, first: bool) -> None:
        old, self._mine = self._mine, mine
        if mine is None:
            if old is not None:
                self._emit(
                    Pop("Help call closed", "Glad you're OK.", "green", "HELP CALL", 6)
                )
            return
        fresh = old is None or old.id != mine.id
        if fresh and not first:
            where = _where(mine.place, mine.system)
            body = f"Your org can see it: you need {KIND_SAY.get(mine.kind, 'help')}"
            body += f" at {where}." if where else "."
            self._emit(
                Pop(
                    "Help call sent",
                    body + " Press Ctrl+Alt+H again to close it.",
                    "red",
                    "HELP CALL",
                    10,
                )
            )
        before = () if fresh else old.helpers
        new = [h for h in mine.helpers if h not in before]
        if new and not first:
            verb = "is" if len(new) == 1 else "are"
            self._emit(
                Pop(
                    "Help is on the way!",
                    f"{', '.join(new)} {verb} coming.",
                    "green",
                    "HELP CALL",
                    10,
                )
            )

    def _call_pop(self, call, shard: str) -> Pop:
        bits = [f"{call.username} needs {KIND_SAY.get(call.kind, 'help')}"]
        where = _where(call.place, call.system)
        body = bits[0] + (f" at {where}." if where else ".")
        if call.ship:
            body += f" Ship: {call.ship}."
        if shard and call.shard:
            body += (
                " Same server as you." if shard == call.shard else " On another server."
            )
        if call.helpers:
            body += " On the way: " + ", ".join(call.helpers) + "."
        hint = (
            "Copies their in-game name and tells them you're on your way. "
            if call.handle
            else "Tells them you're on your way. "
        )
        hint += f"In the game press {ONWAY_KEY_WORDS}, or Alt+Tab out and click."
        return Pop(
            HELP_HEADS.get(call.kind, HELP_HEADS[""]),
            body,
            "red",
            "HELP CALL",
            20,
            action="onway",
            target=call.id,
            who=call.handle,
            hint=hint,
        )

    @staticmethod
    def _onway_pop(call) -> Pop:
        body = f"{call.username} knows you're coming."
        if call.handle:
            body += " Their in-game name is copied: add them as a friend in the game."
        where = _where(call.place, call.system)
        if where:
            body += f" They're at {where}."
        return Pop(
            "On your way!",
            body,
            "green",
            "HELP CALL",
            10,
            who=call.handle,
            copy=call.handle,
        )

    # ---- the party ---------------------------------------------------------------------

    def party_view(self, view) -> None:
        if getattr(view, "status", "") != "ready":
            return
        first = not self._party_fed
        self._party_fed = True
        for ask in getattr(view, "asks", ()):
            if ask.id in self._seen_asks:
                continue
            self._seen_asks.add(ask.id)
            if ask.kind == "invite":
                self._emit(
                    Pop(
                        "Party invite",
                        f"{ask.from_name} invites you to their party.",
                        "amber",
                        "PARTY",
                        15,
                        action="join",
                        target=ask.id,
                        hint="Alt+Tab out to press JOIN, or answer on the Toad page's SOCIAL.",
                    )
                )
            elif ask.kind == "request":
                self._emit(
                    Pop(
                        "Asks to join",
                        f"{ask.from_name} asks to join your party.",
                        "amber",
                        "PARTY",
                        15,
                        action="letin",
                        target=ask.id,
                        hint="Alt+Tab out to press LET IN, or answer on the Toad page's SOCIAL.",
                    )
                )
        for ask in getattr(view, "told", ()):
            if ask.id in self._seen_asks:
                continue
            self._seen_asks.add(ask.id)
            words = ASK_WORDS.get(ask.kind)
            if words and not first:
                self._emit(
                    Pop("Party", words[0].format(ask.from_name), words[1], "PARTY", 6)
                )
        for event in getattr(view, "heard", ()):
            if event.id in self._seen_heard:
                continue
            self._seen_heard.add(event.id)
            if not first and not event.you:
                pop = self._event_pop(event)
                if pop is not None:
                    self._emit(pop)

    @staticmethod
    def _event_pop(event) -> Optional[Pop]:
        who = event.from_name
        if event.kind == "callout":
            from src.utils.asop_party import CALLOUTS

            words = CALLOUTS.get(event.what)
            if not words:
                return None
            to = (
                "everyone"
                if event.to_squad in ("", "all")
                else f"squad {event.to_squad}"
            )
            return Pop(
                words[0], f"{words[1]}\nfrom {who}, to {to}", "green", "CALLOUT", 8
            )
        if event.kind == "call":
            words = CALL_WORDS.get(event.what)
            if not words:
                return None
            return Pop(words[0], words[1].format(who), words[2], "CREW CALL", 7)
        if event.kind == "emote":
            words = EMOTE_WORDS.get(event.what)
            if not words:
                return None
            body = (
                EMOTE_TO_YOU[event.what].format(who)
                if event.to_you
                else words[1].format(who)
            )
            return Pop(words[0], body, words[2], "EMOTE", 7)
        return None


class NoteLog:
    """LATEST POP-UPS: the last ``KEEP`` pop-ups, newest last, in *path*
    (a JSON list of ``{t, head, body, state}``; never an in-game name)."""

    def __init__(self, path: Optional[Path], clock: Callable[[], float] = time.time):
        self._path = path
        self._clock = clock
        self._items: Optional[List[dict]] = None

    def _load(self) -> List[dict]:
        if self._items is None:
            self._items = []
            try:
                if self._path is not None and self._path.is_file():
                    raw = json.loads(self._path.read_text(encoding="utf-8"))
                    self._items = [_clean_note(n) for n in raw if _clean_note(n)][
                        -KEEP:
                    ]
            except (OSError, ValueError, TypeError):
                log.warning("LATEST POP-UPS: the kept pop-ups could not be read")
        return self._items

    def add(self, pop: Pop) -> None:
        if not pop.keep:
            return
        items = self._load()
        items.append(
            {
                "t": self._clock(),
                "head": pop.head,
                "body": pop.body,
                "state": pop.state if pop.state in STATES else "green",
            }
        )
        del items[:-KEEP]
        if self._path is None:
            return
        try:
            from src.utils.atomic_io import atomic_write_text

            self._path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(self._path, json.dumps(items, ensure_ascii=False))
        except OSError:
            log.warning("LATEST POP-UPS: the pop-up could not be kept")

    def model(self, now: Optional[float] = None) -> dict:
        """The page's ``latest`` model (Toad's: newest on top, the time it came)."""
        now = self._clock() if now is None else now
        today = datetime.fromtimestamp(now).date()
        items = []
        for note in reversed(self._load()):
            when = datetime.fromtimestamp(note["t"])
            items.append(
                {
                    "head": note["head"],
                    "line": "  ".join(
                        part.strip()
                        for part in note["body"].splitlines()
                        if part.strip()
                    ),
                    "state": note["state"],
                    "when": (
                        when.strftime("%H:%M")
                        if when.date() == today
                        else when.strftime("%a %H:%M")
                    ),
                }
            )
        return {
            "title": "LATEST POP-UPS",
            "sub": "newest on top",
            "state": "green",
            "items": items,
        }


def _clean_note(note) -> Optional[dict]:
    if not isinstance(note, dict):
        return None
    t, head, body = note.get("t"), note.get("head"), note.get("body")
    if (
        not isinstance(t, (int, float))
        or isinstance(t, bool)
        or not isinstance(head, str)
    ):
        return None
    state = note.get("state") if note.get("state") in STATES else "green"
    return {
        "t": float(t),
        "head": head[:80],
        "body": body[:400] if isinstance(body, str) else "",
        "state": state,
    }


__all__ = ["Pop", "PopupFeed", "NoteLog", "KEEP", "ONWAY_KEY_WORDS"]
