"""Toad's pop-ups and LATEST POP-UPS: the feed, the kept list, the controller
and the window (Toad's ``Show-Note`` / ``Save-Note`` / ``ToadNote``)."""

import json
from dataclasses import replace
from datetime import datetime

import pytest

from src.uplink import help_calls as hc
from src.uplink import party as pm
from src.uplink.popup_sink import PopupController
from src.uplink.popups import KEEP, NoteLog, Pop, PopupFeed
from src.utils import asop_help as ah
from src.utils import asop_party as ap


def _call(cid="c1", **kw):
    base = dict(
        id=cid,
        username="Frog",
        kind="medic",
        system="Stanton",
        place="Port Tressler",
        ship="Cutlass Red",
        handle="FrogInGame",
        shard="pub_1",
        open=True,
        mine=False,
        on_it=False,
        helpers=(),
        tags=(),
    )
    base.update(kw)
    return ah.Call(**base)


def _help(calls=(), mine=None, shard="pub_1"):
    return hc.HelpView(status=hc.READY, calls=tuple(calls), mine=mine, shard=shard)


def _event(eid, kind, what, **kw):
    base = dict(
        id=eid,
        kind=kind,
        what=what,
        from_id="2",
        from_name="Frog",
        you=False,
        to_you=False,
        to_id="",
        to_squad="",
    )
    base.update(kw)
    return ap.Event(**base)


def _feed():
    got = []
    return PopupFeed(got.append), got


# ---- help calls ----------------------------------------------------------------------------


def test_a_new_call_pops_once_with_on_my_way_and_the_callers_name():
    feed, got = _feed()
    feed.help_view(hc.HelpView())  # loading: nothing
    feed.help_view(_help([_call()]))
    feed.help_view(_help([_call()]))
    assert len(got) == 1
    pop = got[0]
    assert (pop.head, pop.state, pop.band, pop.action, pop.target) == (
        "Medic needed!",
        "red",
        "HELP CALL",
        "onway",
        "c1",
    )
    assert pop.who == "FrogInGame" and pop.secs == 20
    assert "Port Tressler (Stanton)" in pop.body and "Same server as you." in pop.body
    assert "Ctrl+Alt+Insert" in pop.hint


def test_on_my_way_copies_the_name_and_a_closed_call_is_all_clear():
    feed, got = _feed()
    feed.help_view(_help([_call()]))
    feed.help_view(_help([_call(on_it=True, helpers=("Toad",))]))
    assert got[-1].head == "On your way!" and got[-1].copy == "FrogInGame"
    feed.help_view(_help([]))
    assert got[-1].head == "All clear" and "Frog's help call is closed." in got[-1].body
    assert len(got) == 3


def test_my_own_call_sent_helped_and_closed():
    feed, got = _feed()
    mine = _call("m1", mine=True, username="Toad", handle="")
    feed.help_view(_help(mine=mine))  # already open when the app starts: no pop-up
    assert got == []
    feed.help_view(_help())
    assert got[-1].head == "Help call closed"
    feed.help_view(_help(mine=replace(mine, id="m2")))
    assert got[-1].head == "Help call sent" and "a medic" in got[-1].body
    feed.help_view(_help(mine=replace(mine, id="m2", helpers=("Frog", "Newt"))))
    assert (
        got[-1].head == "Help is on the way!"
        and got[-1].body == "Frog, Newt are coming."
    )


# ---- the party -----------------------------------------------------------------------------


def _party(**kw):
    return pm.PartyView(status=hc.READY, **kw)


def test_invites_and_asks_pop_with_join_and_let_in():
    feed, got = _feed()
    feed.party_view(
        _party(
            asks=(
                ap.Ask("a1", "invite", "2", "Frog"),
                ap.Ask("a2", "request", "3", "Newt"),
            )
        )
    )
    assert [(p.head, p.action, p.target) for p in got] == [
        ("Party invite", "join", "a1"),
        ("Asks to join", "letin", "a2"),
    ]
    feed.party_view(_party(asks=(ap.Ask("a1", "invite", "2", "Frog"),)))
    assert len(got) == 2


