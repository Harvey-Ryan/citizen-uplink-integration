"""Chunk 9: the help module against a fake ASOP and a fake live stream."""

import itertools
import threading
import time

import pytest

from src.uplink import help_calls as hc
from src.uplink.services.asop_calls import AsopCalls
from src.utils.asop_link import AsopError, AsopSignedOut

T = "<2026-12-11T18:00:00.000Z>"


class FakeAsop:
    """ASOP's /help rules, enough for two players: one open call each, On my way,
    and the caller's name, game server and place wiped when a call closes."""

    def __init__(self):
        self.calls = {}
        self.streams = []
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        self.sent = []

    def client(self, user):
        def request(method, path, token, body=None):
            self.sent.append((user, method, path, body))
            with self.lock:
                answer = self._answer(user, method, path, body)
            if method != "GET":
                for stream in list(self.streams):
                    stream.notice("help")
            return answer

        return request

    def _open_of(self, user):
        return next(
            (c for c in self.calls.values() if c["owner"] == user and c["closedAt"] is None), None
        )

    def _dto(self, call, user):
        return {
            "id": call["id"],
            "username": call["owner"],
            "kind": call["kind"],
            "system": call["system"],
            "place": call["place"],
            "ship": call["ship"],
            "handle": call["handle"],
            "shard": call["shard"],
            "closedAt": call["closedAt"],
            "mine": call["owner"] == user,
            "imOnIt": user in call["onIt"],
            "onIt": [{"username": u} for u in call["onIt"]],
            "guildTags": ["F919"],
        }

    def _answer(self, user, method, path, body):
        mine = self._open_of(user)
        if method == "GET":
            return {
                "mine": self._dto(mine, user) if mine else None,
                "calls": [self._dto(c, user) for c in self.calls.values()],
                "serversUnavailable": False,
            }
        if method == "POST" and path == "/help":
            if mine is None:
                cid = f"c{next(self.ids)}"
                mine = self.calls[cid] = {"id": cid, "owner": user, "closedAt": None, "onIt": []}
            mine.update(
                {k: body.get(k, "") for k in ("kind", "system", "place", "ship", "handle", "shard")}
            )
            return {"call": self._dto(mine, user)}
        if method == "PATCH":
            if mine is not None:
                mine.update(body)
            return {"call": self._dto(mine, user) if mine else None}
        if method == "DELETE":
            if mine is not None:
                mine.update(closedAt="now", handle="", shard="")
            return {}
        if method == "POST" and path.endswith("/onit"):
            call = self.calls.get(path.split("/")[2])
            if call is None or call["closedAt"] is not None:
                raise AsopError(404, "gone", "gone")
            if user not in call["onIt"]:
                call["onIt"].append(user)
            return {}
        raise AssertionError((method, path))


class FakeStream:
    def __init__(self, state="up"):
        self.subs = []
        self.state = state

    def subscribe(self, on_notice, on_state=None, kinds=None):
        entry = (on_notice, on_state, kinds)
        self.subs.append(entry)
        if on_state:
            on_state(self.state)
        return lambda: self.subs.remove(entry)

    def notice(self, kind):
        for on_notice, _, kinds in list(self.subs):
            if kinds is None or kind in kinds:
                on_notice()

    def set_state(self, state):
        self.state = state
        for _, on_state, _ in list(self.subs):
            if on_state:
                on_state(state)


class FakeLog:
    def __init__(self):
        self.subs = []

    def subscribe(self, cb, pattern=None):
        self.subs.append(cb)
        return lambda: self.subs.remove(cb)

    def line(self, text):
        for cb in list(self.subs):
            cb(text)


class FakeHotkeys:
    def __init__(self):
        self.keys = {}

    def register(self, name, mods, vk, cb):
        self.keys[name] = (mods, vk, cb)
        return lambda: self.keys.pop(name, None)


