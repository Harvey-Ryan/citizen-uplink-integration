"""Capture every screen and state of the CURRENT app (the "before" set).

Playwright and axe-core drive browsers; this app is PyQt6, so they cannot
attach to it. This is the faithful substitute: the real widgets, built from
the real code with fixture data, rendered by Qt's offscreen platform at each
target screen size and device pixel ratio, saved with QWidget.grab().

One profile per process (Qt reads the screen config at start):

    python tools/ui_audit/run_capture.py            # all profiles
    python tools/ui_audit/capture_current.py 1080p  # one

Writes  <out>/<profile>/<name>.png  and  <out>/<profile>/manifest.json, a
record of every captured widget tree (class, object name, accessible name,
text, focus policy, geometry) used by the heuristic audit and the a11y check.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ui_audit.profiles import PROFILES, qpa_for  # noqa: E402

PROFILE = sys.argv[1] if len(sys.argv) > 1 else "1080p"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "evidence" / "before") / PROFILE
os.environ["QT_QPA_PLATFORM"] = qpa_for(PROFILE)
os.environ.setdefault("HOME", tempfile.mkdtemp())

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication(sys.argv)

import pytest  # noqa: E402

from src.gui import theme  # noqa: E402
from src.gui.asop_alert_banner import AlertBanner  # noqa: E402
from src.gui.asop_sign_in_dialog import AsopSignInDialog  # noqa: E402
from src.gui.sco_events_page import EventsPage, EventsView  # noqa: E402
from src.gui.sco_overlay import BlueprintDrawer, ScanLabelWindow, SECTION_ICONS  # noqa: E402
from src.utils import asop_events as ev  # noqa: E402
from src.utils.asop_alerts import parse_alerts  # noqa: E402
from tests.gui_window import build_main_window  # noqa: E402

NOW = datetime(2026, 12, 5, 19, 0, tzinfo=timezone.utc)
SPEC = PROFILES[PROFILE]
OUT.mkdir(parents=True, exist_ok=True)
manifest: list[dict] = []


def _tree(w: QWidget) -> list[dict]:
    rows = []
    for c in [w, *w.findChildren(QWidget)]:
        if not c.isVisibleTo(w) and c is not w:
            continue
        text = ""
        for attr in ("text", "title", "placeholderText"):
            f = getattr(c, attr, None)
            if callable(f):
                try:
                    v = f()
                    if isinstance(v, str) and v:
                        text = v
                        break
                except TypeError:
                    pass
        g = c.geometry()
        rows.append({
            "cls": type(c).__name__,
            "name": c.objectName(),
            "accessibleName": c.accessibleName(),
            "toolTip": c.toolTip()[:120],
            "text": text[:120],
            "focus": c.focusPolicy().name,
            "enabled": c.isEnabled(),
            "w": g.width(), "h": g.height(),
            "font_px": c.fontInfo().pixelSize(),
        })
    return rows


def snap(name: str, w: QWidget, note: str = "") -> None:
    app.processEvents()
    img = w.grab()
    path = OUT / f"{name}.png"
    img.save(str(path))
    manifest.append({
        "name": name, "file": path.name, "note": note,
        "logical": [w.width(), w.height()],
        "pixels": [img.width() * img.devicePixelRatio(), img.height() * img.devicePixelRatio()],
        "dpr": img.devicePixelRatio(),
        "widgets": _tree(w),
    })


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def event_dto(i, minutes, mine=None, name=None, phase="upcoming"):
    return {
        "id": f"e{i}", "name": name or f"Op {i}", "hostGuildId": "100", "hostName": "Fleet 919",
        "hostTag": "F919", "guildId": "100", "startTime": _iso(NOW + timedelta(minutes=minutes)),
        "endTime": None, "phase": phase, "startVersion": "1", "musterPoint": "Lorville gate 3",
        "briefingSummary": None, "vcNames": ["Alpha"], "threadUrl": "https://discord.com/channels/100/200",
        "webUrl": "https://asop.f919.org/dashboard/servers/100", "briefingUrl": None,
        "yes": 3, "maybe": 1, "slots": 4,
        "roles": [{"key": "p", "name": "Pilot", "count": 2, "taken": 1, "waiting": 0, "forMe": True},
                  {"key": "g", "name": "Gunner", "count": 2, "taken": 2, "waiting": 1, "forMe": True}],
        "mine": mine or {"status": None, "role": None, "roleName": None, "waitlistRole": None},
    }


def events_list():
    return ev.parse_events({
        "serverNow": _iso(NOW), "hiddenGuilds": 0,
        "events": [
            event_dto(1, 20, {"status": "yes", "role": "p", "roleName": "Pilot", "waitlistRole": None},
                      name="Hammerhead escort"),
            event_dto(2, 26 * 60, name="Mining op: Aaron Halo"),
            event_dto(3, 3 * 24 * 60, name="Bounty sweep, Pyro"),
        ],
    })


def capture_main_window(tmp: pathlib.Path, mode: str, theme_name: str) -> None:
    theme.apply_theme(app, theme_name)
    with pytest.MonkeyPatch.context() as mp:
        w = build_main_window(tmp / f"{mode}-{theme_name}", mp, mode)
        w.setGeometry(0, 0, SPEC["win_w"], SPEC["win_h"])
        w.show()
        app.processEvents()
        if mode == "simple":
            snap(f"main-simple-{theme_name}", w, "Simple view, first screen after install")
            return
        for i in range(w.tabs.count()):
            w.tabs.setCurrentIndex(i)
            app.processEvents()
            label = w.tabs.tabText(i).lower().replace(" ", "-")
            snap(f"main-{label}-{theme_name}", w, f"Advanced view, {w.tabs.tabText(i)} tab")
        # Overlay and Help are pages of their own since the app layout
        # cleanup (docs/ui-redesign/06-app-layout.md).
        for page in ("overlay", "help"):
            w._show_page(page)
            app.processEvents()
            snap(f"main-{page}-page-{theme_name}", w, f"Advanced view, {page.title()} page")
        w.hide()


def capture_overlay() -> None:
    theme.apply_theme(app, theme.THEME_SCLE)
    # The drawer on each section, at its real size, docked right.
    d = BlueprintDrawer()
    d.set_sections(list(SECTION_ICONS))
    d.show_docked()
    snap("overlay-drawer-closed", d, "Drawer handle only")
    for name in SECTION_ICONS:
        d.open_section(name)
        snap(f"overlay-drawer-{name}", d, f"Drawer open on {name}")
    # Events section: every state the page has.
    page = d.events_page
    page._now = lambda: NOW
    for state in (ev.SIGNED_OUT, ev.NEEDS_PERMISSION, ev.LOADING, ev.OFFLINE):
        if d.open_section_name() != "events":
            d.open_section("events")
        page.set_view(EventsView(state=state))
        snap(f"overlay-events-{state}", d, f"Events: {state}")
    page.set_view(EventsView(state=ev.READY, events=events_list(), loaded_at=NOW))
    snap("overlay-events-ready", d, "Events: list with next op starting in 20 min")
    page.set_view(EventsView(state=ev.READY, events=events_list(), loaded_at=NOW - timedelta(minutes=9)))
    snap("overlay-events-stale", d, "Events: list not updated for 9 minutes")
    page.set_view(EventsView(state=ev.READY, events=ev.parse_events(
        {"serverNow": _iso(NOW), "hiddenGuilds": 0, "events": []}), loaded_at=NOW))
    snap("overlay-events-empty", d, "Events: signed in, nothing scheduled")
    d.close_drawer()
    d.hide()

    # Scan label and alert banner.
    label = ScanLabelWindow()
    label.show_text("2 x Quantanium (Ore)", label.pos())
    snap("overlay-scan-label", label, "Mining scan decoder label")
    label.set_watched(True)
    snap("overlay-scan-label-watched", label, "Scan label, watched ore")
    label.hide()

    banner = AlertBanner()
    banner.offer(parse_alerts([{
        "id": "a1", "kind": "event.starting", "title": "Hammerhead escort starts in 15 min",
        "body": "Muster at Lorville gate 3. Voice: Alpha.", "at": _iso(NOW),
        "expiresAt": _iso(datetime.now(timezone.utc) + timedelta(hours=1)),
    }]))
    banner.show()
    snap("overlay-alert-banner", banner, "ASOP alert banner")
    banner.stop()


def capture_dialogs() -> None:
    theme.apply_theme(app, theme.THEME_SCLE)
    dlg = AsopSignInDialog("ABCD-EFGH", "https://asop.f919.org/link?code=ABCD-EFGH")
    dlg.show()
    snap("dialog-asop-sign-in", dlg, "Current ASOP sign-in (device code) dialog")
    dlg.hide()


def main() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp())
    capture_main_window(tmp, "simple", theme.THEME_SCLE)
    for t in (theme.THEME_SCLE, theme.THEME_DARK, theme.THEME_LIGHT):
        capture_main_window(tmp, "advanced", t)
    capture_overlay()
    capture_dialogs()
    (OUT / "manifest.json").write_text(json.dumps({
        "profile": PROFILE, "spec": SPEC, "platform": sys.platform,
        "qt": __import__("PyQt6.QtCore", fromlist=["QT_VERSION_STR"]).QT_VERSION_STR,
        "captures": manifest,
    }, indent=1))
    print(f"{PROFILE}: {len(manifest)} captures -> {OUT}", flush=True)  # os._exit skips the flush


if __name__ == "__main__":
    main()
    os._exit(0)  # skip Qt teardown of the kept-alive windows (see tests/gui_window.py)
