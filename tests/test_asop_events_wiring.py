"""The overlay's Events section in the app: talking to ASOP (the change
table, the clock, the missing-scope answer, the notice stream), the two
workers on real threads against a stand-in ASOP, the page drawn offscreen,
the window code on a ``MagicMock`` self, and the texts in every language.
"""

import http.server
import io
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QPushButton, QWidget

from src.gui.main_window import MainWindow
from src.gui.sco_events_page import EventsPage, EventsView, role_change
from src.gui.workers import (
    ASOP_FAILED,
    ASOP_NEEDS_PERMISSION,
    ASOP_OFFLINE,
    ASOP_OK,
    ASOP_SIGNED_OUT,
    AsopEventsWorker,
    AsopNoticeStreamWorker,
)
from src.utils import asop_events as ev
from src.utils import asop_link
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.json_settings import JsonSettings
from src.utils.settings import AppSettings
from tests.event_loop import pump_until

pytestmark = pytest.mark.unit

TOKEN = "asopd_" + "x" * 43
ACCOUNT = {
    "token": TOKEN,
    "deviceId": "d1",
    "discordId": "42",
    "username": "Ryan",
    "scopes": ["alerts:read", "events:read", "events:write"],
}
NOW = datetime(2026, 12, 5, 19, 0, tzinfo=timezone.utc)


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def _dto(i=1, minutes=60, **extra):
    d = {
        "id": f"e{i}",
        "name": f"Op {i}",
        "hostGuildId": "100",
        "hostName": "Fleet 919",
        "hostTag": "F919",
        "guildId": "100",
        "startTime": _iso(NOW + timedelta(minutes=minutes)),
        "endTime": None,
        "phase": "upcoming",
        "startVersion": "1",
        "musterPoint": "Lorville gate 3",
        "briefingSummary": None,
        "vcNames": ["Alpha"],
        "threadUrl": "https://discord.com/channels/100/200",
        "webUrl": "https://asop.f919.org/dashboard/servers/100",
        "briefingUrl": None,
        "yes": 3,
        "maybe": 1,
        "slots": 4,
        "roles": [
            {"key": "p", "name": "Pilot", "count": 1, "taken": 1, "waiting": 2, "forMe": True},
            {"key": "g", "name": "Gunner", "count": 3, "taken": 1, "waiting": 0, "forMe": True},
            {"key": "x", "name": "Ally", "count": 2, "taken": 0, "waiting": 0, "forMe": False},
        ],
        "mine": {"status": "none", "role": None, "waitlistRole": None},
        "canChange": True,
    }
    d.update(extra)
    return d


def _list(*events, **extra):
    d = {
        "serverNow": _iso(NOW),
        "events": list(events),
        "more": 0,
        "hiddenServers": 0,
        "serversUnavailable": False,
    }
    d.update(extra)
    return d


def _asop(answers, calls=None):
    calls = [] if calls is None else calls

    def request(method, path, token=None, body=None):
        calls.append((method, path, token, body))
        a = answers.pop(0) if answers else {}
        if isinstance(a, Exception):
            raise a
        return a

    return request, calls


def _run(worker):
    got = []
    worker.finished.connect(lambda *a: got.append(a))
    worker.start()
    assert pump_until(lambda: got)
    worker.wait()
    return got[0]


@pytest.fixture
def json_backend(tmp_path, monkeypatch):
    monkeypatch.setattr(AppSettings, "_backend", JsonSettings(tmp_path / "config.json"))
    monkeypatch.setattr(AppSettings, "get_asop_dir", staticmethod(lambda: tmp_path / "asop"))


@pytest.fixture(autouse=True)
def fresh_clock():
    ev.CLOCK.reset()
    yield
    ev.CLOCK.reset()


# ── Talking to ASOP ──────────────────────────────────────────────────────────