class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _player(asop, user, calls, stream=None, **kw):
    stream = stream or FakeStream()
    asop.streams.append(stream)
    log, keys = FakeLog(), FakeHotkeys()
    player = hc.HelpCalls(
        calls, stream, log, keys, request=asop.client(user), token_fn=lambda: "asopd_test", **kw
    )
    player.start()
    return player, log, keys


def test_open_answer_and_close_through_asop():
    asop, clock = FakeAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, toad_log, keys = _player(asop, "Toad", calls, kind="medic")
    frog, _, frog_keys = _player(asop, "Frog", calls)
    keys_of = {frog: frog_keys}
    calls.drain()
    assert toad.view.status == hc.READY and frog.view.calls == ()
    assert keys.keys["help"][:2] == (0x3, 0x48)

    toad_log.line(f"{T} <Join PU> shard[pub_euw1b_9] x")
    toad_log.line(f"{T} User Login Success - Handle[Toad_1] - Time[1]")
    toad_log.line(f"{T} <RequestLocationInventory> Location[RR_HUR_LEO]")
    keys.keys["help"][2]()  # Ctrl+Alt+H
    calls.drain()
    assert toad.view.mine is not None and toad.view.note.startswith("Help call sent")
    sent = [s for s in asop.sent if s[1] == "POST" and s[2] == "/help"][0][3]
    assert (
        sent["kind"] == "medic"
        and sent["place"] == "Everus Harbor"
        and sent["shard"] == "pub_euw1b_9"
    )
    assert sent["handle"] == "Toad_1"
    call = frog.view.calls[0]
    assert call.username == "Toad" and call.handle == "Toad_1"

    assert frog.newest_call() == call.id
    frog_keys = keys_of[frog]
    assert frog_keys.keys["onmyway"][:2] == (0x3, 0x2D)
    frog_keys.keys["onmyway"][2]()  # Ctrl+Alt+Insert: On my way to the newest call
    calls.drain()
    assert frog.view.calls[0].on_it and not frog.on_my_way(call.id)

    toad.press()
    calls.drain()
    assert toad.view.mine is None and frog.view.calls == ()
    # Nothing about the closed call is left on ASOP's copy or in either view.
    closed = next(iter(asop.calls.values()))
    assert closed["handle"] == "" and closed["shard"] == ""
    toad.stop()
    frog.stop()


def test_a_move_goes_to_the_open_call_once_after_the_delay():
    asop, clock = FakeAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, log, _ = _player(asop, "Toad", calls)
    log.line(f"{T} <RequestLocationInventory> Location[RR_HUR_LEO]")
    toad.press()
    calls.drain()
    log.line(f"{T} <RequestLocationInventory> Location[RR_CRU_LEO]")
    log.line(f"{T} <RequestLocationInventory> Location[RR_ARC_LEO]")
    calls.drain()
    assert not [s for s in asop.sent if s[1] == "PATCH"]
    clock.t = hc.UPDATE_DELAY_S
    calls.drain()
    patches = [s[3] for s in asop.sent if s[1] == "PATCH"]
    assert patches == [{"place": "Baijini Point"}]
    toad.stop()


def test_my_game_name_leaves_and_comes_back_on_the_open_call():
    asop, clock = FakeAsop(), _Clock()
    calls = AsopCalls(clock)
    toad, log, _ = _player(asop, "Toad", calls)
    toad.set_show_name(False)  # no call open: nothing sent, the next call follows it
    calls.drain()
    log.line(f"{T} User Login Success - Handle[Toad_1] - Time[1]")
    toad.press()
    calls.drain()
    opened = [s[3] for s in asop.sent if s[1] == "POST" and s[2] == "/help"][0]
    assert opened["handle"] == "" and not [s for s in asop.sent if s[1] == "PATCH"]
    toad.set_show_name(True)
    toad.set_show_name(True)  # (the same again sends nothing more)
    calls.drain()
    toad.set_show_name(False)
    calls.drain()
    assert [s[3] for s in asop.sent if s[1] == "PATCH"] == [{"handle": "Toad_1"}, {"handle": ""}]
    toad.stop()