def test_notes_and_calls_pop_after_the_first_view_but_never_my_own():
    feed, got = _feed()
    old = (_event(1, "call", "hold"),)
    feed.party_view(_party(heard=old, told=(ap.Ask("t0", "yes", "2", "Frog"),)))
    assert got == []  # (what was there before the app started)
    feed.party_view(
        _party(
            heard=old
            + (
                _event(2, "call", "pirates"),
                _event(3, "emote", "o7", to_you=True),
                _event(4, "callout", "hold", to_squad="B"),
                _event(5, "call", "hold", you=True),
                _event(6, "call", "no-such-call"),
            ),
            told=(ap.Ask("t1", "out", "2", "Frog"),),
        )
    )
    assert [(p.band, p.head, p.state) for p in got] == [
        ("PARTY", "Party", "grey"),
        ("CREW CALL", "Pirates!", "red"),
        ("EMOTE", "o7", "green"),
        ("CALLOUT", "HOLD", "green"),
    ]
    assert got[0].body == "Frog took you out of the party."
    assert got[2].body == "Frog to you: o7"
    assert got[3].body.endswith("from Frog, to squad B")


# ---- LATEST POP-UPS ------------------------------------------------------------------------


def test_the_last_twenty_are_kept_newest_on_top_without_names(tmp_path):
    path = tmp_path / "uplink" / "notes.json"
    now = [datetime(2026, 12, 12, 9, 30).timestamp()]
    log = NoteLog(path, clock=lambda: now[0])
    for i in range(KEEP + 3):
        log.add(Pop(f"Pop {i}", f"line one\nline two {i}", "amber", who="FrogInGame"))
    log.add(Pop("Not kept", "", keep=False))
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert len(kept) == KEEP and kept[-1]["head"] == f"Pop {KEEP + 2}"
    assert "FrogInGame" not in path.read_text(encoding="utf-8")

    again = NoteLog(path, clock=lambda: now[0] + 86400)
    model = again.model()
    assert model["title"] == "LATEST POP-UPS" and len(model["items"]) == KEEP
    top = model["items"][0]
    assert top == {
        "head": f"Pop {KEEP + 2}",
        "line": f"line one  line two {KEEP + 2}",
        "state": "amber",
        "when": "Sat 09:30",
    }
    assert NoteLog(path, clock=lambda: now[0]).model()["items"][0]["when"] == "09:30"


def test_a_spoiled_list_is_cleaned_or_dropped(tmp_path):
    path = tmp_path / "notes.json"
    path.write_text(
        json.dumps(
            [
                {"t": 1.0, "head": "Fine", "body": "x", "state": "purple"},
                {"t": True, "head": "Bad time"},
                {"head": "No time"},
                "junk",
                {"t": 2.0, "head": "H" * 500, "body": 7},
            ]
        ),
        encoding="utf-8",
    )
    items = NoteLog(path).model()["items"]
    assert [(i["head"][:4], i["state"], i["line"]) for i in items] == [
        ("HHHH", "green", ""),
        ("Fine", "green", "x"),
    ]
    assert len(items[0]["head"]) == 80
    path.write_text("{not json", encoding="utf-8")
    assert NoteLog(path).model()["items"] == []


# ---- the controller ------------------------------------------------------------------------


