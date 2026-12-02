"""The Overlay tab's "Use ASOP's live signature list" switch and the window
code that fetches the list and hands it to the decoder (D6).

The fetch worker runs on a real thread against a stand-in ``resolve_table``
(no network). The window's methods run on a ``MagicMock`` self, the way the
other overlay tests drive ``MainWindow``.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.gui.main_window import MainWindow
from src.gui.overlay_tab import OverlayTab
from src.gui.workers import AsopSignatureFetchWorker
from src.utils import asop_signatures as asop
from src.utils.json_settings import JsonSettings
from src.utils.mining_signatures import (
    BUILT_IN_ROWS,
    SignatureMatch,
    decode_signature,
    set_signature_rows,
    signature_rows,
)
from src.utils.settings import AppSettings
from tests.event_loop import pump_until

pytestmark = pytest.mark.unit

FIXTURE = Path(__file__).parent / "fixtures" / "asop" / "mining_4_10_3.json"
ROWS = [("gold", 3585, 4), ("salvage", 1700, 1)]


@pytest.fixture
def json_backend(tmp_path, monkeypatch):
    monkeypatch.setattr(AppSettings, "_backend", JsonSettings(tmp_path / "config.json"))
    monkeypatch.setattr(
        AppSettings,
        "get_asop_signature_cache_path",
        staticmethod(lambda: tmp_path / "asop" / asop.CACHE_FILE),
    )
    yield
    set_signature_rows(None)


def _window(running=True):
    win = MagicMock()
    win._asop_signature_worker = None
    win._close_committed = False
    win._sco_overlay.is_running.return_value = running
    return win


class TestTheSwitch:
    def test_off_by_default_and_saved(self, qapp, json_backend):
        assert AppSettings.get_sco_option(AppSettings.SCO_ASOP_SIGNATURES) is False
        tab = OverlayTab()
        tab._checks[AppSettings.SCO_ASOP_SIGNATURES].setChecked(True)
        assert AppSettings.get_sco_option(AppSettings.SCO_ASOP_SIGNATURES) is True

    def test_greyed_with_the_decoder(self, qapp, json_backend):
        tab = OverlayTab()
        tab._checks[AppSettings.SCO_SCAN_DECODER].setChecked(False)
        assert not tab._checks[AppSettings.SCO_ASOP_SIGNATURES].isEnabled()
        tab._checks[AppSettings.SCO_SCAN_DECODER].setChecked(True)
        assert tab._checks[AppSettings.SCO_ASOP_SIGNATURES].isEnabled()

    def test_its_texts_in_every_language(self):
        langs = Path(__file__).parent.parent / "languages"
        for folder in sorted(p for p in langs.iterdir() if (p / "ui.json").exists()):
            d = json.loads((folder / "ui.json").read_text("utf-8"))
            leaves = [
                d["overlay"]["asop_signatures"],
                d["overlay"]["asop_signatures_hint"],
            ] + [d["sco"][f"signatures_{s}"] for s in ("asop", "cache", "builtin")]
            for leaf in leaves:
                if folder.name == "english":
                    assert leaf["ht"] and not leaf["at"], folder.name
                else:
                    assert leaf["at"] and not leaf["ht"], folder.name
            assert "asop.f919.org" in (leaves[1]["ht"] or leaves[1]["at"]), folder.name


class TestTheWindow:
    def test_off_keeps_the_built_in_table_and_starts_nothing(
        self, json_backend, monkeypatch
    ):
        started = []
        monkeypatch.setattr(
            AsopSignatureFetchWorker, "start", lambda self: started.append(self)
        )
        set_signature_rows(ROWS)
        MainWindow._sync_asop_signatures(_window())
        assert signature_rows() == BUILT_IN_ROWS and not started

    def test_decoder_off_keeps_the_built_in_table(self, json_backend, monkeypatch):
        started = []
        monkeypatch.setattr(
            AsopSignatureFetchWorker, "start", lambda self: started.append(self)
        )
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_SIGNATURES, True)
        AppSettings.set_sco_option(AppSettings.SCO_SCAN_DECODER, False)
        MainWindow._sync_asop_signatures(_window())
        assert not started

    def test_on_starts_one_fetch_while_the_overlay_runs(
        self, json_backend, monkeypatch
    ):
        started = []
        monkeypatch.setattr(
            AsopSignatureFetchWorker, "start", lambda self: started.append(self)
        )
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_SIGNATURES, True)
        win = _window()
        MainWindow._sync_asop_signatures(win)
        MainWindow._sync_asop_signatures(win)
        assert len(started) == 1 and win._asop_signature_worker is started[0]
        assert MainWindow._sync_asop_signatures(_window(running=False)) is None
        assert len(started) == 1
        closing = _window()
        closing._close_committed = True
        MainWindow._sync_asop_signatures(closing)
        assert len(started) == 1

    def test_the_answer_sets_the_rows_and_says_where_from(
        self, json_backend, monkeypatch
    ):
        monkeypatch.setattr("src.gui.main_window.tr", lambda key, **kw: key)
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_SIGNATURES, True)
        win = _window()
        worker = object()
        win._asop_signature_worker = worker
        MainWindow._on_asop_signatures_ready(win, worker, ROWS, "asop")
        assert signature_rows() == tuple(ROWS)
        assert win._asop_signature_worker is None
        win._reap_worker.assert_called_once_with(worker)
        win.statusBar().showMessage.assert_called_once_with("sco.signatures_asop", 8000)

    def test_a_stale_or_late_answer_changes_nothing(self, json_backend):
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_SIGNATURES, True)
        win = _window()
        win._asop_signature_worker = object()
        MainWindow._on_asop_signatures_ready(win, object(), ROWS, "asop")
        assert signature_rows() == BUILT_IN_ROWS
        mine = win._asop_signature_worker
        win._close_committed = True
        MainWindow._on_asop_signatures_ready(win, mine, ROWS, "asop")
        assert signature_rows() == BUILT_IN_ROWS

    def test_switched_off_meanwhile_keeps_the_built_in_table(self, json_backend):
        win = _window()
        mine = object()
        win._asop_signature_worker = mine
        MainWindow._on_asop_signatures_ready(win, mine, ROWS, "asop")
        assert signature_rows() == BUILT_IN_ROWS

    def test_switching_off_goes_back_at_once(self, json_backend):
        set_signature_rows(ROWS)
        MainWindow._sync_asop_signatures(_window())
        assert signature_rows() == BUILT_IN_ROWS


class TestTheWorker:
    def _run(self, qapp, cache):
        worker = AsopSignatureFetchWorker(cache)
        got = []
        worker.finished.connect(lambda rows, source: got.append((rows, source)))
        worker.start()
        assert pump_until(lambda: got)
        worker.wait()
        return got

    def test_replayed_answer_reaches_the_decoder(self, qapp, tmp_path, monkeypatch):
        payload = json.loads(FIXTURE.read_text("utf-8"))

        def replay():
            return asop.fetch_table(
                get_json=lambda url, timeout: payload if url == asop.MINING_URL else {}
            )

        monkeypatch.setattr(asop.resolve_table, "__defaults__", (replay, None))
        [(rows, source)] = self._run(qapp, tmp_path / "c.json")
        assert source == "asop" and (tmp_path / "c.json").exists()
        set_signature_rows(rows)
        try:
            assert decode_signature(1700) == [SignatureMatch("salvage", 1)]
        finally:
            set_signature_rows(None)

    def test_offline_with_no_cache_is_builtin(self, qapp, tmp_path, monkeypatch):
        def offline():
            raise OSError("no network")

        monkeypatch.setattr(asop.resolve_table, "__defaults__", (offline, None))
        assert self._run(qapp, tmp_path / "c.json") == [([], "builtin")]

    def test_a_surprise_is_logged_and_builtin(
        self, qapp, tmp_path, monkeypatch, caplog
    ):
        monkeypatch.setattr(
            asop, "resolve_table", lambda path: (_ for _ in ()).throw(RuntimeError("x"))
        )
        assert self._run(qapp, tmp_path / "c.json") == [([], "builtin")]
        assert any(r.levelname == "WARNING" for r in caplog.records)
