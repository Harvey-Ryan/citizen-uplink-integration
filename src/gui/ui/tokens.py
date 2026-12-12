"""Design tokens: the only place new UI code gets a colour, size or font.

Spec: docs/ui-redesign/03-spec.md §3. Contrast for every pair is pinned by
tests/test_ui_tokens.py; change a value here and that test tells you whether
it still meets WCAG AA (including the overlay over a sunlit game scene).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    bg: str
    surface: str
    surface_raised: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    accent: str
    on_accent: str
    # The Toad Uplink look (Toad and the ship makers): its font, near-square
    # corners and upper-case rail labels. Empty / False = the redesign's own.
    fonts: tuple = ()
    toad_look: bool = False


DARK = Palette(
    bg="#0E1116",
    surface="#151A21",
    surface_raised="#1C222B",
    border="#2B3440",
    border_strong="#6B7685",
    text="#E9EDF2",
    text_muted="#A9B3C1",
    accent="#6CB6FF",
    on_accent="#0B1220",
)

LIGHT = Palette(
    bg="#F6F7F9",
    surface="#FFFFFF",
    surface_raised="#EEF1F4",
    border="#D5DBE2",
    border_strong="#7A8491",
    text="#14181F",
    text_muted="#4D5866",
    accent="#0B63C4",
    on_accent="#FFFFFF",
)

# The ASOP website's charcoal and gold (asop.f919.org: #181818, #212121,
# #B98A13), with text, outlines and the accent lifted to meet the same contrast rules.
ASOP = Palette(
    bg="#181818",
    surface="#212121",
    surface_raised="#2A2A2A",
    border="#333333",
    border_strong="#7A7A7A",
    text="#E8E6E1",
    text_muted="#ADA9A0",
    # The website's #B98A13 lifted a little: over a snow scene the
    # overlay needs 4.5:1, which #B98A13 misses (3.9).
    accent="#CC9C22",
    on_accent="#141414",
)

# ── The Toad Uplink look ────────────────────────────────────────────────────
# Toad Uplink's own page (src/uplink/web/app.css): navy window, slate-navy
# panels, toad green for the chrome, Bahnschrift. The default theme. The ship
# makers below are the same look in the colours of ASOP's loadout page
# (ASOP_Terminal apps/web/src/pages/tools/tools.css), muted text and accents
# lifted where the contrast rules asked for it. Origin is light, like there.
TOAD_FONTS = ("Bahnschrift", "Segoe UI", "sans-serif")
_TOAD_LOOK = {"fonts": TOAD_FONTS, "toad_look": True}

TOAD = Palette(
    bg="#06121F", surface="#0B1A27", surface_raised="#112332",
    border="#2A4632", border_strong="#5F8A48",
    text="#C4D0DA", text_muted="#9FB0BD", accent="#8FD14F", on_accent="#06121F",
    **_TOAD_LOOK,
)
DRAKE = Palette(
    bg="#15110D", surface="#211A14", surface_raised="#2A2119",
    border="#3B2F24", border_strong="#8A7764",
    text="#E8DCCD", text_muted="#A8978A", accent="#FF8A1F", on_accent="#15110D",
    **_TOAD_LOOK,
)
ORIGIN = Palette(
    bg="#F3F4F2", surface="#FFFFFF", surface_raised="#E6E8E5",
    border="#D3D6D2", border_strong="#7D858A",
    text="#2A2F33", text_muted="#545C62", accent="#1A6E66", on_accent="#FFFFFF",
    **_TOAD_LOOK,
)
RSI = Palette(
    bg="#0B111C", surface="#121B2A", surface_raised="#182334",
    border="#1F2B40", border_strong="#5E7290",
    text="#D3DEEC", text_muted="#8A9BB3", accent="#5CB0FF", on_accent="#0B111C",
    **_TOAD_LOOK,
)
AEGIS = Palette(
    bg="#121417", surface="#1A1D21", surface_raised="#22262B",
    border="#2D3238", border_strong="#737C86",
    text="#DDE2E7", text_muted="#979FA8", accent="#F5776F", on_accent="#121417",
    **_TOAD_LOOK,
)
ANVIL = Palette(
    bg="#0F130F", surface="#161C16", surface_raised="#1D251D",
    border="#283128", border_strong="#6B7967",
    text="#D6DFD2", text_muted="#939F8F", accent="#9AD25A", on_accent="#0F130F",
    **_TOAD_LOOK,
)
MISC = Palette(
    bg="#0E1415", surface="#141C1D", surface_raised="#1A2526",
    border="#243234", border_strong="#668082",
    text="#D2E2E2", text_muted="#8CA0A1", accent="#3CC9C1", on_accent="#0E1415",
    **_TOAD_LOOK,
)
# Light palettes: never drawn over the game (the overlay check skips them).
LIGHT_PALETTES = (LIGHT, ORIGIN)


def radii(p: Palette) -> tuple:
    """(small, medium) corner radius for *p*: Toad's look is near-square."""
    return (2, 3) if p.toad_look else (RADIUS_SM, RADIUS_MD)