class _Module:
    def __init__(self, view):
        self.view = view
        self.listeners = []
        self.pressed = []

    def listen(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def tell(self, view):
        self.view = view
        for listener in list(self.listeners):
            listener(view)

    def on_my_way(self, call_id):
        self.pressed.append(("onway", call_id))
        return True

    def answer(self, ask_id, yes):
        self.pressed.append(("answer", ask_id, yes))


class _Focus:
    def __init__(self):
        self.listeners = []

    def subscribe(self, listener):
        self.listeners.append(listener)
        listener(False)
        return lambda: self.listeners.remove(listener)


class _Window:
    def __init__(self, on_action):
        self.on_action = on_action
        self.shown, self.front, self.hidden_on_stream = [], None, None
        self.closed = False

    def show_pop(self, pop):
        self.shown.append(pop)

    def set_game_front(self, front):
        self.front = front

    def set_hide_on_stream(self, hide):
        self.hidden_on_stream = hide

    def dismiss(self):
        pass

    def close(self):
        self.closed = True

    def deleteLater(self):
        pass


class _Models:
    def __init__(self):
        self.models = {}

    def set(self, name, model):
        self.models[name] = model


class _Page:
    def __init__(self):
        self.link = type("Link", (), {})()
        self.link.models = _Models()


@pytest.fixture
def rig(qapp, tmp_path):
    on = {"overlay": True}
    copied, windows = [], []

    def make_window(on_action):
        windows.append(_Window(on_action))
        return windows[-1]

    ctl = PopupController(
        tmp_path / "notes.json",
        lambda key: on.get(key, False),
        lambda: False,
        copy_text=copied.append,
        make_window=make_window,
    )
    yield ctl, on, copied, windows
    ctl.close()


def test_the_controller_shows_keeps_and_answers(rig):
    ctl, on, copied, windows = rig
    help_mod = _Module(_help())
    party = _Module(_party())
    focus = _Focus()
    page = _Page()
    ctl.set_page(page)
    assert page.link.models.models["latest"]["items"] == []
    ctl.attach(help_mod, party, focus)
    assert len(help_mod.listeners) == 1 and len(focus.listeners) == 1

    help_mod.tell(_help([_call()]))
    assert [p.head for p in windows[0].shown] == ["Medic needed!"]
    assert windows[0].hidden_on_stream is True and windows[0].front is False
    assert page.link.models.models["latest"]["items"][0]["head"] == "Medic needed!"
    windows[0].on_action(windows[0].shown[0])
    assert help_mod.pressed == [("onway", "c1")]
    help_mod.tell(_help([_call(on_it=True)]))
    assert copied == ["FrogInGame"]

    focus.listeners[0](True)
    assert windows[0].front is True

    party.tell(_party(asks=(ap.Ask("a1", "invite", "2", "Frog"),)))
    windows[0].on_action(windows[0].shown[-1])
    assert party.pressed == [("answer", "a1", True)]


def test_with_the_overlay_off_pop_ups_are_only_kept(rig):
    ctl, on, copied, windows = rig
    on["overlay"] = False
    help_mod = _Module(_help())
    ctl.attach(help_mod, None, None)
    help_mod.tell(_help([_call()]))
    assert windows == []
    page = _Page()
    ctl.set_page(page)
    assert page.link.models.models["latest"]["items"][0]["head"] == "Medic needed!"


def test_attaching_again_drops_the_old_listeners(rig):
    ctl, on, copied, windows = rig
    first, focus = _Module(_help()), _Focus()
    ctl.attach(first, _Module(_party()), focus)
    second = _Module(_help([_call()]))
    ctl.attach(second, None, None)
    assert first.listeners == [] and focus.listeners == []
    assert len(second.listeners) == 1
    assert [p.head for p in windows[0].shown] == ["Medic needed!"]  # (its current view)
    ctl.close()
    assert second.listeners == [] and windows[0].closed


# ---- the window ----------------------------------------------------------------------------


def test_the_window_waits_out_of_the_game_when_it_has_a_button(qapp):
    from src.gui.uplink_popup import WAIT_AFTER_BACK_S, PopupWindow

    pressed = []
    win = PopupWindow(pressed.append)
    try:
        win.set_game_front(True)
        pop = Pop(
            "Medic needed!",
            "Frog needs a medic.",
            "red",
            "HELP CALL",
            20,
            action="onway",
            target="c1",
            who="FrogInGame",
            hint="h",
        )
        win.show_pop(pop)
        assert win.isVisible() and win._timer.isActive()
        assert (
            win._act.text() == "ON MY WAY" and not win._act.isEnabled()
        )  # clicks go through
        assert win._who.isVisible() and "FrogInGame" in win._who.text()

        win.set_game_front(False)  # Alt+Tab out: it waits, and its buttons work
        assert not win._timer.isActive() and win._act.isEnabled()
        win._time_up()
        assert win.isVisible()
        win.set_game_front(True)
        assert (
            win._timer.isActive() and win._timer.interval() == WAIT_AFTER_BACK_S * 1000
        )

        win._pressed()
        assert pressed == [pop] and not win.isVisible() and win.pop is None

        win.show_pop(Pop("All clear", "Closed.", "green", "HELP CALL", 6))
        assert not win._act.isVisible() and not win._who.isVisible()
        win._time_up()
        assert not win.isVisible()
    finally:
        win.close()
        win.deleteLater()
