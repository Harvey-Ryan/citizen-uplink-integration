"""Chunk 9 part 2: ASOP parties, the answers read and the requests sent."""

from src.utils import asop_party as ap


def _member(**kw):
    row = {
        "discordId": "111",
        "username": "Toad",
        "squad": "A",
        "squadLead": True,
        "leader": True,
        "you": True,
        "state": "online",
        "goneMinutes": None,
        "vitals": {"health": 80, "oxygen": 101, "fuel": "x"},
        "vitalsAt": None,
        "help": False,
    }
    row.update(kw)
    return row


def _state(**kw):
    data = {
        "serverNow": "now",
        "beatMs": 10000,
        "eventsTop": 4,
        "party": {
            "code": "ABC-DEF",
            "private": False,
            "youLead": True,
            "leaderId": "111",
            "leadSquad": "A",
            "max": 12,
            "squads": ["A"],
            "members": [_member()],
        },
        "asks": [
            {
                "id": "a1",
                "kind": "invite",
                "fromId": "222",
                "fromName": "Frog",
                "at": "",
                "expiresAt": "",
            },
            {"id": "a2", "kind": "bogus"},
        ],
        "events": [
            {
                "id": 4,
                "kind": "callout",
                "what": "hold",
                "fromId": "111",
                "fromName": "Toad",
                "you": True,
                "toId": None,
                "toYou": False,
                "toSquad": "all",
                "at": "",
            },
            {"id": "x"},
        ],
    }
    data.update(kw)
    return data


def test_parse_state():
    state = ap.parse(_state())
    assert state.party.code == "ABC-DEF" and state.party.you_lead and state.party.lead_squad == "A"
    m = state.party.members[0]
    assert (m.health, m.oxygen, m.fuel) == (80, 100, -1) and m.squad_lead and m.leader
    assert [a.kind for a in state.asks] == ["invite"] and state.top == 4 and state.beat_ms == 10000
    assert state.events[0].what == "hold" and state.events[0].to_squad == "all"


def test_parse_a_write_answer_and_nonsense():
    assert ap.parse({"done": "new", "state": _state(party=None)}).party is None
    assert ap.done_of({"done": "new"}) == "new"
    empty = ap.parse("x")
    assert empty.party is None and empty.beat_ms == ap.DEFAULT_BEAT_MS


def test_squad_lead_needs_a_squad():
    state = ap.parse(_state(party={"code": "ABC-DEF", "members": [_member(squad="Z")]}))
    m = state.party.members[0]
    assert m.squad == "" and not m.squad_lead and state.party.max == 12


def test_codes_paths_and_refs():
    assert ap.normalise_code(" abc def ") == "ABC-DEF"
    assert ap.normalise_code("ab-cd") == ""
    assert ap.get_path(None) == "/party" and ap.get_path(7) == "/party?since=7"
    assert ap.member_path("9") == "/party/members/9" and ap.ask_path("a") == "/party/asks/a"
    ref = ap.ref_of("123456789")
    assert len(ref) == 16 and "123456789" not in ref and ref == ap.ref_of("123456789")
