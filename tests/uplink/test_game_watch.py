"""Chunk 2: the shared game watcher (docs/uplink/chunks/02-shared-services.md)."""

import threading
import time

from src.uplink.services.game_watch import GameWatch


def _wait_for(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def test_looks_until_found_then_waits_on_the_process():
    pid = {"v": None}
    looks = []
    exited = threading.Event()

    def finder():
        looks.append(1)
        return pid["v"]

    def waiter(p, stop):
        while not stop.is_set() and not exited.is_set():
            time.sleep(0.005)

    seen = []
    w = GameWatch(finder, waiter, look_s=0.01)
    w.subscribe(seen.append)
    w.start()
    assert _wait_for(lambda: len(looks) >= 2)
    pid["v"] = 4242
    assert _wait_for(lambda: seen == [False, True])
    n = len(looks)
    time.sleep(0.05)
    assert len(looks) == n  # no looking while the game runs
    pid["v"] = None
    exited.set()
    assert _wait_for(lambda: seen == [False, True, False])
    w.stop()
    assert w._thread is None


def test_new_subscriber_hears_the_current_state_and_stop_is_prompt():
    w = GameWatch(lambda: None, lambda p, s: s.wait(), look_s=30)
    w.start()
    got = []
    w.subscribe(got.append)
    assert got == [False]
    t0 = time.monotonic()
    w.stop()
    assert time.monotonic() - t0 < 1


def test_a_failing_finder_or_listener_doesnt_stop_it():
    calls = []

    def finder():
        calls.append(1)
        raise OSError("snapshot refused")

    def bad(_):
        raise ValueError()

    w = GameWatch(finder, lambda p, s: s.wait(), look_s=0.01)
    w.subscribe(bad)
    w.start()
    assert _wait_for(lambda: len(calls) >= 3)
    w.stop()
