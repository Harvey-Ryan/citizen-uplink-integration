"""Toad Uplink's window part of the page (src/uplink/web/window.py)."""

import re
from pathlib import Path

from src.uplink.web.window import (
    LIVE_PAGES,
    MFD_DEFAULT,
    NOTE_LONG_MS,
    NOTE_MS,
    MemoryStore,
    NoHooks,
    WindowState,
    _clean_kept,
)

WEB = Path(__file__).resolve().parents[2] / "src" / "uplink" / "web"


class Recorder:
    def __init__(self):
        self.ui = {}
        self.calls = []
        self.timers = []

    def set_ui(self, **values):
        self.calls.append(values)
        self.ui.update(values)

    def schedule(self, ms, fn):
        self.timers.append((ms, fn))


def _window(store=None, hooks=None):
    rec = Recorder()
    win = WindowState(rec.set_ui, rec.schedule, store=store, hooks=hooks)
    rec.ui.update(win.ui())
    return win, rec


def _tool(rec, key):
    return next(t for t in rec.ui["tools"] if t["key"] == key)


def test_every_header_key_of_the_page_is_answered():
    tabs = re.findall(
        r"\['(\w+)', '[A-Z ]+', ", (WEB / "app.js").read_text(encoding="utf-8")
    )
    assert "contracts" in tabs and "settings" in tabs
    win, rec = _window()
    for key in tabs:
        rec.calls.clear()
        win.act("page", key)
        assert rec.calls, key
    tools = re.search(
        r"const TOOL_ORDER = \[([^\]]+)\]", (WEB / "app.js").read_text(encoding="utf-8")
    )
    assert {t["key"] for t in rec.ui["tools"]} == set(
        re.findall(r"'(\w+)'", tools.group(1))
    )


def test_tabs_flight_and_unknown_pages():
    win, rec = _window()
    assert rec.ui["page"] == "cockpit"
    win.act("page", "flight")
    assert rec.ui["page"] == "ship"
    win.act("page", "ops")
    assert rec.ui["page"] == "ops"
    rec.calls.clear()
    win.act("page", "nowhere")
    win.act("page", 3)
    assert rec.calls == [] and rec.ui["page"] == "ops"


def test_contracts_is_the_drawer_and_is_never_lit_on_settings():
    win, rec = _window()
    win.act("page", "contracts")
    assert rec.ui["drawer"] is True and rec.ui["page"] == "cockpit"
    win.act("page", "contracts")
    assert rec.ui["drawer"] is False
    win.act("page", "contracts")
    win.act("page", "settings")
    assert rec.ui["page"] == "settings" and rec.ui["drawer"] is False
    win.act("page", "contracts")
    assert rec.ui["page"] == "cockpit" and rec.ui["drawer"] is True


def test_a_light_opens_settings():
    win, rec = _window()
    win.act("light", "discord")
    assert rec.ui["page"] == "settings"
    win.act("page", "ops")
    win.act("light", "nope")
    assert rec.ui["page"] == "ops"


def test_lock_ignores_presses_until_unlocked():
    win, rec = _window()
    win.act("tool", "BLock")
    assert rec.ui["locked"] is True and _tool(rec, "BLock")["text"] == "LOCKED"
    win.act("page", "ops")
    win.act("mfd", {"slot": 0, "dir": 1})
    assert rec.ui["page"] == "cockpit" and rec.ui["mfd"]["slots"] == list(MFD_DEFAULT)
    win.act("lockpress", None)
    win.act("unlock", None)
    assert rec.ui["locked"] is False and _tool(rec, "BLock")["text"] == "LOCK"
    win.act("page", "ops")
    assert rec.ui["page"] == "ops"


def test_mfd_screens_step_wrap_and_are_kept():
    store = MemoryStore()
    win, rec = _window(store=store)
    win.act("mfd", {"slot": 0, "dir": 1})
    assert rec.ui["mfd"]["slots"][0] == "config"
    win.act("mfd", {"slot": 2, "dir": 1})  # diag -> self (wraps)
    assert rec.ui["mfd"]["slots"][2] == "self"
    win.act("mfd", {"slot": 2, "dir": -1})
    assert rec.ui["mfd"]["slots"][2] == "diag"
    for bad in (
        {"slot": 4, "dir": 1},
        {"slot": 0, "dir": 2},
        {"slot": True, "dir": 1},
        {"slot": "0", "dir": 1},
    ):
        win.act("mfd", bad)
    win.act("mfdcfg", "gunnery")
    win.act("mfdcfg", "nope")
    assert rec.ui["mfd"] == {
        "slots": ["config", "config", "diag", "weapons"],
        "cfg": "gunnery",
    }
    _, again = _window(store=store)
    assert again.ui["mfd"] == {
        "slots": ["config", "config", "diag", "weapons"],
        "cfg": "gunnery",
    }


def test_edit_panels_only_on_live_pages_and_hidden_panels_are_kept():
    store = MemoryStore()
    win, rec = _window(store=store)
    win.act("tool", "BEdit")
    assert rec.ui["edit"] is False and rec.ui["note"]["state"] == "amber"
    assert _tool(rec, "BEdit")["off"] is True
    win.act("page", "onfoot")
    assert _tool(rec, "BEdit")["off"] is False
    win.act("tool", "BEdit")
    assert rec.ui["edit"] is True
    win.act("hide", "vitals")
    win.act("hide", "vitals")
    win.act("hide", "bad id!")
    assert rec.ui["hidden"] == ["vitals"]
    win.act("btn", "BEditDone")
    assert rec.ui["edit"] is False
    win.act("page", "ship")
    assert rec.ui["hidden"] == []
    win.act("page", "onfoot")
    assert rec.ui["hidden"] == ["vitals"]
    _, again = _window(store=store)
    assert again is not None and store.load()["hidden"] == {"onfoot": ["vitals"]}
    win.act("show", "vitals")
    assert rec.ui["hidden"] == [] and store.load()["hidden"] == {}
    win.act("page", "ops")
    win.act("hide", "vitals")
    assert store.load()["hidden"] == {}


