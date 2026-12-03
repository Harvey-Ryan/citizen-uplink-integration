"""Visual regression for the redesign's fixture-driven states (the
substitute for Playwright's toHaveScreenshot): every Login state, every Home
state of spec §5 and the drawer's Home section over a game backdrop, each
drawn at a fixed size at device pixel ratio 1 with the font pinned to a
bundled copy of Inter (tests/fixtures/fonts/, renamed so an installed Inter
of another version can't take its place), and compared with a baseline PNG in tests/fixtures/ui_baselines/.

The baselines are rendered on Linux by Qt's offscreen platform (the CI job
in .github/workflows/ui-evidence.yml runs on ubuntu 24.04, the release they
were drawn on: Qt rasterises text with the system FreeType, so a newer
release means new baselines). Windows draws text
differently, so this test runs on Linux only; the Windows job of that
workflow captures screenshots for people to look at instead.

    UPDATE_UI_BASELINES=1 pytest tests/test_ui_visual.py   # write new baselines

A failure writes the new picture and a diff (changed pixels in magenta over
a faded copy of the baseline) to $UI_DIFF_DIR, or to the test's tmp folder,
and names both.
"""
from __future__ import annotations

import os
import pathlib
import sys

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from src.gui.ui import qss
from src.gui.ui import tokens as t
from src.utils.settings import AppSettings
from tools.ui_audit import home_fixtures as fx
from tools.ui_audit.contrast import GAME_BACKDROPS

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui"),
              pytest.mark.skipif(not sys.platform.startswith("linux"),
                                 reason="baselines are Linux-rendered (see the docstring)")]

BASELINES = pathlib.Path(__file__).resolve().parent / "fixtures" / "ui_baselines"
FONTS = pathlib.Path(__file__).resolve().parent / "fixtures" / "fonts"
TEST_FAMILY = "Inter UI Test"
# The few symbols Inter lacks (the state glyphs ⏱ ⏻ ▣ and the like), so
# they too come from the fixture and not from whatever fallback font a
# machine has: a subset of GNU Unifont (OFL 1.1), renamed.
SYMBOL_FAMILY = "UI Test Symbols"
UPDATE = os.environ.get("UPDATE_UI_BASELINES") == "1"
PAGE_SIZE = (960, 720)
# A channel may differ by this much (anti-aliasing), and this share of the
# pixels by more (a glyph's edge moving a pixel) before a picture fails.
CHANNEL_TOLERANCE = 40
PIXEL_SHARE = 0.003

LOGIN = [(case, "dark") for case in fx.LOGIN_CASES] + [("idle", "light")]
HOME = [(case, "dark") for case in fx.HOME_CASES] + [("officer-t5", "light")]
DRAWER = [(case, "dark") for case in ("officer-t5", "partial-t3", "lower-rank-t2", "loading",
                                      "empty", "error", "stale", "needs-scope",
                                      "discord-busy", "signed-out", "expired")] + \
         [("officer-t5", "light")]


@pytest.fixture(scope="module", autouse=True)
def pinned_font(qapp):
    """The bundled test font for every family the tokens and the app ask
    for, whatever the machine has installed, and as the app font.

    tests/fixtures/fonts/ holds Inter 4.0 renamed to "Inter UI Test", so no
    system font can stand in for it: an installed Inter of another version
    (Ubuntu's fonts-inter is 4.1) draws glyphs differently enough to fail
    every picture.

    The design-system sheet names its families in order, and Qt only
    consults a substitution when a family is missing, so an installed
    "Inter" would still win over one. The token stack itself is pointed at
    the test family for the module instead (the sheet reads it each time it
    is built), and the substitutions cover anything else that names a
    family. test_the_test_font_is_what_draws checks it took."""
    for name in ("InterUITest-Regular.otf", "InterUITest-SemiBold.otf", "UITestSymbols-Regular.otf"):
        if QFontDatabase.addApplicationFont(str(FONTS / name)) < 0:
            pytest.fail(f"could not load {FONTS / name}")
    asked = list(t.FONT_FAMILIES)
    for family in asked:
        QFont.insertSubstitution(family, TEST_FAMILY)
    patch = pytest.MonkeyPatch()
    patch.setattr(t, "FONT_FAMILIES", (TEST_FAMILY, SYMBOL_FAMILY))
    saved = QApplication.font()
    font = QFont(TEST_FAMILY)
    font.setFamilies([TEST_FAMILY, SYMBOL_FAMILY])
    font.setPixelSize(13)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    QApplication.setFont(font)
    yield
    QApplication.setFont(saved)
    patch.undo()
    for family in asked:
        QFont.removeSubstitutions(family)


