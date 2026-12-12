"""Chunk 3: the Modules tab, and the window following its switches."""

import json

import pytest

from src.uplink.modules import MODULES, ModuleSwitches, setting_key
from src.gui.main_window import _module_on, _sco_option
from src.utils.settings import AppSettings
from tests.gui_window import build_main_window, retire_main_window
from tests.uplink.test_modules import FakeStore

pytestmark = [pytest.mark.unit]


def _tab(qapp, values=None):
    from src.gui.modules_tab import ModulesTab

    store = FakeStore(values)
    return ModulesTab(ModuleSwitches(store)), store


def test_one_switch_per_module_showing_the_saved_choice(qapp):
    tab, _ = _tab(qapp, {setting_key("events"): False})
    assert set(tab.checks) == {m.key for m in MODULES}
    assert not tab.checks["events"].isChecked()
    assert tab.checks["loot"].isChecked()


def test_game_text_cannot_be_switched_off_yet(qapp):
    tab, _ = _tab(qapp, {setting_key("game_text"): False})
    assert tab.checks["game_text"].isChecked()
    assert not tab.checks["game_text"].isEnabled()


def test_a_click_saves_and_says_so(qapp):
    tab, store = _tab(qapp)
    seen = []
    tab.switches_changed.connect(lambda: seen.append(1))
    tab.checks["loot"].setChecked(False)
    assert store.values[setting_key("loot")] is False
    assert seen == [1]


def test_low_power_switches_off_the_heavy_modules(qapp):
    on = {setting_key(m.key): True for m in MODULES}
    tab, store = _tab(qapp, on)
    seen = []
    tab.switches_changed.connect(lambda: seen.append(1))
    tab.low_power_btn.click()
    for m in MODULES:
        assert tab.checks[m.key].isChecked() == (not m.low_power_off)
    assert seen == [1]
    tab.low_power_btn.click()  # nothing left to switch off: no change sent
    assert seen == [1]


def test_a_failed_start_is_shown(qapp):
    tab, _ = _tab(qapp)
    tab.set_failed({"radio": "no address"})
    assert "no address" in tab._notes["radio"].text()