class TestRequests:
    @pytest.mark.parametrize(
        "change,role,want",
        [
            (ev.YES, "g", ("PUT", "/rsvp", {"role": "g"})),
            (ev.YES, None, ("PUT", "/rsvp", {"role": None})),
            (ev.MAYBE, "g", ("PUT", "/rsvp", {"role": None, "tentative": True})),
            (ev.LEAVE, None, ("DELETE", "/rsvp", None)),
            (ev.WAITLIST, "p", ("PUT", "/waitlist", {"role": "p"})),
            (ev.LEAVE_WAITLIST, None, ("DELETE", "/waitlist", None)),
        ],
    )
    def test_each_change(self, change, role, want):
        method, path, body = ev.change_request("100", "e1", change, role)
        assert (method, path, body) == (want[0], "/guilds/100/events/e1" + want[1], want[2])

    def test_ids_are_quoted_and_bad_changes_refused(self):
        assert ev.change_request("1/2", "a b", ev.LEAVE)[1] == "/guilds/1%2F2/events/a%20b/rsvp"
        with pytest.raises(ValueError):
            ev.change_request("1", "e", ev.WAITLIST)
        with pytest.raises(ValueError):
            ev.change_request("1", "e", "delete_everything")

    def test_send_change_passes_the_token(self):
        request, calls = _asop([{}])
        ev.send_change(TOKEN, request, "100", "e1", ev.YES, "g")
        assert calls == [("PUT", "/guilds/100/events/e1/rsvp", TOKEN, {"role": "g"})]

    def test_fetch_teaches_the_clock(self):
        clock = ev.AsopClock(now=lambda: NOW + timedelta(minutes=7))
        request, calls = _asop([_list(_dto())])
        got = ev.fetch_events(TOKEN, request, clock, pc_now=lambda: NOW + timedelta(minutes=7))
        assert calls == [("GET", "/events", TOKEN, None)]
        assert got.events[0].id == "e1" and clock.now() == NOW and clock.is_off()

    def test_fetch_refuses_a_bad_list(self):
        request, _ = _asop([{"events": "nope"}])
        with pytest.raises(ValueError):
            ev.fetch_events(TOKEN, request, ev.AsopClock())

    def test_missing_scope(self):
        assert ev.is_missing_scope(AsopError(403, "no", ev.MISSING_SCOPE))
        assert not ev.is_missing_scope(AsopError(403, "no"))
        assert not ev.is_missing_scope(AsopError(404, "no", ev.MISSING_SCOPE))
        assert not ev.is_missing_scope(ValueError("x"))

    def test_failed_with_nothing_loaded_is_offline_not_loading(self):
        assert ev.view_state(ACCOUNT, False, None, None, NOW) == ev.LOADING
        assert ev.view_state(ACCOUNT, False, None, None, NOW, failed=True) == ev.OFFLINE
        loaded = ev.parse_events(_list())
        assert ev.view_state(ACCOUNT, False, loaded, NOW, NOW, failed=True) == ev.READY


def _http_error(code, body):
    return urllib.error.HTTPError("https://x", code, "x", {}, io.BytesIO(json.dumps(body).encode()))


class TestRequestJson:
    def test_asops_code_is_kept(self):
        def opener(req, timeout):
            raise _http_error(
                403, {"success": False, "error": "Sign in again", "code": "missing_scope"}
            )

        with pytest.raises(AsopError) as got:
            asop_link.request_json("GET", "/events", token=TOKEN, opener=opener)
        assert (got.value.status, got.value.code, str(got.value)) == (
            403,
            "missing_scope",
            "Sign in again",
        )
        assert ev.is_missing_scope(got.value)

    def test_no_code_is_empty(self):
        def opener(req, timeout):
            raise _http_error(409, {"error": "Role full"})

        with pytest.raises(AsopError) as got:
            asop_link.request_json("PUT", "/x", token=TOKEN, body={}, opener=opener)
        assert got.value.code == "" and got.value.status == 409


class _Response:
    def __init__(self, lines, hold=None):
        self._lines, self._hold, self.closed = lines, hold, False

    def __iter__(self):
        for line in self._lines:
            if line is None:
                self._hold.wait(5)
                continue
            yield line

    def close(self):
        self.closed = True


class TestNoticeStream:
    def test_only_refetch_data_lines_count(self):
        seen, asked = [], []
        resp = _Response(
            [
                b": ping\n",
                b'data: {"refetch":true}\n',
                b"\n",
                b"data: {}\n",
                b"event: x\n",
                b'data: {"refetch":true}\n',
            ]
        )

        def opener(req, timeout):
            asked.append((req.full_url, req.get_header("Authorization"), timeout))
            return resp

        asop_link.NoticeStream(TOKEN, opener, timeout=7).listen(lambda: seen.append(1))
        assert len(seen) == 2 and resp.closed
        assert asked == [(asop_link.DESKTOP_API_URL + "/alerts/stream", f"Bearer {TOKEN}", 7)]

    def test_401_is_signed_out_and_other_refusals_are_errors(self):
        def refuse(code):
            def opener(req, timeout):
                raise urllib.error.HTTPError("https://x", code, "x", {}, None)

            return opener

        with pytest.raises(AsopSignedOut):
            asop_link.NoticeStream(TOKEN, refuse(401)).listen(lambda: None)
        with pytest.raises(AsopError) as got:
            asop_link.NoticeStream(TOKEN, refuse(503)).listen(lambda: None)
        assert got.value.status == 503

        def offline(req, timeout):
            raise urllib.error.URLError("down")

        with pytest.raises(AsopError) as got:
            asop_link.NoticeStream(TOKEN, offline).listen(lambda: None)
        assert got.value.status == 0

    def test_stop_drops_what_comes_after(self):
        hold = threading.Event()
        seen = []
        stream = asop_link.NoticeStream(
            TOKEN,
            lambda req, timeout: _Response([b"data: refetch\n", None, b"data: refetch\n"], hold),
        )
        t = threading.Thread(target=stream.listen, args=(lambda: seen.append(1),))
        t.start()
        deadline = time.monotonic() + 5
        while not seen and time.monotonic() < deadline:
            time.sleep(0.01)
        stream.stop()
        hold.set()
        t.join(5)
        assert not t.is_alive() and seen == [1]

    def test_stop_ends_a_real_blocked_read(self):
        """A real connection that sends nothing: stop() shuts the socket and
        listen() returns at once rather than after its read timeout."""
        release = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"refetch":true}\n\n')
                self.wfile.flush()
                release.wait(10)

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        try:
            stream = asop_link.NoticeStream(
                TOKEN,
                lambda req, timeout: urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/", timeout=timeout
                ),
                timeout=30,
            )
            seen = []
            t = threading.Thread(target=stream.listen, args=(lambda: seen.append(1),), daemon=True)
            t.start()
            deadline = time.monotonic() + 5
            while not seen and time.monotonic() < deadline:
                time.sleep(0.01)
            assert seen == [1]
            started = time.monotonic()
            stream.stop()
            t.join(5)
            assert not t.is_alive() and time.monotonic() - started < 3
        finally:
            release.set()
            server.shutdown()
            server.server_close()


