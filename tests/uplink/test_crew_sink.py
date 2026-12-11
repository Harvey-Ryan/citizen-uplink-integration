"""The Crew Board rides the Jobs feed: drawn by it, polled only while shown."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from src.uplink.crew_sink import MODEL, CrewSink
from src.uplink.web.bridge import ActionRouter
from src.utils import asop_home as h
from src.utils import asop_tabs as at

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "asop" / "tabs" / "jobs.json"


@pytest.fixture
def made():
    """Qt objects a test built, deleted at its end in a fixed order (a cycle
    left to the garbage collector can take a widget down mid-run)."""
    objs = []
    yield objs
    for obj in reversed(objs):
        if not sip.isdeleted(obj):
            if isinstance(obj, QWidget):
                obj.hide()
                obj.__dict__.pop("link", None)
            sip.delete(obj)


class _Models:
    def __init__(self):
        self.sent = {}

    def set(self, name, value):
        self.sent[name] = value


class _Feed:
    def __init__(self, data):
        self.fetch = SimpleNamespace(data=data)
        self.pages, self.writes, self.refreshes = [], [], 0

    def register(self, page):
        self.pages.append(page)
        page.write_requested.connect(lambda *a: self.writes.append(a))

    def refresh(self, fetch=False):
        self.refreshes += 1


def _setup(made, on=True):
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))["posted_and_crewing"]["body"]
    switches = {"jobs": on}
    page = QWidget()
    answers = []
    page.link = SimpleNamespace(models=_Models(),
                                router=ActionRouter(lambda k: switches.get(k, False),
                                                    answers.append))
    feed = _Feed(at.parse_jobs_tab(body["data"]))
    sink = CrewSink(page, feed, lambda k: switches.get(k, False))
    made += [page, sink]
    return page, feed, sink, switches, answers


def test_registered_with_the_feed_and_drawn_by_it(qapp, made):
    page, feed, sink, _, _ = _setup(made)
    assert feed.pages == [sink]
    sink.set_model({"open": h.PanelState("open", h.READY)}, None, True)
    model = page.link.models.sent[MODEL]
    assert model["can"] and model["lfg"][0]["id"] == "g919/j1"


def test_visible_only_while_the_page_shows_and_jobs_is_on(qapp, made):
    page, _, sink, switches, _ = _setup(made)
    assert not sink.isVisible()          # page not shown
    page.show()
    assert sink.isVisible()
    switches["jobs"] = False
    assert not sink.isVisible()          # module off: the feed stops polling
    page.hide()


def test_join_is_a_take_with_a_fresh_key(qapp, made):
    page, feed, sink, _, answers = _setup(made)
    page.link.router.dispatch(json.dumps({"act": "lfg", "id": 1,
                                          "arg": {"post": "g919/j1", "head": "x"}}))
    assert feed.writes == [(at.JOB_TAKE, "g919", "j1", sink.last_key)]
    assert sink.busy and len(sink.last_key) >= 8
    # A second press while the first is out sends nothing.
    page.link.router.dispatch(json.dumps({"act": "lfg", "arg": {"post": "g919/j2"}}))
    assert len(feed.writes) == 1
    sink.write_done(at.JOB_TAKE, True, "ref")
    assert not sink.busy
    page.link.router.dispatch(json.dumps({"act": "lfg", "arg": {"post": "g919/j3"}}))
    assert len(feed.writes) == 1         # can't take j3


def test_join_refused_while_jobs_is_off(qapp, made):
    page, feed, _, _, _ = _setup(made, on=False)
    page.link.router.dispatch(json.dumps({"act": "lfg", "arg": {"post": "g919/j1"}}))
    assert feed.writes == []


def test_the_real_jobs_feed_takes_it_as_a_page(qapp, made):
    from src.gui.tab_jobs import JobsFeed

    class _Window(QWidget):
        _asop_account = None
        _sco_overlay = None

    window = _Window()
    made.append(window)
    feed = JobsFeed(window, access=lambda: None)
    page = QWidget()
    page.link = SimpleNamespace(models=_Models(), router=ActionRouter(lambda k: True, print))
    sink = CrewSink(page, feed, lambda k: True)
    made += [page, sink]
    assert sink in feed.pages
    # Signed out: the feed draws the board with the reason, and reads nothing.
    model = page.link.models.sent[MODEL]
    assert not model["can"] and "Sign in" in model["why"]
    feed.stop_for_close()