def test_leaving_a_live_page_ends_editing():
    win, rec = _window()
    win.act("page", "mfd")
    win.act("tool", "BEdit")
    win.act("page", "ops")
    assert rec.ui["edit"] is False
    win.act("page", "mfd")
    assert rec.ui["edit"] is False


def test_notes_go_away_by_themselves_but_a_newer_one_stays():
    win, rec = _window()
    win.note("Saved.")
    assert rec.ui["note"] == {"text": "Saved.", "state": "green"}
    assert rec.timers[-1][0] == NOTE_MS
    first = rec.timers[-1][1]
    win.note("Oops.", "red")
    assert rec.timers[-1][0] == NOTE_LONG_MS
    first()  # the first note's timer must not clear the second
    assert rec.ui["note"]["text"] == "Oops."
    rec.timers[-1][1]()
    assert rec.ui["note"] is None
    win.note("Busy...", "grey")
    assert rec.ui["note"]["text"] == "Busy..." and len(rec.timers) == 2
    win.act("note-x", None)
    assert rec.ui["note"] is None


class Hooks(NoHooks):
    def __init__(self, screens=1, pin_ok=True):
        self.n = screens
        self.pin_ok = pin_ok
        self.pinned = None
        self.moved = 0
        self.pressed = []

    def lights(self):
        return [
            {"key": "discord", "label": "ASOP", "text": "SIGNED IN", "state": "green"}
        ]

    def settings(self):
        return [
            {"id": "asop", "title": "ASOP", "tiles": [{"key": "BLink", "label": "X"}]}
        ]

    def press(self, key):
        self.pressed.append(key)
        return ("Done.", "green") if key == "BLink" else None

    def pin(self, on):
        self.pinned = on
        return self.pin_ok

    def screens(self):
        return self.n

    def next_screen(self):
        self.moved += 1
        return True


def test_pin_and_screen_go_through_the_apps_hooks():
    store = MemoryStore()
    hooks = Hooks(screens=2)
    win, rec = _window(store=store, hooks=hooks)
    assert _tool(rec, "BScreen")["off"] is False
    win.act("tool", "BPin")
    assert (
        hooks.pinned is True
        and _tool(rec, "BPin")["text"] == "PINNED"
        and store.load()["pin"] is True
    )
    win.act("tool", "BScreen")
    assert hooks.moved == 1
    win2, rec2 = _window(hooks=Hooks(screens=1, pin_ok=False))
    win2.act("tool", "BPin")
    assert _tool(rec2, "BPin")["text"] == "PIN" and rec2.ui["note"]["state"] == "amber"
    win2.act("tool", "BScreen")
    assert "one screen" in rec2.ui["note"]["text"]
    assert _tool(rec2, "BScreen")["off"] is True


def test_settings_tiles_lights_and_presses_come_from_the_app():
    hooks = Hooks()
    win, rec = _window(hooks=hooks)
    assert rec.ui["lights"][0]["key"] == "discord"
    assert rec.ui["settings"][0]["tiles"][0]["key"] == "BLink"
    rec.calls.clear()
    win.act("btn", "BLink")
    assert hooks.pressed == ["BLink"] and rec.ui["note"]["text"] == "Done."
    assert any("settings" in c and "lights" in c for c in rec.calls)


def test_a_failing_hook_never_breaks_the_page():
    class Broken(NoHooks):
        def lights(self):
            raise RuntimeError("boom")

        def press(self, key):
            raise RuntimeError("boom")

    win, rec = _window(hooks=Broken())
    assert rec.ui["lights"] == []
    win.act("btn", "BLink")
    assert rec.ui["lights"] == []


def test_auto_and_pop_out_say_why_they_are_off():
    win, rec = _window()
    assert _tool(rec, "BAuto")["off"] is True and _tool(rec, "BPop")["off"] is True
    win.act("tool", "BAuto")
    assert "Cockpit" in rec.ui["note"]["text"]
    win.act("tool", "BPop")
    assert "POP OUT" in rec.ui["note"]["text"]


def test_a_broken_or_strange_store_is_cleaned():
    assert _clean_kept(None)["mfd"] == list(MFD_DEFAULT)
    kept = _clean_kept(
        {
            "mfd": ["self", "nope", "diag", 3],
            "cfg": "x",
            "hidden": {
                "onfoot": ["ok-1", "<script>", 5],
                "ops": ["a"],
                "ship": "x",
                "mfd": [],
            },
            "pin": "yes",
        }
    )
    assert kept == {
        "mfd": ["self", "config", "diag", "weapons"],
        "cfg": "flight",
        "hidden": {"onfoot": ["ok-1"]},
        "pin": False,
    }
    assert set(kept["hidden"]) <= set(LIVE_PAGES)

    class Bad:
        def load(self):
            return ["not", "a", "dict"]

        def save(self, data):
            raise OSError("read-only")

    win, rec = _window(store=Bad())
    win.act("mfd", {"slot": 1, "dir": 1})
    assert rec.ui["mfd"]["slots"][1] == "weapons"