def test_safety_read_only_while_the_stream_is_down():
    asop, clock = FakeAsop(), _Clock()
    calls = AsopCalls(clock)
    stream = FakeStream(state="up")
    toad, _, _ = _player(asop, "Toad", calls, stream=stream)
    calls.drain()
    gets = lambda: len([s for s in asop.sent if s[1] == "GET"])  # noqa: E731
    first = gets()
    clock.t = hc.SAFETY_S * 3
    calls.drain()
    assert gets() == first  # stream up: no poll
    stream.set_state("down")
    clock.t += hc.SAFETY_S
    calls.drain()
    assert gets() == first + 1
    toad.stop()
    clock.t += hc.SAFETY_S * 3
    calls.drain()
    assert gets() == first + 1  # stopped: nothing left scheduled


@pytest.mark.parametrize(
    "exc, status",
    [
        (AsopSignedOut(401, "x"), hc.SIGNED_OUT),
        (AsopError(404, "x", "not_enabled"), hc.SERVER_OFF),
        (AsopError(403, "x", "missing_scope"), hc.NEEDS_SIGN_IN),
        (AsopError(0, "x"), hc.OFFLINE),
    ],
)
def test_failures_become_a_status(exc, status):
    calls = AsopCalls(_Clock())

    def refuse(*a, **k):
        raise exc

    player = hc.HelpCalls(calls, FakeStream(), FakeLog(), request=refuse, token_fn=lambda: "t")
    player.start()
    calls.drain()
    assert player.view.status == status
    player.stop()


def test_no_token_is_signed_out_and_429_is_a_note():
    calls = AsopCalls(_Clock())
    player = hc.HelpCalls(
        calls, FakeStream(), FakeLog(), request=FakeAsop().client("x"), token_fn=lambda: None
    )
    player.start()
    calls.drain()
    assert player.view.status == hc.SIGNED_OUT
    player.stop()

    def busy(*a, **k):
        raise AsopError(429, "slow", "rate_limited")

    player = hc.HelpCalls(calls, FakeStream(), FakeLog(), request=busy, token_fn=lambda: "t")
    player.start()
    calls.drain()
    assert "30 seconds" in player.view.note
    player.stop()


def test_kind_keys_toggle_and_are_saved():
    saved = []
    player = hc.HelpCalls(
        AsopCalls(_Clock()),
        FakeStream(),
        FakeLog(),
        request=FakeAsop().client("x"),
        token_fn=lambda: "t",
        on_kind=saved.append,
    )
    assert player.set_kind("fuel") == "fuel"
    assert player.set_kind("fuel") == ""  # the same key again: any help
    assert player.set_kind("nonsense") == ""
    assert saved == ["fuel", "", ""]


def test_two_players_see_each_others_call_within_5_seconds():
    """Plan's Done-when: two clients through a fake ASOP and live stream, on
    the real shared thread; nothing about the call is kept once it closes."""
    asop = FakeAsop()
    calls = AsopCalls()
    calls.start()
    try:
        toad, log, _ = _player(asop, "Toad", calls)
        seen = threading.Event()
        gone = threading.Event()
        frog = hc.HelpCalls(
            calls,
            FakeStream(),
            FakeLog(),
            request=asop.client("Frog"),
            token_fn=lambda: "t",
            on_change=lambda v: (seen.set() if v.calls else gone.set() if seen.is_set() else None),
        )
        asop.streams.append(frog._stream)
        frog.start()
        log.line(f"{T} User Login Success - Handle[Toad_1] - Time[1]")
        started = time.monotonic()
        toad.press()
        assert seen.wait(5) and time.monotonic() - started < 5
        assert frog.view.calls[0].handle == "Toad_1"
        toad.press()
        assert gone.wait(5)
        assert frog.view.calls == () and toad.view.mine is None
        assert all(c["handle"] == "" and c["shard"] == "" for c in asop.calls.values())
        toad.stop()
        frog.stop()
    finally:
        calls.stop()
