"""The app shell and the drawer's Home section (docs/ui-redesign/03-spec.md
§2, §7 "Navigation", §9).

The rail, its keys and pages are tested on a bare ``AppShell``; the jumps,
the landing page, the Overlay and Help pages and the Simple/Advanced
switch on one real MainWindow (docs/ui-redesign/06-app-layout.md); the
drawer's Home section on a bare ``BlueprintDrawer`` and ``ScoOverlay``.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.gui.app_shell import AppShell, RAIL_ITEMS, SHORTCUT_KEYS  # noqa: E402
from src.gui.ui import tokens as t  # noqa: E402
from src.utils.settings import AppSettings  # noqa: E402

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui")]


def _pages():
    return {key: QLabel(key) for key in ("login", "home", "tools", "account")}


@pytest.fixture
def shell(qapp):
    """A shown, active shell at a wide window, on Home."""
    pages = _pages()
    s = AppShell(pages)
    s.pages_given = pages
    s.resize(t.RAIL_LABEL_MIN_WINDOW + 100, 700)
    s.show()
    s.activateWindow()
    QApplication.setActiveWindow(s)
    s.set_page("home")
    qapp.processEvents()
    yield s
    s.hide()
    s.deleteLater()


def _focused_item(shell):
    w = QApplication.focusWidget()
    return getattr(w, "key", None)


# -- the rail ------------------------------------------------------------------

def test_rail_order_and_labels(shell):
    assert shell.rail.keys() == ["home", "overlay", "tools", "uplink", "account", "help"]
    labels = [shell.rail.item(k).label for k in shell.rail.keys()]
    assert labels == ["Home", "Overlay", "Game text", "Toad Uplink", "Account", "Help"]
    # Account and Help sit at the bottom, under the stretch.
    bottom = [k for k, _g, b in RAIL_ITEMS if b]
    assert bottom == ["account", "help"]
    ys = {k: shell.rail.item(k).mapTo(shell, shell.rail.item(k).rect().topLeft()).y()
          for k in shell.rail.keys()}
    assert ys["home"] < ys["overlay"] < ys["tools"] < ys["uplink"] < ys["account"] < ys["help"]
    assert ys["account"] - ys["uplink"] > 2 * t.ROW_H["comfortable"]   # the stretch


def test_every_rail_item_is_named_and_focusable(shell):
    for key in shell.rail.keys():
        item = shell.rail.item(key)
        assert item.accessibleName()
        assert item.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert item.minimumHeight() >= t.MIN_TARGET


def test_the_current_item_is_marked(shell):
    shell.rail.item("tools").click()
    assert shell.current_page() == "tools"
    for key in shell.rail.keys():
        item = shell.rail.item(key)
        assert item.isChecked() == (key == "tools")
        assert item.accessibleDescription() == ("current" if key == "tools" else "")


@pytest.mark.parametrize("n, key", list(enumerate(SHORTCUT_KEYS, start=1)))
def test_ctrl_number_jumps_to_its_rail_item(shell, qapp, n, key):
    QTest.keyClick(shell.pages_given["home"], Qt.Key(Qt.Key.Key_0 + n),
                   Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()
    assert shell.rail.current() == key
    assert shell.current_page() == key


def test_shortcut_order_is_home_overlay_tools_account():
    assert SHORTCUT_KEYS == ("home", "overlay", "tools", "account")


def test_every_rail_item_is_its_own_page(shell, qapp):
    """No rail item jumps into another page's tabs any more: each opens its
    own page (the duplication Ryan reported)."""
    seen = set()
    for key in shell.rail.keys():
        shell.rail.item(key).click()
        qapp.processEvents()
        assert shell.current_page() == key and shell.rail.current() == key
        seen.add(id(shell.pages[key]))
    assert len(seen) == len(shell.rail.keys())


def test_arrow_keys_move_along_the_rail_and_enter_opens(shell, qapp):
    shell.rail.item("home").setFocus()
    qapp.processEvents()
    QTest.keyClick(shell.rail.item("home"), Qt.Key.Key_Down)
    assert _focused_item(shell) == "overlay"
    QTest.keyClick(shell.rail.item("overlay"), Qt.Key.Key_Down)
    QTest.keyClick(shell.rail.item("tools"), Qt.Key.Key_Down)
    assert _focused_item(shell) == "uplink"
    QTest.keyClick(shell.rail.item("uplink"), Qt.Key.Key_Down)
    assert _focused_item(shell) == "account"            # across the gap to the bottom group
    QTest.keyClick(shell.rail.item("account"), Qt.Key.Key_Up)
    assert _focused_item(shell) == "uplink"
    # A hidden item (Toad Uplink with its modules off) is stepped over.
    shell.set_item_shown("uplink", False)
    shell.rail.item("account").setFocus()
    QTest.keyClick(shell.rail.item("account"), Qt.Key.Key_Up)
    assert _focused_item(shell) == "tools"
    shell.set_item_shown("uplink", True)
    # Moving focus opens nothing.
    assert shell.current_page() == "home"
    QTest.keyClick(shell.rail.item("tools"), Qt.Key.Key_Return)
    assert shell.current_page() == "tools"
    shell.rail.item("account").setFocus()
    QTest.keyClick(shell.rail.item("account"), Qt.Key.Key_Space)
    assert shell.current_page() == "account"


def test_arrows_stop_at_the_ends(shell, qapp):
    shell.rail.item("home").setFocus()
    QTest.keyClick(shell.rail.item("home"), Qt.Key.Key_Up)
    assert _focused_item(shell) == "home"
    shell.rail.item("help").setFocus()
    QTest.keyClick(shell.rail.item("help"), Qt.Key.Key_Down)
    assert _focused_item(shell) == "help"


def _accent_at_edges(widget, accent: str) -> int:
    """Pixels close to *accent* at the widget's left and right edges, halfway
    down (as tests/test_ui_components.py measures the painted ring)."""
    from PyQt6.QtGui import QColor
    img = widget.grab().toImage()
    want = QColor(accent)
    y = img.height() // 2
    hits = 0
    for x in (0, 1, 2, img.width() - 2, img.width() - 3):
        c = img.pixelColor(x, y)
        if max(abs(c.red() - want.red()), abs(c.green() - want.green()),
               abs(c.blue() - want.blue())) < 40:
            hits += 1
    return hits


def test_focus_shows_a_ring(shell, qapp):
    """The design system paints the focus ring (2 px accent) on a rail item
    that has keyboard focus, in the stylesheet's ring colour."""
    item = shell.rail.item("tools")  # not current: no accent bar of its own
    accent = t.palette_for_theme("dark").accent
    shell.rail.item("home").setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()
    assert _accent_at_edges(item, accent) == 0
    item.setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()
    assert item.hasFocus()
    assert _accent_at_edges(item, accent) >= 2


