"""ASOP's Job Board as the page's Crew Board (against the Jobs tab examples)."""

import json
from pathlib import Path

from src.uplink.page_models import crew
from src.utils import asop_home as h
from src.utils import asop_tabs as at

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "asop" / "tabs" / "jobs.json"


def _jobs(example="posted_and_crewing"):
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))[example]["body"]
    return at.parse_jobs_tab(body["data"])


def test_open_jobs_first_with_join_then_crewed_then_posted():
    m = crew.crew_model(_jobs(), h.READY)
    assert m["can"] and m["title"] == "CREW BOARD" and not m["why"]
    ids = [p["id"] for p in m["lfg"]]
    assert ids == ["g919/j1", "g919/j2", "g919/j6", "g919/j4"]
    first = m["lfg"][0]
    assert first["head"] == "Haul to Area18" and first["when"] == "Tonight 20:00"
    assert first["by"].startswith("Ava") and "1/3" in first["tags"]
    assert not first["joined"] and not first["mine"]
    by_id = {p["id"]: p for p in m["lfg"]}
    assert by_id["g919/j6"]["joined"]
    assert by_id["g919/j4"]["mine"]
    # Closed jobs (expired, done) never show.
    assert "g919/j5" not in by_id and "g919/j7" not in by_id


def test_no_join_without_jobs_write():
    m = crew.crew_model(_jobs(), h.READY, can_write=False)
    assert all(p["mine"] or p["joined"] for p in m["lfg"])


def test_states_without_posts_say_why():
    for state in (h.SIGNED_OUT, h.NEEDS_SCOPE, h.LOADING, h.ERROR, h.LOCKED, h.EXPIRED):
        m = crew.crew_model(None, state)
        assert not m["can"] and m["why"] and m["lfg"] == []
    off = crew.crew_model(_jobs(), h.READY, on=False)
    assert not off["can"] and not off["lfg"] and off["state"] == "grey"
    empty = crew.crew_model(_jobs("all_empty"), h.EMPTY)
    assert empty["can"] and empty["lfg"] == [] and "Job Board" in empty["empty"]


def test_join_takes_only_a_job_the_player_can_take():
    jobs = _jobs()
    assert crew.join_request(jobs, {"post": "g919/j1", "head": "x"}) == ("g919", "j1")
    assert crew.join_request(jobs, {"post": "g919/j3"}) is None   # canTake false
    assert crew.join_request(jobs, {"post": "g919/j4"}) is None   # mine
    assert crew.join_request(jobs, {"post": "nope"}) is None
    assert crew.join_request(jobs, None) is None
    assert crew.join_request(None, {"post": "g919/j1"}) is None
