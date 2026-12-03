"""Accessibility check over the UI captures: the axe-core substitute.

axe-core reads a browser's accessibility tree; this app is PyQt6, and PyQt6
does not expose Qt's accessibility interfaces (QAccessible is not in its
bindings). So the capture scripts record, for every widget shown, what Qt's
accessibility layer would hand a screen reader, worked out the way Qt does
it (``qt_name`` below: the accessible name, else the button, check box or
label text with "&" removed, else the text of a label whose buddy it is,
else a line edit's placeholder), its role (``qt_role``), its size, font,
place and the window's Tab order. The rules then run over the manifest.

Rules, with axe-like impact levels:

  name             serious   an interactive widget with no accessible name
  name-tooltip     moderate  named only by its tooltip (Qt does not read a
                             tooltip as the name; NVDA reads it as a hint)
  focusable        serious   main window: an interactive widget the
                             keyboard cannot reach (focus policy NoFocus)
  overlay-focus    serious   overlay: any widget that can take focus (the
                             drawer must never take the game's keyboard)
  target-size      serious   an interactive widget under 24 px on a side
                             (WCAG 2.5.8); moderate under the spec's 32 px
  text-size        moderate  text under 13 logical px (spec §3.2)
  scrollable-region serious  main window: a scroll bar shows and nothing
                             inside its area takes keyboard focus (axe's
                             scrollable-region-focusable)
  duplicate-name   minor     two interactive widgets in one view with the
                             same name (a screen reader cannot tell them
                             apart)
  status-colour    serious   a status badge with no word or number in it
                             (a dot or a colour alone: overlay tabs spec §4,
                             WCAG 1.4.1 Use of Color)
  focus-order      serious   Tab order that goes against reading order
                             inside a region (rail, panel), leaves a region
                             and comes back, or visits regions out of
                             reading order

    python tools/ui_audit/a11y_audit.py <captures dir> [<out dir>] [--label after]

Writes <out>/a11y-<label>-<profile>.json and a text summary per profile,
the new screens (area new and overlay) apart from Tools (pre-existing).
Manifests from capture_current.py (the "before" set) lack the place, role
and Tab order, so focus-order is "not checked" there and the names fall
back to the recorded accessibleName, text and tooltip.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import Counter

IMPACTS = ("serious", "moderate", "minor")
MIN_TARGET_SERIOUS = 24
MIN_TARGET = 32
MIN_TEXT_PX = 13
ROW_TOLERANCE = 6  # px: two widgets this close vertically are on one line

# capture_current.py's class list (metrics.py), for manifests with no roles.
LEGACY_INTERACTIVE = {"QPushButton", "QCheckBox", "QComboBox", "QLineEdit", "QToolButton",
                      "QRadioButton", "QListWidget", "QTableView", "QTabBar", "NoScrollComboBox",
                      "DrawerSearch", "HotkeyEdit", "_NoWheelComboBox", "QTreeWidget", "QSpinBox",
                      "Button", "NavItem"}
INTERACTIVE_ROLES = {"button", "checkbox", "radio", "combobox", "textbox", "list", "table",
                     "tree", "tablist", "slider", "spinbox", "row-button"}
ITEM_VIEWS = {"list", "table", "tree"}
# Status badges (components.Badge): each must carry a word or a number, not
# only a glyph or its tone's colour.
STATUS_CLASSES = {"Badge"}
_WORDISH = re.compile(r"[^\W_]")
# Region containers for the focus-order rule (object names).
REGION_NAMES = ("uiNavRail", "uiPanel", "uiAccount")


# ── Live part: used by the capture scripts and the tests (needs Qt) ──────────

def qt_role(w) -> str:
    """The role Qt's accessibility layer gives *w*, in axe-like words."""
    from PyQt6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider,
                                 QAbstractSpinBox, QCheckBox, QComboBox, QLabel, QLineEdit,
                                 QListView, QPlainTextEdit, QRadioButton, QScrollBar, QTabBar,
                                 QTableView,
                                 QTextEdit, QTreeView)
    if w.objectName() == "uiRow":
        return "row-button" if w.property("actionable") else "row"
    if isinstance(w, QCheckBox):
        return "checkbox"
    if isinstance(w, QRadioButton):
        return "radio"
    if isinstance(w, QAbstractButton):
        return "button"
    if isinstance(w, QComboBox):
        return "combobox"
    if isinstance(w, QLineEdit):
        return "textbox"
    if isinstance(w, (QTextEdit, QPlainTextEdit)):
        return "document" if w.isReadOnly() else "textbox"
    if isinstance(w, QTableView):
        return "table"
    if isinstance(w, QTreeView):
        return "tree"
    if isinstance(w, (QListView, QAbstractItemView)):
        return "list"
    if isinstance(w, QTabBar):
        return "tablist"
    if isinstance(w, QScrollBar):
        return "scrollbar"
    if isinstance(w, QAbstractSlider):
        return "slider"
    if isinstance(w, QAbstractSpinBox):
        return "spinbox"
    if isinstance(w, QLabel):
        return "text"
    return "group"


