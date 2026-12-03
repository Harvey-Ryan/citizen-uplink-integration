"""The Login screen (docs/ui-redesign/03-spec.md §5 "Login screen states",
§7 "Login and auth"): each state's texts and buttons, its signals, and the
keyboard (Tab order, Enter on the primary, Esc while waiting)."""

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from src.gui.login_view import LoginView
from src.gui.ui.components import Button
from src.utils import asop_session as s
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

URL = "https://asop.example/dashboard/link?code=ABCD-1234"


@pytest.fixture
def view(qapp, english_ui):
    v = LoginView()
    v.resize(900, 700)
    v.show()
    v.activateWindow()
    QApplication.setActiveWindow(v)
    QTest.qWaitForWindowExposed(v)
    yield v
    v.hide()
    v.deleteLater()


def _shown_buttons(v):
    return [b for b in v.findChildren(Button) if b.isVisibleTo(v)]


def _primaries(v):
    return [b for b in _shown_buttons(v) if b.property("variant") == "primary"]


def _shown_texts(v):
    from PyQt6.QtWidgets import QLabel
    return [lab.text() for lab in v.findChildren(QLabel) if lab.isVisibleTo(v) and lab.text()]


NOTE_STATES = {
    s.LOGIN_REFUSED: "login.refused_title",
    s.LOGIN_CODE_EXPIRED: "login.code_expired_title",
    s.LOGIN_UNREACHABLE: "login.unreachable_title",
    s.LOGIN_EXPIRED: "login.expired_title",
    s.LOGIN_NEEDS_SCOPE: "login.needs_scope_title",
}


class TestStates:
    def test_every_state_has_exactly_one_primary_button(self, view):
        for state in s.LOGIN_STATES:
            view.set_state(state)
            assert len(_primaries(view)) == 1, state
        view.show_code("ABCD-1234", URL)
        assert len(_primaries(view)) == 1

    def test_idle(self, view):
        view.set_state(s.LOGIN_IDLE)
        texts = _shown_texts(view)
        assert tr("login.title") in texts and tr("login.intro") in texts
        assert [b.text() for b in _shown_buttons(view)] == [tr("login.sign_in"), tr("login.offline")]
        assert not view.note.isVisibleTo(view)
        assert view.primary_button() is view.sign_in_btn

    @pytest.mark.parametrize("state", sorted(NOTE_STATES))
    def test_note_states_show_their_note_above_the_button(self, view, state):
        view.set_state(state)
        assert view.note.isVisibleTo(view)
        assert view.note.title.text() == tr(NOTE_STATES[state])
        assert view.note.kind == {"refused": "error", "unreachable": "error",
                                  "code_expired": "stale", "expired": "expired",
                                  "needs_scope": "needs_scope"}[state]
        assert not view.note.action.isVisibleTo(view)  # one primary: the sign-in
        assert [b.text() for b in _shown_buttons(view)] == [tr("login.sign_in"), tr("login.offline")]
        assert view.note.geometry().bottom() < view.sign_in_btn.mapTo(
            view.note.parentWidget(), view.sign_in_btn.rect().topLeft()).y()

    def test_expired_session_note_text(self, view):
        view.set_state(s.LOGIN_EXPIRED)
        assert view.note.title.text() == "Your session ended. Sign in again."

    def test_needs_scope_note_text(self, view):
        view.set_state(s.LOGIN_NEEDS_SCOPE)
        assert view.note.title.text() == "Sign in again to allow the new Home panels"

    def test_waiting_before_the_code_arrives(self, view):
        view.set_state(s.LOGIN_WAITING)
        texts = _shown_texts(view)
        assert tr("login.waiting") in texts and tr("login.getting_code") in texts
        assert not view.code_label.isVisibleTo(view)
        assert not view.open_btn.isEnabled()
        assert view.cancel_btn.isVisibleTo(view)
        assert not view.sign_in_btn.isVisibleTo(view)

    def test_waiting_shows_the_code_big(self, view):
        view.show_code("ABCD-1234", URL)
        assert view.state == s.LOGIN_WAITING
        assert view.code_label.text() == "ABCD-1234" and view.code_label.isVisibleTo(view)
        assert view.code_label.property("type") == "display"
        texts = _shown_texts(view)
        assert "Waiting for you to approve in your browser" in texts
        assert tr("login.waiting_hint") in texts
        assert [b.text() for b in _shown_buttons(view)] == [
            tr("login.open_again"), tr("login.cancel"), tr("login.offline")]
        assert view.open_btn.isEnabled() and view.url == URL
        assert "ABCD-1234" in view.code_label.accessibleName()

    def test_leaving_waiting_forgets_the_code(self, view):
        view.show_code("ABCD-1234", URL)
        view.set_state(s.LOGIN_REFUSED)
        assert view.code == "" and view.url == ""
        assert not view.waiting.isVisibleTo(view)

    def test_unknown_state_is_refused(self, view):
        with pytest.raises(AssertionError):
            view.set_state("nope")

    def test_every_button_is_named_and_focusable(self, view):
        for b in view.findChildren(Button):
            if b.text():
                assert b.accessibleName() == b.text()
                assert b.focusPolicy() == Qt.FocusPolicy.StrongFocus


