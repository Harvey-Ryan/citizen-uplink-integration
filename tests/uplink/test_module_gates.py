"""Chunk 3: a module that is off turns off the existing switches it covers."""

from src.uplink import module_gates as g
from src.uplink.modules import BY_KEY, MODULES


def _on(*keys):
    return lambda key: key in keys


def test_every_mapped_module_exists():
    for option in g._OPTION_MODULES:
        for key in g.modules_for(option):
            assert key in BY_KEY
    for key in g.BUILT_IN + g.ALWAYS_ON:
        assert key in BY_KEY


def test_overlay_off_turns_off_every_overlay_option():
    everything_but_overlay = _on(*[m.key for m in MODULES if m.key != "overlay"])
    for option in ("drawer", "drawer_home", "alert_glow", "drawer_events", "scan_decoder",
                   "live_blueprint_watch", "asop_alerts"):
        assert not g.gated_option(option, True, everything_but_overlay)


def test_a_feature_module_turns_off_only_its_own_options():
    no_events = _on(*[m.key for m in MODULES if m.key != "events"])
    assert not g.gated_option("drawer_events", True, no_events)
    assert g.gated_option("drawer_loot", True, no_events)
    no_mining = _on(*[m.key for m in MODULES if m.key != "mining"])
    for option in ("scan_decoder", "drawer_minerals", "drawer_crafting", "asop_signatures"):
        assert not g.gated_option(option, True, no_mining)
    assert g.gated_option("drawer_blueprints", True, no_mining)


def test_the_players_own_switch_still_counts():
    assert not g.gated_option("drawer_events", False, _on(*BY_KEY))
    assert g.gated_option("drawer_events", True, _on(*BY_KEY))


def test_blueprint_upload_needs_blueprints_but_not_the_overlay():
    assert g.gated_option("asop_blueprint_sync", True, _on("blueprints"))
    assert not g.gated_option("asop_blueprint_sync", True, _on("overlay"))
    assert g.gated_option("asop_error_reports", True, _on())


def test_status_words():
    assert g.status("game_text", False) == "always"
    assert not g.switchable("game_text")
    assert g.status("events", False) == "ready"
    assert g.status("radio", False) == "later"
    assert g.status("radio", True) == "ready"
