"""Rendered-pixel contrast over the UI captures: the substitute for axe-core's
color-contrast rule.

axe reads each text node's computed colours; Qt has no computed style to
read, and a stylesheet colour can be overridden or blended (the overlay is
see-through). So this measures the pixels the screenshot really holds, the
way tests/test_ui_components.py's rendered-contrast tests do: for every
widget that shows text, crop its box from the capture, take the commonest
colour in the crop as the background and the pixel furthest from it in
luminance as the text colour (the core of a glyph stem reaches the text
colour; anti-aliasing only lowers the figure), and work out the WCAG 2.x
ratio. Large text (24 px and up, WCAG's 18 pt) needs 3:1, other text 4.5:1.
Disabled widgets are left out, as WCAG 1.4.3 allows, and so are widgets
scrolled mostly out of view (less than 60% of the box on screen: their box
holds other pixels); only the on-screen part of the rest is measured.

It also lists the design tokens' own pairs (src/gui/ui/tokens.py), text and
UI parts (3:1 for borders and the focus ring), on the window and over each
game backdrop for the overlay.

    python tools/ui_audit/contrast_audit.py <captures dir> [<out dir>] [--label after]

Writes <out>/contrast-<label>-<profile>.json and .txt, and
<out>/contrast-tokens.txt. Needs numpy and Pillow (a tool, not the app).
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ui_audit.contrast import GAME_BACKDROPS, over, ratio  # noqa: E402

TEXT_ROLES = {"text", "button", "checkbox", "radio"}
LARGE_PX = 24
NEEDS = {"text": 4.5, "large": 3.0}


def _lum(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722])


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(v):02x}" for v in rgb[:3])


def measure(img: np.ndarray, box) -> tuple[str, str, float] | None:
    """(text colour, background, ratio) for the pixels in *box* (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    crop = img[max(0, y0):y1, max(0, x0):x1, :3]
    if crop.size == 0 or crop.shape[0] < 3 or crop.shape[1] < 3:
        return None
    flat = crop.reshape(-1, 3)
    colours, counts = np.unique(flat, axis=0, return_counts=True)
    bg = colours[counts.argmax()]
    lum = _lum(flat)
    bg_lum = _lum(bg[None, :])[0]
    i = int(np.abs(lum - bg_lum).argmax())
    fg = flat[i]
    if (fg == bg).all():
        return None
    return _hex(fg), _hex(bg), ratio(_hex(fg), _hex(bg))


def audit_capture(cap: dict, png: pathlib.Path | None, dpr: float, img=None):
    """(measured pairs, widgets left out as scrolled out of view)."""
    if img is None:
        img = np.asarray(Image.open(png).convert("RGB"))
    out = []
    hidden = 0
    for w in cap["widgets"]:
        role = w.get("a11y_role") or ("text" if w["cls"] in ("QLabel",) else
                                      "button" if "Button" in w["cls"] else "")
        if role not in TEXT_ROLES or not w.get("text") or not w.get("enabled", True):
            continue
        if "x" not in w or w["w"] <= 0 or w["h"] <= 0:
            continue
        # Only the part on screen: a widget scrolled mostly out of its
        # viewport would measure whatever lies under its box.
        x, y, bw, bh = w.get("visible") or (w["x"], w["y"], w["w"], w["h"])
        if "visible" in w and (w["visible"] is None or bw * bh < 0.6 * w["w"] * w["h"]):
            hidden += 1
            continue
        box = (round(x * dpr), round(y * dpr), round((x + bw) * dpr), round((y + bh) * dpr))
        m = measure(img, box)
        if m is None:
            continue
        fg, bg, r = m
        size = "large" if w.get("font_px", 0) >= LARGE_PX else "text"
        out.append({"widget": f'{w["cls"]} "{w["text"][:50]}"', "area": w.get("area", ""),
                    "font_px": w.get("font_px"), "kind": size, "fg": fg, "bg": bg,
                    "ratio": r, "needs": NEEDS[size], "pass": r >= NEEDS[size]})
    return out, hidden


def audit_dir(prof_dir: pathlib.Path) -> dict:
    m = json.loads((prof_dir / "manifest.json").read_text(encoding="utf-8"))
    caps = []
    for cap in m["captures"]:
        png = prof_dir / cap["file"]
        if not png.exists():
            continue
        # The capture's own scale: offscreen grabs can come out at 1:1 whatever
        # the profile's DPR, so the spec's figure would put the boxes wrong.
        scale = cap["pixels"][0] / cap["logical"][0] if cap.get("logical") else 1.0
        rows, hidden = audit_capture(cap, png, scale)
        caps.append({"capture": cap["name"], "area": cap.get("area", ""), "pairs": rows,
                     "scrolled_out": hidden,
                     "fails": [r for r in rows if not r["pass"]]})
    return {"profile": m["profile"], "captures": caps}


def summary(result: dict, label: str) -> str:
    lines = [f"Rendered contrast ({label}), profile {result['profile']}"]
    groups = (("new", ("new",)), ("overlay", ("overlay",)),
              ("pre-existing", ("tools", "overlay-chrome", "dialog", "")))
    for title, areas in groups:
        pairs = [p for c in result["captures"] for p in c["pairs"] if p["area"] in areas]
        fails = [p for p in pairs if not p["pass"]]
        worst = min((p["ratio"] for p in pairs), default=None)
        lines.append(f"  {title}: {len(pairs)} text widgets measured, {len(fails)} below "
                     f"4.5:1 (3:1 large), lowest {worst}")
    lines.append(f"  not measured, scrolled mostly out of view: "
                 f"{sum(c.get('scrolled_out', 0) for c in result['captures'])}")
    lines.append("")
    for c in result["captures"]:
        for p in c["fails"]:
            lines.append(f"  [{p['area']}] {c['capture']}: {p['widget']} {p['fg']} on {p['bg']}"
                         f" = {p['ratio']} (needs {p['needs']}, {p['font_px']} px)")
    return "\n".join(lines) + "\n"


def token_table() -> str:
    from src.gui.ui import tokens as t
    lines = ["Design-token pairs (src/gui/ui/tokens.py), WCAG 2.x ratio", ""]
    rows = []
    for name, p in (("dark", t.DARK), ("light", t.LIGHT)):
        for fg_name, need in (("text", 4.5), ("text_muted", 4.5), ("accent", 4.5)):
            for bg_name in ("bg", "surface", "surface_raised"):
                rows.append((name, fg_name, bg_name, ratio(getattr(p, fg_name), getattr(p, bg_name)), need))
        rows.append((name, "on_accent", "accent", ratio(p.on_accent, p.accent), 4.5))
        for bg_name in ("bg", "surface", "surface_raised"):
            rows.append((name, "border_strong (UI)", bg_name, ratio(p.border_strong, getattr(p, bg_name)), 3.0))
            rows.append((name, "accent (focus ring, UI)", bg_name, ratio(p.accent, getattr(p, bg_name)), 3.0))
        for bd, colour in GAME_BACKDROPS.items():
            surf = over(p.surface, t.OVERLAY_ALPHA, colour)
            for fg_name in ("text", "text_muted", "accent"):
                rows.append((name, fg_name, f"overlay surface over {bd}",
                             ratio(getattr(p, fg_name), surf), 4.5))
    for theme, fg, bg, r, need in rows:
        lines.append(f"  {theme:<5} {fg:<24} on {bg:<28} {r:>6.2f}  needs {need}  "
                     f"{'ok' if r >= need else 'FAIL'}")
    fails = sum(1 for *_, r, need in rows if r < need)
    lines.insert(1, f"{len(rows)} pairs, {fails} below their minimum")
    return "\n".join(lines) + "\n"


def main(argv) -> int:
    label = "after"
    if "--label" in argv:
        i = argv.index("--label")
        label = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    base = pathlib.Path(argv[0])
    out = pathlib.Path(argv[1]) if len(argv) > 1 else base
    out.mkdir(parents=True, exist_ok=True)
    for prof in sorted(p for p in base.iterdir() if (p / "manifest.json").exists()):
        result = audit_dir(prof)
        (out / f"contrast-{label}-{prof.name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        text = summary(result, label)
        (out / f"contrast-{label}-{prof.name}.txt").write_text(text, encoding="utf-8")
        print(text.split("\n\n")[0])
    (out / "contrast-tokens.txt").write_text(token_table(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
