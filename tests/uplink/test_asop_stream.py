"""Chunk 2: the one shared ASOP stream (docs/uplink/chunks/02-shared-services.md)."""

import threading
import time

from src.uplink.services.asop_stream import AsopStream
from src.utils import asop_link


def _wait_for(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


class FakeStream:
    """listen() blocks until stop() or end(); the test pushes notices with notice()."""

    made = []

    def __init__(self, token, refuse=None):
        self.token = token
        self.refuse = refuse
        self._cb = None
        self._ended = threading.Event()
        FakeStream.made.append(self)

    def listen(self, on_notice, on_ready=None, on_kinds=None):
        if self.refuse is not None:
            raise self.refuse
        self._cb = on_kinds or on_notice
        if on_ready:
            on_ready()
        self._ended.wait(5)

    def notice(self, kinds=()):
        self._cb(kinds)

    def end(self):
        self._ended.set()

    stop = end


def _svc(token="tok", **kw):
    FakeStream.made.clear()
    tokens = {"v": token}
    s = AsopStream(lambda: tokens["v"], FakeStream, retry_s=0.01, coalesce_s=0.05, **kw)
    return s, tokens


def test_one_stream_bursts_coalesced_and_state_reported():
    s, _ = _svc()
    states, notices = [], []
    s.subscribe(lambda: notices.append(1), states.append)
    s.subscribe(lambda: notices.append(2))
    s.start()
    assert _wait_for(lambda: states[-1:] == ["up"])
    stream = FakeStream.made[0]
    for _ in range(5):
        stream.notice()  # a burst
    assert _wait_for(lambda: sorted(notices) == [1, 2])
    time.sleep(0.1)
    assert sorted(notices) == [1, 2]  # five notices, one refetch each
    assert len(FakeStream.made) == 1 and stream.token == "tok"
    s.stop()
    assert states[0] == "off" and states[-1] == "off"


def test_dropped_stream_reconnects_and_says_down_between():
    s, _ = _svc()
    states = []
    s.subscribe(lambda: None, states.append)
    s.start()
    assert _wait_for(lambda: len(FakeStream.made) == 1 and s.state == "up")
    FakeStream.made[0].end()
    assert _wait_for(lambda: len(FakeStream.made) == 2 and s.state == "up")
    assert "down" in states
    s.stop()


def test_signed_out_opens_nothing_until_token_changes():
    s, tokens = _svc(token=None)
    s.start()
    time.sleep(0.05)
    assert FakeStream.made == [] and s.state == "off"
    tokens["v"] = "new"
    s.token_changed()
    assert _wait_for(lambda: s.state == "up")
    assert FakeStream.made[0].token == "new"
    s.stop()


def test_token_that_stopped_working_waits_for_a_new_sign_in():
    FakeStream.made.clear()
    refuse = {"v": asop_link.AsopSignedOut(401, "HTTP 401")}

    def stream_fn(token):
        return FakeStream(token, refuse=refuse["v"])

    s = AsopStream(lambda: "tok", stream_fn, retry_s=0.01)
    s.start()
    assert _wait_for(lambda: s.state == "signed_out")
    time.sleep(0.05)
    assert len(FakeStream.made) == 1  # no retry loop against a dead token
    refuse["v"] = None
    s.token_changed()
    assert _wait_for(lambda: s.state == "up")
    s.stop()


def test_refused_waits_the_long_retry():
    FakeStream.made.clear()
    s = AsopStream(
        lambda: "tok",
        lambda t: FakeStream(t, refuse=asop_link.AsopError(503, "busy")),
        retry_s=0.01,
        refused_retry_s=30,
    )
    s.start()
    assert _wait_for(lambda: s.state == "down")
    time.sleep(0.05)
    assert len(FakeStream.made) == 1
    t0 = time.monotonic()
    s.stop()
    assert time.monotonic() - t0 < 1


def test_notice_stream_says_when_asop_accepted_it():
    class Resp:
        closed = False

        def __iter__(self):
            return iter([b'data: {"refetch":true}\n'])

        def close(self):
            self.closed = True

    order = []
    asop_link.NoticeStream("t", lambda req, timeout: Resp()).listen(
        lambda: order.append("notice"), on_ready=lambda: order.append("ready")
    )
    assert order == ["ready", "notice"]


def test_modules_hear_only_their_kinds_and_unnamed_notices_reach_everyone():
    s, _ = _svc()
    loot, events, everything = [], [], []
    s.subscribe(lambda: loot.append(1), kinds={"loot"})
    s.subscribe(lambda: events.append(1), kinds={"events"})
    s.subscribe(lambda: everything.append(1))
    s.start()
    assert _wait_for(lambda: s.state == "up")
    stream = FakeStream.made[0]
    stream.notice(("loot",))
    assert _wait_for(lambda: loot == [1] and everything == [1])
    time.sleep(0.1)
    assert events == []
    stream.notice(("events",))
    stream.notice(("loot",))  # same burst: one refetch each
    assert _wait_for(lambda: events == [1] and loot == [1, 1] and everything == [1, 1])
    stream.notice(())  # an older ASOP names nothing: everyone refetches
    assert _wait_for(lambda: events == [1, 1] and loot == [1, 1, 1])
    s.stop()


def test_notice_kinds_read_from_asops_json():
    assert asop_link.notice_kinds(' {"refetch":true,"kinds":["loot","events","loot"]}') == (
        "events",
        "loot",
    )
    assert asop_link.notice_kinds('{"refetch":true}') == ()
    assert asop_link.notice_kinds("not json") == ()
    assert asop_link.notice_kinds('{"refetch":true,"kinds":"loot"}') == ()


def test_notice_stream_passes_kinds_when_asked():
    class Resp:
        def __iter__(self):
            return iter(
                [b'data: {"refetch":true,"kinds":["events"]}\n', b'data: {"refetch":true}\n']
            )

        def close(self):
            pass

    got, plain = [], []
    asop_link.NoticeStream("t", lambda req, timeout: Resp()).listen(
        lambda: plain.append(1), on_kinds=got.append
    )
    assert got == [("events",), ()] and plain == []
