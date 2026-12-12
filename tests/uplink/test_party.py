"""Chunk 9 part 2: the party module against a fake ASOP and a fake live stream."""

import itertools
import threading
import time

from src.uplink import help_calls as hc
from src.uplink import party as pm
from src.uplink.services.asop_calls import AsopCalls
from src.utils import asop_party as ap
from src.utils.asop_link import AsopError
from tests.uplink.test_help_calls import FakeStream, _Clock


class FakePartyAsop:
    """ASOP's party rules, enough for a few players."""

    def __init__(self):
        self.parties = {}
        self.member_of = {}
        self.asks = []
        self.events = []
        self.ids = itertools.count(1)
        self.codes = iter(["AAA-AAA", "BBB-BBB", "CCC-CCC", "DDD-DDD"])
        self.lock = threading.Lock()
        self.streams = {}
        self.sent = []

    def client(self, user):
        def request(method, path, token, body=None):
            self.sent.append((user, method, path, body))
            with self.lock:
                answer = self._answer(
                    user,
                    method,
                    path.split("?")[0],
                    body,
                    int(path.split("since=")[1]) if "since=" in path else None,
                )
            if method not in ("GET", "PUT"):
                for stream in list(self.streams.values()):
                    stream.notice("party")
            return answer

        return request

    def _state(self, user, since=None):
        code = self.member_of.get(user)
        party = None
        if code:
            p = self.parties[code]
            party = {
                "code": code,
                "private": p["private"],
                "youLead": p["leader"] == user,
                "leaderId": p["leader"],
                "leadSquad": p["squad"][user] if p["slead"].get(user) else "",
                "max": 12,
                "squads": [],
                "members": [
                    {
                        "discordId": u,
                        "username": u,
                        "squad": p["squad"].get(u, ""),
                        "squadLead": p["slead"].get(u, False),
                        "leader": p["leader"] == u,
                        "you": u == user,
                        "state": "online",
                        "goneMinutes": None,
                        "vitals": None,
                        "vitalsAt": None,
                        "help": False,
                    }
                    for u in p["members"]
                ],
            }
        asks = [
            {
                "id": a["id"],
                "kind": a["kind"],
                "fromId": a["from"],
                "fromName": a["from"],
                "at": "",
                "expiresAt": "",
            }
            for a in self.asks
            if a["to"] == user
        ]
        self.asks = [
            a for a in self.asks if not (a["to"] == user and a["kind"] not in ("invite", "request"))
        ]
        mine = [e for e in self.events if e["code"] == code]
        events = (
            []
            if since is None
            else [
                {
                    "id": e["id"],
                    "kind": e["kind"],
                    "what": e["what"],
                    "fromId": e["from"],
                    "fromName": e["from"],
                    "you": e["from"] == user,
                    "toId": e["to"],
                    "toYou": e["to"] == user,
                    "toSquad": e["sq"],
                    "at": "",
                }
                for e in mine
                if e["id"] > since and (e["to"] in (None, user) or e["from"] == user)
            ]
        )
        return {
            "party": party,
            "asks": asks,
            "beatMs": 5000,
            "events": events,
            "eventsTop": max([e["id"] for e in mine], default=0),
        }

    def _leave(self, user):
        code = self.member_of.pop(user, None)
        if code:
            p = self.parties[code]
            p["members"].remove(user)
            if not p["members"]:
                del self.parties[code]
            elif p["leader"] == user:
                p["leader"] = p["members"][0]

    def _write(self, user, done):
        return {"done": done, "state": self._state(user)}

    def _answer(self, user, method, path, body, since):
        if method == "GET":
            return self._state(user, since)
        if method == "PUT":
            return self._state(user, (body or {}).get("since"))
        if path == "/party" and method == "POST":
            self._leave(user)
            code = next(self.codes)
            self.parties[code] = {
                "private": body["private"],
                "leader": user,
                "members": [user],
                "squad": {},
                "slead": {},
            }
            self.member_of[user] = code
            return self._write(user, "new")
        if path == "/party/join":
            p = self.parties.get(body["code"])
            if p is None:
                raise AsopError(404, "No party with that code right now.", "gone")
            if p["private"]:
                self.asks.append(
                    {
                        "id": f"k{next(self.ids)}",
                        "kind": "request",
                        "from": user,
                        "to": p["leader"],
                        "code": body["code"],
                    }
                )
                return self._write(user, "asked")
            self._leave(user)
            p["members"].append(user)
            self.member_of[user] = body["code"]
            return self._write(user, "joined")
        if path.startswith("/party/asks/"):
            ask = next(a for a in self.asks if a["id"] == path.rsplit("/", 1)[1])
            self.asks.remove(ask)
            if body["yes"]:
                self._leave(ask["from"])
                self.parties[ask["code"]]["members"].append(ask["from"])
                self.member_of[ask["from"]] = ask["code"]
            self.asks.append(
                {
                    "id": f"k{next(self.ids)}",
                    "kind": "yes" if body["yes"] else "no",
                    "from": user,
                    "to": ask["from"],
                    "code": "",
                }
            )
            return self._write(user, "let-in" if body["yes"] else "no")
        if path == "/party/leave":
            self._leave(user)
            return self._write(user, "left")
        if path.startswith("/party/members/"):
            target = path.rsplit("/", 1)[1]
            p = self.parties[self.member_of[user]]
            if p["leader"] != user:
                raise AsopError(403, "Only the party's leader can do that.")
            if method == "DELETE":
                self._leave(target)
                self.asks.append(
                    {"id": f"k{next(self.ids)}", "kind": "out", "from": user, "to": target}
                )
                return self._write(user, "out")
            if "squad" in body:
                p["squad"][target] = body["squad"]
            if "squadLead" in body:
                p["slead"][target] = body["squadLead"]
            if body.get("leader"):
                p["leader"] = target
            return self._write(user, "changed")
        if path in ("/party/callouts", "/party/calls"):
            code = self.member_of[user]
            self.events.append(
                {
                    "id": next(self.ids),
                    "kind": body.get("kind", "callout"),
                    "what": body["what"],
                    "from": user,
                    "to": body.get("to") if path == "/party/calls" else None,
                    "sq": body.get("to") if path == "/party/callouts" else None,
                    "code": code,
                }
            )
            return {"id": 1, "heard": 1}
        raise AssertionError((method, path))


