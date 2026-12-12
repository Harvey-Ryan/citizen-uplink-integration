"""Which of Smart Citizen's existing switches each module turns off.

Chunk 3 (docs/uplink/chunks/03-switch-existing-features.md): until a feature's
start-up code moves behind its module's entry point, ``MainWindow`` reads the
overlay's switches through ``gated_option``, so a module that is off starts
nothing even while its own switch on the Overlay page stays ticked. Switching
the module on again brings back the player's own choice.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

from typing import Callable, Dict, Tuple

# Smart Citizen's features that already run in the app. Their module switch
# works today through the gates below; every other module waits for its
# entry point (``modules.Module.entry``).
BUILT_IN = ("game_text", "overlay", "events", "jobs", "loot", "trades", "presence", "blueprints",
            "mining")

# Modules that live on Toad Uplink's page: its rail item shows while any is on,
# and WebView2 runs only while the page has been opened and one is on.
PAGE_MODULES = (
    "help", "party", "events", "jobs", "presence", "contracts", "cockpit", "radio", "launcher"
)

# Modules that can't be switched off yet: the string editor is the app's root.
ALWAYS_ON = ("game_text",)

# Overlay option name (``AppSettings.SCO_OPTION_SETTING``) -> modules that must
# all be on for it to count. Every overlay option also needs "overlay".
_OPTION_MODULES: Dict[str, Tuple[str, ...]] = {
    "drawer_events": ("events",),
    "drawer_loot": ("loot",),
    "drawer_trades": ("trades",),
    "drawer_jobs": ("jobs",),
    "drawer_blueprints": ("blueprints",),
    "live_blueprint_watch": ("blueprints",),
    "asop_blueprint_sync": ("blueprints",),
    "scan_decoder": ("mining",),
    "drawer_minerals": ("mining",),
    "drawer_crafting": ("mining",),
    "asop_signatures": ("mining",),
}

# Options that are not part of the overlay: they keep working with it off.
_NOT_OVERLAY = ("asop_blueprint_sync", "asop_error_reports")


def modules_for(option: str) -> Tuple[str, ...]:
    """The modules *option* needs, the overlay first when it is an overlay option."""
    own = _OPTION_MODULES.get(option, ())
    return own if option in _NOT_OVERLAY else ("overlay",) + own


def gated_option(option: str, value: bool, is_on: Callable[[str], bool]) -> bool:
    """*value* (the player's own switch) when every module *option* needs is on."""
    return bool(value) and all(is_on(key) for key in modules_for(option))


def switchable(key: str) -> bool:
    return key not in ALWAYS_ON


def status(key: str, entry_built: bool) -> str:
    """What the Modules page says beside a module: "always" (can't be switched
    off yet), "ready" (switching works), or "later" (listed, not in this build)."""
    if key in ALWAYS_ON:
        return "always"
    if key in BUILT_IN or entry_built:
        return "ready"
    return "later"


def page_wanted(is_on: Callable[[str], bool]) -> bool:
    return any(is_on(key) for key in PAGE_MODULES)