@pytest.fixture(scope="module")
def window(qapp, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("modules_tab")
    with pytest.MonkeyPatch.context() as patch:
        win = build_main_window(tmp, patch, AppSettings.UI_MODE_ADVANCED)
        yield win
        retire_main_window(win)


def _switch(win, key, on):
    win.modules_tab.checks[key].setChecked(on)


def test_window_has_the_modules_tab_and_runs_only_built_modules(window):
    """Help calls, parties (chunk 9) and contracts are the modules with their own entry point."""
    assert window.tabs.widget(window._modules_tab_index) is window.modules_tab
    assert window._module_host.running() == ["help", "party", "contracts"]


def test_events_off_turns_off_its_drawer_section_at_run_time(window):
    events = AppSettings.SCO_DRAWER_SECTION_PREFIX + "events"
    AppSettings.set_sco_option(events, True)
    _switch(window, "events", False)
    assert not _sco_option(window, events)
    _switch(window, "events", True)
    assert _sco_option(window, events)


def test_blueprints_off_hides_the_tracker_and_the_live_watch(window):
    idx = window._blueprint_tracker_tab_index
    _switch(window, "blueprints", False)
    assert not window.tabs.isTabVisible(idx)
    assert not _sco_option(window, AppSettings.SCO_LIVE_BLUEPRINT_WATCH)
    _switch(window, "blueprints", True)
    assert window.tabs.isTabVisible(idx)


def test_mining_off_turns_off_the_scan_decoder(window):
    AppSettings.set_sco_option(AppSettings.SCO_SCAN_DECODER, True)
    _switch(window, "mining", False)
    assert not _sco_option(window, AppSettings.SCO_SCAN_DECODER)
    _switch(window, "mining", True)
    assert _sco_option(window, AppSettings.SCO_SCAN_DECODER)


def test_overlay_off_refuses_to_start_it(window):
    _switch(window, "overlay", False)
    try:
        window._blueprint_meta = {"x": object()}
        window.sco_btn.setChecked(True)
        assert not window.sco_btn.isChecked()
        assert window._sco_overlay is None
    finally:
        window._blueprint_meta = {}
        _switch(window, "overlay", True)


def test_the_toad_page_item_follows_its_modules(window):
    from src.uplink.module_gates import PAGE_MODULES

    item = window._shell.rail.item("uplink")
    for key in PAGE_MODULES:
        _switch(window, key, False)
    assert item.isHidden()
    window._show_page("uplink")  # nothing to show: goes Home, builds nothing
    assert window._shell.current_page() == "home"
    assert window.__dict__.get("_toad_page") is None
    _switch(window, "help", True)
    assert not item.isHidden()


def test_the_page_is_built_on_opening_and_dropped_when_its_modules_go_off(window):
    from src.uplink.module_gates import PAGE_MODULES

    _switch(window, "help", True)
    window._show_page("uplink")
    page = window._toad_page
    assert window._shell.pages["uplink"] is page
    _switch(window, "radio", not page.radio_on)  # the radio's CSP: the page is built again
    assert window._toad_page is not page and window._shell.current_page() == "uplink"
    for key in PAGE_MODULES:
        _switch(window, key, False)
    window._show_page("uplink")
    assert window.__dict__.get("_toad_page") is None


def test_the_open_page_gets_the_ops_model_and_routes_answers(window):
    sent = []
    _switch(window, "help", True)  # keeps the page up while Events goes off
    _switch(window, "events", True)
    window._show_page("uplink")
    page = window._toad_page
    page.link.models.set = lambda name, value: sent.append((name, value))
    window._push_toad_ops()
    name, model = sent[-1]
    assert name == "ops" and model["on"] and model["why"]  # signed out: says why
    assert page.link.router._routes["rsvp"][0] == "events"
    assert page.link.router._routes["asop"][0] == "events"
    _switch(window, "events", False)
    # (the Crew Board and "In game now" redraw too: take the last OPS model)
    assert [m for n, m in sent if n == "ops"][-1]["on"] is False
    _switch(window, "events", True)


def test_leaving_the_page_closes_webview2_unless_the_radio_is_on(window):
    _switch(window, "help", True)
    _switch(window, "radio", False)
    window._show_page("uplink")
    assert window.__dict__.get("_toad_page") is not None
    window._show_page("home")
    assert window.__dict__.get("_toad_page") is None   # nothing of it left running
    assert window._shell.current_page() == "home"
    _switch(window, "radio", True)
    window._show_page("uplink")
    page = window._toad_page
    window._show_page("home")
    assert window._toad_page is page                    # the radio keeps playing
    window._show_page("uplink")
    assert window._toad_page is page                    # and coming back is instant
    _switch(window, "radio", False)
    window._show_page("home")


def test_the_pages_settings_and_lights_come_from_the_app(window, qapp):
    _switch(window, "help", True)
    _switch(window, "party", True)
    _switch(window, "radio", False)
    window._show_page("uplink")
    ui = window._toad_page.link.ui
    assert [g["id"] for g in ui["settings"]] == ["asop", "game", "app", "social"]
    assert [light["key"] for light in ui["lights"]] == ["words", "discord", "live", "radio"]
    assert ui["linked"] is False and ui["version"]
    keys = {t["key"] for g in ui["settings"] for t in g["tiles"]}
    assert {"BLink", "BKind", "BName", "BWords", "BLive", "BRadio", "BSocial"} <= keys

    # PARTIES on SETTINGS switches the party module, as the Modules tab does
    window._toad_page.link.on_message('{"act": "btn", "arg": "BSocial"}')
    qapp.processEvents()
    assert not _module_on(window, "party") and window._module_host.handle("party") is None
    assert not window.modules_tab.checks["party"].isChecked()
    tiles = [t for g in window._toad_page.link.ui["settings"] for t in g["tiles"]]
    tile = next(t for t in tiles if t["key"] == "BSocial")
    assert tile["sub"] == "OFF"
    window._toad_page.link.on_message('{"act": "btn", "arg": "BSocial"}')
    qapp.processEvents()
    assert _module_on(window, "party") and window._module_host.handle("party") is not None
    window._show_page("home")


def test_pop_ups_hear_the_help_and_party_modules_and_feed_latest(window, qapp):
    popups = window._toad_popups
    _switch(window, "help", True)
    _switch(window, "party", True)
    help_calls = window._module_host.handle("help")
    party = window._module_host.handle("party")
    assert popups._help is help_calls and popups._party is party
    _switch(window, "help", False)
    assert popups._help is None and popups._party is party  # (listeners moved over)
    _switch(window, "help", True)
    assert popups._help is window._module_host.handle("help")

    _switch(window, "radio", False)
    window._show_page("uplink")
    store = window._toad_page.link.models
    latest = json.loads({**store._sent, **store._pending}["latest"])
    assert latest["title"] == "LATEST POP-UPS" and isinstance(latest["items"], list)
    window._show_page("home")
    assert popups._page is None  # (the page was dropped on leaving it)


def test_the_page_shows_the_contracts_module_and_its_switch(window, qapp):
    from src.uplink.page_models import contracts as cm

    def shown():
        store = window._toad_page.link.models
        return json.loads({**store._sent, **store._pending}["contracts"])

    _switch(window, "radio", False)
    _switch(window, "contracts", True)
    window._show_page("uplink")
    assert window._toad_contracts._contracts is window._module_host.handle("contracts")
    assert shown()["empty"] == cm.EMPTY_NO_GAME  # (the test window's game never runs)
    _switch(window, "contracts", False)
    assert window._module_host.handle("contracts") is None
    assert shown()["empty"] == cm.EMPTY_OFF and shown()["rows"] == []
    _switch(window, "contracts", True)
    assert shown()["empty"] == cm.EMPTY_NO_GAME
    window._show_page("home")
    assert window.__dict__.get("_toad_contracts") is None