# ── Workers ──────────────────────────────────────────────────────────────────


class TestEventsWorker:
    def test_a_plain_read(self, qapp):
        request, calls = _asop([_list(_dto())])
        outcome, loaded, error = _run(AsopEventsWorker(TOKEN, request=request))
        assert outcome == ASOP_OK and loaded.events[0].id == "e1" and error == ""
        assert [c[:2] for c in calls] == [("GET", "/events")]

    def test_a_change_then_the_list(self, qapp):
        request, calls = _asop([{}, _list(_dto())])
        outcome, _, error = _run(AsopEventsWorker(TOKEN, ("100", "e1", ev.YES, "g"), request))
        assert outcome == ASOP_OK and error == ""
        assert [c[:2] for c in calls] == [("PUT", "/guilds/100/events/e1/rsvp"), ("GET", "/events")]

    def test_a_refused_change_still_reads_the_list(self, qapp):
        request, calls = _asop([AsopError(409, "That role is full"), _list(_dto())])
        outcome, loaded, error = _run(AsopEventsWorker(TOKEN, ("100", "e1", ev.YES, "p"), request))
        assert outcome == ASOP_OK and loaded is not None and error == "That role is full"
        assert len(calls) == 2

    @pytest.mark.parametrize(
        "exc,want",
        [
            (AsopSignedOut(401, "x"), ASOP_SIGNED_OUT),
            (AsopError(403, "x", ev.MISSING_SCOPE), ASOP_NEEDS_PERMISSION),
            (AsopError(0, "offline"), ASOP_OFFLINE),
        ],
    )
    def test_a_change_that_cannot_reach_asop_stops_there(self, qapp, exc, want):
        request, calls = _asop([exc, _list(_dto())])
        outcome, loaded, _ = _run(AsopEventsWorker(TOKEN, ("100", "e1", ev.LEAVE, None), request))
        assert (outcome, loaded, len(calls)) == (want, None, 1)

    @pytest.mark.parametrize(
        "answer,want",
        [
            (AsopError(403, "x", ev.MISSING_SCOPE), ASOP_NEEDS_PERMISSION),
            (AsopError(0, "offline"), ASOP_OFFLINE),
            (AsopError(500, "boom"), ASOP_FAILED),
            ({"events": 1}, ASOP_FAILED),
        ],
    )
    def test_a_list_that_cannot_be_read(self, qapp, answer, want):
        request, _ = _asop([answer])
        assert _run(AsopEventsWorker(TOKEN, request=request))[:2] == (want, None)


class _FakeStream:
    plan = []
    made = []

    def __init__(self, token, opener=None):
        self.stopped = threading.Event()
        _FakeStream.made.append(self)

    def listen(self, on_notice):
        step = _FakeStream.plan.pop(0) if _FakeStream.plan else "hold"
        if isinstance(step, Exception):
            raise step
        if step == "notice":
            on_notice()
        self.stopped.wait(10)

    def stop(self):
        self.stopped.set()


@pytest.fixture
def fake_stream(monkeypatch):
    _FakeStream.plan, _FakeStream.made = [], []
    monkeypatch.setattr(asop_link, "NoticeStream", _FakeStream)
    return _FakeStream


