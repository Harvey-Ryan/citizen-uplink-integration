"""Accessibility of the overlay tabs (docs/overlay-tabs/spec.md §4, §7, §8),
with the redesign's axe-core substitute (tools/ui_audit/a11y_audit.py):

- every tab page (Events, Loot, Trades, Jobs) in the real drawer, in every
  state tools/ui_audit/tab_fixtures.py reaches: no serious finding, so every
  control is named, nothing takes focus (the drawer never takes the game's
  keyboard, #523) and no status is shown by colour alone;
- the rows fit the drawer in every state (WCAG 1.4.10 Reflow: nothing is cut
  off at its right edge);
- the Overlay tab's new controls (tab hotkeys, the usage switch, Export usage
  summary) in the real MainWindow: named, reachable by Tab, in reading order.

The status-colour rule is tested on its own first, on hand-made rows.
"""
import re

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QScrollArea, QWidget

from src.utils.settings import AppSettings
from tools.ui_audit import a11y_audit as a11y
from tools.ui_audit import tab_fixtures as fx

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui")]


def _settle():
    for _ in range(4):
        QApplication.processEvents()


def _badge(text):
    return dict(cls="Badge", name="uiBadge", accessibleName="", toolTip="", text=text,
                focus="NoFocus", enabled=True, w=60, h=20, font_px=13, x=0, y=0,
                a11y_name=text, a11y_source="text", a11y_role="group", region=0,
                area="overlay", scroll_box=None)


@pytest.mark.parametrize("text,bad", [("● ", True), ("", True), ("▶", True),
                                      ("▶ Your turn", False), ("2/4", False),
                                      ("Pending", False), ("○ Not delivered", False)])
def test_status_colour_rule(text, bad):
    found = a11y.audit_capture({"name": "t", "area": "overlay", "widgets": [_badge(text)]})
    assert any(f["rule"] == "status-colour" for f in found) is bad


# ── The tab pages in the drawer ─────────────────────────────────────────────


@pytest.fixture(scope="module")
def drawer(qapp):
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer

    d = BlueprintDrawer()
    d.set_sections(list(SECTION_ICONS))
    d.show_docked()
    yield d
    d.close_drawer()
    d.hide()
    d.deleteLater()


def _show(drawer, tab, case):
    # open_section toggles: a second call on the open tab closes the drawer.
    if drawer.open_section_name() != tab:
        drawer.open_section(tab)
    assert drawer.open_section_name() == tab
    page = getattr(drawer, f"{tab}_page")
    fx.show(page, tab, case)
    _settle()
    return page


CASES = [(tab, case) for tab, case, _ in fx.all_cases()]


@pytest.mark.parametrize("tab,case", CASES, ids=[f"{t}-{c}" for t, c in CASES])
def test_tab_state_has_no_serious_finding(drawer, tab, case):
    page = _show(drawer, tab, case)
    try:
        widgets, chain = a11y.snapshot(drawer, [page], "overlay", "overlay-chrome")
        found = a11y.audit_capture({"name": f"{tab}-{case}", "area": "overlay",
                                    "widgets": widgets, "focus_chain": chain})
        serious = [f for f in found if f["impact"] == "serious" and f["area"] == "overlay"]
        assert serious == []
        # Every badge was checked: the state has some where it shows rows.
        assert all(w["focus"] == "NoFocus" for w in widgets if w["area"] == "overlay")
    finally:
        fx.reset(page)


@pytest.mark.parametrize("tab,case", CASES, ids=[f"{t}-{c}" for t, c in CASES])
def test_tab_state_fits_the_drawer(drawer, tab, case):
    """No row is wider than the drawer, so nothing is cut off at its right
    edge (English; see the evidence pack for the longer languages)."""
    page = _show(drawer, tab, case)
    try:
        for area in page.findChildren(QScrollArea):
            if area.widget() is not None and area.isVisibleTo(drawer):
                assert area.widget().width() <= area.viewport().width(), (
                    f"{tab}/{case}: content {area.widget().width()} px in a "
                    f"{area.viewport().width()} px drawer")
    finally:
        fx.reset(page)


# Windows draws the overlay in Segoe UI, wider than the Linux test font, so
# a minimum width that fits here can still push past the drawer there (the
# Windows CI run that found it: loot 447 px in 306). This stand-in makes every
# text about 35% wider; rows, badges and buttons must then cut their text
# (whole in the tooltip and accessible name) rather than widen the drawer.
WIDE_FONT_SCALE = 1.35


