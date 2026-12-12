"""Toad's page follows the app's theme without its files being edited."""

import re

import pytest

from src.gui import theme as app_theme
from src.uplink.web import page_host
from src.uplink.web import page_theme as T

FOLDER = page_host.page_folder()
INDEX = (FOLDER / "index.html").read_text(encoding="utf-8")
READ = T.css_reader(FOLDER)
GREEN = re.compile(r"#8fd14f|143\s*,\s*209\s*,\s*79", re.I)


@pytest.mark.parametrize("name", ["toad", "light", "dark", "scle", "odw"])
def test_toad_and_the_older_themes_serve_the_page_untouched(name):
    assert T.themed_page(INDEX, name, READ) == INDEX


def test_every_page_theme_is_an_app_theme_and_every_maker_has_one():
    assert set(T.PAGE_COLOURS) <= set(app_theme.AVAILABLE_THEMES)
    assert set(app_theme.MAKER_THEMES) | {"asop"} == set(T.PAGE_COLOURS)


@pytest.mark.parametrize("name", sorted(T.PAGE_COLOURS))
def test_a_maker_theme_inlines_every_stylesheet_recoloured(name):
    linked = re.findall(r'<link rel="stylesheet" href="([a-z0-9_-]+\.css)">', INDEX)
    assert linked, "index.html links its stylesheets"
    page = T.themed_page(INDEX, name, READ)
    assert '<link rel="stylesheet"' not in page
    for css in linked:
        assert f'data-css="{css}"' in page
    body = page.replace(T.STATE_RULE, "")
    assert not GREEN.search(body), "Toad's green is left only for states"
    assert T.STATE_RULE in page
    # The page's CSP allows inline styles, which the inlined sheets need.
    assert re.search(r"style-src[^;]*'unsafe-inline'", INDEX)


def test_status_colours_black_white_and_the_allies_blue_stay():
    r = T.Recolour(*T.PAGE_COLOURS["drake"])
    for c in ("#f2b134", "#ff3b30", "#5aa9ff", "#000000", "#ffffff", "#74848f00"[:7]):
        if r.family(T._rgb(c)) is None:
            assert r.css(c) == c
    assert r.family(T._rgb("#f2b134")) is None
    assert r.family(T._rgb("#ff3b30")) is None
    assert r.family(T._rgb("#5aa9ff")) is None


def test_the_green_and_navy_land_on_the_themes_colours():
    accent, base = T.PAGE_COLOURS["asop"]
    r = T.Recolour(accent, base)
    assert r.css("#8fd14f") == accent.lower()
    assert r.css("#06121f") == base.lower()
    # rgba keeps its alpha; shorthand hex is read too.
    assert r.css("rgba(143,209,79,.30)") == "rgba(204,156,34,.30)"
    assert r.css("rgb(6, 18, 31)") == "rgb(24,24,24)"


def test_stylesheets_are_read_once_per_theme():
    reads = []

    def read(name):
        reads.append(name)
        return READ(name)

    cache = {}
    T.themed_page(INDEX, "rsi", read, cache)
    first = len(reads)
    T.themed_page(INDEX, "rsi", read, cache)
    assert len(reads) == first