class TestNoticeStreamWorker:
    def test_notices_reach_the_gui_and_stop_ends_it(self, qapp, fake_stream):
        fake_stream.plan = ["notice"]
        w = AsopNoticeStreamWorker(TOKEN, step=0.01)
        seen = []
        w.notice.connect(lambda: seen.append(1))
        w.start()
        assert pump_until(lambda: seen)
        w.stop()
        assert w.wait(3000)

    def test_401_signs_out_and_ends(self, qapp, fake_stream):
        fake_stream.plan = [AsopSignedOut(401, "x")]
        w = AsopNoticeStreamWorker(TOKEN, step=0.01)
        out = []
        w.signed_out.connect(lambda: out.append(1))
        w.start()
        assert pump_until(lambda: out)
        assert w.wait(3000) and len(fake_stream.made) == 1

    def test_a_drop_connects_again(self, qapp, fake_stream, monkeypatch):
        monkeypatch.setattr(AsopNoticeStreamWorker, "RETRY_S", 0.05)
        fake_stream.plan = [AsopError(0, "down"), "hold"]
        w = AsopNoticeStreamWorker(TOKEN, step=0.01)
        w.start()
        assert pump_until(lambda: len(fake_stream.made) == 2)
        w.stop()
        assert w.wait(3000)

    def test_a_refusal_waits_longer(self, qapp, fake_stream, monkeypatch):
        monkeypatch.setattr(AsopNoticeStreamWorker, "RETRY_S", 0.05)
        fake_stream.plan = [AsopError(503, "busy")]
        w = AsopNoticeStreamWorker(TOKEN, step=0.01)
        w.start()
        assert pump_until(lambda: len(fake_stream.made) == 1)
        assert not pump_until(lambda: len(fake_stream.made) > 1, seconds=0.3)
        w.stop()
        assert w.wait(3000)


# ── The page ─────────────────────────────────────────────────────────────────


def _view(*events, listed=None, **kw):
    loaded = ev.parse_events(_list(*events, **(listed or {})))
    kw.setdefault("state", ev.READY)
    kw.setdefault("loaded_at", NOW)
    return EventsView(events=loaded, **kw)


def _page(qapp, opened=None):
    page = EventsPage(now=lambda: NOW, open_url=(opened.append if opened is not None else None))
    page.resize(320, 600)
    return page


def _visible_buttons(page):
    return {b.text() for b in page.findChildren(QPushButton) if not b.isHidden()}


def _role_rows(page):
    """The Roles panel's rows by role name (the rebuild's role buttons)."""
    return {r.primary.text(): r for r in page.panels["roles"].rows}


def _note(page, panel="next"):
    return page.panels[panel].note.text()


