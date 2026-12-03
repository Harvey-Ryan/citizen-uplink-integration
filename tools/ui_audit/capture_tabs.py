"""Capture every overlay tab page in every reachable state (overlay tabs spec
§4, §7, §8), the twin of capture_redesign.py for the tabs.

The real ``BlueprintDrawer`` opened on each tab (Events, Loot, Trades,
Jobs), its page fed a state from tools/ui_audit/tab_fixtures.py, drawn by
Qt's offscreen platform at the profile's size and device pixel ratio, and
laid over each game backdrop in contrast.py (hangar, snow, space) in the
Dark and Light themes. Then the Overlay tab of the real MainWindow (Tools)
with its new "Overlay tabs" box (tab hotkeys, usage switch, Export usage
summary), in both themes, for the focus-order and naming checks. One
profile per process:

    python tools/ui_audit/run_capture.py <out> capture_tabs.py
    python tools/ui_audit/capture_tabs.py 1080p <out>

Writes <out>/<profile>/<name>.png and <out>/<profile>/manifest.json in
capture_redesign.py's format, so a11y_audit.py and contrast_audit.py read it
unchanged. Names:

  tab-<tab>-<case>-<theme>-<backdrop>   the drawer on that tab
  settings-overlay-tabs-<theme>         Tools > Overlay, the new box in view

Profiles other than 1080p capture the Light theme over snow only (the
worst backdrop for it) and Dark over every backdrop, to keep the pack small;
1080p captures every combination.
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
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "evidence" / "tabs") / PROFILE
os.environ["QT_QPA_PLATFORM"] = qpa_for(PROFILE)
os.environ.setdefault("HOME", tempfile.mkdtemp())
os.environ["TZ"] = "UTC"  # "Offline: showing 19:59" and the event times
if hasattr(__import__("time"), "tzset"):
    __import__("time").tzset()

from PyQt6.QtCore import QLocale  # noqa: E402
from PyQt6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
app = QApplication(sys.argv)

import pytest  # noqa: E402

from src.gui import theme  # noqa: E402
from src.gui.sco_overlay import SECTION_ICONS, BlueprintDrawer  # noqa: E402
from src.utils.i18n import set_language  # noqa: E402
from src.utils.settings import AppSettings  # noqa: E402
from tests.gui_window import build_main_window  # noqa: E402
from tools.ui_audit import a11y_audit as a11y  # noqa: E402
from tools.ui_audit import tab_fixtures as fx  # noqa: E402
from tools.ui_audit.contrast import GAME_BACKDROPS  # noqa: E402

SPEC = PROFILES[PROFILE]
OUT.mkdir(parents=True, exist_ok=True)
manifest: list[dict] = []
THEMES = ("dark", "light")


def settle() -> None:
    for _ in range(4):
        app.processEvents()


def snap(name: str, w: QWidget, note: str, area: str, image, new_roots=(),
         chrome: str = "tools") -> None:
    settle()
    path = OUT / f"{name}.png"
    image.save(str(path))
    widgets, chain = a11y.snapshot(w, new_roots, "overlay" if area == "overlay" else "new", chrome)
    manifest.append({
        "name": name, "file": path.name, "note": note, "area": area,
        "logical": [w.width(), w.height()],
        "pixels": [round(image.width()), round(image.height())],
        "dpr": image.devicePixelRatio(),
        "widgets": widgets, "focus_chain": chain,
    })


def over_backdrop(d: QWidget, backdrop: str) -> QPixmap:
    """The see-through drawer as the player sees it over the game (as
    capture_redesign.py draws it; that module opens its own QApplication on
    import, so it is not imported here)."""
    # The profile's scale, drawn for real: the offscreen platform's grabs
    # come out at 1:1 whatever its configured device pixel ratio.
    dpr = max(d.devicePixelRatioF(), SPEC["dpr"])
    pix = QPixmap(round(d.width() * dpr), round(d.height() * dpr))
    pix.setDevicePixelRatio(dpr)
    pix.fill(QColor(GAME_BACKDROPS[backdrop]))
    painter = QPainter(pix)
    d.render(painter)
    painter.end()
    return pix


def grab_at_scale(w: QWidget) -> QPixmap:
    dpr = max(w.devicePixelRatioF(), SPEC["dpr"])
    pix = QPixmap(round(w.width() * dpr), round(w.height() * dpr))
    pix.setDevicePixelRatio(dpr)
    pix.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pix)
    w.render(painter)
    painter.end()
    return pix


def backdrops_for(th: str):
    if PROFILE == "1080p" or th == "dark":
        return tuple(GAME_BACKDROPS)
    return ("snow",)


def capture_tabs() -> None:
    for th in THEMES:
        theme.apply_theme(app, th)
        AppSettings.set_theme(th)
        d = BlueprintDrawer()
        d.set_sections(list(SECTION_ICONS))
        d.show_docked()
        for tab in fx.TAB_ORDER:
            d.open_section(tab)
            page = getattr(d, f"{tab}_page")
            settle()
            for case, what in fx.CASES[tab].items():
                fx.show(page, tab, case)
                settle()
                for backdrop in backdrops_for(th):
                    snap(f"tab-{tab}-{case}-{th}-{backdrop}", d,
                         f"Overlay drawer, {tab.title()} tab: {what}; {th} over {backdrop}",
                         "overlay", over_backdrop(d, backdrop), new_roots=[page],
                         chrome="overlay-chrome")
            fx.reset(page)
        d.close_drawer()
        d.hide()
        d.deleteLater()
        settle()


def capture_settings(tmp: pathlib.Path, mp) -> None:
    """Tools > Overlay with the "Overlay tabs" box scrolled into view."""
    w = build_main_window(tmp / "tabs", mp, "advanced")
    feed = w._home_feed()
    feed._closed = True
    feed._timer.stop()
    w.setGeometry(0, 0, SPEC["win_w"], SPEC["win_h"])
    w.show()
    w._show_page("tools")
    w.tabs.setCurrentWidget(w.tabs.widget(next(
        i for i in range(w.tabs.count())
        if w.tabs.widget(i).isAncestorOf(w.overlay_tab) or w.tabs.widget(i) is w.overlay_tab)))
    settle()
    box = w.overlay_tab._tabs_box
    for th in THEMES:
        theme.apply_theme(app, th)
        AppSettings.set_theme(th)
        w.refresh_action_buttons()
        settle()
        from PyQt6.QtWidgets import QScrollArea
        scroll = next((p for p in _ancestors(box) if isinstance(p, QScrollArea)), None)
        if scroll is not None:
            scroll.ensureWidgetVisible(box, 0, 0)
        settle()
        snap(f"settings-overlay-tabs-{th}", w,
             "Tools > Overlay: the Overlay tabs box (tab hotkeys, usage switch, Export usage "
             "summary)", "new", grab_at_scale(w), new_roots=[box])
    theme.apply_theme(app, "dark")
    AppSettings.set_theme("dark")


def _ancestors(widget):
    p = widget.parentWidget()
    while p is not None:
        yield p
        p = p.parentWidget()


def main() -> None:
    set_language("english")
    tmp = pathlib.Path(tempfile.mkdtemp())
    with pytest.MonkeyPatch.context() as mp:
        capture_settings(tmp, mp)
        set_language("english")
        capture_tabs()
    (OUT / "manifest.json").write_text(json.dumps({
        "profile": PROFILE, "spec": SPEC, "platform": sys.platform,
        "qt": __import__("PyQt6.QtCore", fromlist=["QT_VERSION_STR"]).QT_VERSION_STR,
        "font": QApplication.font().family(),
        "captures": manifest,
    }, indent=1))
    print(f"{PROFILE}: {len(manifest)} captures -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
    os._exit(0)  # skip Qt teardown of the kept-alive windows (see tests/gui_window.py)
