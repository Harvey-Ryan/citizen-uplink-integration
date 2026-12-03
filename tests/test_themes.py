"""The app's themes: ASOP is the default, and every theme has an entry in
every per-theme table, so a new theme cannot leave one out."""

import pytest

from src.gui import theme
from src.gui.ui import tokens

_TABLES = ("_SECONDARY_TEXT_COLORS", "_BUTTON_COLORS", "_TITLE_COLORS", "_TAGLINE_COLORS",
           "_PROGRESS_GROOVE_COLORS", "_PROGRESS_CHUNK_COLORS")


def test_asop_is_the_default_and_the_four_older_themes_stay():
    assert theme.DEFAULT_THEME == theme.THEME_ASOP == "asop"
    assert set(theme.AVAILABLE_THEMES) == {"asop", "scle", "light", "dark", "odw"}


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
    # The themes with no palette of their own keep the Dark one, as before.
    for name in ("dark", "scle", "odw", "unknown"):
        assert tokens.palette_for_theme(name) is tokens.DARK


def test_the_picker_offers_every_theme_once_asop_first():
    from src.gui import config_tab
    themes = [t for _key, t in config_tab._THEME_CHOICES]
    assert themes[0] == theme.THEME_ASOP
    assert sorted(themes) == sorted(theme.AVAILABLE_THEMES)