class TestThePage:
    # Rebuilt on the tab frame (tab_page.TabPage, docs/overlay-tabs/spec.md):
    # these follow the old checks through the new widgets. More in
    # tests/test_tab_events.py.
    @pytest.mark.parametrize(
        "state,button,signal",
        [
            (ev.SIGNED_OUT, "Sign in", "sign_in_requested"),
            (ev.NEEDS_PERMISSION, "Sign in again", "sign_in_requested"),
            (ev.OFFLINE, "Try again", "refresh_requested"),
        ],
    )
    def test_each_screen_has_its_button(self, qapp, state, button, signal):
        from src.utils.i18n import set_language

        set_language("english")
        page = _page(qapp)
        page.set_view(EventsView(state=state))
        action = page.panels["next"].state.action
        assert action.text() == button and not action.isHidden()
        assert page.panels["roles"].isHidden() and page.panels["actions"].isHidden()
        fired = []
        getattr(page, signal).connect(lambda: fired.append(1))
        action.click()
        assert fired == [1]

    def test_loading_has_no_button(self, qapp):
        page = _page(qapp)
        page.set_view(EventsView(state=ev.LOADING))
        assert not page.panels["next"].skeleton.isHidden()
        assert page.panels["next"].state.isHidden()

    def test_nothing_takes_the_keyboard(self, qapp):
        page = _page(qapp)
        page.set_view(_view(_dto()))
        for w in [page, *page.findChildren(QWidget)]:
            if w is not page:
                assert w.focusPolicy() == Qt.FocusPolicy.NoFocus, w

    def test_the_card_shows_the_next_op_and_its_voice_when_starting(self, qapp):
        page = _page(qapp)
        mine = {"status": "yes", "role": "g", "roleName": "Gunner", "waitlistRole": None}
        page.set_view(_view(_dto(1, minutes=120, mine=mine)))
        card = page.panels["next"].rows[0]
        assert card.primary.text() == "Op 1 [F919]"
        assert any("Gunner" in b.text() for b in card.badges)
        assert "Alpha" not in _note(page) and page._thread_btn.text() == "Thread"
        page.set_view(_view(_dto(1, minutes=20, mine=mine)))
        assert "Alpha" in _note(page)

    def test_no_next_op(self, qapp):
        page = _page(qapp)
        page.set_view(_view(_dto()))  # not signed up
        assert "No upcoming op" in _note(page)

    def test_role_buttons_ask_for_the_right_change(self, qapp):
        page = _page(qapp)
        asked = []
        page.change_requested.connect(asked.append)
        page.set_view(_view(_dto()))
        rows = _role_rows(page)
        assert set(rows) == {"Pilot", "Gunner", "Ally"}
        assert not rows["Ally"].actionable  # another server's role
        rows["Gunner"].activated.emit()
        rows["Pilot"].activated.emit()  # full: the waitlist
        assert asked == [("100", "e1", ev.YES, "g"), ("100", "e1", ev.WAITLIST, "p")]

    def test_actions_follow_the_players_place(self, qapp):
        page = _page(qapp)
        mine = {
            "status": "yes",
            "role": "g",
            "roleName": "Gunner",
            "waitlistRole": "p",
            "waitlistRoleName": "Pilot",
            "waitlistPlace": 2,
        }
        page.set_view(_view(_dto(mine=mine)))
        assert not page._leave_btn.isHidden() and not page._leave_line_btn.isHidden()
        assert not page._maybe_btn.isHidden() and page._signup_btn.isHidden()
        badges = " ".join(b.text() for b in page.panels["next"].rows[0].badges)
        assert "Waitlist" in badges and "2" in badges
        asked = []
        page.change_requested.connect(asked.append)
        page._leave_line_btn.click()
        page._maybe_btn.click()
        assert asked == [("100", "e1", ev.LEAVE_WAITLIST, None), ("100", "e1", ev.MAYBE, None)]

    def test_no_roles_offers_sign_up(self, qapp):
        page = _page(qapp)
        asked = []
        page.change_requested.connect(asked.append)
        page.set_view(_view(_dto(roles=[])))
        assert not page._signup_btn.isHidden() and page._leave_btn.isHidden()
        page._signup_btn.click()
        assert asked == [("100", "e1", ev.YES, None)]

    def test_busy_or_cannot_change_asks_nothing(self, qapp):
        page = _page(qapp)
        asked = []
        page.change_requested.connect(asked.append)
        page.set_view(_view(_dto(), busy=True))
        assert not any(r.actionable for r in page.panels["roles"].rows)
        page._maybe_btn.click()
        page.set_view(_view(_dto(canChange=False)))
        page._maybe_btn.click()
        page._ask(ev.MAYBE)
        assert asked == []
        assert (
            role_change(
                ev.parse_events(_list(_dto(canChange=False))).events[0],
                ev.EventRole("g", "Gunner", 3, 1, 0, True),
            )
            is None
        )

    def test_links_open_only_asop_and_discord(self, qapp):
        opened = []
        page = _page(qapp, opened)
        page.set_view(_view(_dto(briefingUrl="https://evil.example/x")))
        assert page._briefing_btn.isHidden()  # dropped when read
        page._thread_btn.click()
        page.open_asop.click()
        assert opened == [
            "https://discord.com/channels/100/200",
            "https://asop.f919.org/dashboard/servers/100",
        ]

    def test_status_lines(self, qapp):
        page = _page(qapp)
        page.set_view(
            _view(
                _dto(),
                busy=True,
                error="That role is full",
                clock_off=True,
                loaded_at=NOW - timedelta(minutes=10),
                listed={"hiddenServers": 2},
            )
        )
        assert "That role is full" in _note(page, "actions")
        assert "Saving" in _note(page, "actions")
        # Servers it can't see are never mentioned (Ryan), only the clock.
        assert "hidden" not in _note(page) and "clock" in _note(page)
        fresh = page.panels["next"].freshness
        assert fresh.property("stale") is True and "10 min" in fresh.text()
        assert not page._maybe_btn.isEnabled()

    def test_a_row_click_picks_the_event(self, qapp):
        page = _page(qapp)
        page.set_view(_view(_dto(1, minutes=60), _dto(2, minutes=90)))
        page._next_btn.click()
        assert page.panels["next"].rows[0].primary.text() == "Op 2 [F919]"

    def test_empty_and_more(self, qapp):
        page = _page(qapp)
        page.set_view(_view(listed={"more": 3}))
        # No "+N more" here: with no events there are no rows, so the panel
        # shows its empty message, and show_panel only draws the "+N more"
        # footer beside rows (ASOP counts "more" only past the events it sent).
        assert page.panels["next"].state.kind == "empty"
        assert not page.panels["next"].footer.isVisibleTo(page)
        assert page.panels["actions"].isHidden()


# ── The window ───────────────────────────────────────────────────────────────