def _strip_amp(text: str) -> str:
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")


def buddies(top) -> dict:
    """id(widget) -> the text of the label whose buddy it is."""
    from PyQt6.QtWidgets import QLabel
    out = {}
    for lab in top.findChildren(QLabel):
        b = lab.buddy()
        if b is not None and lab.text():
            out[id(b)] = _strip_amp(lab.text())
    return out


def qt_name(w, buddy_text: dict) -> tuple[str, str]:
    """(name, where it came from) as Qt's accessibility layer works it out."""
    from PyQt6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit
    if w.accessibleName():
        return w.accessibleName(), "accessibleName"
    if isinstance(w, (QAbstractButton, QLabel)) and w.text():
        return _strip_amp(w.text()), "text"
    if isinstance(w, QComboBox) and w.currentText():
        return w.currentText(), "text"
    if id(w) in buddy_text:
        return buddy_text[id(w)], "buddy"
    if isinstance(w, QLineEdit) and w.placeholderText():
        return w.placeholderText(), "placeholder"
    if w.toolTip():
        return w.toolTip(), "tooltip"
    return "", ""


def region_of(w, top) -> object:
    """The nearest region container of *w* inside *top*, or *top*."""
    p = w
    while p is not None and p is not top:
        if p.objectName() in REGION_NAMES:
            return p
        p = p.parentWidget()
    return top


def _text(c) -> str:
    for attr in ("text", "title", "placeholderText"):
        f = getattr(c, attr, None)
        if callable(f):
            try:
                v = f()
                if isinstance(v, str) and v:
                    return v
            except TypeError:
                pass
    return ""


