"""Login and auth routing (docs/ui-redesign/03-spec.md §2, §7 "Login and
auth"): the Qt-free decision table in ``asop_session``, then a real
``MainWindow`` (tests/gui_window.py) driving the Login screen through the
existing device-code sign-in with a stand-in link worker. ``_show_page`` is
the Navigation branch's; here it is recorded."""

import pytest
from PyQt6.QtCore import QObject, pyqtSignal

from src.utils import asop_link
from src.utils import asop_session as s
from tests.gui_window import build_main_window, retire_main_window

pytestmark = pytest.mark.unit

TOKEN = "asopd_" + "x" * 43
ACCOUNT = {"token": TOKEN, "deviceId": "d1", "discordId": "42", "username": "Ryan"}
URL = "https://asop.example/dashboard/link?code=ABCD-1234"


# ── The decision table (Qt-free) ────────────────────────────────────────────

class TestDecide:
    @pytest.mark.parametrize("account, reason, signing_in, state, page, login", [
        # Signed out
        (None, "", False, s.SIGNED_OUT, "login", s.LOGIN_IDLE),
        (None, s.REASON_SIGNED_OUT, False, s.SIGNED_OUT, "login", s.LOGIN_IDLE),
        (None, s.REASON_CANCELLED, False, s.SIGNED_OUT, "login", s.LOGIN_IDLE),
        (None, s.REASON_EXPIRED, False, s.EXPIRED, "login", s.LOGIN_EXPIRED),
        (None, s.REASON_REFUSED, False, s.SIGNED_OUT, "login", s.LOGIN_REFUSED),
        (None, s.REASON_CODE_EXPIRED, False, s.SIGNED_OUT, "login", s.LOGIN_CODE_EXPIRED),
        (None, s.REASON_UNREACHABLE, False, s.SIGNED_OUT, "login", s.LOGIN_UNREACHABLE),
        (None, s.REASON_NEEDS_SCOPE, False, s.SIGNED_OUT, "login", s.LOGIN_IDLE),
        # Signing in wins over everything: the code stays on screen.
        (None, "", True, s.SIGNING_IN, "login", s.LOGIN_WAITING),
        (None, s.REASON_EXPIRED, True, s.SIGNING_IN, "login", s.LOGIN_WAITING),
        (ACCOUNT, "", True, s.SIGNING_IN, "login", s.LOGIN_WAITING),
        # Signed in
        (ACCOUNT, "", False, s.SIGNED_IN, "home", s.LOGIN_IDLE),
        (ACCOUNT, s.REASON_CANCELLED, False, s.SIGNED_IN, "home", s.LOGIN_IDLE),
        (ACCOUNT, s.REASON_EXPIRED, False, s.SIGNED_IN, "home", s.LOGIN_IDLE),
        (ACCOUNT, s.REASON_NEEDS_SCOPE, False, s.NEEDS_SCOPE, "login", s.LOGIN_NEEDS_SCOPE),
        # A "Sign in again" that failed: still signed in, the failure shown.
        (ACCOUNT, s.REASON_REFUSED, False, s.SIGNED_IN, "login", s.LOGIN_REFUSED),
        (ACCOUNT, s.REASON_UNREACHABLE, False, s.SIGNED_IN, "login", s.LOGIN_UNREACHABLE),
    ])
    def test_table(self, account, reason, signing_in, state, page, login):
        d = s.decide(account, reason, signing_in)
        assert (d.state, d.page, d.login_state) == (state, page, login)
        assert d.state in s.SESSION_STATES and d.login_state in s.LOGIN_STATES

    def test_missing_home_scopes_stay_signed_in(self):
        old = dict(ACCOUNT, scopes=list(s.BASE_SCOPES))
        d = s.decide(old, "")
        assert (d.state, d.page) == (s.SIGNED_IN, "home")
        assert d.missing_scopes == ("loot:read", "presence:read", "presence:write")
        d = s.decide(old, s.REASON_NEEDS_SCOPE)
        assert (d.state, d.page, d.login_state) == (s.NEEDS_SCOPE, "login", s.LOGIN_NEEDS_SCOPE)

    def test_required_scopes(self):
        assert s.HOME_SCOPES == ("loot:read", "presence:read", "presence:write")
        assert set(s.HOME_SCOPES) <= set(s.REQUIRED_SCOPES)
        assert set(s.BASE_SCOPES) <= set(s.REQUIRED_SCOPES)

    def test_missing_scopes(self):
        assert s.missing_scopes(ACCOUNT) == ()  # scopes unknown: none we know of
        assert s.missing_scopes(None) == ()
        assert s.missing_scopes(dict(ACCOUNT, scopes=list(s.REQUIRED_SCOPES))) == ()
        assert s.missing_scopes(dict(ACCOUNT, scopes=["loot:read"]), ("loot:read", "x")) == ("x",)

    @pytest.mark.parametrize("outcome, reason", [
        (asop_link.LINK_DENIED, s.REASON_REFUSED),
        (asop_link.LINK_EXPIRED, s.REASON_CODE_EXPIRED),
        ("cancelled", s.REASON_CANCELLED),
        ("offline", s.REASON_UNREACHABLE),
        ("failed", s.REASON_UNREACHABLE),
    ])
    def test_reason_for_link_outcome(self, outcome, reason):
        assert s.reason_for_link_outcome(outcome) == reason

    def test_qt_free(self):
        import ast
        import pathlib
        src = (pathlib.Path(__file__).parent.parent / "src" / "utils" / "asop_session.py").read_text("utf-8")
        names = [a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for a in n.names]
        names += [n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)]
        assert not any("PyQt" in n or n.startswith("src.gui") for n in names)


