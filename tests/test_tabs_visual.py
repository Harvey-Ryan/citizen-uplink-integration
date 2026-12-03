"""Visual regression for the overlay tab pages (docs/overlay-tabs/spec.md §4),
the tabs' twin of tests/test_ui_visual.py and drawn the same way: the real
drawer opened on each tab, its page fed a state from
tools/ui_audit/tab_fixtures.py, the font pinned to the bundled test copy of
Inter, and the page drawn over a game backdrop and compared with a baseline
PNG in tests/fixtures/visual/overlay_tabs/.

Which pictures are kept (only the ones that differ):

- every state of every tab in the Dark theme over space, and again in the
  Light theme over snow (the theme changes every colour), at scale 1;
- each tab's "ready" state over hangar in both themes (the backdrop only
  shows through the see-through parts);
- each tab's "ready" state and one write state (Loot picked, Jobs taken) at
  125 % and 150 % (1440p and 4K), both themes, so the scaled drawing is
  compared too.

Linux only, as test_ui_visual.py (baselines rendered by Qt's offscreen
platform on Ubuntu 24.04). Times are pinned to the fixtures' clock and the
process's time zone to UTC.

    UPDATE_UI_BASELINES=1 pytest tests/test_tabs_visual.py   # write new baselines
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

import pytest
from PyQt6.QtGui import QColor, QImage, QPainter, QPixmap

from src.utils.settings import AppSettings
from tests.test_ui_visual import FONTS, _compare, _settle, pinned_font  # noqa: F401
from tools.ui_audit import tab_fixtures as fx
from tools.ui_audit.contrast import GAME_BACKDROPS

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("english_ui"),
              pytest.mark.skipif(not sys.platform.startswith("linux"),
                                 reason="baselines are Linux-rendered (see test_ui_visual.py)"),
              pytest.mark.skipif(not (FONTS / "InterUITest-Regular.otf").exists(),
                                 reason="the bundled test fonts are missing")]

BASELINES = pathlib.Path(__file__).resolve().parent / "fixtures" / "visual" / "overlay_tabs"
SCALES = {"1440p": 1.25, "4k": 1.5}
WRITE_CASES = {"loot": "picked", "jobs": "taken"}

FULL = [(tab, case, theme, backdrop) for theme, backdrop in (("dark", "space"), ("light", "snow"))
        for tab, case, _ in fx.all_cases()]
HANGAR = [(tab, "ready", theme, "hangar") for theme in ("dark", "light") for tab in fx.TAB_ORDER]
SCALED = [(tab, case, theme, profile)
          for profile in SCALES for theme in ("dark", "light") for tab in fx.TAB_ORDER
          for case in ("ready", *([WRITE_CASES[tab]] if tab in WRITE_CASES else []))]


@pytest.fixture(scope="module", autouse=True)
def utc():
    """Clock text ("Offline: showing 20:00") in UTC, whatever the machine's zone."""
    saved = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    yield
    if saved is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = saved
    time.tzset()


@pytest.fixture(scope="module")
def drawers(qapp, pinned_font):  # noqa: F811
    """One drawer per theme, built when first asked for."""
    from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer

    built = {}

    def get(theme: str):
        if theme not in built:
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(AppSettings, "get_theme", staticmethod(lambda: theme))
                d = BlueprintDrawer()
                d.set_sections(list(SECTION_ICONS))
                d.show_docked()
            built[theme] = d
        return built[theme]

    yield get
    for d in built.values():
        d.close_drawer()
        d.hide()
        d.deleteLater()


def _page(drawer, tab: str, case: str):
    # open_section toggles: a second call on the open tab closes the drawer.
    if drawer.open_section_name() != tab:
        drawer.open_section(tab)
    assert drawer.open_section_name() == tab
    page = getattr(drawer, f"{tab}_page")
    fx.show(page, tab, case)
    _settle()
    return page


def _grab(drawer, backdrop: str, scale: float = 1.0) -> QImage:
    """The whole see-through drawer over *backdrop*, as the player sees it
    (a page drawn on its own would leave its scroll area's viewport out)."""
    pix = QPixmap(round(drawer.width() * scale), round(drawer.height() * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(QColor(GAME_BACKDROPS[backdrop]))
    painter = QPainter(pix)
    try:
        drawer.render(painter)
    finally:
        painter.end()
    image = pix.toImage().convertToFormat(QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(1.0)
    return image


def _check(drawers, theme, tab, case, backdrop, name, tmp_path, monkeypatch, scale=1.0):
    monkeypatch.setattr(AppSettings, "get_theme", staticmethod(lambda: theme))
    drawer = drawers(theme)
    page = _page(drawer, tab, case)
    try:
        _compare(name, _grab(drawer, backdrop, scale), tmp_path, BASELINES)
    finally:
        fx.reset(page)


@pytest.mark.parametrize("tab,case,theme,backdrop", FULL + HANGAR,
                         ids=[f"{t}-{c}-{th}-{b}" for t, c, th, b in FULL + HANGAR])
def test_tab_state(drawers, tab, case, theme, backdrop, tmp_path, monkeypatch):
    _check(drawers, theme, tab, case, backdrop, f"tab-{tab}-{case}-{theme}-{backdrop}", tmp_path,
           monkeypatch)


@pytest.mark.parametrize("tab,case,theme,profile", SCALED,
                         ids=[f"{t}-{c}-{th}-{p}" for t, c, th, p in SCALED])
def test_tab_state_scaled(drawers, tab, case, theme, profile, tmp_path, monkeypatch):
    backdrop = "space" if theme == "dark" else "snow"
    _check(drawers, theme, tab, case, backdrop, f"tab-{tab}-{case}-{theme}-{backdrop}-{profile}",
           tmp_path, monkeypatch, SCALES[profile])


def test_every_kept_picture_is_used():
    """No stale baseline left behind by a state that was renamed or removed."""
    names = {f"tab-{t}-{c}-{th}-{b}" for t, c, th, b in FULL + HANGAR}
    names |= {f"tab-{t}-{c}-{th}-{'space' if th == 'dark' else 'snow'}-{p}"
              for t, c, th, p in SCALED}
    kept = {p.stem for p in BASELINES.glob("*.png")}
    assert kept <= names, sorted(kept - names)


def test_states_differ_where_kept(qapp):
    """Control: the compared pictures are not all one picture (a page that
    failed to draw would make every comparison pass against itself)."""
    kept = sorted(BASELINES.glob("tab-loot-*-dark-space.png"))
    if len(kept) < 2:
        pytest.skip("no baselines yet")
    images = {p.stem: QImage(str(p)).convertToFormat(QImage.Format.Format_RGB32) for p in kept}
    ready = images["tab-loot-ready-dark-space"]
    others = [im for name, im in images.items() if name != "tab-loot-ready-dark-space"]
    assert all(im != ready for im in others)
