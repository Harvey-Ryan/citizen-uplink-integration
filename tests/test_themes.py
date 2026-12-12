"""The app's themes: Toad Uplink is the default, the ship makers wear its
look, and every theme has an entry in every per-theme table, so a new theme
cannot leave one out."""

from pathlib import Path

import pytest

from src.gui import theme
from src.gui.ui import tokens

_TABLES = ("_SECONDARY_TEXT_COLORS", "_BUTTON_COLORS", "_TITLE_COLORS", "_TAGLINE_COLORS",
           "_PROGRESS_GROOVE_COLORS", "_PROGRESS_CHUNK_COLORS")


def test_toad_is_the_default_and_the_older_themes_stay():
    assert theme.DEFAULT_THEME == theme.THEME_TOAD == "toad"
    assert set(theme.AVAILABLE_THEMES) == {
        "toad", "drake", "origin", "rsi", "aegis", "anvil", "misc",
        "asop", "light", "dark"}


def test_the_toad_palette_is_the_pages_navy_and_green(qapp):
    """Toad Uplink's page colours (src/uplink/web/app.css)."""
    from PyQt6.QtGui import QPalette
    css = (Path(__file__).parents[1] / "src/uplink/web/app.css").read_text(encoding="utf-8")
    assert "--mint: #8fd14f" in css and "background: #06121f" in css
    p = theme._palette_for(theme.THEME_TOAD)
    assert p.color(QPalette.ColorRole.Window).name() == "#06121f"
    assert p.color(QPalette.ColorRole.Highlight).name() == "#8fd14f"
    assert tokens.TOAD.fonts[0] == "Bahnschrift"


@pytest.mark.parametrize("name", ["toad", "drake", "origin", "rsi", "aegis", "anvil", "misc"])
def test_every_toad_look_theme_uses_its_tokens(qapp, name):
    from PyQt6.QtGui import QPalette
    pal = tokens.palette_for_theme(name)
    assert pal.toad_look
    p = theme._palette_for(name)
    assert p.color(QPalette.ColorRole.Window).name() == pal.bg.lower()
    assert theme._TITLE_COLORS[name] == pal.accent


def test_the_toad_look_brings_its_font_and_the_others_put_the_old_one_back(qapp):
    from PyQt6.QtGui import QFont
    stock = QFont(qapp.font())
    # The font step alone: apply_theme would leave its style on the run's app.
    theme._apply_font(qapp, "drake")
    assert qapp.font().families()[0] == "Bahnschrift"
    theme._apply_font(qapp, "dark")
    assert qapp.font() == stock


def test_tabs_get_room_for_the_tails_of_g_and_q_in_toads_font(qapp, monkeypatch):
    """Bahnschrift's descent comes out short in Fusion's tab size: "Loq", "Leqal"."""
    from PyQt6.QtWidgets import QTabBar

    # (on the proxy alone: setting the app's style again on a live app can crash Qt)
    style = theme._SmartCitizenProxyStyle("Fusion")

    def tab_height(extra):
        monkeypatch.setattr(theme, "_tab_extra_px", extra)
        bar = QTabBar()
        bar.setStyle(style)
        bar.addTab("Log")
        try:
            return bar.sizeHint().height()
        finally:
            bar.deleteLater()

    assert tab_height(theme._TOAD_TAB_EXTRA_PX) == tab_height(0) + theme._TOAD_TAB_EXTRA_PX
    stock = theme._tab_extra_px
    try:
        theme._apply_font(qapp, "drake")
        assert theme._tab_extra_px == theme._TOAD_TAB_EXTRA_PX
        theme._apply_font(qapp, "dark")
        assert theme._tab_extra_px == 0
    finally:
        monkeypatch.setattr(theme, "_tab_extra_px", stock)


@pytest.mark.parametrize("table", _TABLES)
def test_every_theme_is_in_every_table(table):
    assert set(getattr(theme, table)) == set(theme.AVAILABLE_THEMES)


def test_every_theme_has_every_button_role():
    roles = set(theme._BUTTON_COLORS[theme.THEME_LIGHT])
    for name in theme.AVAILABLE_THEMES:
        assert set(theme._BUTTON_COLORS[name]) == roles, name


def test_the_asop_palette_is_the_websites_charcoal_and_gold(qapp):
    from PyQt6.QtGui import QPalette
    p = theme._palette_for(theme.THEME_ASOP)
    assert p.color(QPalette.ColorRole.Window).name() == "#181818"
    assert p.color(QPalette.ColorRole.Highlight).name() == "#b98a13"
    assert tokens.ASOP.bg == "#181818" and tokens.ASOP.surface == "#212121"


def test_the_new_screens_follow_the_theme():
    assert tokens.palette_for_theme("asop") is tokens.ASOP
    assert tokens.palette_for_theme("light") is tokens.LIGHT
    assert tokens.palette_for_theme("toad") is tokens.TOAD
    assert tokens.palette_for_theme("origin") is tokens.ORIGIN
    # The themes with no palette of their own keep the Dark one, as before.
    for name in ("dark", "unknown"):
        assert tokens.palette_for_theme(name) is tokens.DARK


def test_the_picker_offers_every_theme_once_toad_first():
    from src.gui import config_tab
    themes = [t for _key, t in config_tab._THEME_CHOICES]
    assert themes[:7] == ["toad", "drake", "origin", "rsi", "aegis", "anvil", "misc"]
    assert sorted(themes) == sorted(theme.AVAILABLE_THEMES)
