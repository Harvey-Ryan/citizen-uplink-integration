"""The a11y check (tools/ui_audit/a11y_audit.py, the axe-core substitute) on
the live redesign: every Login state, every Home state of spec §5 and the
Account page in the real MainWindow, and the drawer's Home section. No
serious finding is allowed on a new screen (spec §7 "Verify"); the Tools
tabs are pre-existing and reported by the evidence run, not asserted here.

The rules are tested on their own first, on hand-made manifest rows, so a
rule that stopped finding anything would fail here too.
"""
import pytest
from PyQt6.QtWidgets import QApplication

from src.utils.settings import AppSettings
from tools.ui_audit import a11y_audit as a11y
from tools.ui_audit import home_fixtures as fx

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui")]


def _row(**kw):
    row = dict(cls="Button", name="uiButton", accessibleName="", toolTip="", text="",
               focus="StrongFocus", enabled=True, w=120, h=36, font_px=15, x=0, y=0,
               a11y_name="Go", a11y_source="text", a11y_role="button", region=0,
               area="new", scroll_box=None)
    row.update(kw)
    return row


def _rules(widgets, chain=None, area="new"):
    cap = {"name": "t", "area": area, "widgets": widgets}
    if chain is not None:
        cap["focus_chain"] = chain
    return sorted({(f["rule"], f["impact"]) for f in a11y.audit_capture(cap)})


# ── The rules find what they are for ────────────────────────────────────────

def test_rules_find_each_problem():
    group = _row(cls="QWidget", name="", a11y_name="", a11y_role="group", w=800, h=600,
                 focus="NoFocus")
    assert _rules([group, _row(a11y_name="", a11y_source="")]) == [("name", "serious")]
    assert _rules([group, _row(a11y_source="tooltip")]) == [("name-tooltip", "moderate")]
    assert _rules([group, _row(focus="NoFocus")]) == [("focusable", "serious")]
    assert _rules([group, _row(h=20)]) == [("target-size", "serious")]
    assert _rules([group, _row(h=28)]) == [("target-size", "moderate")]
    assert _rules([group, _row(cls="QLabel", a11y_role="text", text="x", font_px=11)]) == [
        ("text-size", "moderate")]
    assert _rules([group, _row(), _row(y=50)]) == [("duplicate-name", "minor")]
    overlay = [dict(group, area="overlay"), _row(area="overlay")]
    assert _rules(overlay, area="overlay") == [("overlay-focus", "serious")]
    bar = _row(cls="QScrollBar", a11y_role="scrollbar", a11y_name="", w=14, h=300,
               focus="NoFocus", scroll_box=[0, 0, 400, 300])
    assert _rules([group, bar]) == [("scrollable-region", "serious")]
    assert _rules([group, bar, _row(x=10, y=10)]) == []


def test_focus_order_against_reading_order():
    group = _row(cls="QWidget", a11y_role="group", w=800, h=600)
    top = _row(a11y_name="A", y=10)
    below = _row(a11y_name="B", y=100)
    assert _rules([group, top, below], chain=[1, 2]) == []
    assert _rules([group, top, below], chain=[2, 1]) == [("focus-order", "serious")]
    # Columns: the top of the next column is not "back up".
    right = _row(a11y_name="C", x=400, y=10, region=4)
    col = _row(cls="Panel", name="uiPanel", a11y_role="group", x=380, y=0, w=300, h=500,
               region=None)
    assert _rules([group, top, below, col, right], chain=[1, 2, 4]) == []


# ── The real window ─────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def window(qapp, tmp_path_factory):
    from tests.gui_window import build_main_window, retire_main_window

    tmp = tmp_path_factory.mktemp("ui_a11y")
    with pytest.MonkeyPatch.context() as patch:
        win = build_main_window(tmp, patch, AppSettings.UI_MODE_ADVANCED)
        feed = win._home_feed()
        feed._closed = True  # fixture models only: no polling, no network
        feed._timer.stop()
        win.resize(1280, 860)
        win.show()
        qapp.processEvents()
        yield win
        retire_main_window(win)