def _window(signed_in=True, running=True, section="events"):
    win = MagicMock()
    win._asop_account = dict(ACCOUNT) if signed_in else None
    win._close_committed = False
    win._asop_events = win._asop_events_loaded_at = None
    win._asop_events_failed = win._asop_events_missing_scope = False
    win._asop_events_error = ""
    win._asop_events_worker = None
    win._asop_events_pending_change = None
    win._asop_events_again = False
    win._asop_events_moved = ev.MovedTracker()
    win._asop_stream_worker = None
    win._asop_stream_workers_ending = []
    win._sco_overlay.is_running.return_value = running
    win._sco_overlay.drawer.open_section_name.return_value = section
    win._asop_events_timer.isActive.return_value = False
    win._asop_events_wanted = lambda: MainWindow._asop_events_wanted(win)
    win._fetch_asop_events = lambda change=None: MainWindow._fetch_asop_events(win, change)
    win._push_asop_events_view = lambda: MainWindow._push_asop_events_view(win)
    win._asop_wanted = lambda switch: MainWindow._asop_wanted(win, switch)
    win._home_feed_if_made = lambda: MainWindow._home_feed_if_made(win)
    return win


@pytest.fixture
def started(monkeypatch):
    got = []
    monkeypatch.setattr(AsopEventsWorker, "start", lambda self: got.append(self))
    return got


def _drawer_on():
    AppSettings.set_sco_option(AppSettings.SCO_DRAWER, True)
    AppSettings.set_sco_option(AppSettings.SCO_DRAWER_SECTION_PREFIX + "events", True)


def _last_view(win):
    return win._sco_overlay.drawer.events_page.set_view.call_args[0][0]


