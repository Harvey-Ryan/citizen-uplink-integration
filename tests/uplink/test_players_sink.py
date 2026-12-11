"""Who's in game rides Home's feed: drawn by it, read only while shown."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from src.uplink.players_sink import MODEL, PlayersSink
from src.uplink.web.bridge import ActionRouter
from src.utils import asop_home as h

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "asop" / "home" / "presence.json"


@pytest.fixture
def made():
    """Qt objects a test built, deleted at its end in a fixed order."""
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


def _page(made):
    page = QWidget()
    page.link = SimpleNamespace(models=_Models(), router=ActionRouter(lambda k: True, print))
    made.append(page)
    return page


class _Window(QWidget):
    _asop_account = None
    _asop_events = None
    _close_committed = False


def test_home_feed_takes_it_as_a_view_and_draws_it(qapp, made):
    from src.gui.home_workers import HomeFeed
    window = _Window()
    made.append(window)
    feed = HomeFeed(window)
    switches = {"presence": True}
    page = _page(made)
    sink = PlayersSink(page, feed, lambda k: switches.get(k, False))
    made.append(sink)
    assert sink in feed.views
    # Signed out: the card says so, and Home reads nothing.
    model = page.link.models.sent[MODEL]
    assert not model["can"] and "Sign in" in model["why"]
    # With an answer the players show (the reader left out).
    window._asop_account = {"token": "t", "discordId": "100", "scopes": ["presence:read"]}
    feed._token = "t"
    data = h.parse_presence(json.loads(FIXTURE.read_text(encoding="utf-8")))
    feed.players = h.Fetch(data=data, loaded_at=data.server_now)
    feed._draw(sink)
    names = [f["name"] for f in page.link.models.sent[MODEL]["friends"]]
    assert "Rook" not in names and "Ava" in names


def test_visible_only_while_the_page_shows_and_presence_is_on(qapp, made):
    switches = {"presence": True}
    page = _page(made)
    feed = SimpleNamespace(register=lambda v: None, refresh=lambda fetch=False: None,
                           _sync_timer=lambda: None)
    sink = PlayersSink(page, feed, lambda k: switches.get(k, False))
    made.append(sink)
    assert not sink.isVisible()
    page.show()
    assert sink.isVisible()
    switches["presence"] = False
    assert not sink.isVisible()
