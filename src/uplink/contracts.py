"""Your contracts this game, from Game.log (the ``contracts`` module).

A port of Toad Uplink's reader (``toadlink.ps1`` pack 13 and to-do 4:
``Use-ContractNote``, ``Use-RewardNote``, ``Use-MissionAccept``,
``Use-MissionCrew``, ``Use-MissionEnd`` and the contract lines of
``Use-LogLine``). The game's own notices name each contract by its mission id::

    Added notification "Contract Accepted:  Settle a Score <EM4>[BP]</EM4>
        <EM4>[100 Rep]</EM4>: " [53] to queue. ... MissionId: [9a44...], ObjectiveId: []
    Added notification "New Objective: Go to Asteroid Mining Base: " [54] to queue.
        ... MissionId: [9a44...], ObjectiveId: [724c...]

(each one line in the log).

"Contract Complete / Failed / Abandoned / Withdrawn" end one, as do
``<MissionEnded>`` (any language) and, for one the player abandoned,
``<EndMission> ... CompletionType[Abandon]``. ``<CommsNotifications>`` says
who gave it and what kind it is; ``<PlayerJoined>`` / ``<PlayerLeft>`` how many
are on it. "Received Blueprint" and "You've Earned" go to the contract that
finished 0-6 s before them.

Light: the module reads nothing itself. It listens to the shared ``game_log``
reader only while ``game_watch`` says the game runs, with a pattern that lets
through only these lines, and asks for the current log's earlier lines once
(``backlog``), so the app (re)started mid-game still shows the whole game. A
new log starts it again. Nothing is kept when the game closes.

Private: everything stays in memory and on the app's own page. Nothing is
written, logged or sent anywhere. The player's in-game name (only compared with
an ``<EndMission>`` line) and other players' ids (only counted) never leave
this module.
"""

from __future__ import annotations

import logging
import re
import threading
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Deque, Dict, List, Optional, Set, Tuple

log = logging.getLogger(__name__)

CONTRACT_MAX = (
    60  # the whole game's (Toad's $ContractMax); past it the oldest finished go
)
STEP_MAX = 15  # a contract's steps kept (past it the oldest finished step goes)
REWARD_TIE_S = 6  # a blueprint or reward goes to the contract done 0-6 s before it
REWARDS_MAX = 100  # blueprints and rewards kept for the game
META_MAX = 300  # givers and crews by mission id (cleared past it, as Toad did)

# The lines this module is handed (everything else never reaches it).
LINE_PATTERN = (
    r'Added notification "|<MissionEnded>|<EndMission>|<CommsNotifications> SendCommsNotification'
    r'|<Player(?:Joined|Left)> |" \[\d+\] to queue|User Login Success'
)

_GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_STAMP_RE = re.compile(r"^<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[^>]*>(.*)$")
_CUT_RE = re.compile(r'^\s*: " \[\d+\] to queue')
_TITLE_RE = re.compile(r'Added notification "([^":\r\n]{1,80})')
_REWARD_BODY_RE = re.compile(r'Added notification "[^":\r\n]{1,80}:([^"\r\n]*)')
_NOTE_BODY_RE = re.compile(
    r'Added notification "[^":\r\n]{1,80}:(.*?)"\s*\[\d+\]\s*to queue'
)
_NOTE_CUT_RE = re.compile(r'Added notification "[^":\r\n]{1,80}:(.*)$')
_CONTRACT_NOTE_RE = re.compile(
    r"^(Contract (Accepted|Complete|Completed|Failed|Abandoned|Withdrawn)|New Objective"
    r"|Objective (Complete|Completed|Withdrawn|Failed))$",
    re.IGNORECASE,
)
# Notices the game shows in English: any one of them = an English game.
_ENGLISH_RE = re.compile(
    r"^(Incapacitated|Medical Bed|Exit Bed|Injury Detected|Standby|Entered |Exited |Entering "
    r"|Leaving |Hangar Request|Contract |New Objective|Received Blueprint|Quantum Travel"
    r"|New Member Joined)",
    re.IGNORECASE,
)
_MISSION_ID_RE = re.compile(r"MissionId: \[(" + _GUID + r")\]", re.IGNORECASE)
_OBJECTIVE_ID_RE = re.compile(r"ObjectiveId: \[(" + _GUID + r")\]", re.IGNORECASE)
_ENDED_RE = re.compile(
    r"<MissionEnded>.*?mission_id (" + _GUID + r") - mission_state (MISSION_STATE_\w+)"
)
_ACCEPT_RE = re.compile(
    r"SendCommsNotification \+(\S{1,600}) - .*?Mission: \[(" + _GUID + r")\]"
)
_CREW_RE = re.compile(
    r"<Player(Joined|Left)> .*?mission_id (" + _GUID + r") - player_id (\w{1,40})"
)
_END_MISSION_RE = re.compile(
    r"<EndMission>.*?MissionId\[(" + _GUID + r")\].*?Player\[([^\]\r\n]{1,80})\]"
    r".*?CompletionType\[(\w+)\]"
)
_HANDLE_LINE_RE = re.compile(r"User Login Success - Handle\[([^\]\r\n]{1,80})\]")
_HANDLE_RE = re.compile(r"^[A-Za-z0-9_-]{2,60}$")
_ITEM_KEY_RE = re.compile(r"^@?(item_name\w+)$", re.IGNORECASE)
_REP_RE = re.compile(r"^(\d[\d,.]*)\s*Rep$", re.IGNORECASE)
_TAG_RE = re.compile(r"^[A-Z][A-Z0-9 &\-]{1,22}$")