def font_families(p: Palette) -> tuple:
    return p.fonts or FONT_FAMILIES


# Overlay surfaces are `surface` at this opacity over the game (spec §3.1).
OVERLAY_ALPHA = 0.90

# Each app theme (src/gui/theme.py) to its palette. A theme with no palette
# of its own (SCLE, ODW, Dark) draws the new screens in Dark. A new theme
# with its own palette adds one line here.
THEME_PALETTES = {"light": LIGHT, "dark": DARK, "asop": ASOP, "toad": TOAD,
                  "drake": DRAKE, "origin": ORIGIN, "rsi": RSI, "aegis": AEGIS,
                  "anvil": ANVIL, "misc": MISC}


def palette_for_theme(theme: str) -> Palette:
    """The palette the new screens and the overlay use for an app theme."""
    return THEME_PALETTES.get(theme, DARK)


# ── Type (px, logical) ──────────────────────────────────────────────────────
FONT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI", "Inter", "sans-serif")


@dataclass(frozen=True)
class TypeStyle:
    px: int
    weight: int  # 400 regular, 600 semibold


CAPTION = TypeStyle(13, 400)
BODY = TypeStyle(15, 400)
LABEL = TypeStyle(15, 600)
TITLE = TypeStyle(18, 600)
HEADING = TypeStyle(24, 600)
DISPLAY = TypeStyle(32, 600)
TYPE_SCALE = {"caption": CAPTION, "body": BODY, "label": LABEL,
              "title": TITLE, "heading": HEADING, "display": DISPLAY}
MIN_TEXT_PX = 13
LINE_HEIGHT = 1.4

# ── Space, size, shape (px) ─────────────────────────────────────────────────
XS, SM, MD, LG, XL, XXL, XXXL = 4, 8, 12, 16, 24, 32, 48
SPACE = {"xs": XS, "sm": SM, "md": MD, "lg": LG, "xl": XL, "xxl": XXL, "xxxl": XXXL}
ROW_H = {"comfortable": 44, "compact": 36}
BUTTON_H = 36
MIN_TARGET = 32
RADIUS_SM, RADIUS_MD = 6, 10
FOCUS_RING = 2
RAIL_W_COLLAPSED, RAIL_W_LABELLED = 56, 200
# The Toad look's top bar (Toad Uplink's header row, 2.875rem at 16 px).
TOP_BAR_H = 46
RAIL_LABEL_MIN_WINDOW = 1200  # logical px; below this the rail shows glyphs only

# ── Freshness (seconds) ─────────────────────────────────────────────────────
STALE_AFTER_S = {"events": 300, "loot": 300, "players": 120}

# ── State glyphs (spec §5): drawn as text, never emoji fonts ────────────────
GLYPH = {
    "loading": "…",      # …  (a StateMessage of this kind; a Panel shows Skeleton rows)
    "empty": "○",        # ○
    "error": "!",
    "stale": "⏱",        # ⏱
    "expired": "⏻",      # ⏻
    "locked": "▣",       # ▣  (the lock is drawn; this is its text fallback)
    "needs_scope": "↻",  # ↻
    "signed_out": "→",   # →
    "live": "●",         # ●
    # A write's result line (overlay tabs §3): done.
    "ok": "✓",           # ✓ U+2713, text presentation (never ✔, which has an emoji form)
    # Job kinds (overlay tabs §1 Jobs): geometric shapes only. Medical is a
    # plain "+": ✚ falls back to an emoji font on some Windows setups.
    "job_hauling": "▤", "job_escort": "◈", "job_mining": "◆", "job_salvage": "◍",
    "job_crafting": "◫", "job_bounty": "◎", "job_medical": "+", "job_other": "•",
}
