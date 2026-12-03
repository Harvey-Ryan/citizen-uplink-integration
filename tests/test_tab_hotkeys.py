"""Overlay tab hotkeys (docs/overlay-tabs/spec.md §4): the settings, the
Overlay tab's rows (a clash is refused), and ScoOverlay holding them, a press
opening the drawer on that tab or closing it."""
from __future__ import annotations

import pytest

from src.gui import sco_overlay
from src.gui.global_hotkey import GlobalHotkey
from src.gui.overlay_tab import CLASH_PREFIX, OverlayTab
from src.gui.sco_overlay import TAB_HOTKEY_CLASH, ScoOverlay
from src.utils import asop_tabs
from src.utils.json_settings import JsonSettings
from src.utils.settings import AppSettings

pytestmark = pytest.mark.unit

F7 = ("register", 0x4000, 0x76)


class _FakeUser32:
    def __init__(self):
        self.calls = []

    def RegisterHotKey(self, hwnd, hotkey_id, modifiers, key):  # noqa: N802
        self.calls.append(("register", modifiers, key))
        return True

    def UnregisterHotKey(self, hwnd, hotkey_id):  # noqa: N802
        self.calls.append(("unregister",))
        return True

    def GetAsyncKeyState(self, virtual_key):  # noqa: N802
        return 0


@pytest.fixture
def json_backend(tmp_path):
    saved = AppSettings._backend
    AppSettings._backend = JsonSettings(tmp_path / "config.json")
    yield AppSettings._backend
    AppSettings._backend = saved


@pytest.fixture
def loot_unbuilt(monkeypatch):
    """Loot's page as if not built yet, whichever tab branches have landed."""
    from dataclasses import replace
    monkeypatch.setitem(asop_tabs.TABS, "loot", replace(asop_tabs.TABS["loot"], built=False))


@pytest.fixture
def overlay(qapp, monkeypatch):
    fake = _FakeUser32()
    o = ScoOverlay()
    o.set_reader(None)

    def new(tab):
        hotkey = GlobalHotkey(o, user32=fake)
        hotkey.activated.connect(lambda t=tab: o.toggle_tab(t))
        return hotkey

    monkeypatch.setattr(o, "_new_tab_hotkey", new)
    problems = []
    o.tab_hotkey_problem.connect(lambda tab, p: problems.append((tab, p)))
    yield o, fake, problems
    o.stop()


class TestSettings:
    def test_defaults_and_round_trip(self, json_backend):
        assert AppSettings.get_sco_tab_hotkeys() == {t: "" for t in asop_tabs.TAB_ORDER}
        AppSettings.set_sco_tab_hotkey("loot", "Ctrl+Alt+L")
        assert AppSettings.get_sco_tab_hotkey("loot") == "Ctrl+Alt+L"
        assert json_backend.value(AppSettings.SCO_TAB_HOTKEY_PREFIX + "loot") == "Ctrl+Alt+L"
        AppSettings.set_sco_tab_hotkey("loot", "")
        assert AppSettings.get_sco_tab_hotkey("loot") == ""

    def test_in_the_settings_backup_defaults(self):
        defaults = AppSettings.profile_default_values()
        for tab in asop_tabs.TAB_ORDER:
            assert defaults[AppSettings.SCO_TAB_HOTKEY_PREFIX + tab] == ""
        assert defaults[AppSettings.SCO_TAB_USAGE] is False


