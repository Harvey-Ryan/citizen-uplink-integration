"""The redesign's tokens meet WCAG AA (docs/ui-redesign/03-spec.md §3.1).

Pure arithmetic on the token values: no Qt, runs everywhere.
"""
import pytest

from src.gui.ui import tokens as t
from tools.ui_audit.contrast import GAME_BACKDROPS, over, ratio

pytestmark = pytest.mark.unit

PALETTES = {"dark": t.DARK, "light": t.LIGHT, "asop": t.ASOP, "toad": t.TOAD,
            "drake": t.DRAKE, "origin": t.ORIGIN, "rsi": t.RSI, "aegis": t.AEGIS,
            "anvil": t.ANVIL, "misc": t.MISC}
# The palettes the overlay can be drawn in over the game: every dark one.
OVERLAY_PALETTES = {name: p for name, p in PALETTES.items() if p not in t.LIGHT_PALETTES}
SURFACES = ("bg", "surface", "surface_raised")


@pytest.mark.parametrize("name", PALETTES)
@pytest.mark.parametrize("surface", SURFACES)
@pytest.mark.parametrize("fg", ("text", "text_muted", "accent"))
def test_text_on_every_surface_meets_aa(name, surface, fg):
    p = PALETTES[name]
    assert ratio(getattr(p, fg), getattr(p, surface)) >= 4.5


@pytest.mark.parametrize("name", PALETTES)
def test_text_on_accent_meets_aa(name):
    p = PALETTES[name]
    assert ratio(p.on_accent, p.accent) >= 4.5


@pytest.mark.parametrize("name", PALETTES)
@pytest.mark.parametrize("surface", SURFACES)
def test_control_outlines_and_focus_ring_meet_non_text_contrast(name, surface):
    p = PALETTES[name]
    assert ratio(p.border_strong, getattr(p, surface)) >= 3.0
    assert ratio(p.accent, getattr(p, surface)) >= 3.0


@pytest.mark.parametrize("name", OVERLAY_PALETTES)
@pytest.mark.parametrize("backdrop", GAME_BACKDROPS)
@pytest.mark.parametrize("fg", ("text", "text_muted", "accent"))
def test_overlay_text_meets_aa_over_the_game(name, backdrop, fg):
    p = OVERLAY_PALETTES[name]
    bg = over(p.surface, t.OVERLAY_ALPHA, GAME_BACKDROPS[backdrop])
    assert ratio(getattr(p, fg), bg) >= 4.5


def test_every_palette_is_checked():
    """A palette a theme can pick is in the contrast checks above."""
    assert set(t.THEME_PALETTES.values()) <= set(PALETTES.values())


def test_the_toad_look_is_near_square_and_the_redesign_keeps_its_corners():
    assert t.radii(t.TOAD) == (2, 3)
    assert t.radii(t.DARK) == (t.RADIUS_SM, t.RADIUS_MD)
    assert t.font_families(t.DARK) == t.FONT_FAMILIES


def test_no_text_below_the_minimum():
    assert min(s.px for s in t.TYPE_SCALE.values()) >= t.MIN_TEXT_PX == 13


def test_targets_meet_wcag_2_5_8():
    assert t.MIN_TARGET >= 24 and t.BUTTON_H >= t.MIN_TARGET
    assert min(t.ROW_H.values()) >= t.MIN_TARGET
