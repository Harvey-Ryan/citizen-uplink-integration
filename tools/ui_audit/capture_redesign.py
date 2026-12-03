"""Capture every new screen and state of the redesign (the "after" set).

The twin of capture_current.py, with the same substitute for Playwright:
the real MainWindow built by tests/gui_window.py, fed the fixture data in
tests/fixtures/asop/home/ (through tools/ui_audit/home_fixtures.py), drawn
by Qt's offscreen platform at each profile's size and device pixel ratio
and saved with QWidget.grab(). One profile per process:

    python tools/ui_audit/run_capture.py evidence/after capture_redesign.py
    python tools/ui_audit/capture_redesign.py 1080p evidence/after

Writes <out>/<profile>/<name>.png and <out>/<profile>/manifest.json. The
manifest has capture_current.py's fields for every widget, plus what the
a11y check needs: its place in the capture (x, y), the name and role Qt's
accessibility layer gives it (a11y_name, a11y_role: what a screen reader
reads, as axe-core reads the browser's accessibility tree) and, per
capture, the Tab order (focus_chain: indexes into widgets) and an "area"
(new | tools | overlay).

What it captures, in the Dark and Light palettes (and the default SCLE
theme for the key screens):
  login-<state>-<theme>          the seven Login states (+ asking for a code)
  home-<case>-<theme>            every Home state in spec §5, comfortable
  home-officer-t5-collapsed-*    below 1200 px: glyph-only rail, stacked panels
  account-<case>-<theme>         the Account page
  tools-<tab>-<theme>            Tools, every tab (unchanged inside)
  drawer-home-<case>-<backdrop>  the drawer's Home section (compact), laid
                                 over each game backdrop in contrast.py
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ui_audit.profiles import PROFILES, qpa_for  # noqa: E402

PROFILE = sys.argv[1] if len(sys.argv) > 1 else "1080p"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "evidence" / "after") / PROFILE
os.environ["QT_QPA_PLATFORM"] = qpa_for(PROFILE)
os.environ.setdefault("HOME", tempfile.mkdtemp())

from PyQt6 import sip  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QAbstractScrollArea, QApplication, QScrollBar, QWidget  # noqa: E402

app = QApplication(sys.argv)

import pytest  # noqa: E402

from src.gui import theme  # noqa: E402
from src.gui.sco_overlay import BlueprintDrawer, SECTION_ICONS  # noqa: E402
from src.utils.settings import AppSettings  # noqa: E402
from tests.gui_window import build_main_window  # noqa: E402
from tools.ui_audit import a11y_audit as a11y  # noqa: E402
from tools.ui_audit import home_fixtures as fx  # noqa: E402
from tools.ui_audit.contrast import GAME_BACKDROPS  # noqa: E402

SPEC = PROFILES[PROFILE]
OUT.mkdir(parents=True, exist_ok=True)
manifest: list[dict] = []
THEMES = ("dark", "light")
# Below tokens.RAIL_LABEL_MIN_WINDOW: the rail shows glyphs only.
COLLAPSED_W = 1100


def _text(c: QWidget) -> str:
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


def tree(top: QWidget, new_roots=(), area: str = "new", chrome: str = "tools"):
    """Every widget shown in *top*, and the Tab order over them. A widget
    inside one of *new_roots* is in *area*; any other in *chrome* (the
    window's pre-existing parts: status bar, Tools, the drawer's tabs)."""
    rows, index = [], {}
    buddy_text = a11y.buddies(top)
    shown = [top, *(c for c in top.findChildren(QWidget) if c.isVisibleTo(top))]
    for c in shown:
        if c is not top and not c.isVisibleTo(top):
            continue
        g = c.geometry()
        p = c.mapTo(top, QPoint(0, 0)) if c is not top else QPoint(0, 0)
        name, source = a11y.qt_name(c, buddy_text)
        region = a11y.region_of(c, top)
        index[id(c)] = len(rows)
        inside = any(r is c or r.isAncestorOf(c) for r in new_roots)
        scroll = c.parentWidget().parentWidget() if isinstance(c, QScrollBar) else None
        sbox = None
        if isinstance(scroll, QAbstractScrollArea):
            sp = scroll.mapTo(top, QPoint(0, 0))
            sbox = [sp.x(), sp.y(), scroll.width(), scroll.height()]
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
            "a11y_role": a11y.qt_role(c),
            "region": sip.unwrapinstance(region),
            "area": area if inside else chrome,
            "scroll_box": sbox,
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


def snap(name: str, w: QWidget, note: str, area: str, image: QPixmap | None = None,
         new_roots=(), chrome: str = "tools") -> None:
    settle()
    img = image if image is not None else w.grab()
    path = OUT / f"{name}.png"
    img.save(str(path))
    widgets, chain = tree(w, new_roots, "overlay" if area == "overlay" else "new", chrome)
    manifest.append({
        "name": name, "file": path.name, "note": note, "area": area,
        "logical": [w.width(), w.height()],
        "pixels": [round(img.width()), round(img.height())],
        "dpr": img.devicePixelRatio(),
        "widgets": widgets, "focus_chain": chain,
    })


def settle() -> None:
    """Let posted layout requests run: a label that changes its text lays
    out over two passes (the real app's event loop runs them at once)."""
    for _ in range(4):
        app.processEvents()


def set_theme(w, name: str) -> None:
    theme.apply_theme(app, name)
    AppSettings.set_theme(name)
    w.refresh_action_buttons()
    app.processEvents()


def capture_window(tmp: pathlib.Path, mp) -> None:
    w = build_main_window(tmp / "after", mp, "advanced")
    feed = w._home_feed()
    feed._closed = True   # no polling, no network: the views get fixture models
    feed._timer.stop()
    w.setGeometry(0, 0, SPEC["win_w"], SPEC["win_h"])
    w.show()
    app.processEvents()
    home = w._home_views[0]
    login = w._login_view
    shell = w._shell
    roots = [shell.rail, *(f for k, f in shell._frames.items() if k != "tools")]
    for th in (*THEMES, "scle"):
        set_theme(w, th)
        key_only = th == "scle"
        # Login: signed out.
        w._asop_account = None
        w._show_page("login")
        for case, (_, _, _, what) in fx.LOGIN_CASES.items():
            if key_only and case not in ("idle", "waiting-code"):
                continue
            fx.show_login(login, case)
            snap(f"login-{case}-{th}", w, f"Login: {what}", "new", new_roots=roots)
        login.set_signed_in(False)
        login.set_state("idle")
        # Home and Account: signed in with the fixture account.
        w._asop_account = fx.account()
        w._show_page("home")
        for case, what in fx.HOME_CASES.items():
            if key_only and case not in ("officer-t5", "error"):
                continue
            home.set_model(fx.home_model(case, "comfortable"))
            snap(f"home-{case}-{th}", w, f"Home: {what}", "new", new_roots=roots)
        if not key_only:
            home.set_model(fx.home_model("officer-t5", "comfortable"))
            w.resize(COLLAPSED_W, SPEC["win_h"])
            app.processEvents()
            snap(f"home-officer-t5-collapsed-{th}", w,
                 "Home below 1200 px: rail collapsed to glyphs, panels stacked", "new",
                 new_roots=roots)
            w.resize(SPEC["win_w"], SPEC["win_h"])
            app.processEvents()
            w._show_page("account")
            for case in fx.ACCOUNT_CASES:
                fx.show_account(w._account_view, case)
                snap(f"account-{case}-{th}", w, f"Account: {case}", "new", new_roots=roots)
        # Tools: the tabbed app, unchanged inside.
        w._show_page("tools")
        for i in range(w.tabs.count()):
            if key_only and i:
                break
            w.tabs.setCurrentIndex(i)
            app.processEvents()
            label = w.tabs.tabText(i).lower().replace(" ", "-")
            snap(f"tools-{label}-{th}", w, f"Tools, {w.tabs.tabText(i)} tab (pre-existing UI)",
                 "tools", new_roots=roots)
        w.tabs.setCurrentIndex(0)
    set_theme(w, "dark")


# Drawer Home cases: every state in the overlay's compact density.
DRAWER_CASES = ("officer-t5", "partial-t3", "lower-rank-t2", "loading", "empty", "error",
                "stale", "needs-scope", "discord-busy", "signed-out", "expired")


def over_backdrop(d: QWidget, backdrop: str) -> QPixmap:
    """The see-through drawer as the player sees it over the game."""
    dpr = d.devicePixelRatioF()
    pix = QPixmap(round(d.width() * dpr), round(d.height() * dpr))
    pix.setDevicePixelRatio(dpr)
    pix.fill(QColor(GAME_BACKDROPS[backdrop]))
    painter = QPainter(pix)
    d.render(painter)
    painter.end()
    return pix


def capture_drawer() -> None:
    for th in THEMES:
        theme.apply_theme(app, th)
        AppSettings.set_theme(th)
        d = BlueprintDrawer()
        d.set_sections(list(SECTION_ICONS))
        d.show_docked()
        d.open_section("home")
        app.processEvents()
        cases = DRAWER_CASES if th == "dark" else ("officer-t5", "error", "lower-rank-t2")
        for case in cases:
            d.home_page.set_model(fx.home_model(case, "compact"))
            settle()
            for backdrop in GAME_BACKDROPS:
                snap(f"drawer-home-{case}-{th}-{backdrop}", d,
                     f"Overlay drawer, Home section: {fx.HOME_CASES[case]}; over {backdrop}",
                     "overlay", over_backdrop(d, backdrop), new_roots=[d.home_page],
                     chrome="overlay-chrome")
        d.close_drawer()
        d.hide()


def main() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp())
    with pytest.MonkeyPatch.context() as mp:
        capture_window(tmp, mp)
        capture_drawer()
    (OUT / "manifest.json").write_text(json.dumps({
        "profile": PROFILE, "spec": SPEC, "platform": sys.platform,
        "qt": __import__("PyQt6.QtCore", fromlist=["QT_VERSION_STR"]).QT_VERSION_STR,
        "font": QApplication.font().family(),
        "captures": manifest,
    }, indent=1))
    print(f"{PROFILE}: {len(manifest)} captures -> {OUT}")


if __name__ == "__main__":
    main()
    os._exit(0)  # skip Qt teardown of the kept-alive windows (see tests/gui_window.py)
