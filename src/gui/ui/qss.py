"""One stylesheet for the new screens, built only from tokens.

Spec: docs/ui-redesign/03-spec.md §3 and §4.

``stylesheet(palette, overlay=False)`` is the contract. ``apply(widget,
palette, overlay=False)`` sets it on a widget and does the one thing a
stylesheet cannot: a see-through window background for the overlay.

Every rule is keyed on the components' object names (``uiPanel``,
``uiButton`` ...) or on the ``type`` property only they set, so the sheet can
sit on a window that also holds the old Tools tabs without restyling them.

Calm by rule: no shadows, gradients, glows or images. The overlay variant
draws ``surface`` at ``OVERLAY_ALPHA`` and leaves the page background
see-through. The focus ring (2 px accent, 2 px gap) is painted by the
components; this sheet hands them its colours through ``qproperty-``.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from src.gui.ui import tokens as t


def _font_family(p: t.Palette = None) -> str:
    families = t.font_families(p) if p is not None else t.FONT_FAMILIES
    return ", ".join(f'"{f}"' if " " in f else f for f in families)


def _rgba(hex_colour: str, alpha: float) -> str:
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{round(alpha * 255)})"


# Every selector the sheet styles, so one rule can give them the font.
_OWN = ("#uiRoot", "#uiPage", "#uiPanel", "#uiState", "#uiRow", "#uiNavRail",
        "#uiNavItem", "#uiButton", "#uiBadge", "#uiFreshness", "QLabel[type]")


def stylesheet(p: t.Palette, overlay: bool = False) -> str:
    alpha = t.OVERLAY_ALPHA if overlay else 1.0
    surface = _rgba(p.surface, alpha)
    page_bg = "transparent" if overlay else p.bg
    type_rules = "\n".join(
        f'QLabel[type="{name}"] {{ font-size: {s.px}px; font-weight: {s.weight}; }}'
        for name, s in t.TYPE_SCALE.items()
    )
    radius_inner, radius_md = t.radii(p)
    return f"""
{", ".join(_OWN)} {{ font-family: {_font_family(p)}; }}
#uiRoot, #uiPage {{ background: {page_bg}; color: {p.text}; font-size: {t.BODY.px}px; }}

/* Text: the type scale, primary and muted colour */
QLabel[type] {{ color: {p.text}; background: transparent; border: none; }}
{type_rules}
QLabel[type][muted="true"] {{ color: {p.text_muted}; }}

/* 3 Panel */
#uiPanel {{ background: {surface}; border: 1px solid {p.border}; border-radius: {radius_md}px; }}
#uiPanel[stale="true"] #uiRow QLabel[type] {{ color: {p.text_muted}; border-color: {p.border_strong}; }}

/* 7 FreshnessLine: muted; the stale form takes full text colour */
#uiFreshness {{ color: {p.text_muted}; }}
#uiFreshness[stale="true"] {{ color: {p.text}; }}

/* 1 Button */
#uiButton {{
    padding: 0 {t.LG}px; border: 1px solid transparent; border-radius: {radius_inner}px;
    font-size: {t.LABEL.px}px; font-weight: {t.LABEL.weight}; outline: none;
    qproperty-ringColor: {p.accent}; qproperty-ringGap: {p.bg};
}}
#uiPanel #uiButton, #uiNavRail #uiButton {{ qproperty-ringGap: {p.surface}; }}
#uiButton[compact="true"] {{ padding: 0 {t.MD}px; }}
#uiButton[variant="primary"] {{ background: {p.accent}; color: {p.on_accent}; border-color: {p.accent}; }}
#uiButton[variant="secondary"] {{ background: transparent; color: {p.text}; border-color: {p.border_strong}; }}
#uiButton[variant="quiet"] {{ background: transparent; color: {p.accent}; padding: 0 {t.MD}px; }}
/* A quiet button outside the panels ("Open on ASOP") sits on the panel surface */
#uiButton[variant="quiet"][onSurface="true"] {{
    background: {surface}; border-color: {p.border}; qproperty-ringGap: {p.surface};
}}
#uiButton[variant="secondary"]:hover, #uiButton[variant="quiet"]:hover,
#uiButton[variant="secondary"]:pressed, #uiButton[variant="quiet"]:pressed {{ background: {p.surface_raised}; }}
#uiButton[variant="primary"]:hover, #uiButton[variant="primary"]:pressed {{ border-color: {p.on_accent}; }}
/* Disabled wins over every variant, hover and press (at least as specific, and last). */
#uiButton:disabled, #uiButton[variant]:disabled, #uiButton[variant]:disabled:hover,
#uiButton[variant]:disabled:pressed {{ background: transparent; color: {p.text_muted}; border-color: {p.border}; }}

