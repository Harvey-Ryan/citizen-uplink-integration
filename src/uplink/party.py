"""Parties (merge chunk 9 part 2): squads, leads, callouts and emotes, on ASOP.

Toad Uplink kept parties on its own server on the gaming PC and read them from
``social.json``, which its helper rewrote every few seconds. Here ASOP holds
them (v1.75.0 and v1.76.0, ``asop_party``) and this module, while switched on:

* reads the party when it starts, again whenever ASOP's live stream
  (``asop_stream``) says the party changed, and every ``SAFETY_S`` only while
  that stream is down;
* sends the heartbeat ASOP asks for (``beatMs``, 5 s) only while the player
  is in a party: it says the player is still there and answers the party's
  state, so members see each other's changes on their own beat;
* runs the page's party presses: new, join, leave, end, private or open,
  squads, squad leads, the lead, take out, answering invites and requests,
  callouts and emotes.

Every request runs on the shared ``asop_calls`` thread. Calls, emotes and
callouts that reach the player are kept in memory for the page: the last
``CALLOUT_LOG`` callouts and each member's emote for ``SAY_S`` seconds. Health,
oxygen and fuel are not sent yet (they wait for the telemetry service).

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, replace
from typing import Callable, List, Optional, Tuple

from src.uplink.help_calls import (
    LOADING,
    NEEDS_SIGN_IN,
    OFFLINE,
    READY,
    SERVER_OFF,
    SIGNED_OUT,
    SAFETY_S,
)
from src.utils import asop_party as ap

log = logging.getLogger(__name__)

SAY_S = 7.0  # an emote's bubble on the sender's row (Toad's item 74)
CALLOUT_LOG = 12  # callouts kept for the page (Toad's CoLog17)
ASKED_S = 120.0  # ASOP's PARTY_ASK_MS: a request to a private party waits this long

NOTES = {
    "new": "New party made: copy its code and give it to friends.",
    "joined": "You joined the party.",
    "asked": "Asked to join: waiting for its leader.",
    "already": "You're already in that party.",
    "left": "You left the party.",
    "ended": "The party is over.",
    "private": "Your party is private: only people you let in can join.",
    "open": "Your party is open: anyone with the code can join.",
    "out": "Taken out of the party.",
    "invited": "Invite sent.",
    "let-in": "Let in.",
}
HEARD_KEEP = 20  # PartyView.heard / told: enough for a pop-up feed to tell new from old
ASK_NOTES = {
    "yes": "{who} let you in.",
    "no": "{who} didn't let you in.",
    "out": "{who} took you out of the party.",
    "ended": "{who} ended the party.",
}


@dataclass(frozen=True)
class Callout:
    id: int
    what: str
    from_name: str
    you: bool
    to: str  # "all" or a squad
    at: float  # monotonic


@dataclass(frozen=True)
class PartyView:
    status: str = LOADING
    party: Optional[ap.Party] = None
    asks: tuple = ()  # invites and requests waiting for the player
    asked: str = ""  # the code of a private party the player asked to join
    callouts: tuple = ()  # newest last
    says: tuple = ()  # (member ref, text, to you, until) for live bubbles
    heard: tuple = ()  # the newest crew calls, emotes and callouts (asop_party.Event), for pop-ups
    told: tuple = ()  # the newest yes / no / out / ended notes (asop_party.Ask), for pop-ups
    busy: bool = False
    note: str = ""


def _stored_token() -> Optional[str]:
    from src.uplink.services.asop_stream import stored_token

    return stored_token()


def _request(*args, **kwargs):
    from src.utils.asop_link import request_json

    return request_json(*args, **kwargs)


class PartyModule:
    def __init__(
        self,
        calls,
        stream,
        *,
        request: Callable = _request,
        token_fn: Callable[[], Optional[str]] = _stored_token,
        clock: Callable[[], float] = time.monotonic,
        on_change: Callable[[PartyView], None] = lambda view: None,
    ):
        self._calls = calls
        self._stream = stream
        self._request = request
        self._token_fn = token_fn
        self._clock = clock
        self._listeners: List[Callable[[PartyView], None]] = [on_change]
        self._lock = threading.Lock()
        self._view = PartyView()
        self._unsubs: List[Callable[[], None]] = []
        self._stream_up = False
        self._top: Optional[int] = None  # the newest event id seen (None: none asked for yet)
        self._beat_s = ap.DEFAULT_BEAT_MS / 1000
        self._asked_at = 0.0
        self._key = f"party:{id(self)}"
        # Toad's 3D models for the page, fetched on the same asop_calls thread (chunk 11).
        from src.uplink.models_cache import ModelFetcher

        self.models = ModelFetcher(
            calls, lambda method, path, token=None: request(method, path, token, None), token_fn
        )

    # ---- module life ----------------------------------------------------------------------

    def start(self) -> None:
        self._unsubs.append(self._stream.subscribe(self.refresh, self._on_stream, kinds={"party"}))
        self.refresh()

    def stop(self) -> None:
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                log.debug("party: unsubscribe failed", exc_info=True)
        self._unsubs.clear()
        for suffix in (":safety", ":beat"):
            self._calls.cancel(self._key + suffix)
        with self._lock:
            self._view = PartyView()

    @property
    def view(self) -> PartyView:
        with self._lock:
            return self._view

    def listen(self, listener: Callable[[PartyView], None]) -> Callable[[], None]:
        """Hear every new view (on the asop_calls thread). Returns a function that stops it."""
        self._listeners.append(listener)

        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop

    def member_id(self, ref: str) -> Optional[str]:
        """The Discord id behind a page ``ref`` (members of the player's party only)."""
        party = self.view.party
        if party is None:
            return None
        return next((m.discord_id for m in party.members if m.ref == ref), None)

    # ---- what the page does ---------------------------------------------------------------

    def refresh(self) -> None:
        self._calls.run(self._fetch)

    def new_party(self, private: bool = False) -> None:
        self._press(*ap.NEW, {"private": bool(private)})

    def join(self, typed: str) -> bool:
        code = ap.normalise_code(typed)
        if not code:
            self._set(lambda v: replace(v, note="That isn't a party code: 6 letters and numbers."))
            return False
        self._press(*ap.JOIN, {"code": code}, asked=code)
        return True

    def leave(self) -> None:
        self._press(*ap.LEAVE)

    def end(self) -> None:
        self._press(*ap.END)

    def set_private(self, on: bool) -> None:
        self._press(*ap.PRIVATE, {"private": bool(on)})

    def cancel_ask(self) -> None:
        """Toad's CANCEL under "Asked to join": ASOP lets the request run out,
        the page forgets it."""
        self._asked_at = 0.0
        self._set(lambda v: replace(v, asked=""))

    def answer(self, ask_id: str, yes: bool) -> None:
        self._press("POST", ap.ask_path(ask_id), {"yes": bool(yes)})

    def set_squad(self, ref: str, squad: str) -> None:
        if squad in ap.SQUADS or squad == "":
            self._member_change(ref, {"squad": squad})

    def set_squad_lead(self, ref: str, on: bool) -> None:
        self._member_change(ref, {"squadLead": bool(on)})

    def make_leader(self, ref: str) -> None:
        self._member_change(ref, {"leader": True})

    def take_out(self, ref: str) -> None:
        discord_id = self.member_id(ref)
        if discord_id:
            self._press("DELETE", ap.member_path(discord_id))

    def callout(self, what: str, to: str) -> None:
        if what in ap.CALLOUTS and (to == "all" or to in ap.SQUADS):
            self._send_call(ap.CALLOUT, {"what": what, "to": to})

    def emote(self, what: str, ref: str = "") -> None:
        if what not in ap.EMOTES:
            return
        to = self.member_id(ref) if ref else None
        self._send_call(ap.CALLS, {"kind": "emote", "what": what, "to": to})

    def crew_call(self, what: str) -> None:
        if what in ap.CREW_CALLS:
            self._send_call(ap.CALLS, {"kind": "call", "what": what})

    # ---- the requests (on the asop_calls thread) ------------------------------------------

    def _call_asop(self, method: str, path: str, body=None):
        token = self._token_fn()
        if not token:
            raise _NoToken()
        return self._request(method, path, token, body)

    def _fetch(self) -> None:
        try:
            data = self._call_asop("GET", ap.get_path(self._top))
        except Exception as exc:  # noqa: BLE001 - every failure is a status
            self._failed(exc)
            return
        self._apply(ap.parse(data))

    def _beat(self) -> None:
        if self.view.party is None:
            return
        body = {"away": False}
        if self._top is not None:
            body["since"] = self._top
        try:
            data = self._call_asop(*ap.BEAT, body)
        except Exception as exc:  # noqa: BLE001
            self._failed(exc)
            self._schedule()
            return
        self._apply(ap.parse(data))

    def _press(self, method: str, path: str, body=None, asked: str = "") -> None:
        if not self._set(lambda v: None if v.busy else replace(v, busy=True)):
            return

        def run() -> None:
            try:
                data = self._call_asop(method, path, body)
            except Exception as exc:  # noqa: BLE001
                self._set(lambda v: replace(v, busy=False))
                self._failed(exc, pressed=True)
                return
            done = ap.done_of(data)
            if done == "asked" and asked:
                self._asked_at = self._clock()
                self._set(lambda v: replace(v, asked=asked))
            self._set(lambda v: replace(v, busy=False, note=NOTES.get(done, v.note)))
            self._apply(ap.parse(data))

        self._calls.run(run)

    def _member_change(self, ref: str, body: dict) -> None:
        discord_id = self.member_id(ref)
        if discord_id:
            self._press("PATCH", ap.member_path(discord_id), body)

    def _send_call(self, route: Tuple[str, str], body: dict) -> None:
        def run() -> None:
            try:
                self._call_asop(*route, body)
            except Exception as exc:  # noqa: BLE001
                self._failed(exc, pressed=True)
                return
            self._fetch()

        self._calls.run(run)

    # ---- what ASOP said -------------------------------------------------------------------

    def _apply(self, state: ap.PartyState) -> None:
        now = self._clock()
        self._beat_s = max(1.0, state.beat_ms / 1000)
        first = self._top is None
        self._top = max(state.top, self._top or 0)
        notes = [
            ASK_NOTES[a.kind].format(who=a.from_name) for a in state.asks if a.kind in ASK_NOTES
        ]
        waiting = tuple(a for a in state.asks if a.kind in ("invite", "request"))
        told_now = tuple(a for a in state.asks if a.kind in ASK_NOTES)
        party = state.party

        def change(v: PartyView) -> PartyView:
            callouts = list(v.callouts) if party is not None else []
            says = [s for s in v.says if s[3] > now] if party is not None else []
            heard = list(v.heard)
            if not first:
                for e in state.events:
                    heard.append(e)
                    if e.kind == "callout" and e.what in ap.CALLOUTS:
                        callouts.append(Callout(e.id, e.what, e.from_name, e.you, e.to_squad, now))
                    elif e.kind in ("emote", "call") and party is not None:
                        ref = next((m.ref for m in party.members if m.discord_id == e.from_id), "")
                        if ref:
                            what = e.what if e.kind == "emote" else "call:" + e.what
                            says = [s for s in says if s[0] != ref]
                            says.append((ref, what, e.to_you, now + SAY_S))
            asked = v.asked
            if party is not None or (asked and now - self._asked_at > ASKED_S):
                asked = ""
            return replace(
                v,
                status=READY,
                party=party,
                asks=waiting,
                asked=asked,
                callouts=tuple(callouts[-CALLOUT_LOG:]),
                says=tuple(says),
                heard=tuple(heard[-HEARD_KEEP:]),
                told=(v.told + told_now)[-HEARD_KEEP:],
                note=notes[-1] if notes else v.note,
            )

        self._set(change)
        self._schedule()

    def _schedule(self) -> None:
        if not self._unsubs:
            return
        if self.view.party is not None:
            self._calls.later(self._key + ":beat", self._beat_s, self._beat)
            self._calls.cancel(self._key + ":safety")  # the beat reads the party too
            return
        self._calls.cancel(self._key + ":beat")
        if self._stream_up:
            self._calls.cancel(self._key + ":safety")
        else:
            self._calls.later(self._key + ":safety", SAFETY_S, self._fetch)

    def _on_stream(self, state: str) -> None:
        self._stream_up = state == "up"
        self._schedule()

    def _failed(self, exc: Exception, pressed: bool = False) -> None:
        from src.utils.asop_link import AsopError, AsopSignedOut

        if isinstance(exc, (_NoToken, AsopSignedOut)):
            status = SIGNED_OUT
        elif isinstance(exc, AsopError) and exc.code == "not_enabled":
            status = SERVER_OFF
        elif isinstance(exc, AsopError) and exc.code == "missing_scope":
            status = NEEDS_SIGN_IN
        elif isinstance(exc, AsopError) and 400 <= exc.status < 500 and pressed:
            # ASOP's own words: "That party is full (12 people)." and the like
            self._set(lambda v: replace(v, note=str(exc)))
            return
        elif isinstance(exc, AsopError) and exc.status == 429:
            return
        else:
            log.info("ASOP: party failed (%s)", getattr(exc, "status", exc.__class__.__name__))
            status = OFFLINE
        note = "That didn't go: ASOP can't be reached." if pressed and status == OFFLINE else ""
        self._set(lambda v: replace(v, status=status, note=note or v.note))
        self._schedule()

    def _set(self, change: Callable[[PartyView], Optional[PartyView]]) -> bool:
        with self._lock:
            new = change(self._view)
            if new is None:
                return False
            changed = new != self._view
            self._view = new
        if changed:
            for listener in list(self._listeners):
                try:
                    listener(new)
                except Exception:
                    log.warning("party: a listener failed", exc_info=True)
        return True


class _NoToken(Exception):
    pass


def start(ctx) -> PartyModule:
    """The ``party`` module's entry point (``modules.MODULES``)."""
    party = PartyModule(ctx.service("asop_calls"), ctx.service("asop_stream"))
    party.start()
    return party


__all__ = ["start", "PartyModule", "PartyView", "Callout", "SAY_S", "CALLOUT_LOG", "NOTES"]