def _settle():
    for _ in range(4):
        QApplication.processEvents()


def _page(view: QWidget, theme: str) -> QWidget:
    """*view* in a page frame with the design-system sheet, as the shell
    hosts it."""
    frame = QWidget()
    frame.setObjectName("uiPage")
    frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    frame.setStyleSheet(qss.stylesheet(t.palette_for_theme(theme)))
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(view)
    frame.resize(*PAGE_SIZE)
    frame.show()
    _settle()
    return frame


def _grab(widget: QWidget, backdrop: str | None = None) -> QImage:
    pix = QPixmap(widget.size())
    pix.fill(QColor(GAME_BACKDROPS[backdrop]) if backdrop else Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    widget.render(painter)
    painter.end()
    return pix.toImage().convertToFormat(QImage.Format.Format_RGB32)


def _array(image: QImage):
    np = pytest.importorskip("numpy")
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    ptr = image.constBits()
    ptr.setsize(image.sizeInBytes())
    rows = np.frombuffer(ptr, np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4)[:, :, :3].copy()


def _diff(base: QImage, new: QImage) -> tuple[int, QImage]:
    """(pixels beyond the tolerance, a picture of them: magenta over a faded
    copy of the baseline)."""
    np = pytest.importorskip("numpy")
    a, b = _array(base).astype(np.int16), _array(new).astype(np.int16)
    bad = np.abs(a - b).max(axis=2) > CHANNEL_TOLERANCE
    faded = (a.mean(axis=2) // 2 + 128).astype(np.uint8)
    pic = np.dstack([faded, faded, faded, np.full_like(faded, 255)])  # BGRA
    pic[bad] = (255, 0, 255, 255)
    pic = np.ascontiguousarray(pic)
    out = QImage(pic.data, pic.shape[1], pic.shape[0], pic.shape[1] * 4,
                 QImage.Format.Format_RGB32).copy()
    return int(bad.sum()), out


def _compare(name: str, image: QImage, tmp_path, baselines: pathlib.Path | None = None) -> None:
    """*image* against baselines/<name>.png (BASELINES by default)."""
    baselines = baselines or BASELINES
    path = baselines / f"{name}.png"
    if UPDATE:
        baselines.mkdir(parents=True, exist_ok=True)
        assert image.save(str(path))
        return
    assert path.exists(), f"no baseline {path.name}: run with UPDATE_UI_BASELINES=1"
    base = QImage(str(path)).convertToFormat(QImage.Format.Format_RGB32)
    out = pathlib.Path(os.environ.get("UI_DIFF_DIR") or tmp_path)
    if base.size() != image.size():
        out.mkdir(parents=True, exist_ok=True)
        image.save(str(out / f"{name}-new.png"))
        pytest.fail(f"{name}: size {image.width()}x{image.height()}, baseline "
                    f"{base.width()}x{base.height()} (new picture in {out})")
    bad, picture = _diff(base, image)
    allowed = int(base.width() * base.height() * PIXEL_SHARE)
    if bad > allowed:
        out.mkdir(parents=True, exist_ok=True)
        image.save(str(out / f"{name}-new.png"))
        picture.save(str(out / f"{name}-diff.png"))
        pytest.fail(f"{name}: {bad} pixels differ (at most {allowed}); "
                    f"{name}-new.png and {name}-diff.png in {out}")


@pytest.mark.parametrize("case,theme", LOGIN, ids=[f"{c}-{th}" for c, th in LOGIN])
def test_login(qapp, case, theme, tmp_path):
    from src.gui.login_view import LoginView

    view = LoginView(theme)
    frame = _page(view, theme)
    fx.show_login(view, case)
    view.clearFocus()  # a focus ring would depend on what had focus before
    _settle()
    try:
        _compare(f"login-{case}-{theme}", _grab(frame), tmp_path)
    finally:
        frame.hide()
        frame.deleteLater()


@pytest.mark.parametrize("case,theme", HOME, ids=[f"{c}-{th}" for c, th in HOME])
def test_home(qapp, case, theme, tmp_path):
    from src.gui.home_view import HomeView

    view = HomeView("comfortable", in_overlay=False)
    frame = _page(view, theme)
    view.set_model(fx.home_model(case, "comfortable"))
    _settle()
    try:
        _compare(f"home-{case}-{theme}", _grab(frame), tmp_path)
    finally:
        frame.hide()
        frame.deleteLater()


@pytest.mark.parametrize("case,theme", DRAWER, ids=[f"{c}-{th}" for c, th in DRAWER])
def test_drawer_home(qapp, case, theme, tmp_path, monkeypatch):
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer

    monkeypatch.setattr(AppSettings, "get_theme", staticmethod(lambda: theme))
    d = BlueprintDrawer()
    d.set_sections(list(SECTION_ICONS))
    d.show_docked()
    d.open_section("home")
    d.home_page.set_model(fx.home_model(case, "compact"))
    _settle()
    try:
        # The drawer's size follows the screen; only its Home page is compared.
        page = d.home_page
        page.resize(page.width(), 640)
        _settle()
        _compare(f"drawer-home-{case}-{theme}", _grab(page, "space"), tmp_path)
    finally:
        d.close_drawer()
        d.hide()
        d.deleteLater()


def test_the_test_font_is_what_draws(qapp):
    """Every visible widget of a Login and a Home page resolves to the
    bundled family, at both weights the type scale uses."""
    from src.gui.home_view import HomeView
    from src.gui.login_view import LoginView

    login = LoginView("dark")
    home = HomeView("comfortable", in_overlay=False)
    seen = set()
    for view, show in ((login, lambda: fx.show_login(login, "idle")),
                       (home, lambda: home.set_model(fx.home_model("officer-t5", "comfortable")))):
        frame = _page(view, "dark")
        show()
        _settle()
        try:
            for w in [frame, *frame.findChildren(QWidget)]:
                if w.isVisible():
                    info = w.fontInfo()
                    assert info.family() == TEST_FAMILY, (w.objectName(), info.family())
                    seen.add(info.weight())
        finally:
            frame.hide()
            frame.deleteLater()
    assert {400, 600} <= seen


def test_the_comparison_finds_a_change(tmp_path, monkeypatch):
    """Control: a picture with a 50x20 patch changed fails and writes its
    diff; the same picture passes."""
    base = QImage(200, 100, QImage.Format.Format_RGB32)
    base.fill(QColor("#151a21"))
    new = base.copy()
    for y in range(10, 30):
        for x in range(10, 60):
            new.setPixelColor(x, y, QColor("#e6edf3"))
    nudged = base.copy()
    nudged.setPixelColor(5, 5, QColor("#1d222a"))  # within the channel tolerance
    assert _diff(base, new)[0] == 20 * 50
    assert _diff(base, nudged)[0] == 0
    folder = tmp_path / "baselines"
    folder.mkdir()
    base.save(str(folder / "control.png"))
    # This module's own globals, whatever name pytest imported it under.
    monkeypatch.setitem(_compare.__globals__, "BASELINES", folder)
    monkeypatch.setitem(_compare.__globals__, "UPDATE", False)
    monkeypatch.delenv("UI_DIFF_DIR", raising=False)
    with pytest.raises(pytest.fail.Exception, match="pixels differ"):
        _compare("control", new, tmp_path)
    assert (tmp_path / "control-diff.png").exists()
    _compare("control", base, tmp_path)
