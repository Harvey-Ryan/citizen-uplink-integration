"""The one read worker of the overlay tabs (workers.AsopTabFetchWorker),
which Trades and Jobs share, and the read Loot's worker makes after a pick:
each fixture answer comes out as the outcome the feeds act on."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.gui import workers
from src.utils import asop_events, asop_tabs
from src.utils.asop_link import AsopError, AsopSignedOut

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop" / "tabs"
EXAMPLES = {tab: json.loads((FIX / f"{tab}.json").read_text(encoding="utf-8"))
            for tab in ("loot", "trades", "jobs")}
READY = {"loot": "my_turn", "trades": "pending_unread", "jobs": "posted_and_crewing"}
PARSED = {"loot": asop_tabs.LootTab, "trades": asop_tabs.TradesTab, "jobs": asop_tabs.JobsTab}


def answer(tab, name):
    """A request stand-in that answers the fixture *name* as asop_link would."""
    ex = EXAMPLES[tab][name]
    calls = []

    def request(method, path, token=None, **kw):
        calls.append((method, path, token))
        body = ex["body"]
        if ex["status"] >= 400:
            raise AsopError(ex["status"], body.get("error", ""), body.get("code", ""))
        return body["data"]
    request.calls = calls
    return request


def run(tab, request):
    got = []
    worker = workers.AsopTabFetchWorker(tab, "asopd_tok", request)
    worker.finished.connect(lambda outcome, data: got.append((outcome, data)))
    worker.run()  # on this thread
    assert len(got) == 1
    return got[0]


@pytest.fixture(autouse=True)
def clock():
    asop_events.CLOCK.reset()
    yield
    asop_events.CLOCK.reset()


@pytest.mark.parametrize("tab", ["trades", "jobs", "loot"])
def test_a_read_gives_the_parsed_tab(tab):
    request = answer(tab, READY[tab])
    outcome, data = run(tab, request)
    assert outcome == asop_tabs.OK and isinstance(data, PARSED[tab])
    assert request.calls == [("GET", f"/{tab}", "asopd_tok")]


@pytest.mark.parametrize("tab", ["trades", "jobs", "loot"])
@pytest.mark.parametrize("name, outcome", [("not_enabled", asop_tabs.NOT_ENABLED),
                                           ("missing_scope", asop_tabs.NEEDS_PERMISSION)])
def test_refusals_name_their_outcome(tab, name, outcome):
    assert run(tab, answer(tab, name)) == (outcome, None)


@pytest.mark.parametrize("exc, outcome", [
    (AsopSignedOut(401, "gone"), asop_tabs.SIGNED_OUT_OUTCOME),
    (AsopError(0, "unreachable"), asop_tabs.outcome_of(AsopError(0, "unreachable")))])
def test_signed_out_and_offline(exc, outcome):
    def request(*a, **kw):
        raise exc
    assert run("jobs", request) == (outcome, None)
