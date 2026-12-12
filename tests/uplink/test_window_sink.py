"""The app's side of Toad's header and SETTINGS (src/uplink/window_sink.py)."""

import os
from types import SimpleNamespace

from src.uplink import window_sink as ws
from src.uplink.web.window import MemoryStore, WindowState


class FakeSettings:
    show_name = True
    on_stream = False

    @classmethod
    def get_popups_on_stream(cls):
        return cls.on_stream

    @classmethod
    def set_popups_on_stream(cls, on):
        cls.on_stream = on

    @classmethod
    def get_help_show_name(cls):
        return cls.show_name

    @classmethod
    def set_help_show_name(cls, on):
        cls.show_name = on


class FakeHelp:
    def __init__(self):
        self.view = SimpleNamespace(kind="")
        self.names = []

    def set_kind(self, kind):
        self.view.kind = kind
        return kind

    def set_show_name(self, on):
        self.names.append(on)


class App:
    def __init__(
        self,
        on=("help", "party", "presence", "game_words"),
        installed=(),
        signed_in=False,
    ):
        self.on = set(on)
        self.installed = set(installed)
        self.signed = signed_in
        self.help = FakeHelp()
        self.opened = []
        self.updates = 0
        self.sharing = False
        self.applied = True
        self.pinned = []
        self.streams = []
        FakeSettings.show_name = True
        FakeSettings.on_stream = False

    def toggle(self, key):
        self.on ^= {key}
        return True

    def hooks(self):
        return ws.WindowHooks(
            is_on=lambda key: key in self.on,
            installed=lambda key: key in self.installed,
            signed_in=lambda: self.signed,
            help_calls=lambda: self.help if "help" in self.on else None,
            open_page=self.opened.append,
            toggle_module=self.toggle,
            check_updates=lambda: setattr(self, "updates", self.updates + 1),
            sharing=lambda: self.sharing,
            set_sharing=lambda on: setattr(self, "sharing", on),
            words_applied=lambda: self.applied,
            pin=lambda on: self.pinned.append(on) or True,
            screens=lambda: 1,
            next_screen=lambda: False,
            settings=FakeSettings,
            version="3.0.1-asop.2",
            stream_changed=self.streams.append,
        )


def _tiles(hooks):
    return {t["key"]: t for g in hooks.settings() for t in g["tiles"]}


def _lights(hooks):
    return {light["key"]: light for light in hooks.lights()}


def test_the_four_lights_say_what_this_app_has():
    app = App()
    hooks = app.hooks()
    lights = _lights(hooks)
    assert list(lights) == ["words", "discord", "live", "radio"]
    assert (lights["words"]["text"], lights["words"]["state"]) == ("APPLIED", "green")
    assert (lights["discord"]["label"], lights["discord"]["text"]) == (
        "ASOP",
        "NOT SIGNED IN",
    )
    assert (
        lights["live"]["text"] == "NOT INSTALLED"
        and lights["radio"]["text"] == "NOT INSTALLED"
    )
    app.signed, app.applied = True, False
    app.installed = {"radio"}
    app.on.add("radio")
    lights = _lights(hooks)
    assert (
        lights["discord"]["text"] == "SIGNED IN"
        and lights["discord"]["state"] == "green"
    )
    assert (lights["words"]["text"], lights["words"]["state"]) == (
        "NOT APPLIED",
        "amber",
    )
    assert lights["radio"]["text"] == "ON"
    app.applied = None
    assert _lights(hooks)["words"]["text"] == "NO GAME"
    app.on.discard("game_words")
    assert _lights(hooks)["words"]["state"] == "grey"


def test_settings_groups_and_tiles_follow_the_modules():
    app = App()
    hooks = app.hooks()
    assert [g["id"] for g in hooks.settings()] == ["asop", "game", "app", "social"]
    tiles = _tiles(hooks)
    assert tiles["BLink"]["label"] == "SIGN IN TO ASOP"
    assert (
        tiles["BKind"]["sub"] == "ANY HELP"
        and tiles["BName"]["sub"] == "SHOWN ON HELP CALLS"
    )
    assert tiles["BUpCheck"]["sub"] == "v3.0.1-asop.2"
    assert tiles["BSeen"]["sub"] == "OFF"
    app.on -= {"help", "presence"}
    tiles = _tiles(hooks)
    assert (
        tiles["BHelp"]["sub"] == "OFF" and "BKind" not in tiles and "BName" not in tiles
    )
    assert "BSeen" not in tiles
    for tile in tiles.values():
        assert set(tile) == {"key", "label", "sub", "pic", "state", "tip", "off"}