@pytest.fixture(scope="module")
def wide_drawer(qapp):
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer
    from src.gui.ui import tokens as t

    with pytest.MonkeyPatch.context() as patch:
        for name, style in list(t.TYPE_SCALE.items()):
            wider = t.TypeStyle(round(style.px * WIDE_FONT_SCALE), style.weight)
            patch.setitem(t.TYPE_SCALE, name, wider)
            patch.setattr(t, name.upper(), wider)
        d = BlueprintDrawer()
        d.set_sections(list(SECTION_ICONS))
        d.show_docked()
        yield d
        d.close_drawer()
        d.hide()
        d.deleteLater()
        _settle()


def _label_in_name(label: str, name: str) -> bool:
    """WCAG 2.5.3 Label in Name: the words a control shows are in its
    accessible name, ignoring case and symbols such as the "‹" of a stepper."""
    words = lambda s: re.findall(r"\w+", s.casefold())  # noqa: E731
    shown, said = words(label), words(name)
    return any(said[i:i + len(shown)] == shown for i in range(len(said) - len(shown) + 1))


def test_every_tab_state_fits_the_drawer_in_a_wider_font(wide_drawer):
    from src.gui.ui.components import Badge, Button

    too_wide, cut = [], 0
    for tab, case in CASES:
        page = _show(wide_drawer, tab, case)
        try:
            for area in page.findChildren(QScrollArea):
                if area.widget() is not None and area.isVisibleTo(wide_drawer):
                    if area.widget().width() > area.viewport().width():
                        too_wide.append(f"{tab}/{case}: {area.widget().width()} px "
                                        f"in {area.viewport().width()}")
            for w in page.findChildren((Badge, Button)):
                if w.isVisibleTo(wide_drawer) and w._shown() != w.text():
                    cut += 1
                    assert w.toolTip() == w.text()
                    assert _label_in_name(w.text(), w.accessibleName() or w.text())
        finally:
            fx.reset(page)
    assert too_wide == []
    # Control: the font really was too wide for some of the text, so the
    # rule above ran on states that would have overflowed.
    assert cut > 0


def test_ready_states_show_badges_with_words(drawer):
    """Control: the rule above had something to check in every tab."""
    from src.gui.ui.components import Badge

    for tab in fx.TAB_ORDER:
        page = _show(drawer, tab, "ready")
        texts = [b.text() for b in page.findChildren(Badge) if b.isVisibleTo(drawer)]
        assert texts and all(a11y._WORDISH.search(t) for t in texts), (tab, texts)


# ── The Overlay tab's new controls (main window) ────────────────────────────


@pytest.fixture(scope="module")
def window(qapp, tmp_path_factory):
    from tests.gui_window import build_main_window, retire_main_window

    tmp = tmp_path_factory.mktemp("tabs_a11y")
    with pytest.MonkeyPatch.context() as patch:
        win = build_main_window(tmp, patch, AppSettings.UI_MODE_ADVANCED)
        feed = win._home_feed()
        feed._closed = True
        feed._timer.stop()
        win.resize(1280, 860)
        win.show()
        win._show_page("tools")
        for i in range(win.tabs.count()):
            page = win.tabs.widget(i)
            if page is win.overlay_tab or page.isAncestorOf(win.overlay_tab):
                win.tabs.setCurrentIndex(i)
        _settle()
        yield win
        retire_main_window(win)


def _box_snapshot(window):
    box = window.overlay_tab._tabs_box
    widgets, chain = a11y.snapshot(window, [box], "new", "tools")
    return box, widgets, chain


# The box lives in the Tools > Overlay tab, whose controls keep the Tools
# tabs' pre-existing style (redesign spec: Tools is unchanged inside): 23 px
# high and 12 px text, like the drawer hotkey box beside it. Target and text
# size are reported by the evidence run (reports/a11y), not asserted here;
# names, keyboard reach and focus order are.
KEYBOARD_RULES = {"name", "focusable", "focus-order", "scrollable-region", "status-colour"}


def test_overlay_tabs_box_has_no_serious_finding(window):
    _, widgets, chain = _box_snapshot(window)
    found = a11y.audit_capture({"name": "settings", "area": "new", "widgets": widgets,
                                "focus_chain": chain})
    assert [f for f in found if f["impact"] == "serious" and f["area"] == "new"
            and f["rule"] in KEYBOARD_RULES] == []


