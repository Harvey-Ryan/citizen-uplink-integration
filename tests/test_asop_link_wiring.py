"""The ASOP account link in the app: the Overlay tab's box, the workers on
real threads against a stand-in ASOP, and the window code on a ``MagicMock``
self, the way the other overlay tests drive ``MainWindow`` (D2, D3, D5).
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.gui.main_window import MainWindow
from src.gui.overlay_tab import OverlayTab
from src.gui.workers import (
    ASOP_FAILED,
    ASOP_OFFLINE,
    ASOP_OK,
    ASOP_SIGNED_OUT,
    AsopAlertsWorker,
    AsopBlueprintSyncWorker,
    AsopLinkWorker,
    AsopSignOutWorker,
)
from src.utils import asop_link
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.json_settings import JsonSettings
from src.utils.settings import AppSettings
from src.utils.user_ini_manager import OWNED_DATA_FOLDERS
from tests.event_loop import pump_until

pytestmark = pytest.mark.unit

TOKEN = "asopd_" + "x" * 43
ACCOUNT = {"token": TOKEN, "deviceId": "d1", "discordId": "42", "username": "Ryan"}
SWITCHES = (AppSettings.SCO_ASOP_BLUEPRINT_SYNC, AppSettings.SCO_ASOP_ALERTS,
            AppSettings.SCO_ASOP_ERROR_REPORTS)


@pytest.fixture
def json_backend(tmp_path, monkeypatch):
    monkeypatch.setattr(AppSettings, "_backend", JsonSettings(tmp_path / "config.json"))
    monkeypatch.setattr(AppSettings, "get_asop_dir", staticmethod(lambda: tmp_path / "asop"))


def _run(worker, *signal_args):
    got = []
    worker.finished.connect(lambda *a: got.append(a))
    worker.start()
    assert pump_until(lambda: got)
    worker.wait()
    return got[0]


def _asop(answers, calls=None):
    calls = [] if calls is None else calls

    def request(method, path, token=None, body=None):
        calls.append((method, path, token, body))
        a = answers.pop(0) if answers else {}
        if isinstance(a, Exception):
            raise a
        return a

    return request, calls


class TestSettings:
    def test_every_switch_is_off_by_default(self, json_backend):
        for name in SWITCHES:
            assert AppSettings.get_sco_option(name) is False

    def test_the_token_is_no_setting(self, json_backend):
        """Export Settings writes settings; the token lives only in the store."""
        keys = [key for key, _default in AppSettings.SCO_OPTION_SETTING.values()]
        assert not any("token" in k for k in keys)
        assert AppSettings.get_asop_token_path().name == asop_link.TOKEN_FILE

    def test_a_data_folder_move_carries_the_asop_folder(self):
        assert "asop" in OWNED_DATA_FOLDERS

    def test_texts_in_every_language(self):
        langs = Path(__file__).parent.parent / "languages"
        keys = [
            ("overlay", k)
            for k in (
                "asop_group",
                "asop_signed_out",
                "asop_signed_in",
                "asop_signing_in",
                "asop_sign_in",
                "asop_sign_out",
                "asop_blueprint_sync",
                "asop_blueprint_sync_hint",
                "asop_alerts",
                "asop_alerts_hint",
                "asop_error_reports",
                "asop_error_reports_hint",
            )
        ] + [
            ("asop", k)
            for k in (
                "sign_in_title",
                "sign_in_body",
                "sign_in_hint",
                "sign_in_open",
                "signed_in",
                "signed_in_session_only",
                "sign_in_refused",
                "sign_in_expired",
                "sign_in_failed",
                "signed_out",
                "signed_out_remote",
                "blueprints_sent",
            )
        ]
        for folder in sorted(p for p in langs.iterdir() if (p / "ui.json").exists()):
            d = json.loads((folder / "ui.json").read_text("utf-8"))
            if set(d) <= {"_comment"}:
                continue  # a stub language, hidden from the selector
            for sec, key in keys:
                leaf = d[sec][key]
                text = leaf["ht"] if folder.name == "english" else leaf["at"]
                assert text, (folder.name, sec, key)
                for field in ("{name}", "{count}"):
                    assert (field in text) == (
                        field
                        in json.loads((langs / "english" / "ui.json").read_text("utf-8"))[sec][key][
                            "ht"
                        ]
                    ), (folder.name, key)


class TestTheAccountSwitches:
    """The link's switches moved from the Overlay tab's ASOP Terminal box to
    the Account page (docs/ui-redesign/06-app-layout.md); sign-in and
    sign-out are Login's and Account's own buttons."""

    def test_switches_are_greyed_while_signed_out(self, qapp, json_backend):
        from src.gui.account_view import AccountView
        view = AccountView()
        view.set_account(None, None, False)
        assert set(view.link_switches) == set(SWITCHES)
        assert not any(view.link_switches[n][0].isEnabled() for n in SWITCHES)
        view.set_account("Ryan", None, False)
        assert all(view.link_switches[n][0].isEnabled() for n in SWITCHES)
        for n in SWITCHES:
            check, label, hint = view.link_switches[n]
            assert label.text() and hint.text() and check.accessibleName()

    def test_error_reports_go_only_signed_in_with_the_switch_on(self, json_backend):
        win = MagicMock()
        win.__dict__["_asop_account"] = None
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_ERROR_REPORTS, True)
        assert MainWindow._asop_error_report_token(win) is None  # signed out
        win.__dict__["_asop_account"] = ACCOUNT
        assert MainWindow._asop_error_report_token(win) == TOKEN
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_ERROR_REPORTS, False)
        assert MainWindow._asop_error_report_token(win) is None  # switched off

    def test_a_switch_is_saved_and_applied(self, qapp, json_backend):
        from src.gui.account_view import AccountView
        view = AccountView()
        view.set_account("Ryan", None, False)
        win = MagicMock()
        view.option_changed.connect(
            lambda name, on: MainWindow._on_account_option(win, name, on))
        name = AppSettings.SCO_ASOP_ALERTS
        view.link_switches[name][0].setChecked(True)
        assert AppSettings.get_sco_option(name) is True
        win._apply_sco_options.assert_called_once()
        view.set_option(name, False)          # mirrors, emits nothing
        assert win._apply_sco_options.call_count == 1

    def test_the_overlay_tab_no_longer_has_them(self, qapp, json_backend):
        tab = OverlayTab()
        assert not any(n in tab._checks for n in SWITCHES)
        assert not hasattr(tab, "set_asop_account")


class TestWorkers:
    def test_sign_in_polls_until_approved(self, qapp):
        request, calls = _asop(
            [
                {"deviceCode": "asopdc_d", "userCode": "ABCD-EFGH", "interval": 1, "expiresIn": 60},
                AsopError(428, "authorization_pending"),
                dict(ACCOUNT),
            ]
        )
        worker = AsopLinkWorker("Smart Citizen", "3.1.0", request=request, sleep_step=0.01)
        codes = []
        worker.code_ready.connect(lambda code, url: codes.append((code, url)))
        worker._wait = lambda seconds: not worker.isInterruptionRequested()
        outcome, detail = _run(worker)
        assert codes == [("ABCD-EFGH", "https://asop.f919.org/dashboard/link?code=ABCD-EFGH")]
        assert outcome == asop_link.LINK_OK and detail["token"] == TOKEN
        assert [c[1] for c in calls] == ["/device/start", "/device/token", "/device/token"]

    def test_cancel_stops_the_poll(self, qapp):
        request, _ = _asop(
            [{"deviceCode": "asopdc_d", "userCode": "ABCD-EFGH", "interval": 30, "expiresIn": 60}]
        )
        worker = AsopLinkWorker("Smart Citizen", "3.1.0", request=request, sleep_step=0.01)
        worker.code_ready.connect(lambda *_: worker.requestInterruption())
        assert _run(worker) == ("cancelled", "")

    def test_no_code_offline(self, qapp):
        request, _ = _asop([AsopError(0, "down")])
        outcome, _ = _run(AsopLinkWorker("x", "1", request=request))
        assert outcome == ASOP_OFFLINE

    def test_sync_reports_signed_out(self, qapp, tmp_path):
        request, _ = _asop([AsopSignedOut(401, "gone")])
        worker = AsopBlueprintSyncWorker(
            tmp_path / "j.json", TOKEN, "42", {"Karna": "Karna"}, request=request
        )
        assert _run(worker) == (ASOP_SIGNED_OUT, {})

    def test_sync_sends(self, qapp, tmp_path):
        request, calls = _asop([{"applied": 1, "unresolved": 0, "rejected": []}])
        worker = AsopBlueprintSyncWorker(
            tmp_path / "j.json", TOKEN, "42", {"Karna": "Karna"}, request=request
        )
        outcome, totals = _run(worker)
        assert outcome == ASOP_OK and totals["sent"] == 1
        assert calls[0][:3] == ("PUT", "/blueprints", TOKEN)

    def test_alerts_ack_then_read(self, qapp):
        alert = {
            "id": "loot.open:s1:1",
            "kind": "loot.open",
            "title": "Loot open",
            "body": "",
            "at": "2026-12-02T20:00:00Z",
            "expiresAt": "2099-01-01T00:00:00Z",
        }
        request, calls = _asop([AsopError(500, "x"), [alert]])
        outcome, alerts = _run(AsopAlertsWorker(TOKEN, ["event.starting:e1:7"], request=request))
        assert outcome == ASOP_OK and [a.id for a in alerts] == ["loot.open:s1:1"]
        assert [c[:2] for c in calls] == [("POST", "/alerts/ack"), ("GET", "/alerts")]

    def test_alerts_failure_is_quiet(self, qapp):
        request, _ = _asop([AsopError(502, "bad gateway")])
        assert _run(AsopAlertsWorker(TOKEN, request=request)) == (ASOP_FAILED, [])

    def test_sign_out_survives_offline(self, qapp):
        request, calls = _asop([AsopError(0, "down")])
        worker = AsopSignOutWorker(TOKEN, request=request)
        _run(worker)
        assert calls[0][:3] == ("POST", "/sign-out", TOKEN)


def _window(signed_in=True, running=True, loaded=True):
    win = MagicMock()
    win._asop_account = dict(ACCOUNT) if signed_in else None
    win._close_committed = False
    win._asop_sync_worker = None
    win._asop_alerts_worker = None
    win._asop_alert_banner = None
    win._asop_sync_again = False
    win._asop_sync_source = "MANUAL"
    win._asop_acks = []
    win._blueprint_meta = {"Karna": object()} if loaded else {}
    win._item_names_by_key = {}
    win._language_name_tables = {}
    win._sco_overlay.is_running.return_value = running
    win._asop_alerts_timer.isActive.return_value = False
    win._asop_wanted = lambda switch: MainWindow._asop_wanted(win, switch)
    return win


class TestTheWindow:
    def test_sync_waits_for_signed_in_and_the_switch(self, json_backend):
        win = _window()
        MainWindow._schedule_asop_sync(win)
        win._asop_sync_timer.start.assert_not_called()
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_BLUEPRINT_SYNC, True)
        MainWindow._schedule_asop_sync(win)
        win._asop_sync_timer.start.assert_called_once()
        signed_out = _window(signed_in=False)
        MainWindow._schedule_asop_sync(signed_out)
        signed_out._asop_sync_timer.start.assert_not_called()

    def test_a_log_change_goes_as_log(self, json_backend):
        win = _window()
        MainWindow._schedule_asop_sync(win, "LOG")
        assert win._asop_sync_source == "LOG"

    def test_nothing_loaded_syncs_nothing(self, json_backend, monkeypatch):
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_BLUEPRINT_SYNC, True)
        started = []
        monkeypatch.setattr(AsopBlueprintSyncWorker, "start", lambda self: started.append(self))
        MainWindow._start_asop_sync(_window(loaded=False))
        assert started == []
        win = _window()
        MainWindow._start_asop_sync(win)
        assert len(started) == 1 and win._asop_sync_worker is started[0]
        assert win._asop_sync_source == "MANUAL"
        MainWindow._start_asop_sync(win)
        assert win._asop_sync_again is True and len(started) == 1

    def test_a_401_signs_out(self, json_backend):
        win = _window()
        worker = win._asop_sync_worker = MagicMock()
        MainWindow._on_asop_sync_finished(win, worker, ASOP_SIGNED_OUT, {})
        win._asop_signed_out_remotely.assert_called_once()

    def test_offline_tries_again_later(self, json_backend):
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_BLUEPRINT_SYNC, True)
        win = _window()
        worker = win._asop_sync_worker = MagicMock()
        MainWindow._on_asop_sync_finished(win, worker, ASOP_OFFLINE, {})
        from src.gui.main_window import ASOP_SYNC_RETRY_MS

        win._asop_sync_timer.start.assert_called_once_with(ASOP_SYNC_RETRY_MS)

    def test_a_stale_answer_changes_nothing(self, json_backend):
        win = _window()
        win._asop_sync_worker = MagicMock()
        MainWindow._on_asop_sync_finished(win, MagicMock(), ASOP_SIGNED_OUT, {})
        win._asop_signed_out_remotely.assert_not_called()

    def test_alerts_only_while_the_overlay_runs(self, json_backend):
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_ALERTS, True)
        stopped = _window(running=False)
        stopped._asop_alert_banner = MagicMock()
        MainWindow._sync_asop_alerts(stopped)
        stopped._asop_alerts_timer.stop.assert_called_once()
        stopped._asop_alert_banner.stop.assert_called_once()
        win = _window()
        MainWindow._sync_asop_alerts(win)
        win._asop_alerts_timer.start.assert_called_once()
        win._poll_asop_alerts.assert_called_once()

    def test_alerts_off_or_signed_out_stop(self, json_backend):
        win = _window()
        MainWindow._sync_asop_alerts(win)  # switch off
        win._asop_alerts_timer.start.assert_not_called()
        AppSettings.set_sco_option(AppSettings.SCO_ASOP_ALERTS, True)
        signed_out = _window(signed_in=False)
        MainWindow._sync_asop_alerts(signed_out)
        signed_out._asop_alerts_timer.start.assert_not_called()

    def test_alerts_reach_the_banner_and_shown_ones_are_acked(self, json_backend):
        win = _window()
        worker = win._asop_alerts_worker = MagicMock()
        win._asop_alerts_timer.isActive.return_value = True
        MainWindow._on_asop_alerts_ready(win, worker, ASOP_OK, ["a"])
        win._asop_banner.return_value.offer.assert_called_once_with(["a"])

    def test_sign_in_saves_the_account(self, json_backend):
        win = _window(signed_in=False)
        worker = win._asop_link_worker = MagicMock()
        win._asop_store.return_value.save.return_value = True
        MainWindow._on_asop_link_finished(win, worker, asop_link.LINK_OK, dict(ACCOUNT))
        win._asop_store.return_value.save.assert_called_once_with(ACCOUNT)
        assert win._asop_account == ACCOUNT
        win._schedule_asop_sync.assert_called_once()
        win._close_asop_sign_in_dialog.assert_called_once()

    def test_sign_in_refused_says_so(self, json_backend, monkeypatch):
        boxes = []
        monkeypatch.setattr(
            "src.gui.main_window.QMessageBox.information", lambda *a: boxes.append(a[2])
        )
        win = _window(signed_in=False)
        worker = win._asop_link_worker = MagicMock()
        MainWindow._on_asop_link_finished(win, worker, asop_link.LINK_DENIED, "no")
        assert len(boxes) == 1 and win._asop_account is None

    def test_sign_out_forgets_first(self, json_backend, monkeypatch):
        started = []
        monkeypatch.setattr(AsopSignOutWorker, "start", lambda self: started.append(self))
        win = _window()
        win._asop_sign_out_workers = []
        win._send_asop_sign_out = lambda token: MainWindow._send_asop_sign_out(win, token)
        MainWindow._on_asop_sign_out(win)
        win._forget_asop_account.assert_called_once()
        assert len(started) == 1 and win._asop_sign_out_workers == started

    def test_forget_clears_the_store(self, json_backend):
        win = _window()
        MainWindow._forget_asop_account(win)
        assert win._asop_account is None
        win._asop_store.return_value.clear.assert_called_once()
        win._sync_asop_alerts.assert_called_once()