# ── A real window ───────────────────────────────────────────────────────────

class FakeLinkWorker(QObject):
    """Stands in for workers.AsopLinkWorker: the test emits its signals."""

    code_ready = pyqtSignal(str, str)
    finished = pyqtSignal(str, object)
    made: list = []

    def __init__(self, label, version):
        super().__init__()
        self.started = self.interrupted = False
        FakeLinkWorker.made.append(self)

    def start(self):
        self.started = True

    def requestInterruption(self):  # noqa: N802
        self.interrupted = True

    def quit(self):
        pass

    def wait(self, *_a):
        return True


class FakeWorker:
    def quit(self):
        pass

    def wait(self, *_a):
        return True

    def deleteLater(self):  # noqa: N802
        pass


def _offline_request(*_args, **_kwargs):
    raise asop_link.AsopError(0, "ASOP could not be reached (test)")


@pytest.fixture
def env(qapp, english_ui, tmp_path, monkeypatch):
    """Records pages, opened URLs and boxes, and fakes the token store."""
    from src.gui.main_window import MainWindow
    rec = {"pages": [], "urls": [], "boxes": [], "saved": [], "cleared": 0,
           "stored": None, "dialogs": []}
    monkeypatch.setattr(MainWindow, "_show_page", lambda self, key: rec["pages"].append(key))
    monkeypatch.setattr(asop_link.TokenStore, "load", lambda self: rec["stored"])
    # A signed-in window starts its Home and Events fetches on real threads;
    # with no fake they called the real ASOP with TOKEN (CI's Windows runners
    # did, every run). They read as offline here instead.
    monkeypatch.setattr(asop_link, "request_json", _offline_request)

    def save(self, account):
        rec["saved"].append(account)
        return True

    def clear(self):
        rec["cleared"] += 1

    monkeypatch.setattr(asop_link.TokenStore, "save", save)
    monkeypatch.setattr(asop_link.TokenStore, "clear", clear)
    monkeypatch.setattr("src.gui.main_window.QDesktopServices.openUrl",
                        lambda url: rec["urls"].append(url.toString()))
    monkeypatch.setattr("src.gui.main_window.QMessageBox.information",
                        lambda *a: rec["boxes"].append(a[2]))
    monkeypatch.setattr("src.gui.workers.AsopLinkWorker", FakeLinkWorker)
    monkeypatch.setattr("src.gui.workers.AsopSignOutWorker.start", lambda self: None)
    from src.gui import asop_sign_in_dialog
    monkeypatch.setattr(asop_sign_in_dialog.AsopSignInDialog, "show",
                        lambda self: rec["dialogs"].append(self))
    monkeypatch.setattr(asop_sign_in_dialog.AsopSignInDialog, "open_page", lambda self: None)
    FakeLinkWorker.made = []
    rec["tmp"], rec["patch"] = tmp_path, monkeypatch
    return rec