def snapshot(top, new_roots=(), area: str = "new", chrome: str = "tools"):
    """Every widget shown in *top*, and the Tab order over them. A widget
    inside one of *new_roots* is in *area*; any other in *chrome* (the
    window's pre-existing parts: status bar, Tools, the drawer's tabs)."""
    from PyQt6 import sip
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtWidgets import QAbstractScrollArea, QScrollBar, QWidget
    rows, index = [], {}
    buddy_text = buddies(top)
    shown = [top, *(c for c in top.findChildren(QWidget) if c.isVisibleTo(top))]
    for c in shown:
        g = c.geometry()
        p = c.mapTo(top, QPoint(0, 0)) if c is not top else QPoint(0, 0)
        name, source = qt_name(c, buddy_text)
        region = region_of(c, top)
        index[id(c)] = len(rows)
        inside = any(r is c or r.isAncestorOf(c) for r in new_roots)
        scroll = c.parentWidget().parentWidget() if isinstance(c, QScrollBar) else None
        sbox = None
        if isinstance(scroll, QAbstractScrollArea):
            sp = scroll.mapTo(top, QPoint(0, 0))
            sbox = [sp.x(), sp.y(), scroll.width(), scroll.height()]
        # What is on screen of it: a row scrolled out of a viewport has a
        # box but no pixels (the contrast audit measures only this part).
        vr = c.visibleRegion().boundingRect()
        vis = None if vr.isEmpty() else [p.x() + vr.x(), p.y() + vr.y(), vr.width(), vr.height()]
        rows.append({
            "cls": type(c).__name__,
            "name": c.objectName(),
            "accessibleName": c.accessibleName(),
            "toolTip": c.toolTip()[:120],
            "text": _text(c)[:120],
            "focus": c.focusPolicy().name,
            "enabled": c.isEnabled(),
            "w": g.width(), "h": g.height(),
            "font_px": c.fontInfo().pixelSize(),
            "x": p.x(), "y": p.y(),
            "a11y_name": name[:160],
            "a11y_source": source,
            "a11y_role": qt_role(c),
            "region": sip.unwrapinstance(region),
            "area": area if inside else chrome,
            "scroll_box": sbox,
            "visible": vis,
        })
    # Regions as indexes into rows.
    by_addr = {sip.unwrapinstance(c): index[id(c)] for c in shown}
    for r in rows:
        r["region"] = by_addr.get(r["region"])
    # Identity by C++ address: a wrapper PyQt makes on the fly can die and
    # its id() be reused by the next one.
    addr = by_addr
    chain, seen = [], set()
    w = top.nextInFocusChain()
    for _ in range(20000):
        if w is None or w is top or sip.unwrapinstance(w) in seen:
            break
        seen.add(sip.unwrapinstance(w))
        i = addr.get(sip.unwrapinstance(w))
        if (i is not None and w.isEnabled() and w.isVisibleTo(top)
                and w.focusPolicy() & Qt.FocusPolicy.TabFocus == Qt.FocusPolicy.TabFocus):
            chain.append(i)
        w = w.nextInFocusChain()
    return rows, chain


# ── Rules over a manifest ────────────────────────────────────────────────────

def _name(w: dict) -> tuple[str, str]:
    if "a11y_name" in w:
        return w["a11y_name"], w.get("a11y_source", "")
    for key, src in (("accessibleName", "accessibleName"), ("text", "text"), ("toolTip", "tooltip")):
        if w.get(key):
            return w[key], src
    return "", ""


def _interactive(w: dict) -> bool:
    if "a11y_role" in w:
        return w["a11y_role"] in INTERACTIVE_ROLES
    return w["cls"] in LEGACY_INTERACTIVE


def _where(w: dict) -> str:
    label = w.get("a11y_name") or w.get("accessibleName") or w.get("text") or w.get("name") or ""
    return f'{w["cls"]}{"#" + w["name"] if w.get("name") else ""} "{label[:40]}"'


def _before(a: dict, b: dict) -> bool:
    """Is box *b* before box *a* in reading order (columns allowed)?"""
    a_top, a_bottom, a_left = a["y"], a["y"] + a["h"], a["x"]
    b_top, b_bottom, b_right = b["y"], b["y"] + b["h"], b["x"] + b["w"]
    if b_bottom <= a_top + ROW_TOLERANCE and b["x"] < a["x"] + a["w"]:
        return True  # above, and not in a new column to the right
    same_line = abs(b_top - a_top) <= ROW_TOLERANCE
    if same_line and b_right <= a_left + ROW_TOLERANCE:
        return True  # left of it on the same line
    if b_right <= a_left and b_top < a_bottom and b_bottom > a_top - ROW_TOLERANCE:
        return True  # a column to the left that reaches up beside it
    return False


