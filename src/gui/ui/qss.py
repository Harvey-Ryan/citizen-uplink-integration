"""One stylesheet for the new screens, built only from tokens.

BASE-BRANCH STARTER: the Design-system branch owns and finishes this.
``stylesheet(palette, overlay=False)`` is the contract.
"""
from __future__ import annotations

from src.gui.ui import tokens as t


def _font_family() -> str:
    return ", ".join(f'"{f}"' if " " in f else f for f in t.FONT_FAMILIES)


def stylesheet(p: t.Palette, overlay: bool = False) -> str:
    alpha = int(t.OVERLAY_ALPHA * 255) if overlay else 255
    r, g, b = (int(p.surface[i:i + 2], 16) for i in (1, 3, 5))
    surface = f"rgba({r},{g},{b},{alpha})"
    type_rules = "\n".join(
        f'QLabel[type="{name}"] {{ font-size: {s.px}px; font-weight: {s.weight}; }}'
        for name, s in t.TYPE_SCALE.items()
    )
    return f"""
#uiRoot, #uiPage {{ background: {p.bg}; color: {p.text}; font-family: {_font_family()}; font-size: {t.BODY.px}px; }}
#uiPanel {{ background: {surface}; border: 1px solid {p.border}; border-radius: {t.RADIUS_MD}px; }}
QLabel {{ color: {p.text}; }}
QLabel[muted="true"] {{ color: {p.text_muted}; }}
{type_rules}
#uiFreshness {{ color: {p.text_muted}; }}
#uiFreshness[stale="true"] {{ color: {p.text}; }}
#uiButton {{ min-height: {t.MIN_TARGET}px; padding: 0 {t.LG}px; border-radius: {t.RADIUS_SM}px;
            font-size: {t.LABEL.px}px; font-weight: {t.LABEL.weight}; }}
#uiButton[variant="primary"] {{ background: {p.accent}; color: {p.on_accent}; border: none; }}
#uiButton[variant="secondary"] {{ background: transparent; color: {p.text}; border: 1px solid {p.border_strong}; }}
#uiButton[variant="quiet"] {{ background: transparent; color: {p.accent}; border: none; }}
#uiButton:focus, #uiNavItem:focus, #uiRow:focus {{ outline: none; border: {t.FOCUS_RING}px solid {p.accent}; }}
#uiNavRail {{ background: {p.surface}; border-right: 1px solid {p.border}; }}
#uiNavItem {{ text-align: left; padding: 0 {t.MD}px; border: none; border-radius: {t.RADIUS_SM}px;
             color: {p.text_muted}; font-size: {t.LABEL.px}px; font-weight: {t.LABEL.weight}; background: transparent; }}
#uiNavItem:checked {{ color: {p.text}; background: {p.surface_raised}; border-left: 3px solid {p.accent}; }}
#uiRow {{ border-radius: {t.RADIUS_SM}px; }}
#uiRow:hover {{ background: {p.surface_raised}; }}
#uiBadge {{ border: 1px solid {p.border_strong}; border-radius: {t.RADIUS_SM}px; padding: 1px {t.SM}px; color: {p.text}; }}
#uiBadge[tone="accent"] {{ border-color: {p.accent}; color: {p.accent}; }}
#uiSkeletonRow {{ background: {p.surface_raised}; border-radius: {t.RADIUS_SM}px; }}
"""
