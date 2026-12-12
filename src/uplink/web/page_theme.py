"""Toad Uplink's page in the app's theme, without editing Toad's files.

Toad's page is drawn in one green (``--mint``, #8fd14f, its chrome and "all
fine") on navy panels (#06121f and its shades). Under a ship-maker theme (or
ASOP) the page's stylesheets are served recoloured: the green family takes the
theme's accent and the navy family its base colour, each colour keeping its
lightness relative to Toad's own. Amber, red, the allies' blue, black and white
are left alone, and elements marked as a state (``.ok`` / ``.green``) keep
Toad's green, so "all fine" still reads as fine.

Colours written as ``#rgb``, ``#rrggbb``, ``rgb()`` / ``rgba()`` and the MFD's
``--*-rgb: r, g, b`` triplets are recoloured.

Toad's own theme, and the app's older themes, serve the page untouched.
The recoloured stylesheets are put inline in the start page (its CSP allows
inline styles), the only file the app serves itself; the files stay as Toad
wrote them.
"""

from __future__ import annotations

import colorsys
import re
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

TOAD_GREEN = "#8fd14f"
TOAD_NAVY = "#06121f"

# App theme -> (accent, base) for the page. Dark themes use their own colours
# (src/gui/ui/tokens.py); light Origin keeps its teal on a dark teal-grey,
# because the page is a dark screen by design. No entry = Toad's page as is.
PAGE_COLOURS: Dict[str, Tuple[str, str]] = {
    "asop": ("#CC9C22", "#181818"),
    "drake": ("#FF8A1F", "#15110D"),
    "origin": ("#3FB7AC", "#101618"),
    "rsi": ("#5CB0FF", "#0B111C"),
    "aegis": ("#F5776F", "#121417"),
    "anvil": ("#9AD25A", "#0F130F"),
    "misc": ("#3CC9C1", "#0E1415"),
}

_COLOUR = re.compile(
    r"#(?P<hex>[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b"
    r"|(?P<head>rgba?\(\s*|--[a-z0-9-]+-rgb:\s*)"
    r"(?P<r>\d{1,3})\s*,\s*(?P<g>\d{1,3})\s*,\s*(?P<b>\d{1,3})(?P<rest>\s*[,);])"
)
_LINK = re.compile(r'<link rel="stylesheet" href="(?P<name>[a-z0-9_-]+\.css)">')


def _rgb(hex_colour: str) -> Tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _hls(rgb) -> Tuple[float, float, float]:
    return colorsys.rgb_to_hls(*(c / 255 for c in rgb))


def _lift(light: float, frm: float, to: float) -> float:
    """Lightness *light* moved so *frm* lands on *to*; 0 and 1 stay put."""
    if light <= frm:
        return light * to / frm if frm else to
    return to + (light - frm) * (1 - to) / (1 - frm)


class Recolour:
    """Maps Toad's green and navy families onto (*accent*, *base*)."""

    def __init__(self, accent: str, base: str):
        self._green = _hls(_rgb(TOAD_GREEN))
        self._navy = _hls(_rgb(TOAD_NAVY))
        self._accent = _hls(_rgb(accent))
        self._base = _hls(_rgb(base))

    def family(self, rgb) -> Optional[str]:
        h, l, s = _hls(rgb)
        deg = h * 360
        if s < 0.05:
            return None  # black, white and plain greys
        if 75 <= deg <= 105 and l >= 0.3:
            return "green"  # the chrome green and its tints
        if 115 <= deg <= 155 and l < 0.2:
            return "navy"  # the radio's green-black panels count as panels
        if 195 <= deg <= 215 and s < 0.75:
            return "navy"  # navy and its slate greys (not the allies' blue)
        return None

    def colour(self, rgb) -> Tuple[int, int, int]:
        kind = self.family(rgb)
        if kind is None:
            return tuple(rgb)  # type: ignore[return-value]
        h, l, s = _hls(rgb)
        src, dst = (self._green, self._accent) if kind == "green" else (self._navy, self._base)
        s2 = min(1.0, s * dst[2] / src[2]) if src[2] else dst[2]
        l2 = _lift(l, src[1], dst[1])
        r, g, b = colorsys.hls_to_rgb(dst[0], l2, s2)
        return tuple(round(c * 255) for c in (r, g, b))  # type: ignore[return-value]

    def css(self, text: str) -> str:
        def swap(m: re.Match) -> str:
            if m.group("hex"):
                out = self.colour(_rgb(m.group("hex")))
                return "#" + "".join(f"{c:02x}" for c in out)
            rgb = tuple(min(255, int(m.group(k))) for k in "rgb")
            out = self.colour(rgb)
            return f"{m.group('head')}{out[0]},{out[1]},{out[2]}{m.group('rest')}"

        return _COLOUR.sub(swap, text)


# Elements that show a state keep Toad's green under any theme.
STATE_RULE = f".ok, .green {{ --c: {TOAD_GREEN}; }}"


def themed_page(
    text: str, theme: str, read_css: Callable[[str], str], cache: Optional[dict] = None
) -> str:
    """The start page *text* for *theme*: unchanged for Toad (and the older
    themes); else each linked stylesheet inline and recoloured. *read_css*
    reads one of the page folder's stylesheets by name."""
    colours = PAGE_COLOURS.get(theme)
    if colours is None:
        return text
    recolour = Recolour(*colours)

    def inline(m: re.Match) -> str:
        name = m.group("name")
        key = (theme, name)
        if cache is not None and key in cache:
            css = cache[key]
        else:
            css = recolour.css(read_css(name))
            if cache is not None:
                cache[key] = css
        return f'<style data-css="{name}">\n{css}\n</style>'

    text = _LINK.sub(inline, text)
    head_end = text.find("</head>")
    rule = f'<style data-css="state">{STATE_RULE}</style>\n'
    return text[:head_end] + rule + text[head_end:] if head_end >= 0 else text + rule


def css_reader(folder: Path) -> Callable[[str], str]:
    return lambda name: (folder / name).read_text(encoding="utf-8")