def _player(asop, user, calls, clock=None):
    stream = FakeStream()
    asop.streams[user] = stream
    kw = {"clock": clock} if clock else {}
    p = pm.PartyModule(
        calls, stream, request=asop.client(user), token_fn=lambda: "asopd_test", **kw
    )
    p.start()
    return p


def test_make_join_squads_callouts_and_leave():
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, frog = _player(asop, "toad", calls, clock), _player(asop, "frog", calls, clock)
    calls.drain()
    assert toad.view.status == hc.READY and toad.view.party is None

    toad.new_party()
    calls.drain()
    code = toad.view.party.code
    assert toad.view.party.you_lead and toad.view.note == pm.NOTES["new"]
    assert frog.join(code.lower().replace("-", ""))
    calls.drain()
    assert [m.name for m in toad.view.party.members] == ["toad", "frog"]
    assert frog.view.party.code == code and not frog.view.party.you_lead

    frog_ref = ap.ref_of("frog")
    toad.set_squad(frog_ref, "B")
    calls.drain()
    toad.set_squad_lead(frog_ref, True)
    calls.drain()
    assert frog.view.party.lead_squad == "B"
    assert [(m.squad, m.squad_lead) for m in frog.view.party.members if m.name == "frog"] == [
        ("B", True)
    ]

    toad.callout("hold", "all")
    calls.drain()
    assert [c.what for c in frog.view.callouts] == ["hold"] and not frog.view.callouts[0].you
    assert toad.view.callouts[0].you
    toad.emote("o7", frog_ref)
    calls.drain()
    assert frog.view.says[0][1:3] == ("o7", True)

    frog.leave()
    calls.drain()
    assert frog.view.party is None and [m.name for m in toad.view.party.members] == ["toad"]
    assert frog.view.callouts == ()


def test_private_party_asks_the_leader():
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, frog = _player(asop, "toad", calls, clock), _player(asop, "frog", calls, clock)
    toad.new_party(private=True)
    calls.drain()
    frog.join(toad.view.party.code)
    calls.drain()
    assert frog.view.asked == toad.view.party.code and frog.view.party is None
    ask = toad.view.asks[0]
    assert ask.kind == "request" and ask.from_name == "frog"
    toad.answer(ask.id, True)
    calls.drain()
    assert frog.view.party is not None and frog.view.asked == ""
    assert frog.view.note == "toad let you in."