def _settle():
    for _ in range(4):
        QApplication.processEvents()


def _serious_new(window, overlay=False):
    shell = window._shell
    roots = [shell.rail, *(f for k, f in shell._frames.items() if k != "tools")]
    widgets, chain = a11y.snapshot(window, roots, "new", "tools")
    found = a11y.audit_capture({"name": "live", "area": "new", "widgets": widgets,
                                "focus_chain": chain})
    return [f for f in found if f["impact"] == "serious" and f["area"] == "new"]


@pytest.mark.parametrize("case", list(fx.LOGIN_CASES))
def test_login_states_have_no_serious_finding(window, case):
    window._asop_account = None
    window._show_page("login")
    fx.show_login(window._login_view, case)
    _settle()
    assert _serious_new(window) == []


@pytest.mark.parametrize("case", list(fx.HOME_CASES))
def test_home_states_have_no_serious_finding(window, case):
    window._asop_account = fx.account()
    window._show_page("home")
    window._home_views[0].set_model(fx.home_model(case))
    _settle()
    assert _serious_new(window) == []


@pytest.mark.parametrize("case", list(fx.ACCOUNT_CASES))
def test_account_has_no_serious_finding(window, case):
    window._asop_account = fx.account()
    window._show_page("account")
    fx.show_account(window._account_view, case)
    _settle()
    assert _serious_new(window) == []


def test_home_collapsed_rail_has_no_serious_finding(window):
    # The rail collapses only down the side; Toad's look (the default) puts
    # it across the top, where it never does.
    window._shell.apply_theme("dark")
    window._asop_account = fx.account()
    window._show_page("home")
    window._home_views[0].set_model(fx.home_model("officer-t5"))
    window.resize(1100, 860)
    _settle()
    try:
        assert not window._shell.is_labelled()
        assert _serious_new(window) == []
    finally:
        window._shell.apply_theme(AppSettings.get_theme())
        window.resize(1280, 860)
        _settle()


@pytest.mark.parametrize("case", list(fx.HOME_CASES))
def test_drawer_home_has_no_serious_finding(qapp, case):
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer

    d = BlueprintDrawer()
    d.set_sections(list(SECTION_ICONS))
    d.show_docked()
    d.open_section("home")
    d.home_page.set_model(fx.home_model(case, "compact"))
    _settle()
    widgets, chain = a11y.snapshot(d, [d.home_page], "overlay", "overlay-chrome")
    found = a11y.audit_capture({"name": "drawer", "area": "overlay", "widgets": widgets,
                                "focus_chain": chain})
    d.close_drawer()
    d.hide()
    d.deleteLater()
    assert [f for f in found if f["impact"] == "serious" and f["area"] == "overlay"] == []



# ── The contrast measure (tools/ui_audit/contrast_audit.py) ─────────────────

def test_contrast_measure_reads_text_on_its_background():
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from tools.ui_audit import contrast_audit as ca

    img = np.zeros((20, 60, 3), dtype=np.uint8)
    img[:] = (0x15, 0x1a, 0x21)            # background, the commonest colour
    img[8:12, 10:40] = (0x77, 0x77, 0x77)  # a grey "glyph stem"
    fg, bg, r = ca.measure(img, (0, 0, 60, 20))
    assert (fg, bg) == ("#777777", "#151a21")
    assert 3.5 < r < 4.5                   # a failing pair is reported as one
    widget = {"cls": "QLabel", "text": "x", "font_px": 15, "x": 0, "y": 0, "w": 60, "h": 20,
              "a11y_role": "text", "area": "new"}
    rows, hidden = ca.audit_capture({"widgets": [widget]}, None, 1.0, img=img)
    assert [row["pass"] for row in rows] == [False] and hidden == 0
    # Scrolled out of its viewport: not measured at all.
    rows, hidden = ca.audit_capture({"widgets": [dict(widget, visible=None)]}, None, 1.0, img=img)
    assert rows == [] and hidden == 1
