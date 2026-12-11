"""Chunk 9: the page's HELP CALLS model and HELP keys."""

from src.uplink import help_calls as hc
from src.uplink.page_models import help as hm
from src.utils import asop_help as ah


def _call(**kw):
    base = dict(
        id="c1",
        username="Toad",
        kind="medic",
        system="Stanton",
        place="Area18",
        ship="Cutlass",
        handle="Toad_1",
        shard="pub_1",
        open=True,
        mine=False,
        on_it=False,
        helpers=(),
        tags=("F919",),
    )
    base.update(kw)
    return ah.Call(**base)


def test_off_and_not_ready_are_grey_with_a_reason():
    assert hm.calls_model(None, on=False)["state"] == "grey"
    model = hm.calls_model(hc.HelpView(status=hc.SERVER_OFF))
    assert (
        model["state"] == "grey" and "switched on in ASOP" in model["why"] and model["ht"] is None
    )


def test_all_clear_and_open_calls():
    assert hm.calls_model(hc.HelpView(status=hc.READY))["state"] == "green"
    view = hc.HelpView(
        status=hc.READY, calls=(_call(), _call(id="c2", shard="", on_it=True)), shard="pub_1"
    )
    model = hm.calls_model(view)
    assert model["state"] == "red" and model["sub"] == "2 open calls"
    first, second = model["calls"]
    assert first == {
        "id": "c1",
        "name": "Toad",
        "handle": "Toad_1",
        "where": "Area18, Stanton",
        "org": "F919",
        "ship": "Cutlass",
        "kind": "medic",
        "down": False,
        "same": True,
        "answered": False,
        "to": "org",
        "party": "",
    }
    assert second["same"] is None and second["answered"] is True


def test_where_text():
    assert hm.where_text(_call(place="", system="")) == "place unknown"
    assert hm.where_text(_call(place="Pyro Gateway", system="Pyro")) == "Pyro Gateway"


def test_keys():
    assert hm.keys_ui(None, on=False)["sub"] == "help calls are off"
    keys = hm.keys_ui(hc.HelpView(status=hc.READY, kind="fuel"))
    assert keys == {
        "title": "HELP",
        "sub": "your help calls ask for fuel",
        "state": "green",
        "kind": "fuel",
        "open": False,
    }
    keys = hm.keys_ui(hc.HelpView(status=hc.READY, mine=_call(mine=True)))
    assert keys["open"] and "press HELP CALL again" in keys["sub"]
