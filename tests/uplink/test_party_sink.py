"""Chunk 9 part 2: the page's party joined to the party module."""

import json
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from src.uplink import help_calls as hc
from src.uplink import party as pm
from src.uplink.party_sink import MODELS, PartySink
from src.uplink.web.bridge import ActionRouter
from src.utils import asop_party as ap


@pytest.fixture
def made():
    objs = []
    yield objs
    for obj in reversed(objs):
        if not sip.isdeleted(obj):
            if isinstance(obj, QWidget):
                obj.__dict__.pop("link", None)
            sip.delete(obj)


class _Models:
    def __init__(self):
        self.sent = {}

    def set(self, name, value):
        self.sent[name] = value


class _Party:
    def __init__(self, view):
        self.view = view
        self.listeners, self.did = [], []

    def listen(self, cb):
        self.listeners.append(cb)
        return lambda: self.listeners.remove(cb)

    def __getattr__(self, name):
        return lambda *a: self.did.append((name,) + a) or True


def _member(did, **kw):
    base = dict(
        discord_id=did,
        name=did,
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


def _view():
    party = ap.Party(
        "ABC-DEF", True, True, "", 12, (_member("toad", you=True, leader=True), _member("frog"))
    )
    return pm.PartyView(status=hc.READY, party=party)


def _setup(made, party, on=True):
    switches = {"party": on}
    page = QWidget()
    answers = []
    page.link = SimpleNamespace(
        models=_Models(), router=ActionRouter(lambda k: switches.get(k, False), answers.append)
    )
    copied = []
    sink = PartySink(page, party, lambda k: switches.get(k, False), copy_text=copied.append)
    made += [page, sink]
    return page, sink, answers, copied


def _send(page, act, arg):
    page.link.router.dispatch(json.dumps({"act": act, "id": 1, "arg": arg}))


def test_draws_every_party_model(qapp, made):
    page, sink, _, _ = _setup(made, _Party(_view()))
    assert set(MODELS) <= set(page.link.models.sent)
    assert page.link.models.sent["partybar"]["party"]["code"] == "ABC-DEF"


def test_soc_presses(qapp, made):
    party = _Party(_view())
    page, _, _, copied = _setup(made, party)
    for arg in (
        {"act": "new"},
        {"act": "join", "code": "xyz123"},
        {"act": "leave"},
        {"act": "end"},
        {"act": "private"},
        {"act": "unask"},
    ):
        _send(page, "soc", arg)
    assert [d[0] for d in party.did] == [
        "new_party",
        "join",
        "leave",
        "end",
        "set_private",
        "cancel_ask",
    ]
    assert party.did[1] == ("join", "xyz123") and party.did[4] == ("set_private", False)
    _send(page, "soc", {"act": "copy"})
    assert copied == ["ABC-DEF"]


def test_selection_squad_tools_and_say(qapp, made):
    party = _Party(_view())
    page, sink, _, _ = _setup(made, party)
    frog = ap.ref_of("frog")
    _send(page, "sel", frog)
    assert sink.ui["sel"] == frog and page.link.models.sent["squads"]["selRef"] == frog
    _send(page, "sq", {"tool": "squad", "ref": frog, "sq": "C"})
    _send(page, "sq", {"tool": "sqlead", "ref": frog, "sq": "C"})
    _send(page, "sq", {"tool": "out", "ref": frog})
    assert party.did[:3] == [
        ("set_squad", frog, "C"),
        ("set_squad_lead", frog, True),
        ("take_out", frog),
    ]
    assert sink.ui["sel"] == ""
    _send(page, "sayto", frog)
    _send(page, "emote", {"emote": "o7"})
    _send(page, "callout", {"what": "hold", "to": "A"})
    _send(page, "ask", {"askId": "a1", "ans": "no"})
    assert party.did[3:] == [
        ("emote", "o7", frog),
        ("callout", "hold", "A"),
        ("answer", "a1", False),
    ]
    _send(page, "sayto", "party")
    assert sink.ui["say_to"] == ""


def test_new_views_cross_to_the_page_and_close_unhooks(qapp, made):
    party = _Party(pm.PartyView(status=hc.READY))
    page, sink, _, _ = _setup(made, party)
    assert page.link.models.sent["partybar"]["party"] is None
    party.view = _view()
    party.listeners[0](party.view)
    qapp.processEvents()
    assert page.link.models.sent["partybar"]["party"]["code"] == "ABC-DEF"
    sink.close()
    assert party.listeners == []


def test_off_refuses(qapp, made):
    page, _, answers, _ = _setup(made, None, on=False)
    assert page.link.models.sent["partybar"]["can"] is False
    _send(page, "soc", {"act": "new"})
    assert "module_off" in answers[-1]