def _window(env, login=True):
    """A real window. The shell always builds the Login page; *login* False
    stubs ``_build_login_page`` to return None, which is the older path
    (sign-in dialog and message box) the code still keeps for a window
    without a Login page."""
    if not login:
        from src.gui.main_window import MainWindow
        env["patch"].setattr(MainWindow, "_build_login_page", lambda self: None)
    return build_main_window(env["tmp"], env["patch"], "advanced")


@pytest.fixture
def win(env):
    w = _window(env)
    yield w
    retire_main_window(w)


class TestStartPage:
    def test_no_saved_token_shows_login(self, env):
        w = _window(env)
        try:
            assert env["pages"][-1] == "login" and w._asop_account is None
        finally:
            retire_main_window(w)

    def test_saved_token_shows_home(self, env):
        env["stored"] = dict(ACCOUNT)
        w = _window(env)
        try:
            assert env["pages"][-1] == "home" and w._asop_account == ACCOUNT
        finally:
            retire_main_window(w)

    def test_login_page_is_the_login_view(self, win):
        from src.gui.login_view import LoginView
        assert isinstance(win._login_view, LoginView)
        assert win._login_view.state == s.LOGIN_IDLE


class TestSignIn:
    def test_the_code_shows_in_the_login_view_and_ok_goes_home(self, win, env):
        view = win._login_view
        view.sign_in_btn.click()
        (worker,) = FakeLinkWorker.made
        assert worker.started
        assert env["pages"][-1] == "login" and view.state == s.LOGIN_WAITING
        worker.code_ready.emit("ABCD-1234", URL)
        assert view.code_label.text() == "ABCD-1234" and view.state == s.LOGIN_WAITING
        assert env["urls"] == [URL]  # ASOP's page opened, as the dialog did
        assert env["dialogs"] == [] and win._asop_sign_in_dialog is None
        view.open_btn.click()
        assert env["urls"] == [URL, URL]
        worker.finished.emit(asop_link.LINK_OK, dict(ACCOUNT))
        assert win._asop_account == ACCOUNT and env["saved"] == [ACCOUNT]
        assert env["pages"][-1] == "home"
        assert env["boxes"] == []

    @pytest.mark.parametrize("outcome, state", [
        (asop_link.LINK_DENIED, s.LOGIN_REFUSED),
        (asop_link.LINK_EXPIRED, s.LOGIN_CODE_EXPIRED),
        ("offline", s.LOGIN_UNREACHABLE),
        ("failed", s.LOGIN_UNREACHABLE),
    ])
    def test_failures_are_login_states_not_boxes(self, win, env, outcome, state):
        win._on_asop_sign_in()
        worker = FakeLinkWorker.made[-1]
        worker.code_ready.emit("ABCD-1234", URL)
        worker.finished.emit(outcome, "no")
        assert env["boxes"] == []
        assert win._login_view.state == state and env["pages"][-1] == "login"
        assert win._asop_account is None and win._asop_link_worker is None

    def test_cancel_and_esc_stop_the_worker(self, win, env):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        view = win._login_view
        win._on_asop_sign_in()
        worker = FakeLinkWorker.made[-1]
        worker.code_ready.emit("ABCD-1234", URL)
        QTest.keyClick(view, Qt.Key.Key_Escape)
        assert worker.interrupted
        worker.finished.emit("cancelled", "")
        assert view.state == s.LOGIN_IDLE and env["pages"][-1] == "login"
        assert env["boxes"] == []
        win._on_asop_sign_in()
        worker = FakeLinkWorker.made[-1]
        view.cancel_btn.click()
        assert worker.interrupted

    def test_offline_tools_reaches_tools(self, win, env):
        win._login_view.offline_btn.click()
        assert env["pages"][-1] == "tools"


