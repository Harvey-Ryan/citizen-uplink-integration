"""Automated heuristics over a capture manifest: what can be counted, not judged.

    python tools/ui_audit/metrics.py <captures dir> [<profile>]

Per capture: smallest text in physical px, controls under 24 logical px tall
(WCAG 2.5.8 target size), interactive widgets with no accessible name and no
visible text, how many take keyboard focus, and how many words of text show.
"""
import json
import pathlib
import sys

INTERACTIVE = {"QPushButton", "QCheckBox", "QComboBox", "QLineEdit", "QToolButton",
               "QRadioButton", "QListWidget", "QTableView", "QTabBar", "NoScrollComboBox",
               "DrawerSearch", "HotkeyEdit", "_NoWheelComboBox", "QTreeWidget", "QSpinBox"}


def summarise(manifest: dict) -> list[dict]:
    dpr = manifest["spec"]["dpr"]
    rows = []
    for c in manifest["captures"]:
        ws = c["widgets"]
        inter = [w for w in ws if w["cls"] in INTERACTIVE]
        texts = [w for w in ws if w["text"] and w["font_px"] > 0]
        rows.append({
            "capture": c["name"],
            "min_text_phys_px": round(min((w["font_px"] for w in texts), default=0) * dpr, 1),
            "interactive": len(inter),
            "small_targets": sum(1 for w in inter if 0 < w["h"] < 24 and w["cls"] not in {"QTableView", "QListWidget", "QTreeWidget"}),
            "unnamed": sum(1 for w in inter if not (w["accessibleName"] or w["text"] or w["toolTip"])),
            "focusable": sum(1 for w in inter if w["focus"] != "NoFocus"),
            "words": sum(len(w["text"].split()) for w in ws if w["cls"] == "QLabel"),
        })
    return rows


if __name__ == "__main__":
    base = pathlib.Path(sys.argv[1])
    profiles = sys.argv[2:] or sorted(p.name for p in base.iterdir() if (p / "manifest.json").exists())
    out = {}
    for p in profiles:
        out[p] = summarise(json.loads((base / p / "manifest.json").read_text(encoding="utf-8")))
    json.dump(out, sys.stdout, indent=1)