# Who gave it: the game's organisation code -> a short name (others: the code with spaces).
GIVERS = {
    "FoxwellEnforcement": "Foxwell",
    "InterSec": "InterSec",
    "HeadHunters": "Headhunters",
    "Navy": "UEE Navy",
    "CrusaderSecurity": "Crusader Security",
    "HurstonSecurity": "Hurston Security",
    "MicroTechProtection": "microTech Protection",
    "ArcCorpSecurity": "ArcCorp Security",
    "NineTails": "Nine Tails",
}

ACTIVE, DONE, FAILED, DROPPED = "active", "done", "failed", "dropped"


# ---------------------------------------------------------------- the notices' words


def note_text(s: str, most: int) -> str:
    """A notice's text without the game's markup (Toad's ``Get-NoteText``)."""
    s = re.sub(r"<EM\d>\[[^\]]*\]</EM\d>", " ", s)
    s = re.sub(r"<[^<>]{1,20}>", "", s).replace("\\n", " ")
    s = re.sub(r"\s+", " ", s).strip().rstrip(":").strip()
    if len(s) > most:
        s = s[: most - 1].rstrip() + "\u2026"
    return s


def note_rewards(s: str) -> Tuple[str, ...]:
    """``<EM4>[100 Rep]</EM4> <EM4>[BP]</EM4>`` -> "100 rep", "blueprint" ("?" tags left out)."""
    out: List[str] = []
    for m in re.finditer(r"<EM\d>\[([^\]\?<>]{1,24})\]</EM\d>", s):
        v = m.group(1).strip()
        rep = _REP_RE.match(v)
        if rep:
            v = rep.group(1) + " rep"
        elif v.lower() == "bp":
            v = "blueprint"
        if v and v not in out:
            out.append(v)
    return tuple(out)


@dataclass
class _Tags:
    rep: Optional[int] = None
    bp: str = ""
    ace: str = ""
    tags: Tuple[str, ...] = ()


def note_tags(s: str) -> _Tags:
    """Every tag on a contract (Toad's ``Get-NoteTags``): the rep it pays, [BP] / [BP?],
    [ACE] / [ACE?], and upper-case tags such as the org's division tags."""
    r = _Tags()
    tags: List[str] = []
    for m in re.finditer(r"\[([^\]\[<>\r\n]{1,24})\]", s):
        v = m.group(1).strip()
        low = v.lower()
        rep = _REP_RE.match(v)
        if rep:
            digits = re.sub(r"[,.]", "", rep.group(1))
            if digits.isdigit():
                r.rep = int(digits)
        elif low == "bp":
            r.bp = "yes"
        elif low == "bp?":
            if r.bp != "yes":
                r.bp = "maybe"
        elif low == "ace":
            r.ace = "yes"
        elif low == "ace?":
            if r.ace != "yes":
                r.ace = "maybe"
        elif _TAG_RE.match(v) and v not in tags:
            tags.append(v)
    r.tags = tuple(tags)
    return r


def _spaced(code: str) -> str:
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", code).replace("_", " ").strip()


# ---------------------------------------------------------------- what the page is given


