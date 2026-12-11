"""Chunk 9: the page's HELP CALLS joined to the help module."""

import json
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from src.uplink import help_calls as hc
from src.uplink.help_sink import MODEL, HelpSink
from src.uplink.web.bridge import ActionRouter
from src.utils import asop_help as ah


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


class _Help:
    def __init__(self, view):
        self.view = view
        self.listeners, self.presses, self.answered = [], 0, []

    def listen(self, cb):
        self.listeners.append(cb)
        return lambda: self.listeners.remove(cb)

    def press(self):
        self.presses += 1

    def on_my_way(self, call_id):
        self.answered.append(call_id)
        return True

    def newest_call(self):
        return self.view.calls[-1].id if self.view.calls else None

    def set_kind(self, kind):
        return kind


def _call(cid="c1", handle="Toad_1"):
    return ah.Call(
        id=cid,
        username="Toad",
        kind="",
        system="Stanton",
        place="Area18",
        ship="",
        handle=handle,
        shard="",
        open=True,
        mine=False,
        on_it=False,
        helpers=(),
        tags=(),
    )


def _setup(made, help_obj, on=True):
    switches = {"help": on}
    page = QWidget()
    answers, ui = [], {}
    page.link = SimpleNamespace(
        models=_Models(),
        set_ui=lambda **kw: ui.update(kw),
        router=ActionRouter(lambda k: switches.get(k, False), answers.append),
    )
    copied = []
    sink = HelpSink(page, help_obj, lambda k: switches.get(k, False), copy_text=copied.append)
    made += [page, sink]
    return page, sink, answers, ui, copied


def test_draws_the_calls_and_keys(qapp, made):
    help_obj = _Help(hc.HelpView(status=hc.READY, calls=(_call(),)))
    page, sink, _, ui, _ = _setup(made, help_obj)
    assert page.link.models.sent[MODEL]["state"] == "red"
    assert ui["keys"]["title"] == "HELP"
    help_obj.view = hc.HelpView(status=hc.READY)
    help_obj.listeners[0](help_obj.view)  # a new view from the module's thread
    qapp.processEvents()
    assert page.link.models.sent[MODEL]["state"] == "green"
    sink.close()
    assert help_obj.listeners == []


def test_on_my_way_copies_the_name(qapp, made):
    help_obj = _Help(hc.HelpView(status=hc.READY, calls=(_call(),)))
    page, _, answers, _, copied = _setup(made, help_obj)
    page.link.router.dispatch(json.dumps({"act": "onway", "id": 1, "arg": "c1"}))
    assert help_obj.answered == ["c1"] and copied == ["Toad_1"]
    page.link.router.dispatch(json.dumps({"act": "onway", "id": 2, "arg": "nope"}))
    assert help_obj.answered == ["c1"]
    page.link.router.dispatch(json.dumps({"act": "key", "id": 3, "arg": "onmyway"}))
    assert help_obj.answered == ["c1", "c1"]


def test_keys_press_and_kind(qapp, made):
    help_obj = _Help(hc.HelpView(status=hc.READY))
    page, _, _, _, _ = _setup(made, help_obj)
    page.link.router.dispatch(json.dumps({"act": "key", "id": 1, "arg": "call"}))
    assert help_obj.presses == 1


def test_off_module_shows_grey_and_refuses(qapp, made):
    page, _, answers, ui, _ = _setup(made, None, on=False)
    assert page.link.models.sent[MODEL]["state"] == "grey"
    assert ui["keys"]["state"] == "grey"
    page.link.router.dispatch(json.dumps({"act": "key", "id": 1, "arg": "call"}))
    assert "module_off" in answers[-1]