class TestOverlayHoldsThem:
    def test_held_only_while_running_and_only_for_built_tabs(self, loot_unbuilt, overlay):
        o, fake, problems = overlay
        o.set_tab_hotkeys({"events": "F7", "loot": "F8"})
        assert fake.calls == []                                  # not running
        o.start()
        assert fake.calls == [F7]                                # loot's page is not built
        assert "loot" not in o._tab_hotkeys or not o._tab_hotkeys["loot"].registered
        o.set_tab_hotkeys({"events": ""})
        assert fake.calls[-1] == ("unregister",)
        o.set_tab_hotkeys({"events": "F7"})
        o.stop()
        assert fake.calls[-1] == ("unregister",)

    def test_a_clash_with_the_drawer_hotkey_is_not_held(self, overlay):
        o, fake, problems = overlay
        o.set_drawer_hotkey("F7")
        o.set_tab_hotkeys({"events": "f7"})
        o.start()
        assert ("events", TAB_HOTKEY_CLASH) in problems
        assert fake.calls == []        # the drawer's own hotkey is the real GlobalHotkey
        o.set_tab_hotkeys({"events": "F8"})
        assert problems[-1] == ("events", "")

    def test_a_press_opens_that_tab_and_a_second_closes_it(self, overlay, monkeypatch):
        o, fake, _ = overlay
        monkeypatch.setattr(sco_overlay, "foreground_window", lambda: 4242)
        monkeypatch.setattr(sco_overlay, "give_focus_back", lambda w: True)
        o.set_tab_hotkeys({"events": "F7"})
        o.start()
        drawer = o.drawer
        monkeypatch.setattr(drawer, "activateWindow", lambda: None)
        assert drawer.isVisible()
        o._tab_hotkeys["events"].activated.emit()
        assert drawer.is_open() and drawer.open_section_name() == "events"
        o._tab_hotkeys["events"].activated.emit()
        assert not drawer.is_open()

    def test_another_tab_open_switches_to_this_one(self, overlay, monkeypatch):
        o, _, _ = overlay
        monkeypatch.setattr(sco_overlay, "foreground_window", lambda: 4242)
        monkeypatch.setattr(sco_overlay, "give_focus_back", lambda w: True)
        o.start()
        monkeypatch.setattr(o.drawer, "activateWindow", lambda: None)
        o.drawer.open_section("blueprints")
        o.toggle_tab("events")
        assert o.drawer.is_open() and o.drawer.open_section_name() == "events"

    def test_a_tab_not_shown_does_nothing(self, loot_unbuilt, overlay):
        o, _, _ = overlay
        o.start()
        o.toggle_tab("loot")
        assert not o.drawer.is_open()


class TestOverlayTabRows:
    def test_rows_are_named_and_keyboard_operable(self, qapp, json_backend, loot_unbuilt):
        tab = OverlayTab()
        label, edit, set_btn, clear_btn = tab._tab_rows["events"]
        assert label.buddy() is edit
        assert edit.accessibleName() and set_btn.accessibleName() and clear_btn.accessibleName()
        assert set_btn.text() and clear_btn.text()
        assert not tab._tab_row_widgets["events"].isHidden()
        assert not tab._tab_row_widgets["loot"].isVisibleTo(tab)   # page not built

    def test_a_recorded_hotkey_is_saved(self, qapp, json_backend):
        tab = OverlayTab()
        changed = []
        tab.options_changed.connect(lambda: changed.append(True))
        tab._on_tab_hotkey_recorded("events", "Ctrl+Alt+E")
        assert AppSettings.get_sco_tab_hotkey("events") == "Ctrl+Alt+E" and changed

    def test_a_clash_is_refused_and_says_why(self, qapp, json_backend):
        AppSettings.set_sco_drawer_hotkey("Ctrl+Shift+O")
        AppSettings.set_sco_tab_hotkey("loot", "Ctrl+Alt+L")
        tab = OverlayTab()
        tab._on_tab_hotkey_recorded("events", "Ctrl+Shift+O")
        assert AppSettings.get_sco_tab_hotkey("events") == ""
        assert tab._tab_problems["events"] == CLASH_PREFIX + asop_tabs.CLASH_DRAWER
        assert not tab._tab_hotkey_problem.isHidden()
        tab._on_tab_hotkey_recorded("events", "Ctrl+Alt+L")
        assert tab._tab_problems["events"] == CLASH_PREFIX + "loot"
        assert AppSettings.get_sco_tab_hotkey("events") == ""

    def test_the_overlays_problem_is_shown(self, qapp, json_backend):
        tab = OverlayTab()
        tab.set_tab_hotkey_problem("events", asop_tabs.HOTKEY_CLASH)
        assert tab._tab_hotkey_problem.text() and not tab._tab_hotkey_problem.isHidden()
        tab.set_tab_hotkey_problem("events", "")
        assert tab._tab_hotkey_problem.isHidden()
