"""The eight design-system components (docs/ui-redesign/03-spec.md §4, §7).

Real widgets, offscreen, styled with the real stylesheet. Covers what every
screen built on them relies on: names for screen readers, focus in the main
window and none in the overlay, target sizes, one glyph per state, a Panel
that switches body without leaking widgets, and text that really renders at
the contrast the tokens promise.
"""
from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402

from src.gui.ui import qss  # noqa: E402
from src.gui.ui import tokens as t  # noqa: E402
from src.gui.ui.components import (  # noqa: E402
    STATE_KINDS, Badge, Button, FreshnessLine, ListRow, NavItem, NavRail, Panel, Skeleton,
    StateMessage,
)
from tools.ui_audit.contrast import GAME_BACKDROPS, luminance, over, ratio  # noqa: E402

pytestmark = pytest.mark.usefixtures("qapp", "english_ui")

PALETTES = {"dark": t.DARK, "light": t.LIGHT}
_HOSTS: list[QWidget] = []


@pytest.fixture(autouse=True)
def _close_hosts():
    """Windows made by _host live for the test, then close."""
    yield
    while _HOSTS:
        win = _HOSTS.pop()
        win.close()
        win.deleteLater()
    _drain_deletes()


def _host(*widgets, palette=t.DARK, overlay=False, width=420):
    """A shown, styled window holding ``widgets``."""
    win = QWidget()
    win.setObjectName("uiPage")
    lay = QVBoxLayout(win)
    for w in widgets:
        lay.addWidget(w)
    qss.apply(win, palette, overlay)
    win.resize(width, 10)
    win.show()
    win.adjustSize()
    win.resize(width, max(win.height(), win.heightForWidth(width)))
    QApplication.processEvents()
    _HOSTS.append(win)
    return win


def _drain_deletes():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    QApplication.processEvents()


def _rows(n=3, **kw):
    return [ListRow(f"Op {i}", "Fleet 919", "in 20 min", actionable=True, **kw) for i in range(n)]


def _interactive(root: QWidget) -> list[QWidget]:
    found = [root] if isinstance(root, (Button, NavItem)) or getattr(root, "actionable", False) else []
    for w in root.findChildren(QWidget):
        if not w.isVisibleTo(root):
            continue  # a hidden footer or state action is not in the tab order
        if isinstance(w, (Button, NavItem)) or (isinstance(w, ListRow) and w.actionable):
            found.append(w)
    return found


# ── API stays the base branch's ─────────────────────────────────────────────
@pytest.mark.parametrize("cls, params", [
    (Button, ["text", "variant", "in_overlay", "parent"]),
    (NavItem, ["key", "glyph", "label", "parent"]),
    (NavRail, ["parent"]),
    (FreshnessLine, ["in_overlay", "parent"]),
    (StateMessage, ["in_overlay", "parent"]),
    (Badge, ["text", "tone", "parent"]),
    (ListRow, ["primary", "secondary", "meta", "glyph", "badges", "actionable", "density",
               "in_overlay", "parent"]),
    (Skeleton, ["rows", "density", "parent"]),
    (Panel, ["title", "density", "in_overlay", "parent"]),
])
def test_constructor_arguments_are_the_contract(cls, params):
    assert list(inspect.signature(cls.__init__).parameters)[1:] == params


def test_public_methods_and_signals_are_still_there():
    for cls, names in {
        NavRail: ("current_changed", "add_item", "item", "keys", "set_current", "current", "set_labelled"),
        NavItem: ("set_labelled",),
        FreshnessLine: ("set_text",),
        StateMessage: ("action_triggered", "show_state"),
        ListRow: ("activated",),
        Panel: ("state_action", "footer_action", "show_rows", "show_loading", "show_state", "set_footer"),
    }.items():
        for name in names:
            assert hasattr(cls, name), f"{cls.__name__}.{name}"


# ── Accessible names ────────────────────────────────────────────────────────
def _everything(in_overlay=False):
    rail = NavRail()
    rail.add_item("home", "⌂", "Home")
    rail.add_item("help", "?", "Help", bottom=True)
    panel = Panel("Events", in_overlay=in_overlay)
    panel.set_footer("Open ASOP")
    panel.show_rows(_rows(in_overlay=in_overlay))
    state = StateMessage(in_overlay)
    state.show_state("error", "Can't reach ASOP", "", "Try again")
    return [rail, panel, state, Button("Sign in", "primary", in_overlay),
            ListRow("Kestrel", actionable=True, in_overlay=in_overlay)]