def focus_order(capture: dict) -> list[dict]:
    ws, chain = capture["widgets"], capture.get("focus_chain")
    if chain is None or not ws or "x" not in ws[0]:
        return []
    out = []
    seq = [ws[i] for i in chain]
    # Within a region: never back up the reading order.
    for prev, nxt in zip(seq, seq[1:]):
        if prev.get("region") == nxt.get("region") and _before(prev, nxt):
            out.append({"rule": "focus-order", "impact": "serious",
                        "where": f"{_where(prev)} -> {_where(nxt)}",
                        "why": "Tab goes back up the reading order inside one region",
                        "_areas": (prev.get("area"), nxt.get("area"))})
    # Regions: visited once each, in reading order.
    visits = []
    for w in seq:
        r = w.get("region")
        if not visits or visits[-1] != r:
            visits.append(r)
    for r, n in Counter(visits).items():
        if n > 1:
            out.append({"rule": "focus-order", "impact": "serious",
                        "where": _where(ws[r]) if isinstance(r, int) else str(r),
                        "why": f"Tab leaves this region and comes back ({n} visits)",
                        "_areas": (ws[r].get("area"),) * 2 if isinstance(r, int) else (None, None)})
    boxes = [ws[r] for r in visits if isinstance(r, int)]
    for a, b in zip(boxes, boxes[1:]):
        if _before(a, b):
            out.append({"rule": "focus-order", "impact": "serious",
                        "where": f"{_where(a)} -> {_where(b)}",
                        "why": "Tab moves to a region that comes earlier in reading order",
                        "_areas": (a.get("area"), b.get("area"))})
    return out


TAB_FOCUS = ("TabFocus", "StrongFocus", "WheelFocus")


def _inside(w: dict, box) -> bool:
    cx, cy = w["x"] + w["w"] / 2, w["y"] + w["h"] / 2
    return box[0] <= cx <= box[0] + box[2] and box[1] <= cy <= box[1] + box[3]


def capture_area(capture: dict) -> str:
    if capture.get("area"):
        return capture["area"]
    n = capture["name"]
    return "overlay-chrome" if n.startswith("overlay") else "tools" if n.startswith("main") else "dialog"


def audit_capture(capture: dict, dpr: float = 1.0) -> list[dict]:
    cap_area = capture_area(capture)
    found = _audit_widgets(capture, dpr)
    for f in focus_order(capture):
        a, b = f.pop("_areas", (cap_area, cap_area))
        f["area"] = "new" if a == b == "new" else a if a == b else cap_area
        found.append(f)
    return found


def _audit_widgets(capture: dict, dpr: float) -> list[dict]:
    cap_area = capture_area(capture)
    found = []
    ws = capture["widgets"]
    shown_names = Counter()
    names_area: dict = {}
    for w in ws:
        area = w.get("area") or cap_area
        n0 = len(found)
        inter = _interactive(w) and w.get("enabled", True)
        name, src = _name(w)
        if inter:
            if not name:
                found.append({"rule": "name", "impact": "serious", "where": _where(w),
                              "why": "interactive widget with no accessible name"})
            elif src == "tooltip":
                found.append({"rule": "name-tooltip", "impact": "moderate", "where": _where(w),
                              "why": "named only by its tooltip"})
            if name:
                shown_names[name] += 1
            if area != "overlay" and w["focus"] == "NoFocus":
                found.append({"rule": "focusable", "impact": "serious", "where": _where(w),
                              "why": "the keyboard cannot reach it"})
            role = w.get("a11y_role", "")
            if role not in ITEM_VIEWS and w["cls"] not in {"QTableView", "QListWidget", "QTreeWidget"}:
                side = min(w["w"], w["h"])
                if 0 < side < MIN_TARGET_SERIOUS:
                    found.append({"rule": "target-size", "impact": "serious", "where": _where(w),
                                  "why": f'{w["w"]}x{w["h"]} px, under 24'})
                elif 0 < side < MIN_TARGET:
                    found.append({"rule": "target-size", "impact": "moderate", "where": _where(w),
                                  "why": f'{w["w"]}x{w["h"]} px, under the spec\'s 32'})
        if (w.get("a11y_role") == "scrollbar" and w.get("scroll_box")
                and not area.startswith("overlay")
                and not any(o["focus"] in TAB_FOCUS and o.get("enabled", True)
                            and _inside(o, w["scroll_box"]) for o in ws)):
            found.append({"rule": "scrollable-region", "impact": "serious", "where": _where(w),
                          "why": "scrolls, but nothing inside it takes keyboard focus"})
        if area.startswith("overlay") and w["focus"] not in ("NoFocus",):
            found.append({"rule": "overlay-focus", "impact": "serious", "where": _where(w),
                          "why": f'focus policy {w["focus"]} in the overlay'})
        if w["cls"] in STATUS_CLASSES and not _WORDISH.search(w.get("text") or ""):
            found.append({"rule": "status-colour", "impact": "serious", "where": _where(w),
                          "why": "status shown without a word or number (colour or glyph alone)"})
        if w.get("text") and 0 < w.get("font_px", 0) < MIN_TEXT_PX:
            found.append({"rule": "text-size", "impact": "moderate", "where": _where(w),
                          "why": f'{w["font_px"]} px logical ({w["font_px"] * dpr:g} physical)'})
        for f in found[n0:]:
            f["area"] = area
        if inter and name:
            names_area.setdefault(name, set()).add(area)
    for name, n in shown_names.items():
        if n > 1:
            areas = names_area.get(name, {cap_area})
            found.append({"rule": "duplicate-name", "impact": "minor", "where": f'"{name[:60]}"',
                          "why": f"{n} interactive widgets share this name",
                          "area": "new" if areas == {"new"} else sorted(areas)[0]})
    return found


