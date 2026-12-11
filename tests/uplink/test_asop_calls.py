"""Chunk 9: one shared thread for every module's ASOP requests."""

import threading

from src.uplink.services.asop_calls import AsopCalls


class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_run_and_later_in_order():
    clock = _Clock()
    calls = AsopCalls(clock)
    done = []
    calls.later("a", 10, lambda: done.append("later"))
    calls.run(lambda: done.append("now"))
    calls.drain()
    assert done == ["now"]
    clock.t = 10
    calls.drain()
    assert done == ["now", "later"]


def test_same_key_replaces_and_cancel_drops():
    clock = _Clock()
    calls = AsopCalls(clock)
    done = []
    calls.later("k", 5, lambda: done.append(1))
    calls.later("k", 5, lambda: done.append(2))
    calls.later("x", 5, lambda: done.append(3))
    calls.cancel("x")
    clock.t = 5
    calls.drain()
    assert done == [2]


def test_the_thread_runs_jobs_and_stops():
    calls = AsopCalls()
    calls.start()
    ran = threading.Event()
    calls.run(lambda: (_ for _ in ()).throw(RuntimeError("boom")))  # logged, not fatal
    calls.run(ran.set)
    assert ran.wait(2)
    calls.stop()
    calls.run(lambda: None)  # after stop: dropped, no error
