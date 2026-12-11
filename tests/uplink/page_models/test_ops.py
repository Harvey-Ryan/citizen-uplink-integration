"""ASOP's Events answer as the page's OPS model (against ASOP's own example)."""

import json
from datetime import timedelta, timezone
from pathlib import Path

from src.uplink.page_models import ops
from src.utils import asop_events as ev

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "asop" / "tabs" / "events.json"


def _events(example="next_op"):
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))[example]["body"]
    return ev.parse_events(body["data"])


def _ready(events, tz=timezone.utc, minutes=0):
    return ops.ops_model(events, ev.READY, events.server_now + timedelta(minutes=minutes), tz=tz)


def test_every_op_in_the_next_7_days_by_day_with_its_row_and_card():
    events = _events()
    m = _ready(events)
    assert m["on"] and not m["why"]
    assert [d["label"] for d in m["days"]][:2] == ["TODAY", "TOMORROW"]
    assert len(m["days"]) == 7
    ids = [i for d in m["days"] for i in d["ids"]]
    assert ids == [o["id"] for o in m["ops"]]
    e1 = next(o for o in m["ops"] if o["id"] == "e1")
    assert e1["time"] == "20:20" and not e1["soon"] and e1["chip"] == "F919"
    assert e1["you"] == "going" and e1["going"] == 3 and e1["maybe"] == 1
    assert e1["where"] == "Area18 hangar 03" and e1["text"] == "Salvage the wreck field"
    assert e1["asop"] == {"url": "https://asop.f919.org/events/e1"}
    assert e1["asopLine"] == "2 ROLES · 1 OPEN"
    assert e1["starts"] == "STARTS IN 20 M"
    assert m["selDef"] == "e1" and m["canAnswer"]
    soon = next(o for o in _ready(events, minutes=10)["ops"] if o["id"] == "e1")
    assert soon["soon"] and soon["chip"] == "SOON" and soon["starts"] == "STARTS IN 10 M"
    live = next(o for o in _ready(events, minutes=25)["ops"] if o["id"] == "e1")
    assert live["started"] and live["chip"] == "ON NOW" and live["starts"] == "ON NOW"


def test_times_are_the_players_own():
    events = _events()
    m = _ready(events, tz=timezone(timedelta(hours=-6)))
    assert next(o for o in m["ops"] if o["id"] == "e1")["time"] == "14:20"


def test_not_ready_says_why_and_shows_no_ops():
    for state in (ev.SIGNED_OUT, ev.NEEDS_PERMISSION, ev.LOADING, ev.OFFLINE):
        m = ops.ops_model(None, state, _events().server_now)
        assert m["why"] and m["ops"] == [] and m["state"] == "grey"


def test_an_empty_list_has_days_but_no_ops():
    events = _events("empty")
    m = _ready(events)
    assert m["ops"] == [] and len(m["days"]) == 7 and not m["why"]


def test_answers_become_asop_changes():
    events = _events()
    e1 = next(e for e in events.events if e.id == "e1")
    # Already going: GOING again takes it back; MAYBE and CAN'T change it.
    assert ops.answer_change(events, {"op": "e1", "answer": "going"}) == (
        e1.guild_id, "e1", ev.LEAVE, None)
    assert ops.answer_change(events, {"op": "e1", "answer": "maybe"})[2] == ev.MAYBE
    assert ops.answer_change(events, {"op": "e1", "answer": "cant"})[2] == ev.LEAVE
    assert ops.answer_change(events, {"op": "nope", "answer": "going"}) is None
    assert ops.answer_change(events, {"op": "e1", "answer": "later"}) is None
    assert ops.answer_change(None, {"op": "e1", "answer": "going"}) is None


def test_the_asop_press_opens_the_ops_page():
    events = _events()
    assert ops.op_url(events, {"op": "e1"}) == "https://asop.f919.org/events/e1"
    assert ops.op_url(events, {"op": "nope"}) is None