class TestTheWindow:
    def test_wanted_needs_everything(self, json_backend):
        _drawer_on()
        assert MainWindow._asop_events_wanted(_window())
        assert not MainWindow._asop_events_wanted(_window(signed_in=False))
        assert not MainWindow._asop_events_wanted(_window(running=False))
        AppSettings.set_sco_option(AppSettings.SCO_DRAWER_SECTION_PREFIX + "events", False)
        assert not MainWindow._asop_events_wanted(_window())

    def test_sync_starts_the_minute_timer_and_reads(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._sync_asop_events(win)
        win._asop_events_timer.start.assert_called_once()
        assert len(started) == 1 and started[0] is win._asop_events_worker

    def test_sync_unwanted_stops(self, json_backend, started):
        win = _window(running=False)
        MainWindow._sync_asop_events(win)
        win._asop_events_timer.stop.assert_called_once()
        assert started == []

    def test_one_call_at_a_time(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._fetch_asop_events(win)
        MainWindow._fetch_asop_events(win)
        MainWindow._fetch_asop_events(win, ("100", "e1", ev.YES, "g"))
        assert len(started) == 1
        assert win._asop_events_again and win._asop_events_pending_change == (
            "100",
            "e1",
            ev.YES,
            "g",
        )
        assert _last_view(win).busy

    def test_an_answer_runs_the_waiting_change(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._fetch_asop_events(win)
        first = started[0]
        win._asop_events_pending_change = ("100", "e1", ev.LEAVE, None)
        loaded = ev.parse_events(_list(_dto()))
        MainWindow._on_asop_events_ready(win, first, ASOP_OK, loaded, "")
        assert win._asop_events is loaded and win._asop_events_loaded_at is not None
        assert len(started) == 2 and started[1].had_change
        assert win._asop_events_pending_change is None

    def test_a_refused_change_shows_its_reason(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._on_asop_event_change(win, ["100", "e1", ev.YES, "p"])
        w = started[0]
        assert _last_view(win).busy
        MainWindow._on_asop_events_ready(
            win, w, ASOP_OK, ev.parse_events(_list(_dto())), "Role full"
        )
        view = _last_view(win)
        assert view.error == "Role full" and not view.busy and view.state == ev.READY

    def test_outcomes(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._fetch_asop_events(win)
        MainWindow._on_asop_events_ready(win, started[0], ASOP_NEEDS_PERMISSION, None, "")
        assert _last_view(win).state == ev.NEEDS_PERMISSION
        MainWindow._fetch_asop_events(win)
        MainWindow._on_asop_events_ready(win, started[1], ASOP_OFFLINE, None, "")
        assert win._asop_events_failed and _last_view(win).state == ev.NEEDS_PERMISSION
        win._asop_events_missing_scope = False
        MainWindow._push_asop_events_view(win)
        assert _last_view(win).state == ev.OFFLINE
        MainWindow._fetch_asop_events(win)
        MainWindow._on_asop_events_ready(win, started[2], ASOP_SIGNED_OUT, None, "")
        win._asop_signed_out_remotely.assert_called_once()

    def test_a_stale_or_late_answer_changes_nothing(self, json_backend, started):
        _drawer_on()
        win = _window()
        MainWindow._fetch_asop_events(win)
        MainWindow._on_asop_events_ready(win, MagicMock(), ASOP_SIGNED_OUT, None, "")
        win._asop_signed_out_remotely.assert_not_called()
        win._close_committed = True
        MainWindow._on_asop_events_ready(win, started[0], ASOP_OK, ev.parse_events(_list()), "")
        assert win._asop_events is None

    def test_the_poll_reads_when_shown_old_or_failed(self, json_backend, started):
        _drawer_on()
        win = _window(section=None)
        win._asop_events_loaded_at = ev.CLOCK.now()
        MainWindow._poll_asop_events(win)
        assert started == []
        win._asop_events_failed = True
        MainWindow._poll_asop_events(win)
        assert len(started) == 1
        shown = _window()
        shown._asop_events_loaded_at = ev.CLOCK.now()
        MainWindow._poll_asop_events(shown)
        assert len(started) == 2
        old = _window(section=None)
        old._asop_events_loaded_at = ev.CLOCK.now() - timedelta(seconds=ev.POLL_CLOSED_S)
        MainWindow._poll_asop_events(old)
        assert len(started) == 3

    def test_opening_the_section_reads_unless_fresh(self, json_backend, started):
        _drawer_on()
        win = _window()
        win._asop_events_loaded_at = ev.CLOCK.now()
        MainWindow._on_sco_section_opened(win, "events")
        MainWindow._on_sco_section_opened(win, "minerals")
        assert started == []
        win._asop_events_loaded_at = ev.CLOCK.now() - timedelta(minutes=1)
        MainWindow._on_sco_section_opened(win, "events")
        assert len(started) == 1

    def test_signed_out_or_closing_asks_nothing(self, json_backend, started):
        MainWindow._on_asop_event_change(_window(signed_in=False), ("1", "e", ev.YES, None))
        closing = _window()
        closing._close_committed = True
        MainWindow._fetch_asop_events(closing)
        assert started == []

    def test_forget_clears_the_list_and_the_clock(self, json_backend):
        win = _window()
        win._asop_events = ev.parse_events(_list())
        win._asop_events_error = "x"
        ev.CLOCK.learn(NOW + timedelta(hours=1), NOW, NOW)
        MainWindow._forget_asop_events(win)
        assert win._asop_events is None and win._asop_events_error == ""
        assert ev.CLOCK.offset == timedelta(0)
        win._sync_asop_events.assert_called_once()

    def test_a_notice_reads_again_after_a_pause(self, json_backend, started):
        _drawer_on()
        win = _window()
        stream = win._asop_stream_worker = MagicMock()
        MainWindow._on_asop_notice(win, MagicMock())
        win._asop_notice_timer.start.assert_not_called()
        MainWindow._on_asop_notice(win, stream)
        from src.gui.main_window import ASOP_EVENTS_NOTICE_DELAY_MS

        win._asop_notice_timer.start.assert_called_once_with(ASOP_EVENTS_NOTICE_DELAY_MS)
        win._asop_alerts_timer.isActive.return_value = False
        MainWindow._on_asop_notice_due(win)
        assert len(started) == 1

    def test_the_stream_follows_the_wish(self, json_backend, monkeypatch):
        _drawer_on()
        began = []
        monkeypatch.setattr(AsopNoticeStreamWorker, "start", lambda self: began.append(self))
        win = _window()
        win._end_asop_stream = lambda: MainWindow._end_asop_stream(win)
        MainWindow._sync_asop_stream(win)
        assert len(began) == 1 and win._asop_stream_worker is began[0]
        MainWindow._sync_asop_stream(win)
        assert len(began) == 1
        win._sco_overlay.is_running.return_value = False
        stopped = []
        monkeypatch.setattr(AsopNoticeStreamWorker, "stop", lambda self: stopped.append(self))
        MainWindow._sync_asop_stream(win)
        assert stopped == began and win._asop_stream_worker is None
        assert win._asop_stream_workers_ending == began

    def test_a_new_token_opens_a_new_stream(self, json_backend, monkeypatch):
        _drawer_on()
        began = []
        monkeypatch.setattr(AsopNoticeStreamWorker, "start", lambda self: began.append(self))
        monkeypatch.setattr(AsopNoticeStreamWorker, "stop", lambda self: None)
        win = _window()
        win._end_asop_stream = lambda: MainWindow._end_asop_stream(win)
        MainWindow._sync_asop_stream(win)
        win._asop_account = dict(ACCOUNT, token="asopd_" + "y" * 43)
        MainWindow._sync_asop_stream(win)
        assert len(began) == 2 and win._asop_stream_worker is began[1]

    def test_the_stream_saying_signed_out_signs_out(self, json_backend):
        win = _window()
        stream = win._asop_stream_worker = MagicMock()
        MainWindow._on_asop_stream_signed_out(win, MagicMock())
        win._asop_signed_out_remotely.assert_not_called()
        MainWindow._on_asop_stream_signed_out(win, stream)
        win._asop_signed_out_remotely.assert_called_once()


# ── Texts ────────────────────────────────────────────────────────────────────


LANGS = Path(__file__).parent.parent / "languages"


def _languages():
    for folder in sorted(p for p in LANGS.iterdir() if (p / "ui.json").exists()):
        d = json.loads((folder / "ui.json").read_text("utf-8"))
        if set(d) - {"_comment"}:
            yield folder.name, d


def _keys(source):
    """Every ``"sco.events_…"`` key the page names, in a ``tr()`` or a table."""
    return set(re.findall(r'"(sco\.events_[a-z_]+)"', source))


def test_every_text_in_every_language():
    root = Path(__file__).parent.parent / "src" / "gui"
    used = _keys((root / "sco_events_page.py").read_text("utf-8"))
    # The page names 24 keys; a much smaller count means the pattern broke.
    assert len(used) >= 22
    used |= {"sco.events_ended", "sco.events_cancelled"}  # built from the phase
    used |= {"sco.section_events", "overlay.drawer_events", "overlay.drawer_events_hint"}
    english = dict(_languages())["english"]
    for lang, d in _languages():
        for key in sorted(used):
            sec, name = key.split(".", 1)
            leaf = d[sec][name]
            if lang == "english":
                assert leaf["ht"], key
            else:
                assert leaf["ht"] == "" and leaf["at"], (lang, key)
            text = leaf["ht"] or leaf["at"]
            want = set(re.findall(r"\{[a-z_]+\}", english[sec][name]["ht"]))
            assert set(re.findall(r"\{[a-z_]+\}", text)) == want, (lang, key)


# The overlay tabs' blocks (docs/overlay-tabs/spec.md §6): tab_* whole, and
# the keys the tabs added to the older "tabs" block (the main window's tab
# names before them are human-translated in some languages).
TAB_BLOCKS = ("tab_loot", "tab_trades", "tab_jobs", "tab_events")
TABS_SUBBLOCKS = ("section", "drawer", "state", "needs_scope", "role", "action", "more", "note",
                  "confirm", "result_name", "hotkeys", "usage")
_SENTENCE_RUN_TOGETHER = re.compile(r"[.?!][가-힣]")


def _tab_leaves(d):
    def walk(node, path):
        for k, v in node.items():
            p = f"{path}.{k}"
            if isinstance(v, dict) and set(v) == {"ht", "at"}:
                yield p, v
            elif isinstance(v, dict):
                yield from walk(v, p)
    for block in TAB_BLOCKS:
        yield from walk(d.get(block, {}), block)
    for sub in TABS_SUBBLOCKS:
        node = d.get("tabs", {}).get(sub)
        if node is None:
            continue
        if set(node) == {"ht", "at"}:
            yield f"tabs.{sub}", node
        else:
            yield from walk(node, f"tabs.{sub}")


def test_every_tab_text_in_every_language():
    english = dict(_tab_leaves(dict(_languages())["english"]))
    # Base, Loot, Trades, Jobs and Events together: a much smaller count
    # means a block went missing.
    assert len(english) >= 160
    assert all(leaf["ht"] for leaf in english.values())
    for lang, d in _languages():
        if lang == "english":
            continue
        theirs = dict(_tab_leaves(d))
        assert sorted(theirs) == sorted(english), (lang, sorted(set(english) ^ set(theirs))[:5])
        for key, leaf in theirs.items():
            # AI-written so far: at filled, ht left for a human translator.
            assert leaf["ht"] == "" and leaf["at"], (lang, key)
            want = sorted(re.findall(r"\{[a-z_]+\}", english[key]["ht"]))
            assert sorted(re.findall(r"\{[a-z_]+\}", leaf["at"])) == want, (lang, key)
            if lang == "korean":
                assert not _SENTENCE_RUN_TOGETHER.search(leaf["at"]), key


def test_every_tab_key_the_code_names_exists():
    """Each literal tab_* / tabs.* key in the tab code is in English."""
    root = Path(__file__).parent.parent / "src" / "gui"
    sources = ["tab_page.py", "tab_loot.py", "tab_trades.py", "tab_jobs.py", "sco_events_page.py",
               "overlay_tab.py", "sco_overlay.py"]
    used = set()
    for name in sources:
        text = (root / name).read_text("utf-8")
        used |= set(re.findall(r'"((?:tab_(?:loot|trades|jobs|events)|tabs)\.[a-z_.]+[a-z_])"',
                               text))
    english = dict(_languages())["english"]
    assert len(used) >= 60
    for key in sorted(used):
        node = english
        for part in key.split("."):
            assert part in node, key
            node = node[part]
        assert set(node) == {"ht", "at"}, key