class TestSessionEnds:
    def _signed_in(self, win, env):
        win._on_asop_sign_in()
        FakeLinkWorker.made[-1].finished.emit(asop_link.LINK_OK, dict(ACCOUNT))
        assert env["pages"][-1] == "home"

    def test_a_401_returns_to_login_with_the_expired_note(self, win, env):
        from src.gui.workers import ASOP_SIGNED_OUT
        self._signed_in(win, env)
        worker = win._asop_alerts_worker = FakeWorker()
        win._on_asop_alerts_ready(worker, ASOP_SIGNED_OUT, [])
        assert win._asop_account is None and env["cleared"] == 1
        assert env["pages"][-1] == "login"
        view = win._login_view
        assert view.state == s.LOGIN_EXPIRED
        assert view.note.title.text() == "Your session ended. Sign in again."
        # The note is used once: the next change of account does not repeat it.
        win._show_asop_account()
        assert view.state == s.LOGIN_IDLE

    def test_a_401_tells_home_the_session_ended(self, win, env):
        from src.utils import asop_home
        self._signed_in(win, env)
        win._asop_signed_out_remotely()
        feed = win._home_feed()
        assert feed.expired and feed.model().events.kind == asop_home.EXPIRED
        assert win._login_view.state == s.LOGIN_EXPIRED

    def test_a_401_from_the_events_fetch_too(self, win, env):
        from src.gui.workers import ASOP_SIGNED_OUT
        self._signed_in(win, env)
        worker = win._asop_events_worker = FakeWorker()
        win._on_asop_events_ready(worker, ASOP_SIGNED_OUT, None, "")
        assert win._login_view.state == s.LOGIN_EXPIRED and env["pages"][-1] == "login"

    def test_sign_out_shows_login_idle(self, win, env):
        self._signed_in(win, env)
        win._on_asop_sign_out()
        assert win._asop_account is None
        assert win._login_view.state == s.LOGIN_IDLE and env["pages"][-1] == "login"

    def test_sign_in_again_shows_the_needs_scope_note(self, win, env):
        self._signed_in(win, env)
        win._on_session_changed(s.REASON_NEEDS_SCOPE)
        assert win._asop_account == ACCOUNT
        assert win._login_view.state == s.LOGIN_NEEDS_SCOPE and env["pages"][-1] == "login"

    def test_not_now_goes_back_home_while_signed_in(self, win, env):
        self._signed_in(win, env)
        win._on_session_changed(s.REASON_NEEDS_SCOPE)
        view = win._login_view
        assert view.offline_btn.text() == "Not now"
        view.offline_btn.click()
        assert env["pages"][-1] == "home"
        win._on_asop_sign_out()
        assert view.offline_btn.text() == "Use offline tools"
        view.offline_btn.click()
        assert env["pages"][-1] == "tools"


class TestWithoutTheLoginPage:
    """With no Login page (``_build_login_page`` stubbed to None), the
    sign-in is as it was: the dialog shows the code, a box says why it failed."""

    def test_dialog_and_box_as_before(self, env):
        w = _window(env, login=False)
        try:
            w._on_asop_sign_in()
            worker = FakeLinkWorker.made[-1]
            worker.code_ready.emit("ABCD-1234", URL)
            assert len(env["dialogs"]) == 1 and w._asop_sign_in_dialog is not None
            worker.finished.emit(asop_link.LINK_DENIED, "no")
            assert len(env["boxes"]) == 1
        finally:
            retire_main_window(w)
