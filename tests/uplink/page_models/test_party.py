"""Chunk 9 part 2: the page's party models."""

from src.uplink import help_calls as hc
from src.uplink import party as pm
from src.uplink.page_models import party as pmod
from src.utils import asop_party as ap


def _m(did, **kw):
    base = dict(
        discord_id=did,
        name=did.title(),
        squad="",
        squad_lead=False,
        leader=False,
        you=False,
        state="online",
        gone_minutes=None,
        health=-1,
        oxygen=-1,
        fuel=-1,
        help=False,
    )
    base.update(kw)
    return ap.Member(**base)


def _view(lead=True, **kw):
    members = (
        _m("toad", leader=lead, you=True, squad="A"),
        _m("frog", squad="A", squad_lead=True, help=True),
        _m("newt", state="gone", gone_minutes=3),
        _m("eft", state="away", squad="B"),
    )
    party = ap.Party("ABC-DEF", False, lead, "" if lead else "A", 12, members)
    return pm.PartyView(status=hc.READY, party=party, **kw)


def test_off_and_not_ready():
    off = pmod.models(None, on=False)
    assert off["partybar"]["can"] is False and "Modules tab" in off["partybar"]["why"]
    m = pmod.models(pm.PartyView(status=hc.SERVER_OFF))
    assert "switched on in ASOP" in m["squads"]["why"] and m["callouts"]["on"] is False


def test_party_rows_and_squads():
    m = pmod.models(_view(), {"sel": ap.ref_of("frog")})
    pa = m["partybar"]["party"]
    assert pa["code"] == "ABC-DEF" and pa["count"] == 4 and pa["lead"] and pa["canEnd"]
    assert m["partybar"]["leadName"] == "Toad"
    squads = m["squads"]["squads"]
    assert [s["name"] for s in squads] == ["SQUAD A", "SQUAD B", "NO SQUAD"]
    assert squads[0]["lead"] == "Frog" and squads[0]["state"] == "red"
    frog = squads[0]["members"][1]
    assert frog["tag"] == "HELP" and frog["slead"] and "frog" not in frog["ref"]
    newt = squads[2]["members"][0]
    assert newt["gone"] and newt["state"] == "grey" and "3 min" in newt["line"]
    assert m["squads"]["selRef"] == ap.ref_of("frog") and m["squads"]["sub"] == "2 squads"
    assert m["stage"]["right"] == "3 IN THE GAME"


def test_unknown_selection_is_dropped_and_say_to_one():
    m = pmod.models(_view(), {"sel": "gone", "say_to": ap.ref_of("eft")})
    assert m["squads"]["selRef"] == ""
    assert m["say"]["title"] == "SAY TO EFT" and m["say"]["to"]["cur"] == ap.ref_of("eft")


def test_asks_and_asked():
    v = pm.PartyView(status=hc.READY, asks=(ap.Ask("a1", "invite", "x", "Frog"),), asked="XYZ-123")
    m = pmod.models(v)
    assert (
        m["asks"]["on"]
        and m["asks"]["asks"][0]["from"] == "Frog"
        and m["asks"]["sub"] == "1 waiting for you"
    )
    assert m["partybar"]["asked"] == {"code": "XYZ-123"} and m["partybar"]["state"] == "amber"


def test_callouts_by_role():
    sent = pm.Callout(1, "hold", "Toad", True, "all", 0.0)
    got = pm.Callout(2, "form-on-me", "Frog Lily", False, "A", 0.0)
    leader = pmod.models(_view(callouts=(sent,)), now=30)["callouts"]
    assert leader["role"] == "leader" and leader["keys"][0] == {
        "to": "all",
        "label": "Everyone",
        "n": 4,
    }
    assert leader["sent"]["what"] == "HOLD" and leader["sent"]["ago"] == "30 s ago"
    assert leader["defTo"] == "A"
    lead = pmod.models(_view(lead=False))["callouts"]
    assert lead["role"] == "lead" and lead["lock"]["label"] == "SQUAD A ONLY"
    view = _view(lead=False)
    party = view.party
    members = tuple(m if m.discord_id != "toad" else _m("toad", you=True) for m in party.members)
    view = pm.PartyView(
        status=hc.READY,
        party=ap.Party(party.code, False, False, "", 12, members),
        callouts=(sent, got),
    )
    member = pmod.models(view)["callouts"]
    assert (
        member["role"] == "member"
        and member["got"][0]["line"] == "Get to Frog and fly in formation."
    )
    assert len(member["got"]) == 1


def test_say_bubble():
    v = _view(says=((ap.ref_of("frog"), "hand", True, 10.0),))
    rows = pmod.models(v, now=5.0)["stage"]["members"]
    frog = next(r for r in rows if r["name"] == "Frog")
    assert frog["say"]["text"] == "NEED A HAND" and frog["say"]["toYou"]


def test_a_crew_call_bubble_says_toads_heading():
    assert pmod.say_text("call:toad-down") == "CREW DOWN!"
    assert pmod.say_text("call:hold") == "HOLD!"
    assert pmod.say_text("call:new-one") == "NEW-ONE"
    assert pmod.say_text("gg") == "GG" and pmod.say_text("wave") == "WAVE"