def test_beat_only_while_in_a_party():
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    toad = _player(asop, "toad", calls, clock)
    calls.drain()
    beats = lambda: len([s for s in asop.sent if s[1] == "PUT"])  # noqa: E731
    clock.t += 60
    calls.drain()
    assert beats() == 0
    toad.new_party()
    calls.drain()
    clock.t += 5
    calls.drain()
    assert beats() == 1
    assert asop.sent[-1][3] == {"away": False, "since": 0}
    toad.leave()
    calls.drain()
    clock.t += 60
    calls.drain()
    assert beats() == 1
    toad.stop()


def test_bad_codes_refusals_and_server_off():
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    frog = _player(asop, "frog", calls, clock)
    assert not frog.join("nope")
    assert "isn't a party code" in frog.view.note
    frog.join("ZZZ-ZZZ")
    calls.drain()
    assert frog.view.note == "No party with that code right now." and not frog.view.busy

    def off(*a, **k):
        raise AsopError(404, "x", "not_enabled")

    p = pm.PartyModule(calls, FakeStream(), request=off, token_fn=lambda: "t")
    p.start()
    calls.drain()
    assert p.view.status == hc.SERVER_OFF


def test_take_out_only_for_the_leader_and_members_only():
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, frog = _player(asop, "toad", calls, clock), _player(asop, "frog", calls, clock)
    toad.new_party()
    calls.drain()
    frog.join(toad.view.party.code)
    calls.drain()
    frog.take_out(ap.ref_of("toad"))
    calls.drain()
    assert "leader" in frog.view.note
    toad.take_out("not-a-ref")
    toad.take_out(ap.ref_of("frog"))
    calls.drain()
    assert frog.view.party is None and frog.view.note == "toad took you out of the party."


def test_two_players_see_a_party_change_within_5_seconds():
    """Plan's Done-when, for parties: on the real shared thread, through a fake
    ASOP and live stream."""
    asop = FakePartyAsop()
    calls = AsopCalls()
    calls.start()
    try:
        toad = _player(asop, "toad", calls)
        joined = threading.Event()
        frog = _player(asop, "frog", calls)
        toad.listen(lambda v: joined.set() if v.party and len(v.party.members) == 2 else None)
        made = threading.Event()
        toad.listen(lambda v: made.set() if v.party else None)
        toad.new_party()
        assert made.wait(5)
        started = time.monotonic()
        frog.join(toad.view.party.code)
        assert joined.wait(5) and time.monotonic() - started < 5
        toad.stop()
        frog.stop()
    finally:
        calls.stop()


def test_calls_and_notes_are_kept_for_the_pop_ups():
    """PartyView.heard and .told: the newest crew calls, emotes, callouts and
    yes / no / out / ended notes, for Toad's pop-ups (src/uplink/popups.py)."""
    asop, clock = FakePartyAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, frog = _player(asop, "toad", calls, clock), _player(asop, "frog", calls, clock)
    toad.new_party(private=True)
    calls.drain()
    frog.join(toad.view.party.code)
    calls.drain()
    toad.answer(toad.view.asks[0].id, True)
    calls.drain()
    assert [(a.kind, a.from_name) for a in frog.view.told] == [("yes", "toad")]

    toad.crew_call("hold")
    calls.drain()
    toad.callout("hold", "all")
    calls.drain()
    assert [(e.kind, e.what, e.you) for e in frog.view.heard] == [
        ("call", "hold", False),
        ("callout", "hold", False),
    ]
    assert [(e.kind, e.you) for e in toad.view.heard] == [("call", True), ("callout", True)]
    # the crew call shows over the caller's row on the SOCIAL page, as an emote does
    toad_ref = ap.ref_of("toad")
    assert [s[:2] for s in frog.view.says] == [(toad_ref, "call:hold")]
    for _ in range(pm.HEARD_KEEP + 5):
        toad.crew_call("hold")
        calls.drain()
    assert len(frog.view.heard) == pm.HEARD_KEEP
    assert frog.view.heard[-1].id > frog.view.heard[0].id
