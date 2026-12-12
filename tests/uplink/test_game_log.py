"""Chunk 2: the shared Game.log reader (docs/uplink/chunks/02-shared-services.md)."""

import os
import threading
import time

from src.uplink.services.change_wait import ChangeWaiter
from src.uplink.services.game_log import GameLog
from src.uplink.services.linetail import LineTail


def _append(path, data: bytes):
    with open(path, "ab") as f:
        f.write(data)


# ---- LineTail -----------------------------------------------------------------------------


def test_starts_at_end_then_reads_only_new_lines(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"old 1\nold 2\n")
    tail = LineTail(log)
    assert tail.read() == []
    _append(log, b"new 1\r\nnew 2\n")
    assert tail.read() == ["new 1", "new 2"]
    assert tail.read() == []


def test_from_start_reads_everything(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"a\nb\n")
    assert LineTail(log, from_end=False).read() == ["a", "b"]


def test_partial_line_and_split_character_wait_for_the_rest(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"")
    tail = LineTail(log)
    tail.read()
    name = "Ætherblade".encode()
    _append(log, b"got " + name[:1])  # half of a two-byte character, no newline yet
    assert tail.read() == []
    _append(log, name[1:] + b"\n")
    assert tail.read() == ["got Ætherblade"]


def test_rotation_and_truncation_restart_from_the_top(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"x" * 50 + b"\n")
    tail = LineTail(log)
    tail.read()
    os.replace(log, tmp_path / "old.log")  # the game moves it to logbackups
    log.write_bytes(b"fresh\n")
    assert tail.read() == ["fresh"]
    log.write_bytes(b"t\n")  # shorter than the offset: truncated
    assert tail.read() == ["t"]


def test_missing_file_then_created_is_read_whole(tmp_path):
    log = tmp_path / "Game.log"
    tail = LineTail(log)
    assert tail.read() == []
    log.write_bytes(b"first\n")
    assert tail.read() == ["first"]


# ---- ChangeWaiter (the portable path; Windows' notification is checked on Windows) --------


def test_waiter_times_out_then_stops(tmp_path):
    w = ChangeWaiter(tmp_path, safety_s=0.01)
    assert w.wait() is True
    w.stop()
    assert w.wait() is False
    w.close()


# ---- GameLog ------------------------------------------------------------------------------


class StepWaiter:
    """Lets the test decide when the reader looks again."""

    def __init__(self, folder, safety_s):
        self.go = threading.Event()
        self.waiting = threading.Event()
        self.stopped = False
        self.closed = False

    def wait(self):
        self.waiting.set()
        self.go.wait(5)
        self.go.clear()
        return not self.stopped

    def stop(self):
        self.stopped = True
        self.go.set()

    def close(self):
        self.closed = True


def _service(path):
    made = []

    def waiter(folder, safety):
        made.append(StepWaiter(folder, safety))
        return made[-1]

    return GameLog(lambda: path, waiter_fn=waiter), made


def _start(svc, made):
    """Start the reader and wait until it has opened the log and is waiting, so lines
    the test appends next are new to it (on a cold start the thread can open the log
    after the append and count those lines as old)."""
    svc.start()
    end = time.monotonic() + 5
    while not (made and made[0].waiting.is_set()) and time.monotonic() < end:
        time.sleep(0.005)


def _step(waiter):
    waiter.waiting.wait(5)
    waiter.waiting.clear()
    waiter.go.set()
    waiter.waiting.wait(5)


def test_one_reader_fans_out_by_pattern(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"before\n")
    svc, made = _service(log)
    got_all, got_bp = [], []
    svc.subscribe(got_all.append)
    unsub = svc.subscribe(got_bp.append, r"Received Blueprint")
    _start(svc, made)
    _append(log, b"<Notice> Received Blueprint: Arrowhead\nother line\n")
    _step(made[0])
    assert got_all == ["<Notice> Received Blueprint: Arrowhead", "other line"]
    assert got_bp == ["<Notice> Received Blueprint: Arrowhead"]
    unsub()
    _append(log, b"Received Blueprint: Karna\n")
    _step(made[0])
    assert got_bp == ["<Notice> Received Blueprint: Arrowhead"]
    svc.stop()
    assert made[0].closed and svc._thread is None