class TestSignals:
    def _record(self, view):
        got = []
        for name in ("sign_in_requested", "cancel_requested",
                     "open_page_requested", "offline_requested"):
            getattr(view, name).connect(lambda n=name: got.append(n))
        return got

    def test_buttons_emit(self, view):
        got = self._record(view)
        view.sign_in_btn.click()
        view.offline_btn.click()
        view.show_code("ABCD-1234", URL)
        view.open_btn.click()
        view.cancel_btn.click()
        assert got == ["sign_in_requested", "offline_requested",
                       "open_page_requested", "cancel_requested"]


class TestKeyboard:
    def _tab_walk(self, view, steps):
        seen = [QApplication.focusWidget()]
        for _ in range(steps):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
            seen.append(QApplication.focusWidget())
        return seen

    def test_focus_lands_on_the_primary(self, view):
        view.set_state(s.LOGIN_IDLE)
        assert QApplication.focusWidget() is view.sign_in_btn
        view.show_code("ABCD-1234", URL)
        assert QApplication.focusWidget() is view.open_btn

    def test_focus_goes_to_cancel_while_no_code_yet(self, view):
        view.set_state(s.LOGIN_WAITING)
        assert QApplication.focusWidget() is view.cancel_btn

    def test_tab_order_idle_follows_reading_order(self, view):
        view.set_state(s.LOGIN_EXPIRED)
        seen = self._tab_walk(view, 2)
        assert seen == [view.sign_in_btn, view.offline_btn, view.sign_in_btn]

    def test_tab_order_waiting_follows_reading_order(self, view):
        view.show_code("ABCD-1234", URL)
        seen = self._tab_walk(view, 3)
        assert seen == [view.open_btn, view.cancel_btn, view.offline_btn, view.open_btn]

    def test_tab_reaches_every_shown_control(self, view):
        for state in s.LOGIN_STATES:
            view.set_state(state)
            if state == s.LOGIN_WAITING:
                view.show_code("ABCD-1234", URL)
            shown = {b for b in _shown_buttons(view) if b.isEnabled()}
            assert set(self._tab_walk(view, len(shown))) == shown, state

    @pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
    def test_enter_on_the_primary_starts_sign_in(self, view, key):
        got = []
        view.sign_in_requested.connect(lambda: got.append(1))
        view.set_state(s.LOGIN_IDLE)
        QTest.keyClick(view.sign_in_btn, key)
        assert got == [1]

    def test_enter_on_offline_link_presses_it(self, view):
        got = []
        view.offline_requested.connect(lambda: got.append(1))
        view.offline_btn.setFocus()
        QTest.keyClick(view.offline_btn, Qt.Key.Key_Return)
        assert got == [1]

    def test_esc_cancels_while_waiting(self, view):
        got = []
        view.cancel_requested.connect(lambda: got.append(1))
        view.show_code("ABCD-1234", URL)
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
        assert got == [1]

    def test_esc_does_nothing_when_not_waiting(self, view):
        got = []
        view.cancel_requested.connect(lambda: got.append(1))
        view.set_state(s.LOGIN_IDLE)
        QTest.keyClick(view.sign_in_btn, Qt.Key.Key_Escape)
        assert got == []


class TestTexts:
    def test_every_login_text_is_in_english(self, english_ui):
        import json
        from pathlib import Path
        d = json.loads((Path(__file__).parent.parent / "languages" / "english" / "ui.json")
                       .read_text("utf-8"))
        assert "login" in d  # one block; where it sits depends on the merge order
        for key, leaf in d["login"].items():
            assert leaf["ht"] and leaf["at"] == "", key
            assert tr(f"login.{key}") == leaf["ht"]


class TestLanguageAndTheme:
    def test_retranslate_ui_rewords_every_text(self, view, monkeypatch):
        """A language switch reaches the Login screen (spec §7)."""
        from src.gui import login_view
        view.set_state(s.LOGIN_REFUSED)
        monkeypatch.setattr(login_view, "tr", lambda key, **kw: f"<{key}>")
        view.retranslate_ui()
        texts = _shown_texts(view) + [b.text() for b in _shown_buttons(view)]
        assert "<login.title>" in texts and "<login.refused_title>" in texts
        assert "<login.sign_in>" in texts and "<login.offline>" in texts
        words = [x for x in texts if x != view.note.glyph.text()]  # the glyph isn't a word
        assert all(x.startswith("<") for x in words), words
        assert view.state == s.LOGIN_REFUSED

    def test_apply_theme_restyles(self, view):
        from src.gui.ui import tokens as t
        view.apply_theme("light")
        assert view.theme == "light" and t.LIGHT.bg in view.styleSheet()
        view.apply_theme("dark")
        assert t.DARK.bg in view.styleSheet()


class TestNotNow:
    def test_signed_out_the_quiet_button_opens_the_offline_tools(self, view):
        asked = []
        view.offline_requested.connect(lambda: asked.append("tools"))
        view.home_requested.connect(lambda: asked.append("home"))
        view.set_signed_in(False)
        assert view.offline_btn.text() == "Use offline tools"
        view.offline_btn.click()
        assert asked == ["tools"]

    @pytest.mark.parametrize("state", [s.LOGIN_NEEDS_SCOPE, s.LOGIN_REFUSED, s.LOGIN_UNREACHABLE])
    def test_still_signed_in_it_reads_not_now_and_goes_home(self, view, state):
        asked = []
        view.offline_requested.connect(lambda: asked.append("tools"))
        view.home_requested.connect(lambda: asked.append("home"))
        view.set_signed_in(True)
        view.set_state(state)
        assert view.offline_btn.text() == "Not now"
        assert view.offline_btn.accessibleName() == "Not now"
        view.offline_btn.click()
        assert asked == ["home"]