@dataclass(frozen=True)
class Step:
    text: str
    state: (
        str  # open, done, withdrawn, failed, left (still open when the contract ended)
    )
    at: datetime
    ended: Optional[datetime]


@dataclass(frozen=True)
class Contract:
    key: str  # stays the same while the game runs
    name: str
    state: str  # active, done, failed, dropped
    objective: str  # the newest open step
    rewards: Tuple[str, ...]
    at: datetime
    ended: Optional[datetime]
    steps: Tuple[Step, ...]
    rep: Optional[int]
    bp: str
    ace: str
    tags: Tuple[str, ...]
    giver: str
    kind: str
    crew: Optional[int]  # how many players on it now (numbers only, never who)
    crew_most: Optional[int]
    blueprints: Tuple[str, ...]
    earned: Tuple[str, ...]


@dataclass(frozen=True)
class Reward:
    name: str
    at: datetime
    contract: str  # its contract's name, "" = not known


@dataclass(frozen=True)
class ContractsView:
    game: bool = False  # Star Citizen is running
    notices: bool = False  # the game's notices were seen
    english: bool = False  # ... and they are in English
    contracts: Tuple[
        Contract, ...
    ] = ()  # on it first (newest first), then finished (newest first)
    blueprints: Tuple[Reward, ...] = ()  # oldest first
    earned: Tuple[Reward, ...] = ()


# ---------------------------------------------------------------- the reader


class _Ct:
    __slots__ = (
        "name",
        "state",
        "steps",
        "rewards",
        "at",
        "ended",
        "tags",
        "blueprints",
        "earned",
    )

    def __init__(self, at: datetime):
        self.name = ""
        self.state = ACTIVE
        self.steps: "OrderedDict[str, dict]" = OrderedDict()
        self.rewards: Tuple[str, ...] = ()
        self.at = at
        self.ended: Optional[datetime] = None
        self.tags = _Tags()
        self.blueprints: List[str] = []
        self.earned: List[str] = []

    def end(self, how: str, t: datetime) -> None:
        if self.state != ACTIVE:
            return  # the first end counts
        self.state, self.ended = how, t
        for s in self.steps.values():
            if s["state"] == "open":
                s["state"] = "left"


class _Meta:
    __slots__ = ("giver", "kind", "crew", "most")

    def __init__(self):
        self.giver = ""
        self.kind = ""
        self.crew: Set[str] = set()
        self.most = 0


