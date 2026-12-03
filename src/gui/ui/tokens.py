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

# Overlay surfaces are `surface` at this opacity over the game (spec §3.1).
OVERLAY_ALPHA = 0.90


def palette_for_theme(theme: str) -> Palette:
    """The app's four themes map onto two palettes: Light, and Dark for the rest."""
    return LIGHT if theme == "light" else DARK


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
