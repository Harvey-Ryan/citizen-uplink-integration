"""The page's model asks reach the fetcher; arrivals reach the page."""

import json

from src.uplink.models_cache import ARRIVED, FAILED
from src.uplink.models_sink import ModelsSink
from src.uplink.web.bridge import ActionRouter
from tests.event_loop import pump_until


class Host:
    def __init__(self):
        self.sent = []

    def post_json(self, text):
        self.sent.append(json.loads(text))


class Link:
    def __init__(self):
        self.router = ActionRouter(lambda k: True, lambda t: None)


class Page:
    def __init__(self):
        self.host, self.link = Host(), Link()


class Fetcher:
    def __init__(self, outcome):
        self.outcome = outcome
        self.keys = []

    def want(self, key, done):
        if key == "bad":
            return False
        self.keys.append(key)
        done(key, self.outcome)
        return True


def test_an_arrival_tells_the_page(qapp):
    page, fetcher = Page(), Fetcher(ARRIVED)
    sink = ModelsSink(page, fetcher)
    page.link.router.dispatch(json.dumps({"act": "model", "arg": "ship:x"}))
    assert pump_until(lambda: page.host.sent)
    assert page.host.sent == [{"t": "model", "key": "ship:x"}] and fetcher.keys == ["ship:x"]
    assert sink.on_model({"arg": "bad"}) == {"ok": False}
    sink.close()
    assert "model" not in page.link.router._routes


def test_a_failure_says_nothing(qapp):
    page = Page()
    sink = ModelsSink(page, Fetcher(FAILED))
    assert sink.on_model({"arg": "ship:x"}) == {"ok": True}
    qapp.processEvents()
    assert page.host.sent == []
    assert ModelsSink(Page(), None).on_model({"arg": "ship:x"}) == {"ok": False}