class ContractBook:
    """The game's contracts from its log lines (not thread-safe: ``Contracts`` holds the lock)."""

    def __init__(self, item_name: Callable[[str], str] = lambda key: ""):
        self._item_name = item_name
        self.reset()

    def reset(self) -> None:
        self.contracts: "OrderedDict[str, _Ct]" = OrderedDict()
        self.meta: Dict[str, _Meta] = {}
        self.blueprints: Deque[Reward] = deque(maxlen=REWARDS_MAX)
        self.earned: Deque[Reward] = deque(maxlen=REWARDS_MAX)
        self.cut: Optional[Tuple[str, str, datetime]] = (
            None  # a notice that ran onto the next line
        )
        self.handle = ""
        self.notices = False
        self.english = False

    def feed(self, line: str) -> bool:
        """Read one log line; True when what the page shows may have changed."""
        m = _STAMP_RE.match(line)
        if not m:
            # (a notice's rest on a line of its own, should the game write it without a time)
            cut, self.cut = self.cut, None
            if cut and _CUT_RE.match(line):
                return self._contract_note(cut[0], cut[1], line, cut[2])
            return False
        try:
            t = datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            return False
        text = m.group(2)
        if _CUT_RE.match(text):
            cut, self.cut = self.cut, None
            return bool(cut) and self._contract_note(cut[0], cut[1], text, cut[2])
        self.cut = None
        title_m = _TITLE_RE.search(text)
        if title_m:
            return self._notice(title_m.group(1).strip(), text, t)
        m = _ENDED_RE.search(text)
        if m:
            return self._mission_end(m.group(1), m.group(2), t)
        if "<CommsNotifications>" in text:
            m = _ACCEPT_RE.search(text)
            return bool(m) and self._accept(m.group(2), m.group(1))
        m = _CREW_RE.search(text)
        if m:
            return self._crew(m.group(2), m.group(3), m.group(1) == "Joined")
        m = _END_MISSION_RE.search(text)
        if m:
            # (the name in it is only compared with the player's own, never kept)
            if (
                m.group(3) == "Abandon"
                and self.handle
                and m.group(2).lower() == self.handle.lower()
            ):
                return self._mission_end(m.group(1), "ABANDONED", t)
            return False
        m = _HANDLE_LINE_RE.search(text)
        if m and _HANDLE_RE.match(m.group(1)):
            self.handle = m.group(1)
        return False

    # ---- the notices

    def _notice(self, title: str, text: str, t: datetime) -> bool:
        changed = not self.notices
        self.notices = True
        if not self.english and _ENGLISH_RE.match(title):
            self.english = changed = True
        low = title.lower()
        if low in ("received blueprint", "you've earned"):
            m = _REWARD_BODY_RE.search(text)
            return bool(m) and self._reward(low, m.group(1), t) or changed
        if _CONTRACT_NOTE_RE.match(title):
            m = _NOTE_BODY_RE.search(text)
            if m:
                return self._contract_note(title, m.group(1), text, t) or changed
            m = _NOTE_CUT_RE.search(text)
            if m:
                self.cut = (title, m.group(1), t)
        return changed

    def _contract_note(self, title: str, body: str, ids: str, t: datetime) -> bool:
        m = _MISSION_ID_RE.search(ids)
        mid = m.group(1).lower() if m else ""
        if not mid or not mid.strip("0-"):
            return (
                False  # not a mission of the player's (an offer, or a shared contract)
            )
        m = _OBJECTIVE_ID_RE.search(ids)
        oid = m.group(1).lower() if m else ""
        ct = self.contracts.get(mid)
        low = title.lower()
        if low.startswith("contract "):
            if ct is None:
                ct = self._add(mid, t)
            # (the name without our tags in front: "[ICC] Yellow Level Contract: ..." -> tag ICC)
            name = re.sub(
                r"^\s*(\[[^\]\[]{1,24}\]\s*)+", "", note_text(body, 80)
            ).strip()
            if name:
                ct.name = name
            rewards = note_rewards(body)
            if rewards:
                ct.rewards = rewards
            tags = note_tags(body)
            if tags.rep is not None:
                ct.tags.rep = tags.rep
            if tags.bp:
                ct.tags.bp = tags.bp
            if tags.ace:
                ct.tags.ace = tags.ace
            if tags.tags:
                ct.tags.tags = tags.tags
            if low.endswith("accepted"):
                if ct.state != ACTIVE:
                    ct.state, ct.ended = ACTIVE, None
                ct.at = t
            elif "complete" in low:
                ct.end(DONE, t)
            elif low.endswith("failed"):
                ct.end(FAILED, t)
            elif low.endswith(("abandoned", "withdrawn")):
                ct.end(DROPPED, t)
            return True
        text = note_text(body, 100)
        if low == "new objective":
            if ct is None:  # (one taken before this game's log began)
                ct = self._add(mid, t)
            if not text or ct.state != ACTIVE:
                return True
            key = oid or "text:" + text
            step = ct.steps.get(key)
            if step is not None:  # (the game gave the same step again)
                step.update(text=text, state="open", ended=None)
                return True
            ct.steps[key] = {"text": text, "state": "open", "at": t, "ended": None}
            while len(ct.steps) > STEP_MAX:
                drop = next(
                    (k for k, s in ct.steps.items() if s["state"] != "open"), None
                )
                ct.steps.pop(drop if drop is not None else next(iter(ct.steps)))
            return True
        # Objective Complete / Withdrawn / Failed: that step ends (by its id, else its words)
        if ct is None:
            return False
        step = ct.steps.get(oid) if oid else None
        if step is None:
            step = next(
                (
                    s
                    for s in ct.steps.values()
                    if s["state"] == "open" and s["text"] == text
                ),
                None,
            )
        if step is None:
            return False
        step["ended"] = t
        if low.endswith("withdrawn"):
            step["state"] = "withdrawn"
        elif low.endswith("failed"):
            step["state"] = "failed"
        else:
            step["state"] = "done"
        return True

    def _add(self, mid: str, t: datetime) -> _Ct:
        ct = _Ct(t)
        self.contracts[mid] = ct
        while len(self.contracts) > CONTRACT_MAX:
            drop = next(
                (k for k, c in self.contracts.items() if c.state != ACTIVE), None
            )
            self.contracts.pop(drop if drop is not None else next(iter(self.contracts)))
        return ct

    def _reward(self, title: str, body: str, t: datetime) -> bool:
        name = note_text(body, 80)
        if not name:
            return False
        ct: Optional[_Ct] = None
        for c in self.contracts.values():
            if c.state != DONE or c.ended is None:
                continue
            d = (t - c.ended).total_seconds()
            if 0 <= d <= REWARD_TIE_S and (ct is None or c.ended > ct.ended):
                ct = c
        from_name = (ct.name or "Contract") if ct is not None else ""
        if title == "received blueprint":
            m = _ITEM_KEY_RE.match(name)
            if m:  # (a raw "@item_Name..." key: the game's own text for it)
                found = self._item_name(m.group(1).lower())
                name = (
                    note_text(found, 80)
                    if found
                    else re.sub(r"(?i)^item_name_?", "", m.group(1))
                    .replace("_", " ")
                    .strip()
                )
            if ct is not None and name not in ct.blueprints:
                ct.blueprints.append(name)
            self.blueprints.append(Reward(name, t, from_name))
            return True
        if ct is not None:
            ct.earned.append(name)
        self.earned.append(Reward(name, t, from_name))
        return True

    # ---- the mission lines

    def _meta(self, mid: str) -> _Meta:
        mid = mid.lower()
        m = self.meta.get(mid)
        if m is None:
            if len(self.meta) >= META_MAX:
                self.meta.clear()
            m = self.meta[mid] = _Meta()
        return m

    def _accept(self, mid: str, tags: str) -> bool:
        m = self._meta(mid)
        for part in tags.split(","):
            g = re.match(
                r"^Missions\.Organization\.([A-Za-z0-9_]+)$", part, re.IGNORECASE
            )
            if g and not m.giver:
                m.giver = GIVERS.get(g.group(1)) or _spaced(g.group(1))
                continue
            k = re.match(
                r"^Missions\.MissionType\.([A-Za-z0-9_]+)", part, re.IGNORECASE
            )
            if k and not m.kind and k.group(1) != "Generic":
                m.kind = re.sub(
                    r"\s*Mission$", "", _spaced(k.group(1)), flags=re.IGNORECASE
                ).strip()
        return mid.lower() in self.contracts

    def _crew(self, mid: str, who: str, joined: bool) -> bool:
        m = self._meta(mid)
        if joined:
            m.crew.add(who)
        else:
            m.crew.discard(who)
        m.most = max(m.most, len(m.crew))
        return mid.lower() in self.contracts

    def _mission_end(self, mid: str, how: str, t: datetime) -> bool:
        ct = self.contracts.get(mid.lower())
        if ct is None:
            return False  # only a contract the game told the player about
        if re.search("COMPLETE|SUCCE", how):
            ct.end(DONE, t)
        elif "FAIL" in how:
            ct.end(FAILED, t)
        elif re.search("ABANDON|WITHDRAW|CANCEL", how):
            ct.end(DROPPED, t)
        else:
            return False
        return True

    # ---- the view

    def view(self, game: bool) -> ContractsView:
        if not game:
            return ContractsView()
        on = sorted(
            ((mid, c) for mid, c in self.contracts.items() if c.state == ACTIVE),
            key=lambda p: p[1].at,
            reverse=True,
        )
        done = sorted(
            ((mid, c) for mid, c in self.contracts.items() if c.state != ACTIVE),
            key=lambda p: p[1].ended or p[1].at,
            reverse=True,
        )
        out = []
        for mid, c in (on + done)[:CONTRACT_MAX]:
            steps = tuple(
                Step(s["text"], s["state"], s["at"], s["ended"])
                for s in c.steps.values()
            )
            open_steps = [s.text for s in steps if s.state == "open"]
            me = self.meta.get(mid)
            crew = most = None
            if me is not None and me.most > 0:
                crew, most = len(me.crew), me.most
            out.append(
                Contract(
                    key=f"{c.name}|{c.at.isoformat()}",
                    name=c.name,
                    state=c.state,
                    objective=open_steps[-1] if open_steps else "",
                    rewards=c.rewards,
                    at=c.at,
                    ended=c.ended,
                    steps=steps,
                    rep=c.tags.rep,
                    bp=c.tags.bp,
                    ace=c.tags.ace,
                    tags=c.tags.tags,
                    giver=me.giver if me else "",
                    kind=me.kind if me else "",
                    crew=crew,
                    crew_most=most,
                    blueprints=tuple(c.blueprints),
                    earned=tuple(c.earned),
                )
            )
        return ContractsView(
            True,
            self.notices,
            self.english,
            tuple(out),
            tuple(self.blueprints),
            tuple(self.earned),
        )


