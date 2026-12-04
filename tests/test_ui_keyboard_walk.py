"""Keyboard-only walk through the redesign (docs/ui-redesign/03-spec.md §7
"Keyboard"), on one real MainWindow, with nothing but key presses from the
first screen on:

1. Signed out, the window opens on Login; Tab reaches every button there,
   each named and showing the focus ring, and Enter on "Use offline tools"
   opens Tools.
2. Ctrl+1..4 open Home, Tools, Overlay (Tools on its Overlay tab) and
   Account; Up and Down move along the rail and Enter opens the item.
3. On Home (the T5 officer fixture) Tab reaches every panel action and row in
   reading order, each with a visible focus ring, and Tab and Shift+Tab both
   come back round to where they started: no trap.
4. Esc on Login while it waits for approval cancels; Esc anywhere else
   changes no page.
5. Signed in, the window opens on Home.

Every step's focus is written to a text file for the evidence pack:
``$UI_FOCUS_LOG`` when set, else ``keyboard-walk.txt`` in the test's tmp
folder. The Sign in button is checked, never pressed (it would start the
real device-code sign-in).
"""
from __future__ import annotations

import os
import pathlib

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QWidget

from src.utils.settings import AppSettings
from tools.ui_audit import a11y_audit as a11y
from tools.ui_audit import home_fixtures as fx

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui")]

LOG: list[str] = []


def _settle():
    for _ in range(4):
        QApplication.processEvents()


