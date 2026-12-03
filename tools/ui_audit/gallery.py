"""Render every design-system component in every state, for review.

    python tools/ui_audit/gallery.py [out_dir] [profile]

With no profile it runs itself once per profile in profiles.py (Qt reads
the screen config at start). Writes ``<out_dir>/<profile>/<sheet>.png``.
Default out_dir: evidence/after/gallery.

Sheets, for the Dark and Light palettes:
  <theme>-controls      buttons (each variant: rest, keyboard focus,
                        disabled), badges, freshness lines, the nav rail
                        labelled and collapsed (and -navfocus: a rail item
                        with keyboard focus)
  <theme>-hover         each button variant, a nav item and an actionable
                        row with the pointer over it (one at a time, so
                        each is grabbed alone and set side by side)
  <theme>-comfortable   Panels at Home width: rows, loading, stale (dimmed
                        rows), partial lock note, and every StateMessage kind
  <theme>-compact       the same in compact density
and for the overlay, over each game backdrop in contrast.GAME_BACKDROPS:
  overlay-<theme>-<backdrop>   compact Panels at the drawer's width, every
                               state, surface at OVERLAY_ALPHA over the game
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ui_audit.profiles import PROFILES, qpa_for  # noqa: E402

OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "evidence" / "after" / "gallery"


def _run_all() -> int:
    env = dict(os.environ)
    if sys.platform != "win32":  # winreg exists only on Windows; see shims/winreg.py
        shims = str(ROOT / "tools" / "ui_audit" / "shims")
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [shims, env.get("PYTHONPATH")]))
    for name in PROFILES:
        r = subprocess.run([sys.executable, __file__, str(OUT), name], env=env,
                           capture_output=True, text=True, timeout=600)
        print(r.stdout.strip() or r.stderr[-2000:])
        if r.returncode:
            return r.returncode
    return 0


if len(sys.argv) <= 2:
    sys.exit(_run_all())

PROFILE = sys.argv[2]
os.environ["QT_QPA_PLATFORM"] = qpa_for(PROFILE)
os.environ.setdefault("HOME", tempfile.mkdtemp())

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QColor, QCursor, QPainter, QPalette  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

app = QApplication(sys.argv)

from src.gui.ui import qss  # noqa: E402
from src.gui.ui import tokens as t  # noqa: E402
from src.gui.ui.components import (  # noqa: E402
    STATE_KINDS, Badge, Button, FreshnessLine, ListRow, NavRail, Panel, StateMessage,
)
from tools.ui_audit.contrast import GAME_BACKDROPS  # noqa: E402

SPEC = PROFILES[PROFILE]
DEST = OUT / PROFILE
DEST.mkdir(parents=True, exist_ok=True)
THEMES = {"dark": t.DARK, "light": t.LIGHT}
DRAWER_W = 340  # sco_overlay.DRAWER_PANEL_WIDTH; not imported, to keep this tool light

# Fixture text, per spec §5 (the Home branch owns the real wording).
STATE_TEXT = {
    "loading": ("Loading", "", ""),
    "empty": ("No ops in the next 7 days", "", "Open ASOP"),
    "error": ("Can't reach ASOP", "Check your connection.", "Try again"),
    "stale": ("Showing older data", "Last update failed.", "Refresh"),
    "expired": ("Your session ended", "Sign in to carry on.", "Sign in"),
    "locked": ("Fleet 919 shows loot to its viewer role", "Ask an officer for the role.",
               "Open server on ASOP"),
    "needs_scope": ("Sign in again to show loot rolls", "", "Sign in again"),
    "signed_out": ("Sign in to see your ops", "", "Sign in"),
}


def _rows(density: str, in_overlay: bool) -> list[ListRow]:
    return [
        ListRow("Ironclad escort", "Fleet 919", "now", glyph=t.GLYPH["live"], badges=(("Live", "accent"),),
                actionable=True, density=density, in_overlay=in_overlay),
        ListRow("Pyro salvage run with a long name that must cut", "Fleet 919 · Lorville gate 3",
                "in 20 min", glyph="", badges=("3/4",), actionable=True, density=density, in_overlay=in_overlay),
        ListRow("Quantanium haul", "won by RyanH", "98 · 2 h", badges=("You",),
                density=density, in_overlay=in_overlay),
        ListRow("FS-9 LMG", "won by Kestrel", "71 · 1 d", badges=("Not delivered",),
                density=density, in_overlay=in_overlay),
        ListRow("Kestrel", "F919", "for 1 h 20", density=density, in_overlay=in_overlay),
    ][: 3 if density == "compact" else 5]


def _panels(density: str, in_overlay: bool) -> list[Panel]:
    out = []
    p = Panel("Events", density, in_overlay)
    p.freshness.set_age(120)
    p.show_rows(_rows(density, in_overlay))
    p.set_footer("Open ASOP")
    out.append(p)

    p = Panel("Loot rolls", density, in_overlay)
    p.freshness.set_age(14 * 60, stale=True)
    p.show_rows(_rows(density, in_overlay))
    p.set_footer("Refresh")
    out.append(p)

    p = Panel("In game now", density, in_overlay)
    p.freshness.set_age(30)
    p.show_rows(_rows(density, in_overlay)[-2:], note="1 server hidden: needs a role")
    out.append(p)

    p = Panel("Events", density, in_overlay)
    p.freshness.set_text("")
    p.show_loading()
    out.append(p)

    p = Panel("Loot rolls", density, in_overlay)
    p.freshness.set_age(0, offline_at="18:51")
    p.show_rows(_rows(density, in_overlay)[:2])
    out.append(p)

    for kind in STATE_KINDS:
        if kind == "loading":
            continue
        p = Panel(kind.replace("_", " ").capitalize(), density, in_overlay)
        p.freshness.set_age(300, stale=kind == "stale")
        p.show_state(kind, *STATE_TEXT[kind])
        out.append(p)
    return out


def _page(palette: t.Palette, overlay: bool = False, backdrop: str = "") -> tuple[QWidget, QWidget]:
    """A window and the styled page inside it. In the overlay the window is
    the game backdrop and the page lets it through."""
    win = QWidget()
    win.setAutoFillBackground(True)
    pal = win.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(GAME_BACKDROPS[backdrop] if overlay else palette.bg))
    win.setPalette(pal)
    outer = QVBoxLayout(win)
    outer.setContentsMargins(0, 0, 0, 0)
    page = QWidget(win)
    page.setObjectName("uiPage")
    outer.addWidget(page)
    qss.apply(page, palette, overlay)
    return win, page


def _heading(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("type", "caption")
    lab.setProperty("muted", True)
    return lab


def _fit(win: QWidget) -> None:
    """Size the window to its content, wrapped text included."""
    win.adjustSize()
    hfw = win.heightForWidth(win.width())
    if hfw > win.height():
        win.resize(win.width(), hfw)
    app.processEvents()


def _snap(name: str, win: QWidget) -> None:
    win.show()
    _fit(win)
    app.processEvents()
    win.grab().save(str(DEST / f"{name}.png"))
    win.close()
    win.deleteLater()
    app.processEvents()


def controls(theme: str) -> None:
    pal = THEMES[theme]
    win, page = _page(pal)
    win.setFixedWidth(SPEC["win_w"])
    lay = QHBoxLayout(page)
    lay.setContentsMargins(0, 0, t.XL, t.XL)
    lay.setSpacing(t.XL)

    rails = QHBoxLayout()
    rails.setSpacing(t.SM)
    focus_item = None
    for labelled in (True, False):
        rail = NavRail()
        for key, glyph, label, bottom in (("home", "⌂", "Home", False), ("tools", "⚒", "Tools", False),
                                          ("overlay", "◱", "Overlay", False),
                                          ("account", "◉", "Account", True), ("help", "?", "Help", True)):
            rail.add_item(key, glyph, label, bottom)
        rail.set_current("home")
        rail.set_labelled(labelled)
        rail.setFixedHeight(420)
        rails.addWidget(rail)
        if labelled:
            focus_item = rail.item("account")
    lay.addLayout(rails)

    col = QVBoxLayout()
    col.setContentsMargins(0, t.XL, 0, 0)
    col.setSpacing(t.MD)
    focus_button = None
    for compact in (False, True):
        col.addWidget(_heading("Buttons, overlay size" if compact else "Buttons: rest · focus · disabled"))
        for variant in ("primary", "secondary", "quiet"):
            line = QHBoxLayout()
            line.setSpacing(t.LG)
            for state in ("rest", "focus", "disabled"):
                b = Button(f"{variant.capitalize()} {state}", variant, compact)
                if state == "disabled":
                    b.setEnabled(False)
                elif state == "focus" and not compact and variant == "primary":
                    focus_button = b
                line.addWidget(b)
            line.addStretch(1)
            col.addLayout(line)
    col.addWidget(_heading("Badges"))
    line = QHBoxLayout()
    line.setSpacing(t.SM)
    for text, tone in (("Live", "accent"), ("You", "neutral"), ("Not delivered", "neutral"), ("3/4", "neutral")):
        line.addWidget(Badge(text, tone))
    line.addStretch(1)
    col.addLayout(line)
    col.addWidget(_heading("Freshness"))
    for args in ((120, False, ""), (14 * 60, True, ""), (0, False, "18:51")):
        f = FreshnessLine()
        f.set_age(*args)
        col.addWidget(f)
    col.addWidget(_heading("State messages"))
    grid = QGridLayout()
    grid.setSpacing(t.SM)
    for i, kind in enumerate(STATE_KINDS):
        s = StateMessage()
        s.show_state(kind, *STATE_TEXT[kind])
        grid.addWidget(s, i // 4, i % 4)
    col.addLayout(grid)
    col.addStretch(1)
    lay.addLayout(col, 1)

    win.show()
    win.activateWindow()
    _fit(win)
    # Two keyboard focus examples: QWidget.grab paints each with its own
    # focus state, so the one that has focus last is the one shown.
    focus_item.setFocus(Qt.FocusReason.TabFocusReason)
    app.processEvents()
    win.grab().save(str(DEST / f"{theme}-controls-navfocus.png"))
    focus_button.setFocus(Qt.FocusReason.TabFocusReason)
    _snap(f"{theme}-controls", win)


def hover(theme: str) -> None:
    pal = THEMES[theme]
    win, page = _page(pal)
    lay = QHBoxLayout(page)
    lay.setContentsMargins(t.XL, t.XL, t.XL, t.XL)
    lay.setSpacing(t.LG)
    rail = NavRail()
    rail.add_item("tools", "⚒", "Tools")
    rail.setFixedHeight(t.ROW_H["comfortable"] + 2 * t.LG)
    panel = Panel("Events")
    panel.show_rows([ListRow("Ironclad escort", "Fleet 919", "now", actionable=True)])
    panel.setFixedWidth(320)
    targets = [Button(f"{v.capitalize()} hover", v) for v in ("primary", "secondary", "quiet")]
    for w in (*targets, rail):
        lay.addWidget(w, 0, Qt.AlignmentFlag.AlignTop)
    lay.addWidget(panel, 0, Qt.AlignmentFlag.AlignTop)
    win.show()
    _fit(win)
    if QApplication.focusWidget():  # the first button takes focus on show
        QApplication.focusWidget().clearFocus()
    shots = []
    for target in (*targets, rail.item("tools"), panel.rows[0]):
        QTest.mouseMove(target, target.rect().center())
        app.processEvents()
        shots.append((target, target.grab()))
    QTest.mouseMove(win, win.rect().bottomRight())
    app.processEvents()
    sheet = win.grab()
    painter = QPainter(sheet)
    for target, pix in shots:
        painter.drawPixmap(target.mapTo(win, target.rect().topLeft()), pix)
    painter.end()
    sheet.save(str(DEST / f"{theme}-hover.png"))
    win.close()
    win.deleteLater()
    QCursor.setPos(10_000, 10_000)  # off every later sheet
    app.processEvents()


def panels(theme: str, density: str) -> None:
    pal = THEMES[theme]
    win, page = _page(pal)
    width = SPEC["win_w"] - t.RAIL_W_LABELLED
    win.setFixedWidth(width)
    grid = QGridLayout(page)
    grid.setContentsMargins(t.XL, t.XL, t.XL, t.XL)
    grid.setSpacing(t.XL)
    for i, p in enumerate(_panels(density, False)):
        grid.addWidget(p, i // 3, i % 3, Qt.AlignmentFlag.AlignTop)
    for c in range(3):
        grid.setColumnStretch(c, 1)
    win.show()
    win.activateWindow()
    app.processEvents()
    panel = page.findChild(Panel)
    panel.rows[1].setFocus(Qt.FocusReason.TabFocusReason)
    _snap(f"{theme}-{density}", win)


def overlay(theme: str, backdrop: str) -> None:
    pal = THEMES[theme]
    win, page = _page(pal, overlay=True, backdrop=backdrop)
    grid = QGridLayout(page)
    grid.setContentsMargins(t.LG, t.LG, t.LG, t.LG)
    grid.setSpacing(t.LG)
    for i, p in enumerate(_panels("compact", True)):
        p.setFixedWidth(DRAWER_W)
        grid.addWidget(p, i // 4, i % 4, Qt.AlignmentFlag.AlignTop)
    _snap(f"overlay-{theme}-{backdrop}", win)


for theme in THEMES:
    controls(theme)
    hover(theme)
    for density in t.ROW_H:
        panels(theme, density)
    for backdrop in GAME_BACKDROPS:
        overlay(theme, backdrop)
print(f"{PROFILE}: {len(list(DEST.glob('*.png')))} sheets in {DEST}")