def test_presses_do_what_toads_tiles_did():
    app = App()
    hooks = app.hooks()
    hooks.press("BLink")
    hooks.press("BApply")
    hooks.press("BReadme")
    assert app.opened == ["account", "tools", "help"]
    kinds = []
    for _ in range(5):
        hooks.press("BKind")
        kinds.append(app.help.view.kind)
    assert kinds == ["medic", "backup", "fuel", "mining", ""]
    note = hooks.press("BName")
    assert (
        FakeSettings.show_name is False
        and app.help.names == [False]
        and "leave" in note[0]
    )
    hooks.press("BSeen")
    assert app.sharing is True
    assert hooks.press("BUpCheck")[0].startswith("Checking") and app.updates == 1
    hooks.press("BSocial")
    assert "party" not in app.on
    assert "Apply" in hooks.press("BWords")[0] and "game_words" not in app.on
    # Cockpit and Radio are Anty's: not installed, a press only says so
    assert hooks.press("BLive")[1] == "amber" and "cockpit" not in app.on
    app.installed.add("radio")
    hooks.press("BRadio")
    assert "radio" in app.on
    assert hooks.press("nothing") is None


def test_pop_ups_on_stream_is_toads_tile_with_help_on_or_off():
    app = App()
    hooks = app.hooks()
    assert [t["key"] for t in hooks.settings()[0]["tiles"]] == [
        "BLink",
        "BHelp",
        "BKind",
        "BName",
        "BStream",
    ]
    tile = _tiles(hooks)["BStream"]
    assert (tile["label"], tile["sub"], tile["pic"], tile["state"]) == (
        "POP-UPS",
        "HIDDEN ON STREAM",
        "stream",
        "green",
    )
    note = hooks.press("BStream")
    assert (
        FakeSettings.on_stream is True and app.streams == [True] and note[1] == "amber"
    )
    tile = _tiles(hooks)["BStream"]
    assert (tile["sub"], tile["pic"], tile["state"]) == (
        "SHOWN ON STREAM",
        "stream-shown",
        "amber",
    )
    app.on -= {"help"}
    assert [t["key"] for t in hooks.settings()[0]["tiles"]] == [
        "BLink",
        "BHelp",
        "BStream",
    ]
    hooks.press("BStream")
    assert FakeSettings.on_stream is False and app.streams == [True, False]


def test_help_calls_off_the_help_tile_switches_them_on():
    app = App(on=())
    hooks = app.hooks()
    assert hooks.press("BKind") is None
    hooks.press("BHelp")
    assert "help" in app.on


def test_a_module_that_cant_be_switched_says_so():
    app = App()
    app.toggle = lambda key: False
    hooks = app.hooks()
    assert hooks.press("BSocial")[1] == "amber"


def test_the_window_sends_the_header_and_pins_again_when_the_hooks_come():
    app = App(signed_in=True)
    sent = {}
    state = WindowState(
        sent.update, lambda ms, fn: None, store=MemoryStore({"pin": True})
    )
    state.set_hooks(app.hooks())
    assert sent["version"] == "3.0.1-asop.2" and sent["linked"] is True
    assert app.pinned == [True]
    assert [g["id"] for g in sent["settings"]] == ["asop", "game", "app", "social"]


def test_the_stamp_is_read_once_per_change_of_the_file(tmp_path, monkeypatch):
    game = tmp_path / "LIVE" / "data" / "Localization" / "english"
    game.mkdir(parents=True)
    ini = game / "global.ini"
    reads = []
    from src.utils import install_scanner

    real = install_scanner._read_apply_stamp
    monkeypatch.setattr(
        install_scanner, "_read_apply_stamp", lambda p: reads.append(p) or real(p)
    )
    assert ws.words_applied(None) is None
    assert ws.words_applied(ini) is False  # the game is there, our text isn't
    assert ws.words_applied(tmp_path / "nowhere" / "a" / "b" / "global.ini") is None
    ini.write_text("a=b\n", encoding="utf-8")
    assert ws.words_applied(ini) is False
    assert ws.words_applied(ini) is False
    assert len(reads) == 1
    os.utime(ini, ns=(1, 1))
    ws.words_applied(ini)
    assert len(reads) == 2


def test_pin_and_screen_do_nothing_off_windows_or_with_one_screen(qapp):
    from PyQt6.QtWidgets import QWidget

    widget = QWidget()
    assert ws.set_on_top(widget, True) is False or os.name == "nt"
    assert ws.screen_count() >= 1
    if ws.screen_count() == 1:
        assert ws.move_to_next_screen(widget) is False
    widget.deleteLater()