def test_a_failing_subscriber_doesnt_stop_the_others(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"")
    svc, made = _service(log)
    got = []

    def boom(line):
        raise ValueError(line)

    svc.subscribe(boom)
    svc.subscribe(got.append)
    _start(svc, made)
    _append(log, b"hello\n")
    _step(made[0])
    assert got == ["hello"]
    svc.stop()


def test_stop_is_prompt_with_the_real_waiter(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"")
    svc = GameLog(lambda: log, safety_s=30)
    svc.start()
    time.sleep(0.05)
    t0 = time.monotonic()
    svc.stop()
    assert time.monotonic() - t0 < 1


def test_no_log_set_up_waits_quietly(tmp_path):
    svc = GameLog(lambda: None, safety_s=0.01)
    svc.start()
    time.sleep(0.05)
    svc.stop()


def test_mark_opens_at_the_end_without_reading(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"one\ntwo\n")
    tail = LineTail(log)
    assert tail.mark() == 8 and tail.mark() == 8
    _append(log, b"three\n")
    assert tail.read() == ["three"] and not tail.restarted
    assert LineTail(tmp_path / "none.log").mark() == 0
    log.write_bytes(b"n\n")  # (a new log, shorter than where the tail was)
    assert tail.mark() == 0  # read() starts from the top: nothing old to replay
    assert tail.read() == ["n"] and tail.restarted


def test_restarted_says_when_lines_start_from_the_top(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"old\n")
    tail = LineTail(log)
    tail.read()
    assert not tail.restarted
    log.write_bytes(b"n\n")  # (truncated: shorter than where the tail was)
    assert tail.read() == ["n"] and tail.restarted
    _append(log, b"more\n")
    assert tail.read() == ["more"] and not tail.restarted
    whole = LineTail(log, from_end=False)
    assert whole.read() == ["n", "more"] and whole.restarted


def test_a_backlog_subscriber_gets_the_earlier_lines_once(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"Contract one\nnoise\nContract two\npart")
    svc, made = _service(log)
    plain, story, tops = [], [], []
    svc.subscribe(plain.append, r"Contract")
    _start(svc, made)
    svc.subscribe(
        story.append, r"Contract", backlog=True, on_top=lambda: tops.append(1)
    )
    _append(log, b"ial\nContract three\n")
    _step(made[0])
    # the backlog stops where the reader goes on (a cut line left to it), so nothing
    # comes twice
    assert story == ["Contract one", "Contract two", "Contract three"]
    assert plain == ["Contract three"]
    assert tops == [1]
    _append(log, b"Contract four\n")
    _step(made[0])
    assert story[-1] == "Contract four" and tops == [1]

    # a new game's log (rotated): every on_top subscriber hears it, and lines start again
    os.replace(log, tmp_path / "old.log")
    log.write_bytes(b"Contract new game\n")
    _step(made[0])
    assert tops == [1, 1] and story[-1] == "Contract new game"
    svc.stop()


def test_an_unsubscribed_backlog_is_never_replayed(tmp_path):
    log = tmp_path / "Game.log"
    log.write_bytes(b"Contract one\n")
    svc, made = _service(log)
    _start(svc, made)
    got = []
    stop = svc.subscribe(got.append, backlog=True)
    stop()
    _step(made[0])
    assert got == [] and svc._replays == []
    svc.stop()


def test_another_channels_log_replays_the_backlog_again(tmp_path):
    live, ptu = tmp_path / "LIVE.log", tmp_path / "PTU.log"
    live.write_bytes(b"live line\n")
    ptu.write_bytes(b"ptu line\n")
    which = [live]
    made = []

    def waiter(folder, safety):
        made.append(StepWaiter(folder, safety))
        return made[-1]

    svc = GameLog(lambda: which[0], waiter_fn=waiter)
    got, tops = [], []
    svc.subscribe(got.append, backlog=True, on_top=lambda: tops.append(1))
    _start(svc, made)
    assert got == ["live line"] and tops == [1]
    which[0] = ptu
    made[0].waiting.clear()
    made[0].go.set()  # (the reader looks again and finds the other channel's log)
    end = time.monotonic() + 5
    while len(made) < 2 and time.monotonic() < end:
        time.sleep(0.005)
    made[1].waiting.wait(5)
    assert got == ["live line", "ptu line"] and tops == [1, 1]
    svc.stop()