@pytest.fixture(scope="module")
def window(qapp, tmp_path_factory):
    from tests.gui_window import build_main_window, retire_main_window

    tmp = tmp_path_factory.mktemp("ui_keys")
    with pytest.MonkeyPatch.context() as patch:
        win = build_main_window(tmp, patch, AppSettings.UI_MODE_ADVANCED)
        feed = win._home_feed()
        feed._closed = True  # fixture models only: no polling, no network
        feed._timer.stop()
        win.resize(1280, 860)
        win.show()
        win.activateWindow()
        QApplication.setActiveWindow(win)
        _settle()
        yield win
        retire_main_window(win)
    out = pathlib.Path(os.environ.get("UI_FOCUS_LOG") or tmp / "keyboard-walk.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(LOG) + "\n", encoding="utf-8")


def _focus() -> QWidget | None:
    return QApplication.focusWidget()


def _name(w: QWidget | None) -> str:
    if w is None:
        return "(nothing)"
    name, _source = a11y.qt_name(w, {})
    return f"{type(w).__name__} \"{name}\""


def _note(window, what: str) -> None:
    LOG.append(f"{what:<28} page={window._shell.current_page():<8} focus={_name(_focus())}")


def _key(window, key, mods=Qt.KeyboardModifier.NoModifier, what: str = "") -> QWidget | None:
    target = _focus() or window
    QTest.keyClick(target, key, mods)
    _settle()
    _note(window, what or "key")
    return _focus()


def _tab(window, back=False):
    return _key(window, Qt.Key.Key_Backtab if back else Qt.Key.Key_Tab,
                Qt.KeyboardModifier.ShiftModifier if back else Qt.KeyboardModifier.NoModifier,
                "Shift+Tab" if back else "Tab")


def _edge_band(widget: QWidget) -> list[QColor]:
    """The colours of the outer 4 px of the widget's own picture."""
    img = widget.grab().toImage()
    w, h = img.width(), img.height()
    band = 4
    return [img.pixelColor(x, y) for y in range(h) for x in range(w)
            if x < band or y < band or x >= w - band or y >= h - band]


def _shows_ring(widget: QWidget) -> bool:
    """Keyboard focus changes the widget's edge: at least a ring's worth of
    pixels (half its perimeter) in the outer band differ with focus. On a
    filled button the accent ring sits on accent and shows as its gap, so
    this compares pictures rather than counting accent pixels (the ring's
    colour and contrast are tested in test_ui_components.py)."""
    widget.clearFocus()
    _settle()
    without = _edge_band(widget)
    # Focus that is already there sends no focus-in: it was dropped above,
    # so the Tab reason is what the widget sees.
    widget.setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    with_ring = _edge_band(widget)
    widget.clearFocus()
    _settle()
    changed = sum(1 for a, b in zip(without, with_ring)
                  if max(abs(a.red() - b.red()), abs(a.green() - b.green()),
                         abs(a.blue() - b.blue())) > 40)
    return changed >= widget.width() + widget.height()


def _ring_now(widget: QWidget) -> bool:
    """The widget, as it is now, draws its ring: its edge differs from the
    same widget with focus taken away."""
    with_focus = _edge_band(widget)
    widget.clearFocus()
    _settle()
    without = _edge_band(widget)
    widget.setFocus(Qt.FocusReason.OtherFocusReason)  # back, ring flag kept as it was
    _settle()
    changed = sum(1 for a, b in zip(without, with_focus)
                  if max(abs(a.red() - b.red()), abs(a.green() - b.green()),
                         abs(a.blue() - b.blue())) > 40)
    return changed >= widget.width() + widget.height()


def _in(widget: QWidget | None, root: QWidget) -> bool:
    return widget is not None and (widget is root or root.isAncestorOf(widget))


def _walk_round(window, start: QWidget, back=False, limit=200) -> list[QWidget]:
    """Tab (or Shift+Tab) from *start* until focus comes back to it."""
    start.setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    seen = []
    for _ in range(limit):
        w = _tab(window, back)
        if w is start:
            return seen
        assert w is not None, "focus left the window"
        seen.append(w)
    raise AssertionError(f"Tab never came back to {_name(start)}: a trap")


# ── 1. Login, signed out ────────────────────────────────────────────────────

def test_signed_out_start_lands_on_login(window):
    LOG.append("== Start, signed out")
    _note(window, "window shown")
    assert window._asop_account is None
    assert window._shell.current_page() == "login"
    assert not window._shell.rail.isVisible()
    # Keyboard-only users start on the primary button: its ring shows at
    # once, before any Tab (spec §7, WCAG 2.4.7).
    login = window._login_view
    assert _focus() is login.sign_in_btn
    assert _ring_now(login.sign_in_btn)


def test_the_opening_ring_shows_again_after_each_state(window):
    login = window._login_view
    window._show_page("login")
    fx.show_login(login, "waiting-code")
    _settle()
    assert _focus() is login.open_btn and _ring_now(login.open_btn)
    fx.show_login(login, "idle")
    login._focus_primary()
    _settle()
    assert _focus() is login.sign_in_btn and _ring_now(login.sign_in_btn)


def test_a_mouse_click_shows_no_ring(window):
    login = window._login_view
    window._show_page("login")
    fx.show_login(login, "idle")
    _settle()
    login.offline_btn.setFocus(Qt.FocusReason.MouseFocusReason)
    _settle()
    assert login.offline_btn.hasFocus() and not _ring_now(login.offline_btn)


def test_login_buttons_by_tab_then_offline_tools_by_enter(window):
    LOG.append("== Login: Tab through, Enter on 'Use offline tools'")
    login = window._login_view
    fx.show_login(login, "idle")
    window._show_page("login")
    _settle()
    login.sign_in_btn.setFocus(Qt.FocusReason.OtherFocusReason)
    _settle()
    _note(window, "primary has focus")
    assert _focus() is login.sign_in_btn

    reached = [login.sign_in_btn, *_walk_round(window, login.sign_in_btn)]
    buttons = [w for w in reached if isinstance(w, QAbstractButton) and _in(w, login)]
    assert login.offline_btn in buttons
    for b in buttons:
        assert a11y.qt_name(b, {})[0], f"{_name(b)} has no name"
        assert _shows_ring(b), f"{_name(b)} shows no focus ring"

    login.offline_btn.setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    _key(window, Qt.Key.Key_Return, what="Enter")
    assert window._shell.current_page() == "tools"
    assert window._shell.rail.isVisible()


# ── 2. The rail: Ctrl+1..4, arrows, Enter ──────────────────────────────────

def test_ctrl_numbers_open_every_rail_page(window):
    LOG.append("== Ctrl+1..4")
    window._asop_account = fx.account()
    window._show_page("tools")
    _settle()
    want = {Qt.Key.Key_1: "home", Qt.Key.Key_2: "overlay", Qt.Key.Key_3: "tools",
            Qt.Key.Key_4: "account"}
    for key, page in want.items():
        _key(window, key, Qt.KeyboardModifier.ControlModifier, f"Ctrl+{key - Qt.Key.Key_0}")
        assert window._shell.current_page() == page
        # Focus is somewhere a screen reader can name and Tab can go on from,
        # never the page's own frame (Account shows nothing to focus here:
        # its view was not told about the account).
        focused = _focus()
        assert focused is not None and focused.focusPolicy() != Qt.FocusPolicy.NoFocus
        assert a11y.qt_name(focused, {})[0], f"focus on unnamed {_name(focused)}"


def test_arrows_move_along_the_rail_and_enter_opens(window):
    LOG.append("== Rail: Up/Down, Enter")
    window._asop_account = fx.account()
    window._show_page("home")
    rail = window._shell.rail
    rail.item("home").setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    _note(window, "rail, Home item")
    keys = rail.keys()
    for want in keys[1:]:
        w = _key(window, Qt.Key.Key_Down, what="Down")
        assert getattr(w, "key", None) == want
        assert _shows_ring(w), f"rail item {want} shows no focus ring"
        w.setFocus(Qt.FocusReason.TabFocusReason)
        _settle()
    assert getattr(_key(window, Qt.Key.Key_Down, what="Down (last: stays)"), "key", None) == keys[-1]
    for want in reversed(keys[:-1]):
        assert getattr(_key(window, Qt.Key.Key_Up, what="Up"), "key", None) == want
    # Down to Account, Enter opens it.
    for _ in range(keys.index("account")):
        _key(window, Qt.Key.Key_Down, what="Down")
    _key(window, Qt.Key.Key_Return, what="Enter")
    assert window._shell.current_page() == "account"
    _key(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier, "Ctrl+1")
    assert window._shell.current_page() == "home"


# ── 3. Home: every action by Tab, a ring on each, no trap ───────────────────

def test_home_actions_by_tab_with_a_ring_and_no_trap(window):
    LOG.append("== Home (officer-t5): Tab round, then Shift+Tab round")
    window._asop_account = fx.account()
    window._show_page("home")
    home = window._home_views[0]
    home.set_model(fx.home_model("officer-t5"))
    _settle()
    rail_home = window._shell.rail.item("home")
    forward = _walk_round(window, rail_home)
    on_home = [w for w in forward if _in(w, home)]
    # Every focusable thing Home shows is reached by Tab.
    wanted = [w for w in home.findChildren(QWidget)
              if w.isVisibleTo(home) and w.isEnabled()
              and w.focusPolicy() & Qt.FocusPolicy.TabFocus]
    missing = [_name(w) for w in wanted if w not in on_home]
    assert not missing, f"not reachable by Tab: {missing}"
    assert len(on_home) == len(set(map(id, on_home))), "a Home widget is reached twice"
    # Reading order inside each panel: no step goes back up.
    panels = list(home.panels.values())
    for panel in panels:
        ys = [w.mapTo(home, w.rect().topLeft()).y() for w in on_home if _in(w, panel)]
        assert ys == sorted(ys), f"Tab goes back up in panel {panel.accessibleName()}"
    for w in on_home:
        assert a11y.qt_name(w, {})[0], f"{_name(w)} has no name"
        assert _shows_ring(w), f"{_name(w)} shows no focus ring"
    backward = _walk_round(window, rail_home, back=True)
    assert backward == list(reversed(forward)), "Shift+Tab is not Tab backwards"


def test_esc_on_home_changes_no_page(window):
    LOG.append("== Esc on Home")
    window._asop_account = fx.account()
    window._show_page("home")
    window._shell.rail.item("home").setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    _key(window, Qt.Key.Key_Escape, what="Esc")
    assert window._shell.current_page() == "home"


# ── 4. Esc on Login while waiting cancels ───────────────────────────────────

def test_esc_while_waiting_cancels(window):
    LOG.append("== Login waiting for approval: Esc")
    window._asop_account = None
    window._show_page("login")
    login = window._login_view
    fx.show_login(login, "waiting-code")
    _settle()
    _note(window, "code shown")
    assert _focus() is login.open_btn
    hits = []
    login.cancel_requested.connect(lambda: hits.append(1))
    try:
        _key(window, Qt.Key.Key_Escape, what="Esc")
    finally:
        login.cancel_requested.disconnect()
        login.cancel_requested.connect(window._on_login_cancel)
    assert hits == [1]
    # Ctrl+1..4 are off on Login.
    _key(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier, "Ctrl+1 (off on Login)")
    assert window._shell.current_page() == "login"
    fx.show_login(login, "idle")


# ── 5. Signed in, the window opens on Home ──────────────────────────────────

def test_signed_in_start_lands_on_home(qapp, tmp_path):
    from src.gui.main_window import MainWindow
    from src.utils import asop_link
    from src.utils.asop_link import TokenStore
    from tests.gui_window import build_main_window, retire_main_window

    def _offline_request(*_args, **_kwargs):
        raise asop_link.AsopError(0, "ASOP could not be reached (test)")

    LOG.append("== Start, signed in (a second window)")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(TokenStore, "load", lambda self: fx.account())
        patch.setattr(MainWindow, "_refresh_home", lambda self, fetch=False: None)  # no network
        # The Events fetch a signed-in start begins reaches ASOP too: offline here.
        patch.setattr(asop_link, "request_json", _offline_request)
        win = build_main_window(tmp_path, patch, AppSettings.UI_MODE_ADVANCED)
        try:
            win.show()
            _settle()
            _note(win, "window shown")
            assert win._asop_account is not None
            assert win._shell.current_page() == "home"
            assert win._shell.rail.isVisible()
        finally:
            retire_main_window(win)


# ── Control ─────────────────────────────────────────────────────────────────

def test_the_ring_check_sees_no_ring_where_none_is_drawn(window):
    """Control: a focusable label paints nothing for focus, so the check
    that every walk step shows a ring must say no here."""
    from PyQt6.QtWidgets import QLabel

    label = QLabel("no ring", window._login_view)
    label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    label.resize(160, 36)
    label.show()
    _settle()
    try:
        assert not _shows_ring(label)
    finally:
        label.hide()
        label.setParent(None)  # out of the focus chain now, not at deleteLater
