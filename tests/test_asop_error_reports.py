"""Error reports to ASOP (asop_error_reports): sent only with a token (the
switch on and signed in), without tokens or the Windows user name, once per
kind of error, at most MAX_PER_SESSION, and never from its own failures."""

import logging
import sys
import threading

import pytest

from src.utils import asop_error_reports as er
from src.utils import asop_link

pytestmark = pytest.mark.unit

TOKEN = "asopd_" + "x" * 43


class Sent:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail
        self.lock = threading.Lock()

    def __call__(self, method, path, token=None, body=None, timeout=None):
        with self.lock:
            self.calls.append((method, path, token, body))
        if self.fail:
            raise asop_link.AsopError(0, "ASOP could not be reached")


def _reporter(token=TOKEN, fail=False):
    sent = Sent(fail)
    return er.ErrorReporter(lambda: token, send=sent), sent


def _raise(exc):
    try:
        raise exc
    except Exception:
        return sys.exc_info()


class TestScrub:
    def test_the_windows_user_name_leaves_paths(self):
        text = r'File "C:\Users\Ryan Smith\AppData\x.py" C:/Users/al/y /home/eve/z D:\SC'
        want = r'File "C:\Users\~\AppData\x.py" C:/Users/~/y /home/~/z D:\SC'
        assert er.scrub(text, home="") == want

    def test_the_home_folder_however_it_is_spelled(self):
        home = r"E:\Profiles\ryan"
        assert er.scrub(r"E:\Profiles\ryan\Documents\x", home=home) == r"~\Documents\x"
        assert er.scrub(r"e:\profiles\RYAN\x", home=r"E:\Profiles\ryan") == r"~\x"

    def test_tokens_are_masked(self):
        assert TOKEN not in er.scrub(f"failed with {TOKEN}", home="")


class TestReport:
    def test_nothing_without_a_token(self):
        rep, sent = _reporter(token=None)
        assert rep.report("boom") is False
        assert rep.flush_queue(2)
        assert sent.calls == []

    def test_a_report_goes_to_asop_with_its_traceback_and_ref(self):
        rep, sent = _reporter()
        exc_info = _raise(asop_link.AsopError(409, "taken", "conflict", "K7QW3P"))
        assert rep.report(r"Sync failed in C:\Users\Ryan\Documents", exc_info) is True
        assert rep.flush_queue(5)
        ((method, path, token, body),) = sent.calls
        assert (method, path, token) == ("POST", er.PATH, TOKEN)
        assert body["kind"] == er.KIND_ERROR
        assert body["ref"] == "K7QW3P"
        assert "Ryan" not in body["message"]
        assert "Traceback (most recent call last)" in body["stack"]
        assert "_raise" in body["stack"]
        assert body["version"]

    def test_one_kind_of_error_goes_once(self):
        rep, sent = _reporter()
        assert rep.report("Could not read 'a.ini' (12 bytes)") is True
        assert rep.report("Could not read 'b.ini' (99 bytes)") is False
        assert rep.report("Something else") is True
        assert rep.flush_queue(5)
        assert len(sent.calls) == 2

    def test_at_most_max_per_session(self):
        rep, sent = _reporter()
        took = [rep.report(f"error kind {chr(65 + i)}") for i in range(er.MAX_PER_SESSION + 5)]
        assert took.count(True) == er.MAX_PER_SESSION
        assert rep.flush_queue(5)
        assert len(sent.calls) == er.MAX_PER_SESSION

    def test_long_texts_are_cut_keeping_the_end_of_the_stack(self):
        body = er.build_report("m" * 5000, _raise(ValueError("x" * 20000)), home="")
        assert len(body["message"]) == er.MESSAGE_MAX
        assert len(body["stack"]) <= er.STACK_MAX
        assert body["stack"].rstrip().endswith("x")

    def test_a_failed_send_is_dropped_quietly(self, caplog):
        rep, sent = _reporter(fail=True)
        with caplog.at_level(logging.DEBUG, logger=er.__name__):
            assert rep.report("boom") is True
            assert rep.flush_queue(5)
        assert len(sent.calls) == 1
        assert all(r.levelno < logging.WARNING for r in caplog.records if r.name == er.__name__)


class TestHandler:
    def test_error_records_are_sent_and_quieter_ones_are_not(self):
        rep, sent = _reporter()
        log = logging.getLogger("src.gui.some_tab")
        log.addHandler(rep)
        try:
            log.warning("just a warning")
            try:
                raise KeyError("k")
            except KeyError:
                log.exception("Tab failed")
        finally:
            log.removeHandler(rep)
        assert rep.flush_queue(5)
        ((_, _, _, body),) = sent.calls
        assert body["message"] == "Tab failed"
        assert "KeyError" in body["stack"]

    def test_its_own_and_the_links_records_are_never_sent(self):
        rep, sent = _reporter()
        for name in (er.__name__, asop_link.__name__):
            rep.handle(logging.LogRecord(name, logging.ERROR, __file__, 1, "x", None, None))
        assert rep.flush_queue(2)
        assert sent.calls == []

    def test_a_token_source_that_raises_sends_nothing(self):
        sent = Sent()

        def broken():
            raise RuntimeError("window gone")

        rep = er.ErrorReporter(broken, send=sent)
        assert rep.report("boom") is False


class TestCrash:
    def test_a_crash_is_sent_before_the_old_hook_runs(self, monkeypatch):
        order = []
        monkeypatch.setattr(sys, "excepthook", lambda *a: order.append("old hook"))
        monkeypatch.setattr(threading, "excepthook", threading.excepthook)  # put back after
        monkeypatch.setattr(er, "_installed", None)
        sent = Sent()
        root = logging.getLogger()
        try:
            rep = er.install(
                lambda: TOKEN, send=lambda *a, **k: (sent(*a, **k), order.append("sent")))
            sys.excepthook(*_raise(RuntimeError("crashed")))
        finally:
            root.removeHandler(er._installed)
        assert order == ["sent", "old hook"]
        assert sent.calls[0][3]["kind"] == er.KIND_CRASH
        assert er.install(lambda: None) is rep  # once a process