@pytest.mark.parametrize("in_overlay", [False, True])
def test_every_interactive_component_has_an_accessible_name(in_overlay):
    win = _host(*_everything(in_overlay))
    widgets = _interactive(win)
    assert len(widgets) >= 8
    for w in widgets:
        assert w.accessibleName().strip(), type(w).__name__


def test_names_follow_text_changes():
    b = Button("Sign in")
    b.setText("Cancel")
    assert b.accessibleName() == "Cancel"
    s = StateMessage()
    s.show_state("empty", "Nobody is in game", "Share yours from Account.")
    assert s.accessibleName() == "Nobody is in game. Share yours from Account."
    assert ListRow("Op", "Fleet 919", "now", badges=("Live",)).accessibleName() == "Op, Fleet 919, Live, now"
    assert ListRow("Op", badges=(("Live", "accent"), "3/4")).accessibleName() == "Op, Live, 3/4"
    assert Skeleton().accessibleName() == "Loading"
    assert Badge("You").accessibleName() == "You"


def test_nav_rail_marks_the_current_item():
    rail = NavRail()
    for key in ("home", "tools", "account"):
        rail.add_item(key, "•", key.title())
    rail.set_current("tools")
    assert rail.current() == "tools"
    assert [rail.item(k).accessibleDescription() for k in rail.keys()] == ["", "current", ""]


# ── Focus: main window yes, overlay never ───────────────────────────────────
def test_main_window_components_take_keyboard_focus():
    win = _host(*_everything(False))
    for w in _interactive(win):
        assert w.focusPolicy() == Qt.FocusPolicy.StrongFocus, type(w).__name__


def test_overlay_components_never_take_focus():
    win = _host(*_everything(True)[1:])  # the rail is never in the overlay
    for w in win.findChildren(QWidget):
        assert w.focusPolicy() == Qt.FocusPolicy.NoFocus, f"{type(w).__name__} {w.objectName()}"


def test_a_row_with_no_action_takes_no_focus():
    assert ListRow("Kestrel").focusPolicy() == Qt.FocusPolicy.NoFocus


def test_arrow_keys_move_along_the_rail_and_enter_opens():
    rail = NavRail()
    for key, bottom in (("home", False), ("tools", False), ("account", True)):
        rail.add_item(key, "•", key.title(), bottom)
    _host(rail)
    picked = []
    rail.current_changed.connect(picked.append)
    rail.item("home").setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(rail.item("home"), Qt.Key.Key_Down)
    assert rail.item("tools").hasFocus()
    QTest.keyClick(rail.item("tools"), Qt.Key.Key_Down)
    assert rail.item("account").hasFocus()  # top list runs on into the bottom one
    QTest.keyClick(rail.item("account"), Qt.Key.Key_Down)
    assert rail.item("account").hasFocus()  # stops at the end
    QTest.keyClick(rail.item("account"), Qt.Key.Key_Up)
    QTest.keyClick(rail.item("tools"), Qt.Key.Key_Return)
    assert picked == ["tools"] and rail.current() == "tools"


def test_an_actionable_row_answers_enter_and_a_click():
    row = ListRow("Op", actionable=True)
    _host(row)
    hits = []
    row.activated.connect(lambda: hits.append(1))
    row.setFocus()
    QTest.keyClick(row, Qt.Key.Key_Return)
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    assert len(hits) == 2


def _accent_pixels_at_edge(widget: QWidget, accent: str) -> int:
    img = widget.grab().toImage()
    want = QColor(accent)
    hits = 0
    y = img.height() // 2
    for x in (0, 1, 2, img.width() - 2, img.width() - 3):
        c = img.pixelColor(x, y)
        if max(abs(c.red() - want.red()), abs(c.green() - want.green()), abs(c.blue() - want.blue())) < 40:
            hits += 1
    return hits


