"""The "Show me as in game" heartbeat (spec §6), Qt-free: what is sent and
when. A fake ``request`` records every PUT; nothing reaches the network."""

import threading
import time

import pytest

from src.utils import asop_link
from src.utils import asop_presence as p

pytestmark = pytest.mark.unit


class FakeRequest:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail  # an exception to raise on every call

    def __call__(self, method, path, token=None, body=None):
        self.calls.append((method, path, token, body))
        if self.fail is not None:
            raise self.fail
        return {"success": True, "data": {}}

    @property
    def bodies(self):
        return [c[3] for c in self.calls]


def _loop(running=True, fail=None, interval=60.0, **kw):
    req = FakeRequest(fail)
    state = {"running": running, "asked": 0}

    def is_running():
        state["asked"] += 1
        return state["running"]

    loop = p.HeartbeatLoop("asopd_tok", req, is_running, interval=interval, **kw)
    return loop, req, state


# ── Heartbeat.step ───────────────────────────────────────────────────────

def test_sends_in_game_only_when_signed_in_sharing_and_running():
    hb = p.Heartbeat()
    for signed_in, sharing, running in [(False, True, True), (True, False, True),
                                        (True, True, False), (False, False, False)]:
        assert hb.step(signed_in, sharing, running) is None
    assert hb.step(True, True, True) == {"inGame": True, "sharing": True}
    assert hb.step(True, True, True) == {"inGame": True, "sharing": True}


@pytest.mark.parametrize("change,want_sharing", [
    ((True, True, False), True),    # the game stopped
    ((True, False, True), False),   # the switch went off
    ((False, True, True), False),   # signed out
])
def test_one_final_false_then_nothing(change, want_sharing):
    hb = p.Heartbeat()
    hb.step(True, True, True)
    assert hb.step(*change) == {"inGame": False, "sharing": want_sharing}
    assert hb.step(*change) is None
    assert not hb.in_game_sent


def test_body_is_two_booleans():
    assert p.body(1, 0) == {"inGame": True, "sharing": False}


# ── HeartbeatLoop.tick ───────────────────────────────────────────────────

def test_opt_in_sharing_off_sends_nothing_and_never_asks_tasklist():
    loop, req, state = _loop()
    for _ in range(3):
        assert loop.tick()
    assert req.calls == [] and state["asked"] == 0


def test_signed_out_sends_nothing():
    loop, req, state = _loop()
    loop.update(signed_in=False, sharing=True)
    assert loop.tick()
    assert req.calls == [] and state["asked"] == 0


def test_put_presence_with_the_token():
    loop, req, _ = _loop()
    loop.update(sharing=True)
    loop.tick()
    assert req.calls == [("PUT", "/presence", "asopd_tok",
                          {"inGame": True, "sharing": True})]


def test_game_not_running_sends_nothing_until_it_runs():
    loop, req, state = _loop(running=False)
    loop.update(sharing=True)
    loop.tick()
    assert req.calls == []
    state["running"] = True
    loop.tick()
    assert req.bodies == [{"inGame": True, "sharing": True}]


@pytest.mark.parametrize("how", ["game_stops", "sharing_off", "sign_out"])
def test_final_false(how):
    loop, req, state = _loop()
    loop.update(sharing=True)
    loop.tick()
    if how == "game_stops":
        state["running"] = False
    elif how == "sharing_off":
        loop.update(sharing=False)
    else:
        loop.update(signed_in=False)
    loop.tick()
    loop.tick()
    assert req.bodies[-1]["inGame"] is False
    assert [b["inGame"] for b in req.bodies] == [True, False]


def test_never_sent_in_game_means_no_final_false():
    loop, req, _ = _loop(running=False)
    loop.update(sharing=True)
    loop.tick()
    loop.update(sharing=False)
    loop.tick()
    assert req.calls == []


def test_401_ends_the_loop_and_says_signed_out():
    seen = []
    loop, req, _ = _loop(fail=asop_link.AsopSignedOut(401, "no"),
                         on_signed_out=lambda: seen.append("out"))
    loop.update(sharing=True)
    assert loop.tick() is False
    assert seen == ["out"]


def test_missing_scope_ends_the_loop():
    seen = []
    loop, req, _ = _loop(fail=asop_link.AsopError(403, "scope", code="missing_scope"),
                         on_missing_scope=lambda: seen.append("scope"))
    loop.update(sharing=True)
    assert loop.tick() is False
    assert seen == ["scope"]


def test_other_errors_keep_going_and_retry_in_game():
    loop, req, _ = _loop(fail=asop_link.AsopError(0, "offline"))
    loop.update(sharing=True)
    assert loop.tick() is True
    req.fail = None
    loop.tick()
    assert [b["inGame"] for b in req.bodies] == [True, True]


# ── HeartbeatLoop.run (timing) ───────────────────────────────────────────

def _wait(pred, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.005)
    return pred()


def test_run_beats_every_interval():
    loop, req, _ = _loop(interval=0.05)
    loop.update(sharing=True)
    t = threading.Thread(target=loop.run, daemon=True)
    t.start()
    assert _wait(lambda: len(req.calls) >= 4)
    loop.stop()
    t.join(3)
    assert not t.is_alive()
    assert req.bodies[-1] == {"inGame": False, "sharing": False}
    assert all(b["inGame"] for b in req.bodies[:-1])


def test_run_waits_the_interval_between_beats():
    loop, req, _ = _loop(interval=0.3)
    loop.update(sharing=True)
    t = threading.Thread(target=loop.run, daemon=True)
    started = time.monotonic()
    t.start()
    assert _wait(lambda: len(req.calls) >= 2)
    assert time.monotonic() - started >= 0.25
    loop.stop()
    t.join(3)


def test_default_interval_is_sixty_seconds():
    assert p.HEARTBEAT_S == 60
    assert p.HeartbeatLoop("t", FakeRequest(), lambda: False)._interval == 60


def test_poke_steps_at_once():
    loop, req, _ = _loop(interval=60)
    t = threading.Thread(target=loop.run, daemon=True)
    t.start()
    time.sleep(0.05)
    assert req.calls == []  # sharing off: nothing
    loop.update(sharing=True)  # update wakes the loop
    assert _wait(lambda: len(req.calls) == 1, 2.0)
    loop.stop()
    t.join(3)
    assert not t.is_alive()


def test_stop_while_signed_out_sends_nothing():
    loop, req, _ = _loop(interval=60)
    loop.update(signed_in=False)
    t = threading.Thread(target=loop.run, daemon=True)
    t.start()
    loop.stop()
    t.join(3)
    assert not t.is_alive() and req.calls == []


# ── The opt-in setting ───────────────────────────────────────────────────

def test_setting_off_by_default_and_kept(tmp_profile):
    from src.utils.settings import AppSettings
    assert AppSettings.get_asop_presence_sharing() is False
    AppSettings.set_asop_presence_sharing(True)
    assert AppSettings.get_asop_presence_sharing() is True


def test_setting_left_out_of_settings_export():
    from src.utils.settings import AppSettings
    assert AppSettings.ASOP_PRESENCE_SHARING in AppSettings.PROFILE_EXCLUDE_KEYS


def test_the_one_write_lives_here():
    """Only this module sends PUT /presence."""
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "src"
    hits = [f for f in src.rglob("*.py")
            if '"/presence"' in f.read_text(encoding="utf-8")
            and "PUT" in f.read_text(encoding="utf-8")]
    assert [f.name for f in hits] == ["asop_presence.py"]