def test_login_hides_the_rail_and_its_shortcuts(shell, qapp):
    shell.set_page("login")
    qapp.processEvents()
    assert not shell.rail.isVisible()
    assert shell.rail.current() is None
    QTest.keyClick(shell.pages_given["login"], Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
    assert shell.current_page() == "login"
    shell.set_page("home")
    qapp.processEvents()
    assert shell.rail.isVisible()


def test_set_page_is_idempotent(shell):
    shell.set_page("account")
    before = (shell.stack.currentIndex(), shell.rail.current(), shell.rail.isVisible())
    shell.set_page("account")
    assert (shell.stack.currentIndex(), shell.rail.current(), shell.rail.isVisible()) == before


def test_the_rail_collapses_below_the_width_threshold(shell, qapp):
    assert shell.is_labelled() and shell.rail.width() == t.RAIL_W_LABELLED
    assert shell.rail.item("home").text().endswith("Home")
    shell.resize(t.RAIL_LABEL_MIN_WINDOW - 1, 700)
    qapp.processEvents()
    assert not shell.is_labelled() and shell.rail.width() == t.RAIL_W_COLLAPSED
    home = shell.rail.item("home")
    assert home.text() == home.glyph and home.toolTip() == "Home"
    assert home.accessibleName() == "Home"            # still named for screen readers
    shell.resize(t.RAIL_LABEL_MIN_WINDOW, 700)
    qapp.processEvents()
    assert shell.is_labelled() and shell.rail.width() == t.RAIL_W_LABELLED


def test_the_overlay_item_shows_a_live_dot_while_it_runs(shell, qapp):
    dot = shell.findChild(QLabel, "shellLiveDot")
    assert dot is not None and not dot.isVisible()
    shell.set_overlay_running(True)
    qapp.processEvents()
    assert dot.isVisible() and dot.text() == t.GLYPH["live"]
    assert dot.parent() is shell.rail.item("overlay")
    assert "running" in shell.rail.item("overlay").accessibleName()
    assert shell.rail.item("overlay").rect().contains(dot.geometry())
    shell.set_overlay_running(False)
    assert not dot.isVisible() and shell.rail.item("overlay").accessibleName() == "Overlay"


def test_the_tools_page_keeps_its_own_look(shell):
    tools = shell.pages_given["tools"]
    w = tools
    while w is not None:
        assert "uiNavItem" not in w.styleSheet(), w
        w = w.parentWidget()
    for key in ("login", "home", "account"):
        frame = shell.pages_given[key].parentWidget()
        assert frame.objectName() == "uiPage" and "#uiPanel" in frame.styleSheet()


def test_a_theme_swap_restyles_the_shell(shell):
    dark = shell.rail.styleSheet()
    shell.apply_theme("light")
    assert shell.rail.styleSheet() != dark and t.LIGHT.surface in shell.rail.styleSheet()
    assert t.LIGHT.bg in shell.pages_given["home"].parentWidget().styleSheet()
    shell.apply_theme("dark")
    assert shell.rail.styleSheet() == dark


@pytest.mark.parametrize("theme", ["toad", "drake", "origin", "asop"])
def test_toads_look_puts_the_rail_across_the_top_like_its_header(shell, qapp, theme):
    from PyQt6.QtWidgets import QBoxLayout
    pal = t.palette_for_theme(theme)
    shell.apply_theme(theme)
    qapp.processEvents()
    top = pal.toad_look
    assert shell.rail.is_horizontal() is top
    assert shell.brand.isVisible() is top
    assert shell._layout.direction() == (QBoxLayout.Direction.TopToBottom if top
                                         else QBoxLayout.Direction.LeftToRight)
    if top:
        assert shell.rail.height() == t.TOP_BAR_H
        assert shell.rail.width() > t.RAIL_W_LABELLED
        # Toad's tabs: capitals, no glyph, labelled at any width.
        assert shell.rail.item("home").text() == "HOME"
        assert shell.is_labelled()
        assert not shell.brand.pixmap().isNull()
    shell.apply_theme("dark")
    qapp.processEvents()
    assert not shell.rail.is_horizontal() and not shell.brand.isVisible()
    assert shell.rail.width() == t.RAIL_W_LABELLED
    assert shell.rail.item("home").text().endswith("Home")


def test_left_and_right_move_along_the_top_bar(shell, qapp):
    shell.apply_theme("toad")
    shell.rail.item("home").setFocus()
    qapp.processEvents()
    QTest.keyClick(shell.rail.item("home"), Qt.Key.Key_Right)
    assert _focused_item(shell) == "overlay"
    QTest.keyClick(shell.rail.item("overlay"), Qt.Key.Key_Left)
    assert _focused_item(shell) == "home"
    QTest.keyClick(shell.rail.item("home"), Qt.Key.Key_Down)
    assert _focused_item(shell) == "overlay"
    assert Qt.Key.Key_Right in shell.rail.move_keys()
    shell.apply_theme("dark")
    assert Qt.Key.Key_Right not in shell.rail.move_keys()


class _Page(QLabel):
    """A page that styles and words itself, as Login, Home and Account do."""

    def __init__(self, key):
        super().__init__(key)
        self.themes, self.retranslated = [], 0

    def apply_theme(self, theme):
        self.themes.append(theme)

    def retranslate_ui(self):
        self.retranslated += 1


def test_theme_and_language_reach_the_pages_that_ask(qapp):
    pages = {key: _Page(key) for key in ("login", "home", "account")}
    pages["tools"] = _Page("tools")
    s = AppShell(pages, theme="dark")
    assert pages["login"].themes == ["dark"]          # at build
    s.apply_theme("light")
    s.retranslate_ui()
    for key in ("login", "home", "account"):
        assert pages[key].themes[-1] == "light" and pages[key].retranslated == 1, key
    # Tools keeps the app's own look and retranslates through MainWindow.
    assert pages["tools"].themes == [] and pages["tools"].retranslated == 0
    s.deleteLater()


def test_landing_runs_once_and_only_when_nothing_was_picked(qapp):
    asked = []
    s = AppShell(_pages(), landing=lambda: asked.append(1) or "login")
    s.land()
    assert s.current_page() == "login" and asked == [1]
    s.set_page("home")
    s.land()
    assert s.current_page() == "home" and asked == [1]
    s.deleteLater()


# -- the real window: jumps, landing, modes ------------------------------------

@pytest.fixture(scope="module")
def window(qapp, tmp_path_factory):
    from tests.gui_window import build_main_window, retire_main_window

    tmp = tmp_path_factory.mktemp("shell_nav")
    with pytest.MonkeyPatch.context() as patch:
        win = build_main_window(tmp, patch, AppSettings.UI_MODE_ADVANCED)
        yield win
        retire_main_window(win)


def test_the_window_is_built_in_the_shell(window):
    assert window.centralWidget() is window._shell
    assert window._shell.pages["tools"] is window._tools_scroll
    assert window._content_widget.isAncestorOf(window.tabs)


def test_landing_is_login_without_an_account(window, qapp):
    assert window._asop_account is None
    window._shell._current = None
    window.show()
    qapp.processEvents()
    assert window._shell.current_page() == "login"
    assert not window._shell.rail.isVisible()


def test_landing_is_home_with_a_saved_account(window, monkeypatch):
    monkeypatch.setattr(window, "_asop_account", {"username": "Pilot"})
    window._shell._current = None
    window._shell.land()
    assert window._shell.current_page() == "home"
    assert window._shell.rail.current() == "home"


@pytest.mark.parametrize("account, signing_in", [
    (None, False), ({"username": "Pilot"}, False), ({"username": "Pilot"}, True), (None, True)])
def test_landing_follows_asop_session(window, monkeypatch, account, signing_in):
    """One rule for the start page: asop_session.decide (a sign-in running
    keeps Login, where its code shows)."""
    from src.utils import asop_session
    monkeypatch.setattr(window, "_asop_account", account)
    monkeypatch.setitem(window.__dict__, "_asop_link_worker", object() if signing_in else None)
    want = asop_session.decide(account, signing_in=signing_in).page
    assert window._landing_page() == want
    assert want == ("home" if account and not signing_in else "login")


def test_the_pages_are_built_before_the_shell_takes_them(window):
    assert window._shell.pages["account"] is window._account_view
    assert window._shell.pages["login"] is window._login_view


@pytest.mark.parametrize("mode", [AppSettings.UI_MODE_ADVANCED, AppSettings.UI_MODE_SIMPLE])
def test_overlay_and_help_are_pages_of_their_own_in_both_modes(window, qapp, mode):
    """Overlay and Help used to open Tools on a tab, and in Simple mode all
    three showed the Simple page (the report). Now each is its own page,
    whatever the mode, and Game text keeps the Simple/Advanced swap."""
    window.show()
    try:
        window._apply_ui_mode(mode)
        window._shell.rail.item("overlay").click()
        qapp.processEvents()
        assert window._shell.current_page() == "overlay"
        assert window.overlay_tab.isVisible()
        assert not window.tabs.isVisible() and not window.simple_page.isVisible()
        window._shell.rail.item("help").click()
        qapp.processEvents()
        assert window._shell.current_page() == "help"
        assert window.help_page.isVisible()
        names = [window.help_page.tabs.tabText(i) for i in range(window.help_page.tabs.count())]
        assert names == ["Guide", "FAQ", "Log", "About", "Legal"]
        assert window.help_page.tabs.widget(window._log_tab_index) is window.log_tab
        window._shell.rail.item("tools").click()
        qapp.processEvents()
        simple = mode == AppSettings.UI_MODE_SIMPLE
        assert window.simple_page.isVisible() == simple
        assert window.tabs.isVisible() == (not simple)
        # Game text no longer holds the Overlay, Log, About, FAQ or Legal tabs.
        tabs = [window.tabs.tabText(i) for i in range(window.tabs.count())]
        for gone in ("Overlay", "Log", "About", "FAQ", "Legal"):
            assert gone not in tabs
    finally:
        window._apply_ui_mode(AppSettings.UI_MODE_ADVANCED)
        window.hide()
        qapp.processEvents()


def test_the_mode_switch_is_in_the_game_text_header(window, qapp):
    window.show()
    try:
        window._show_page("tools")
        buttons = window._mode_buttons
        assert buttons[AppSettings.UI_MODE_SIMPLE].text() == "Simple"
        assert buttons[AppSettings.UI_MODE_ADVANCED].text() == "Advanced"
        assert window._mode_switch.accessibleName() == "View mode"
        assert buttons[AppSettings.UI_MODE_ADVANCED].isChecked()
        buttons[AppSettings.UI_MODE_SIMPLE].click()
        qapp.processEvents()
        assert AppSettings.get_ui_mode() == AppSettings.UI_MODE_SIMPLE
        assert window.simple_page.isVisible() and window._mode_switch.isVisible()
        assert buttons[AppSettings.UI_MODE_SIMPLE].isChecked()
        assert not buttons[AppSettings.UI_MODE_ADVANCED].isChecked()
        # The older ways to switch are gone.
        assert not window.simple_page.advanced_btn.isVisibleTo(window.simple_page)
        assert not window._action_switch_to_simple.isVisible()
        buttons[AppSettings.UI_MODE_ADVANCED].click()
        qapp.processEvents()
        assert AppSettings.get_ui_mode() == AppSettings.UI_MODE_ADVANCED
        assert window.tabs.isVisible()
    finally:
        window._apply_ui_mode(AppSettings.UI_MODE_ADVANCED)
        window.hide()
        qapp.processEvents()


def test_the_toolbar_no_longer_repeats_the_rail(window):
    for btn in (window.help_btn, window.tutorial_btn, window.sco_btn):
        assert not btn.isVisibleTo(window.toolbar_container)
    assert window._shell.pages["help"] is window.help_page
    assert window._shell.pages["overlay"] is window.overlay_tab


def test_show_page_is_idempotent(window):
    window._show_page("tools")
    index = window.tabs.currentIndex()
    window._show_page("tools")
    assert window._shell.current_page() == "tools" and window.tabs.currentIndex() == index


def test_the_overlay_state_reaches_the_rail(window, monkeypatch):
    window._show_page("tools")
    window._shell.set_overlay_running(True)
    window._stop_sco_overlay()
    assert not window._shell.overlay_running()


def test_simple_and_advanced_modes_still_swap_inside_tools(window, qapp):
    window.show()
    window._show_page("tools")
    window._apply_ui_mode(AppSettings.UI_MODE_SIMPLE)
    qapp.processEvents()
    assert window.simple_page.isVisible() and not window.tabs.isVisible()
    window._apply_ui_mode(AppSettings.UI_MODE_ADVANCED)
    qapp.processEvents()
    assert window.tabs.isVisible() and not window.simple_page.isVisible()


# -- the drawer's Home section ---------------------------------------------------

def test_home_is_the_first_drawer_section(qapp):
    from src.gui.home_view import HomeView
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer

    assert list(SECTION_ICONS)[0] == "home"
    drawer = BlueprintDrawer()
    assert drawer._handle.sections[0] == "home"
    page = drawer._section_pages["home"]
    assert page is drawer.home_page and isinstance(page, HomeView)
    assert page.density == "compact" and page.in_overlay
    assert not SECTION_ICONS["home"]().isEmpty()
    drawer.open_section("home")
    assert drawer._sections.currentWidget() is page


def test_the_home_switch_is_on_by_default_and_hides_the_section(qapp, monkeypatch):
    from src.gui import sco_overlay as so

    monkeypatch.setattr(so, "game_in_front", lambda: False)
    name = AppSettings.SCO_DRAWER_SECTION_PREFIX + "home"
    assert AppSettings.SCO_OPTION_SETTING[name] == ("sco/drawer_home", True)
    overlay = so.ScoOverlay()
    overlay.set_options({})
    assert overlay.drawer._handle.sections[0] == "home"
    overlay.drawer.open_section("home")
    overlay.set_options({name: False})
    assert "home" not in overlay.drawer._handle.sections
    assert not overlay.drawer.is_open()
    # With Home off the hotkey opens the first section left (Events follows
    # Home since docs/overlay-tabs/spec.md §4).
    overlay.drawer.open_last_section()
    assert overlay.drawer._current == "events"


def test_the_overlay_tab_has_a_home_switch(qapp, tmp_path):
    from src.gui.overlay_tab import OverlayTab
    from src.utils.json_settings import JsonSettings

    saved = AppSettings._backend
    AppSettings._backend = JsonSettings(tmp_path / "config.json")
    try:
        tab = OverlayTab()
        check = tab._checks["drawer_home"]
        # The section table: the name in its own column, the switch beside it.
        assert check.isChecked() and tab._section_names["drawer_home"].text() == "Home"
        assert check.accessibleName() and check.toolTip()
    finally:
        AppSettings._backend = saved


def test_the_home_page_never_takes_focus(qapp):
    from src.gui.sco_overlay import BlueprintDrawer

    drawer = BlueprintDrawer()
    page = drawer.home_page
    for w in [page, *page.findChildren(QWidget)]:
        assert w.focusPolicy() == Qt.FocusPolicy.NoFocus, w
    drawer.show()
    drawer.open_section("home")
    drawer.activateWindow()
    QApplication.setActiveWindow(drawer)
    qapp.processEvents()
    focus = QApplication.focusWidget()
    assert focus is None or not (focus is page or page.isAncestorOf(focus))
    drawer.hide()


def test_the_drawer_home_gets_the_overlay_sheet_and_retranslates(qapp, monkeypatch):
    from src.gui import sco_overlay as so
    from src.gui.ui import qss

    drawer = so.BlueprintDrawer()
    page = drawer.home_page
    sheet = page.styleSheet()
    assert sheet == qss.stylesheet(t.palette_for_theme(AppSettings.get_theme()), overlay=True)
    assert "rgba(" in sheet                      # surface at OVERLAY_ALPHA
    drawer.apply_colors(so.DEFAULT_OVERLAY_COLORS)
    assert page.styleSheet() == sheet
    called = []
    monkeypatch.setattr(page, "retranslate_ui", lambda: called.append(1))
    drawer.retranslate_ui()
    assert called == [1]
    drawer.deleteLater()


# -- window size: Simple/Advanced sizing is for Tools only -----------------------

def _record_sizing(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, "_size_window_for_mode", lambda mode: calls.append(("mode", mode)))
    monkeypatch.setattr(window, "resize", lambda *a: calls.append(("resize", a)))
    monkeypatch.setattr(window, "_maybe_start_first_run_tutorial", lambda: None)
    return calls


@pytest.mark.parametrize("page", ["login", "home"])
def test_first_show_on_login_or_home_uses_the_windowed_default(window, monkeypatch, page):
    from PyQt6.QtGui import QShowEvent
    calls = _record_sizing(window, monkeypatch)
    window._show_page(page)
    monkeypatch.setattr(window, "_initial_size_applied", False, raising=False)
    monkeypatch.setattr(window, "_geometry_restored", False, raising=False)
    window.showEvent(QShowEvent())
    assert calls == [("resize", (window._default_advanced_windowed_size(),))]


def test_first_show_on_tools_sizes_for_the_mode(window, monkeypatch):
    from PyQt6.QtGui import QShowEvent
    calls = _record_sizing(window, monkeypatch)
    window._show_page("tools")
    monkeypatch.setattr(window, "_initial_size_applied", False, raising=False)
    monkeypatch.setattr(window, "_geometry_restored", False, raising=False)
    window.showEvent(QShowEvent())
    assert calls == [("mode", AppSettings.get_ui_mode())]


def test_mode_switch_resizes_only_while_tools_shows(window, qapp, monkeypatch):
    window.show()
    qapp.processEvents()
    calls = _record_sizing(window, monkeypatch)
    mode = AppSettings.get_ui_mode()
    try:
        window._show_page("home")
        window._apply_ui_mode(AppSettings.UI_MODE_SIMPLE)
        assert calls == []
        window._show_page("tools")
        window._apply_ui_mode(AppSettings.UI_MODE_ADVANCED)
        assert calls == [("mode", AppSettings.UI_MODE_ADVANCED)]
    finally:
        window._apply_ui_mode(mode)


def test_page_switches_never_resize(window, qapp, monkeypatch):
    window.show()
    qapp.processEvents()
    calls = _record_sizing(window, monkeypatch)
    for key in ("home", "tools", "account", "login", "overlay", "help", "home"):
        window._show_page(key)
        qapp.processEvents()
    assert calls == []