# ---------------------------------------------------------------- the module


class Contracts:
    """The ``contracts`` module: a ``ContractBook`` fed by ``game_log`` while the game runs.

    Listeners hear "a new view is ready" (on the reader's or the game watch's
    thread) and read ``view``. Until somebody reads it they are not told again,
    so a backlog of hundreds of lines makes one notice, not hundreds.
    """

    def __init__(
        self, game_log, game_watch, *, item_name: Callable[[str], str] = lambda k: ""
    ):
        self._game_log = game_log
        self._game_watch = game_watch
        self._book = ContractBook(item_name)
        self._lock = threading.Lock()
        self._game = False
        self._version = 0
        self._view: Tuple[int, ContractsView] = (-1, ContractsView())
        self._told = False
        self._listeners: List[Callable[[], None]] = []
        self._unwatch: Optional[Callable[[], None]] = None
        self._unread: Optional[Callable[[], None]] = None

    def start(self) -> None:
        self._unwatch = self._game_watch.subscribe(self._game_changed)

    def stop(self) -> None:
        if self._unwatch is not None:
            self._unwatch()
            self._unwatch = None
        self._game_changed(False)
        with self._lock:
            unread, self._unread = self._unread, None
        if unread is not None:
            unread()

    @property
    def view(self) -> ContractsView:
        with self._lock:
            self._told = False
            if self._view[0] != self._version:
                self._view = (self._version, self._book.view(self._game))
            return self._view[1]

    def listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Hear "the view changed" (on a background thread). Returns a function that stops it."""
        self._listeners.append(listener)

        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop

    # ---- what the services call

    def _game_changed(self, running: bool) -> None:
        running = bool(running)
        with self._lock:
            if running == self._game:
                return
            self._game = running
            unread, self._unread = self._unread, None
            self._book.reset()
            self._version += 1
        if unread is not None:
            unread()
        if running:
            unread = self._game_log.subscribe(
                self._on_line, LINE_PATTERN, backlog=True, on_top=self._on_top
            )
            with self._lock:  # (kept unless the game stopped meanwhile)
                if self._game and self._unread is None:
                    self._unread, unread = unread, None
            if unread is not None:
                unread()
        self._tell()

    def _on_line(self, line: str) -> None:
        with self._lock:
            if not self._game or not self._book.feed(line):
                return
            self._version += 1
        self._tell()

    def _on_top(self) -> None:
        """The log starts again from its first line: a new game (or the backlog)."""
        with self._lock:
            self._book.reset()
            self._version += 1
        self._tell()

    def _tell(self) -> None:
        with self._lock:
            if self._told:
                return
            self._told = True
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                log.warning("contracts: a listener failed", exc_info=True)


# ---------------------------------------------------------------- blueprint names

_ITEM_NAMES_MAX = 200


def english_item_name_reader() -> Callable[[str], str]:
    """A raw ``item_Name...`` key's English text from the cached base.ini, looked up only
    when a blueprint notice carries one (rare), and remembered."""
    found: Dict[str, str] = {}

    def lookup(key: str) -> str:
        key = key.lower()
        if key in found:
            return found[key]
        text = ""
        try:
            from src.utils.settings import AppSettings

            path = AppSettings.get_base_ini_leaf("english")
            if path.is_file():
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    for line in f:
                        k, sep, v = line.partition("=")
                        if sep and k.split(",")[0].strip().lower() == key:
                            text = v.rstrip("\r\n")
                            break
        except Exception:  # noqa: BLE001 - no name: the key made readable instead
            log.debug("contracts: blueprint name not read", exc_info=True)
        if len(found) >= _ITEM_NAMES_MAX:
            found.clear()
        found[key] = text
        return text

    return lookup


def start(ctx) -> Contracts:
    """The ``contracts`` module's entry point (``modules.MODULES``)."""
    contracts = Contracts(
        ctx.service("game_log"),
        ctx.service("game_watch"),
        item_name=english_item_name_reader(),
    )
    contracts.start()
    return contracts


__all__ = [
    "start",
    "Contract",
    "ContractBook",
    "Contracts",
    "ContractsView",
    "Reward",
    "Step",
    "LINE_PATTERN",
    "note_rewards",
    "note_tags",
    "note_text",
]