/* 2 NavRail: current item = 3 px accent bar on the left */
#uiNavRail {{ background: {p.surface}; border: none; border-right: 1px solid {p.border}; }}
#uiNavItem {{
    text-align: left; padding: 0 {t.MD}px; background: transparent; outline: none;
    border: none; border-left: 3px solid transparent;
    border-radius: 0; border-top-right-radius: {radius_inner}px; border-bottom-right-radius: {radius_inner}px;
    color: {p.text_muted}; font-size: {t.LABEL.px}px; font-weight: {t.LABEL.weight};
    qproperty-ringColor: {p.accent};
}}
#uiNavItem[labelled="false"] {{ text-align: center; padding: 0; }}
#uiNavItem:hover {{ background: {p.surface_raised}; color: {p.text}; }}
#uiNavItem:checked {{ background: {p.surface_raised}; color: {p.text}; border-left-color: {p.accent}; }}

{_top_bar_rules(p)}
/* 4 ListRow */
#uiRow {{ background: transparent; border: none; border-radius: {radius_inner}px; qproperty-ringColor: {p.accent}; }}
#uiRow[actionable="true"]:hover {{ background: {p.surface_raised}; }}
/* A tab's result line sits outside the panels: it gets the panel surface too */
#uiRow[result] {{ background: {surface}; border: 1px solid {p.border}; }}
#uiRow[result][actionable="true"]:hover {{ background: {p.surface_raised}; }}

/* 5 Badge: neutral outline; accent only for Live */
#uiBadge {{
    background: transparent; color: {p.text}; border: 1px solid {p.border_strong};
    border-radius: {radius_inner}px; padding: 0 {t.SM - 2}px;
    font-size: {t.CAPTION.px}px; font-weight: {t.LABEL.weight};
}}
#uiBadge[tone="accent"] {{ color: {p.accent}; border-color: {p.accent}; }}

/* 6 StateMessage */
#uiState {{ background: transparent; border: none; }}
#uiStateGlyph {{ color: {p.text}; }}

/* 8 Skeleton: flat bars, no animation */
#uiSkeleton {{ background: transparent; }}
#uiSkeletonRow {{ background: {p.surface_raised}; border: none; border-radius: {radius_inner}px; }}
"""



def _top_bar_rules(p: t.Palette) -> str:
    """Toad Uplink's look only: the rail as its header, tabs split by
    hairlines, the current one tinted with the accent and underlined (Toad's
    own gradients; the redesign's calm rule covers the other palettes)."""
    if not p.toad_look:
        return ""
    return f"""/* 2b The rail across the top (Toad Uplink's header) */
#uiNavRail[horizontal="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p.surface_raised}, stop:1 {p.bg});
    border: none; border-bottom: 1px solid {p.border};
}}
#uiNavRail[horizontal="true"] #uiNavItem,
#uiNavRail[horizontal="true"] #uiNavItem[labelled="false"] {{
    text-align: center; padding: 0 {t.LG}px; border: none; border-radius: 0;
    border-right: 1px solid {p.border}; border-bottom: 2px solid transparent;
}}
#uiNavRail[horizontal="true"] #uiNavItem:hover {{
    background: {_rgba(p.accent, 0.05)}; color: {p.text};
}}
#uiNavRail[horizontal="true"] #uiNavItem:checked {{
    color: {p.text}; border-bottom-color: {p.accent};
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(p.accent, 0.22)},
                                stop:1 {_rgba(p.accent, 0.07)});
}}
#uiBrand {{
    background: transparent; padding: 0 {t.LG}px; border: none; border-right: 1px solid {p.border};
}}
"""

def apply(widget: QWidget, palette: t.Palette, overlay: bool = False) -> None:
    """Style ``widget`` and everything under it with the new design.

    A widget with no object name becomes ``uiRoot`` so it gets the page
    background. In the overlay a top-level window is made see-through, so
    only the panels (``surface`` at ``OVERLAY_ALPHA``) cover the game.
    """
    if not widget.objectName():
        widget.setObjectName("uiRoot")
    if overlay and widget.isWindow():
        widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setStyleSheet(stylesheet(palette, overlay))