@pytest.mark.parametrize("theme", PALETTES)
@pytest.mark.parametrize("make", [
    lambda: Button("Secondary"),
    lambda: Button("Primary", "primary"),
    lambda: Button("Quiet", "quiet"),
    lambda: ListRow("Op", "Fleet 919", actionable=True),
], ids=["secondary", "primary", "quiet", "row"])
def test_keyboard_focus_shows_an_accent_ring(theme, make):
    pal = PALETTES[theme]
    widget = make()
    other = Button("elsewhere")
    win = _host(widget, other, palette=pal)
    win.activateWindow()
    other.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert _accent_pixels_at_edge(widget, pal.accent) == 0 or isinstance(widget, Button) and \
        widget.property("variant") == "primary"
    widget.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert widget.hasFocus()
    assert _accent_pixels_at_edge(widget, pal.accent) >= 2


def test_primary_focus_ring_stands_off_the_fill():
    """On a filled button the ring needs its gap, or accent sits on accent."""
    b = Button("Go", "primary")
    other = Button("elsewhere")
    win = _host(b, other)
    win.activateWindow()
    other.setFocus(Qt.FocusReason.TabFocusReason)  # so Tab really moves focus to b
    b.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    img = b.grab().toImage()
    dpr = img.devicePixelRatio()
    gap = img.pixelColor(int(3 * dpr), img.height() // 2).name()
    assert ratio(gap, t.DARK.accent) >= 3.0


# ── Sizes ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("in_overlay", [False, True])
def test_targets_are_at_least_the_minimum(in_overlay):
    win = _host(*_everything(in_overlay))
    for w in _interactive(win):
        assert w.minimumHeight() >= t.MIN_TARGET, type(w).__name__
        assert w.height() >= t.MIN_TARGET, type(w).__name__


def test_sizes_follow_the_tokens():
    assert Button("Go").minimumHeight() == t.BUTTON_H
    assert Button("Go", in_overlay=True).minimumHeight() == t.MIN_TARGET
    for density, h in t.ROW_H.items():
        row = ListRow("Op", "Fleet 919", "now", density=density)
        _host(row)
        assert row.minimumHeight() == h
        assert h <= row.height() <= h + t.SM, (density, row.height())


def test_compact_rows_keep_one_line():
    row = ListRow("Pyro salvage run with a long name", "Fleet 919 · Lorville gate 3", "in 20 min",
                  density="compact")
    _host(row, width=340)
    assert row.height() == t.ROW_H["compact"]
    assert row.primary.text() == "Pyro salvage run with a long name"  # cut on screen only


# ── States ─────────────────────────────────────────────────────────────────
def test_every_state_kind_has_its_own_glyph():
    glyphs = {}
    for kind in STATE_KINDS:
        s = StateMessage()
        _host(s)
        s.show_state(kind, f"Title for {kind}")
        assert s.glyph.isVisible(), kind
        assert s.glyph.text().strip(), kind
        glyphs[kind] = s.glyph.text()
    assert len(set(glyphs.values())) == len(STATE_KINDS), glyphs
    assert glyphs["locked"] == t.GLYPH["locked"]


def test_the_lock_is_drawn_not_typed():
    s = StateMessage()
    _host(s)
    s.show_state("locked", "Locked")
    assert s.glyph.drawn_lock
    s.show_state("empty", "Empty")
    assert not s.glyph.drawn_lock


def test_state_action_shows_only_with_text_and_reports_its_kind():
    panel = Panel("Loot rolls")
    _host(panel)
    got = []
    panel.state_action.connect(got.append)
    panel.show_state("needs_scope", "Sign in again to show loot rolls", "", "Sign in again")
    assert panel.state.action.isVisible()
    panel.state.action.click()
    panel.show_state("empty", "No loot rolled this week")
    assert not panel.state.action.isVisible()
    assert got == ["needs_scope"]


def test_unknown_state_kind_is_refused():
    with pytest.raises(AssertionError):
        StateMessage().show_state("broken", "x")


# ── Freshness ──────────────────────────────────────────────────────────────
def test_freshness_wording_and_stale_form():
    f = FreshnessLine()
    f.set_age(30)
    assert f.text() == "Updated just now" and not f.property("stale")
    f.set_age(125)
    assert f.text() == "Updated 2 min ago"
    f.set_age(14 * 60, stale=True)
    assert f.text() == f"{t.GLYPH['stale']} Stale: updated 14 min ago" and f.property("stale")
    f.set_age(2 * 3600 + 5)
    assert f.text() == "Updated 2 h ago" and not f.property("stale")
    f.set_age(0, offline_at="18:51")
    assert f.text() == f"{t.GLYPH['stale']} Offline: showing 18:51" and f.property("stale")


def test_stale_text_is_full_colour_and_fresh_is_muted():
    f = FreshnessLine()
    _host(f)
    f.set_text("Updated 2 min ago")
    assert f.palette().color(f.foregroundRole()).name() == t.DARK.text_muted.lower()
    f.set_text("Stale: updated 14 min ago", stale=True)
    assert f.palette().color(f.foregroundRole()).name() == t.DARK.text.lower()


def test_a_stale_panel_dims_its_rows():
    panel = Panel("Loot rolls")
    _host(panel)
    panel.show_rows(_rows(2))
    primary = panel.rows[0].primary
    assert primary.palette().color(primary.foregroundRole()).name() == t.DARK.text.lower()
    panel.freshness.set_text("Stale: updated 14 min ago", stale=True)
    assert panel.property("stale")
    assert primary.palette().color(primary.foregroundRole()).name() == t.DARK.text_muted.lower()
    panel.show_rows(_rows(2))  # new rows while stale come in dimmed too
    primary = panel.rows[0].primary
    assert primary.palette().color(primary.foregroundRole()).name() == t.DARK.text_muted.lower()
    panel.freshness.set_text("Updated just now")
    assert primary.palette().color(primary.foregroundRole()).name() == t.DARK.text.lower()


# ── Panel body switching ───────────────────────────────────────────────────
def _shown_parts(panel: Panel) -> set[str]:
    parts = set()
    if panel.state.isVisible():
        parts.add("state")
    if panel.skeleton.isVisible():
        parts.add("skeleton")
    if any(r.isVisible() for r in panel.findChildren(ListRow)):
        parts.add("rows")
    return parts


def test_panel_switches_cleanly_without_leaking_widgets():
    panel = Panel("Events")
    _host(panel)
    for _ in range(25):
        panel.show_rows(_rows(4), note="1 server hidden: needs a role")
        assert _shown_parts(panel) == {"rows"} and panel.note.isVisible()
        panel.show_loading()
        assert _shown_parts(panel) == {"skeleton"} and not panel.note.isVisible()
        panel.show_state("error", "Can't reach ASOP", "", "Try again")
        assert _shown_parts(panel) == {"state"}
        panel.show_rows(_rows(2))
        assert _shown_parts(panel) == {"rows"} and not panel.note.isVisible()
    _drain_deletes()
    assert len(panel.findChildren(ListRow)) == 2
    assert panel.body.count() == 3  # two rows and one stretch
    assert len(panel.findChildren(StateMessage)) == 1
    assert len(panel.findChildren(Skeleton)) == 1


def test_showing_the_same_rows_again_keeps_them():
    panel = Panel("Events")
    _host(panel)
    rows = _rows(2)
    panel.show_rows(rows)
    panel.show_rows(rows)
    _drain_deletes()
    assert panel.rows == rows and all(r.isVisible() for r in rows)


def test_skeleton_rows_follow_density():
    for density, h in t.ROW_H.items():
        sk = Skeleton(3, density)
        bars = sk.findChildren(QWidget, "uiSkeletonRow")
        assert len(bars) == 3 and all(b.height() == h - t.SM for b in bars)


# ── Stylesheet ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("overlay", [False, True])
@pytest.mark.parametrize("theme", PALETTES)
def test_stylesheet_only_styles_its_own_widgets(theme, overlay):
    sheet = qss.stylesheet(PALETTES[theme], overlay)
    selectors = re.findall(r"(?m)^([^{}/\n][^{}]*?)\s*\{", sheet)
    assert selectors
    for sel in selectors:
        for part in sel.split(","):
            part = part.strip()
            # Only the components set a "type" property on a QLabel.
            assert part.startswith("#ui") or re.match(r"QLabel\[type[\]=]", part), part


@pytest.mark.parametrize("overlay", [False, True])
def test_stylesheet_is_calm(overlay):
    sheet = qss.stylesheet(t.DARK, overlay).lower()
    for word in ("gradient", "shadow", "image", "glow"):
        assert word not in sheet


def test_overlay_draws_the_surface_see_through():
    alpha = round(t.OVERLAY_ALPHA * 255)
    assert f"rgba(21,26,33,{alpha})" in qss.stylesheet(t.DARK, overlay=True)
    assert "rgba(21,26,33,255)" in qss.stylesheet(t.DARK)
    win = QWidget()
    qss.apply(win, t.DARK, overlay=True)
    assert win.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert win.objectName() == "uiRoot"


def test_type_scale_reaches_the_labels():
    panel = Panel("Events")
    _host(panel)
    panel.show_rows(_rows(1))
    assert panel.title.font().pixelSize() == t.TITLE.px
    assert panel.freshness.font().pixelSize() == t.CAPTION.px
    assert panel.rows[0].primary.font().pixelSize() == t.LABEL.px
    assert panel.rows[0].primary.font().weight() >= 600
    assert panel.rows[0].secondary.font().pixelSize() == t.CAPTION.px


# ── Rendered contrast ──────────────────────────────────────────────────────
def _hex(c: QColor) -> str:
    return c.name()


def _measured(panel: Panel, label: QWidget) -> float:
    """Contrast of the label's strongest text pixel against the panel's
    surface (sampled inside the panel, clear of any text)."""
    img = panel.grab().toImage()
    dpr = img.devicePixelRatio()
    bg = img.pixelColor(int((panel.width() - 4) * dpr), int(panel.height() / 2 * dpr))
    top_left = label.mapTo(panel, label.rect().topLeft())
    x0, y0 = int(top_left.x() * dpr), int(top_left.y() * dpr)
    x1, y1 = int((top_left.x() + label.width()) * dpr), int((top_left.y() + label.height()) * dpr)
    bg_lum = luminance(_hex(bg))
    best = _hex(bg)
    for y in range(y0, y1):
        for x in range(x0, x1):
            c = _hex(img.pixelColor(x, y))
            if abs(luminance(c) - bg_lum) > abs(luminance(best) - bg_lum):
                best = c
    return ratio(best, _hex(bg))


@pytest.mark.parametrize("theme", PALETTES)
def test_rendered_text_meets_the_token_contrast(theme):
    pal = PALETTES[theme]
    panel = Panel("Events")
    panel.freshness.set_text("Updated 2 min ago")
    panel.show_rows([ListRow("Ironclad escort", "Fleet 919", "in 20 min")])
    _host(panel, palette=pal)
    row = panel.rows[0]
    for label, fg in ((panel.title, pal.text), (row.primary, pal.text),
                      (panel.freshness, pal.text_muted), (row.secondary, pal.text_muted)):
        want = ratio(fg, pal.surface)
        got = _measured(panel, label)
        # Anti-aliasing can only lower it; the strongest pixel of a stem
        # reaches the token colour or very near it.
        assert got >= want * 0.9, (label.text(), got, want)
        assert got >= 4.5, (label.text(), got)


@pytest.mark.parametrize("backdrop", GAME_BACKDROPS)
def test_rendered_overlay_text_is_readable_over_the_game(backdrop):
    host = QWidget()
    host.setAutoFillBackground(True)
    pal = host.palette()
    pal.setColor(host.backgroundRole(), QColor(GAME_BACKDROPS[backdrop]))
    host.setPalette(pal)
    lay = QVBoxLayout(host)
    page = QWidget(host)
    page.setObjectName("uiPage")
    inner = QVBoxLayout(page)
    panel = Panel("Loot rolls", "compact", in_overlay=True)
    panel.freshness.set_text("Updated 2 min ago")
    inner.addWidget(panel)
    lay.addWidget(page)
    qss.apply(page, t.DARK, overlay=True)
    host.resize(340, 200)
    host.show()
    _HOSTS.append(host)
    QApplication.processEvents()
    surface = over(t.DARK.surface, t.OVERLAY_ALPHA, GAME_BACKDROPS[backdrop])
    for label, fg in ((panel.title, t.DARK.text), (panel.freshness, t.DARK.text_muted)):
        want = ratio(fg, surface)
        got = _measured(panel, label)
        assert got >= want * 0.9 and got >= 4.5, (backdrop, label.text(), got, want)


def test_badge_tone_comes_from_the_caller():
    """A plain str badge is neutral, whatever it says; (text, tone) sets it."""
    row = ListRow("Op", badges=("Live", ("En direct", "accent"), ("3/4", "neutral")))
    assert [(b.text(), b.property("tone")) for b in row.badges] == [
        ("Live", "neutral"), ("En direct", "accent"), ("3/4", "neutral")]


# ── Integration fixes ───────────────────────────────────────────────────────
def test_five_show_rows_in_a_row_leak_no_layout_items():
    """show_rows after show_rows (no state between) must not pile up
    stretches or rows in the body."""
    panel = Panel("Loot rolls")
    _host(panel)
    for n in (3, 5, 1, 4, 2):
        panel.show_rows(_rows(n))
    _drain_deletes()
    assert panel.body.count() == len(panel.rows) + 1  # the rows and one stretch
    assert sum(1 for i in range(panel.body.count()) if panel.body.itemAt(i).spacerItem()) == 1
    assert len(panel.findChildren(ListRow)) == len(panel.rows)


@pytest.mark.parametrize("variant", ["primary", "secondary", "quiet"])
def test_the_disabled_style_wins(variant):
    """A disabled button is muted whatever its variant, hovered or not."""
    pal = t.DARK
    b = Button("Sign in", variant)
    other = Button("x")
    _host(b, other)
    b.setEnabled(False)
    for hover in (False, True):
        b.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, hover)
        b.style().unpolish(b)
        b.style().polish(b)
        QApplication.processEvents()
        img = b.grab().toImage()
        fill = img.pixelColor(img.width() - 6, 4).name()      # inside the border
        edge = img.pixelColor(img.width() - 1, img.height() // 2).name()
        assert fill != pal.accent.lower() and ratio(fill, pal.accent) > 1.5, (variant, hover)
        assert ratio(edge, pal.border) < ratio(edge, pal.accent), (variant, hover)
        assert b.palette().color(b.foregroundRole()).name() == pal.text_muted.lower()


def test_primary_hover_outlines_in_on_accent():
    sheet = qss.stylesheet(t.DARK)
    assert re.search(r'#uiButton\[variant="primary"\]:hover[^{]*\{[^}]*border-color: '
                     + re.escape(t.DARK.on_accent), sheet)


@pytest.mark.parametrize("reason, ring", [
    (Qt.FocusReason.TabFocusReason, True),
    (Qt.FocusReason.BacktabFocusReason, True),
    (Qt.FocusReason.ShortcutFocusReason, True),
    (Qt.FocusReason.OtherFocusReason, False),
    (Qt.FocusReason.MouseFocusReason, False),
])
def test_the_ring_shows_only_for_keyboard_focus(reason, ring):
    pal = t.DARK
    b = Button("Secondary")
    other = Button("elsewhere")
    win = _host(b, other)
    win.activateWindow()
    other.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    b.setFocus(reason)
    QApplication.processEvents()
    assert b.hasFocus()
    assert (_accent_pixels_at_edge(b, pal.accent) >= 2) == ring


def test_focus_coming_back_keeps_how_it_came():
    b = Button("Secondary")
    other = Button("x")
    win = _host(b, other)
    win.activateWindow()
    other.setFocus(Qt.FocusReason.TabFocusReason)
    b.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    b.clearFocus()
    b.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
    QApplication.processEvents()
    assert _accent_pixels_at_edge(b, t.DARK.accent) >= 2


def test_an_empty_glyph_keeps_the_column_so_rows_line_up():
    with_glyph = ListRow("Mining op", glyph="✓")
    empty = ListRow("Cargo run", glyph="")
    none = ListRow("Quantanium")
    _host(with_glyph, empty, none)
    assert empty.glyph.isVisibleTo(empty) and not none.glyph.isVisibleTo(none)
    assert empty.primary.x() == with_glyph.primary.x()
    assert none.primary.x() < with_glyph.primary.x()