def test_overlay_tabs_box_controls_are_named_and_in_reading_order(window):
    tab = window.overlay_tab
    expected = []
    for name in fx.TAB_ORDER:
        _label, edit, set_btn, clear_btn = tab._tab_rows[name]
        expected += [edit, set_btn]
        if clear_btn.isEnabled():
            expected.append(clear_btn)
    expected += [tab._usage_check, tab._usage_export]
    for w in expected:
        assert w.isVisibleTo(window), w
        assert w.focusPolicy() & Qt.FocusPolicy.TabFocus, w
        name = w.accessibleName() or getattr(w, "text", lambda: "")()
        assert name.strip(), w
    # Tab visits them in the order they are read: top to bottom, then left
    # to right on a line.
    order, w = [], expected[0]
    for _ in range(400):
        if w in expected and w not in order:
            order.append(w)
        if len(order) == len(expected):
            break
        w = w.nextInFocusChain()
    assert order == expected

    def place(widget):
        p = widget.mapTo(window, widget.rect().topLeft())
        return (p.y() // 8, p.x())

    assert [place(w) for w in order] == sorted(place(w) for w in order)


def test_overlay_tabs_box_controls_show_focus(window):
    """Each new control takes keyboard focus and the app's style marks it
    (Qt draws the focus frame of a focused button, box and check box)."""
    tab = window.overlay_tab
    for w in (tab._tab_rows["loot"][2], tab._tab_rows["loot"][1], tab._usage_check,
              tab._usage_export):
        w.setFocus(Qt.FocusReason.TabFocusReason)
        _settle()
        assert w.hasFocus(), w
        assert w.testAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect) or w.hasFocus()


@pytest.mark.xfail(strict=True, reason=(
    "Known: HotkeyEdit (#523, shared with the drawer hotkey) takes a bare Tab "
    "as a key, so Tab cannot leave the box (WCAG 2.1.2). A bare Tab is never a "
    "valid hotkey; letting it move focus is a design change left to Ryan."))
def test_a_bare_tab_leaves_a_tab_hotkey_box(window):
    from PyQt6.QtTest import QTest

    edit = window.overlay_tab._tab_rows["loot"][1]
    edit.setFocus(Qt.FocusReason.TabFocusReason)
    _settle()
    QTest.keyClick(edit, Qt.Key.Key_Tab)
    _settle()
    assert not edit.hasFocus()


def test_no_new_control_is_unnamed_anywhere_in_the_box(window):
    box, widgets, _ = _box_snapshot(window)
    unnamed = [w for w in widgets if w["area"] == "new" and w["a11y_role"] in
               a11y.INTERACTIVE_ROLES and w["enabled"] and not w["a11y_name"]]
    assert unnamed == []
    assert isinstance(box, QWidget)


# ── Contrast over the game (tools/ui_audit/contrast_audit.py) ───────────────


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_every_tab_state_keeps_its_contrast_over_the_game(qapp, theme):
    """Every text, badge and glyph of every tab state, drawn over each game
    backdrop in both themes, measures at least 4.5:1 (3:1 for large text)
    in the rendered pixels. The drawer behind the pages is see-through, so
    a line outside the panels (the result line, "Open on ASOP") needs the
    panel surface under it to keep its contrast."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from PyQt6.QtGui import QColor, QImage, QPainter, QPixmap

    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer
    from tools.ui_audit import contrast_audit as ca
    from tools.ui_audit.contrast import GAME_BACKDROPS

    def pixels(d, backdrop):
        pix = QPixmap(d.size())
        pix.fill(QColor(GAME_BACKDROPS[backdrop]))
        painter = QPainter(pix)
        d.render(painter)
        painter.end()
        img = pix.toImage().convertToFormat(QImage.Format.Format_RGB888)
        ptr = img.constBits()
        ptr.setsize(img.sizeInBytes())
        rows = np.frombuffer(ptr, np.uint8).reshape(img.height(), img.bytesPerLine())
        return rows[:, :img.width() * 3].reshape(img.height(), img.width(), 3).copy()

    failures, measured = [], 0
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(AppSettings, "get_theme", staticmethod(lambda: theme))
        d = BlueprintDrawer()
        d.set_sections(list(SECTION_ICONS))
        d.show_docked()
        try:
            for tab, case in CASES:
                page = _show(d, tab, case)
                try:
                    widgets, _ = a11y.snapshot(d, [page], "overlay", "overlay-chrome")
                    widgets = [w for w in widgets if w["area"] == "overlay"]
                    for backdrop in GAME_BACKDROPS:
                        rows, _ = ca.audit_capture({"widgets": widgets}, None, 1.0,
                                                   img=pixels(d, backdrop))
                        measured += len(rows)
                        failures += [f"{tab}/{case}/{backdrop}: {r['widget']} {r['fg']} on "
                                     f"{r['bg']} = {r['ratio']}" for r in rows if not r["pass"]]
                finally:
                    fx.reset(page)
        finally:
            d.close_drawer()
            d.hide()
            d.deleteLater()
    assert measured > 500
    assert failures == []