def audit_manifest(manifest: dict) -> dict:
    dpr = manifest["spec"]["dpr"]
    out = {"profile": manifest["profile"], "captures": []}
    for c in manifest["captures"]:
        found = audit_capture(c, dpr)
        out["captures"].append({
            "capture": c["name"], "area": capture_area(c),
            "focus_order_checked": "focus_chain" in c,
            "counts": {i: sum(1 for f in found if f["impact"] == i) for i in IMPACTS},
            "findings": found,
        })
    return out


AREA_GROUPS = (("New screens (Login, Home, Account, rail)", ("new",)),
               ("Overlay drawer, Home section", ("overlay",)),
               ("Pre-existing (Tools tabs, status bar, drawer tabs, dialogs)",
                ("tools", "overlay-chrome", "dialog")))


def totals(result: dict, areas) -> dict:
    """Findings whose widget is in *areas*, over every capture."""
    fs = [f for c in result["captures"] for f in c["findings"] if f.get("area") in areas]
    t = {i: sum(1 for f in fs if f["impact"] == i) for i in IMPACTS}
    t["captures"] = sum(1 for c in result["captures"] if c["area"] in areas)
    t["by_rule"] = dict(sorted(Counter(f'{f["rule"]}/{f["impact"]}' for f in fs).items()))
    return t


def summary_text(result: dict, label: str) -> str:
    lines = [f"a11y check ({label}), profile {result['profile']}"]
    for title, areas in AREA_GROUPS:
        t = totals(result, areas)
        lines.append(f"  {title}: serious {t['serious']}, "
                     f"moderate {t['moderate']}, minor {t['minor']}")
        for k, v in sorted(t["by_rule"].items()):
            lines.append(f"      {k}: {v}")
    lines.append("")
    for c in result["captures"]:
        if not c["findings"]:
            continue
        lines.append(f"[{c['area']}] {c['capture']}: " +
                     ", ".join(f"{k} {v}" for k, v in c["counts"].items()))
        for f in c["findings"][:40]:
            lines.append(f"    {f['impact']:<8} {f['rule']:<17} [{f.get('area')}] {f['where']}"
                         f"  ({f['why']})")
        if len(c["findings"]) > 40:
            lines.append(f"    ... {len(c['findings']) - 40} more")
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
        result = audit_manifest(json.loads((prof / "manifest.json").read_text(encoding="utf-8")))
        (out / f"a11y-{label}-{prof.name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        text = summary_text(result, label)
        (out / f"a11y-{label}-{prof.name}.txt").write_text(text, encoding="utf-8")
        print(text.split("\n\n")[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
