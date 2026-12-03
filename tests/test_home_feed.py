"""HomeFeed (src/gui/home_workers.py) without threads: what it keeps from
each answer and what its actions ask MainWindow for. A stand-in window
records the calls; no worker is started."""

import json
from pathlib import Path

import pytest
from PyQt6.QtCore import QObject

from src.gui.home_workers import HomeFeed
from src.gui.workers import ASOP_OK
from src.utils import asop_home as h
from src.utils import asop_session

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop" / "home"


def _me(name):
    return h.parse_me(json.loads((FIX / name).read_text()))


class FakeWindow(QObject):
    def __init__(self):
        super().__init__()
        self._asop_account = {"token": "asopd_x", "username": "Rook", "discordId": "100"}
        self.calls = []

    def _reap_worker(self, worker):
        pass

    def _fetch_asop_events(self):
        self.calls.append("events")

    def _on_asop_sign_in(self):
        self.calls.append("sign_in")

    def _on_session_changed(self, reason=""):
        self.calls.append(("session", reason))

    def _asop_signed_out_remotely(self):
        self.calls.append("signed_out")

    def _show_page(self, key):
        self.calls.append(("page", key))


class FakeFetchWorker:
    def __init__(self, what, token="asopd_x"):
        self.what, self.token = what, token


@pytest.fixture
def feed(qapp, monkeypatch):
    w = FakeWindow()
    feed = HomeFeed(w)
    feed._token = "asopd_x"  # as if refresh() had seen the account
    started = []
    monkeypatch.setattr(feed, "_start", lambda what: started.append(what))
    feed.started = started
    feed.window = w
    yield feed
    feed._closed = True


def _answer(feed, what, data):
    worker = FakeFetchWorker(what)
    feed._workers[what] = worker
    feed._on_fetched(worker, ASOP_OK, data)


class TestDiscordBusy:
    def test_a_busy_me_with_no_list_yet_is_used_as_it_is(self, feed):
        _answer(feed, "me", _me("me_busy.json"))
        assert feed.access.servers == () and feed.access.discord_busy

    def test_a_busy_me_keeps_the_last_good_list(self, feed):
        good = _me("me_t5.json")
        _answer(feed, "me", good)
        assert feed.access == good
        _answer(feed, "me", _me("me_busy.json"))
        assert feed.access.servers == good.servers
        assert feed.access.servers_unavailable and not feed.access.discord_busy
        # Discord answers again: the new list replaces it.
        t3 = _me("me_t3.json")
        _answer(feed, "me", t3)
        assert feed.access == t3 and not feed.access.servers_unavailable

    def test_try_again_while_discord_is_busy_asks_for_the_servers_too(self, feed):
        _answer(feed, "me", _me("me_busy.json"))
        feed.started.clear()
        feed.on_action("loot", "retry")
        assert feed.started == ["me", "loot"]

    def test_try_again_otherwise_reads_only_the_panel(self, feed):
        _answer(feed, "me", _me("me_t5.json"))
        feed.started.clear()
        feed.on_action("loot", "retry")
        assert feed.started == ["loot"]



class TestSignInAgain:
    def test_sign_in_again_goes_through_the_session_change(self, feed):
        """Home's "Sign in again" shows Login with the needs-scope note
        (asop_session), not the bare sign-in."""
        feed.on_action("loot", "sign_in_again")
        assert feed.window.calls == [("session", asop_session.REASON_NEEDS_SCOPE)]

    def test_sign_in_starts_the_sign_in(self, feed):
        feed.on_action("loot", "sign_in")
        assert feed.window.calls == ["sign_in"]
