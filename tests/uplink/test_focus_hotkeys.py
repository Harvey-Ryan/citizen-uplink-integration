"""Chunk 2: game focus, hotkeys, the message loop, and services that need services."""

import threading
import time

from src.uplink.services.game_focus import GameFocus
from src.uplink.services.hotkeys import CHECK_MS, MOD_ALT, MOD_CONTROL, MODIFIER_KEYS, Hotkeys
from src.uplink.services.manager import ServiceManager
from src.uplink.services.winmsg import MessageLoop


def _wait_for(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


# ---- game_focus ---------------------------------------------------------------------------


def test_focus_reports_only_changes():
    exes = {1: "starcitizen.exe", 2: "discord.exe", 3: None}
    f = GameFocus(exe_of=exes.get, current=lambda: 2)
    seen = []
    f.subscribe(seen.append)
    for hwnd in (2, 1, 1, 3, 2, 1):
        f.foreground_changed(hwnd)
    assert seen == [False, True, False, True]
    assert f.hwnd == 1


def test_a_stray_second_event_is_corrected_by_the_confirm_reads():
    """Ryan's PC: alt-tab into the game raised "in front" then, at once, an event for
    another window; reading the real foreground window again puts it right."""
    exes = {1: "starcitizen.exe", 2: "explorer.exe"}
    front = {"hwnd": 1}
    f = GameFocus(exe_of=exes.get, current=lambda: front["hwnd"])
    seen = []
    f.subscribe(seen.append)
    f.window_event(1)
    f.window_event(2)  # the switcher's late notice; the game is still in front
    assert f.in_front and seen == [False, True]
    assert f._loop.on_idle == f.confirm and f._loop.idle_ms == 200
    for _ in range(10):
        f.confirm()
    assert f._loop.on_idle is None  # one second of checks, then no wake-ups
    front["hwnd"] = 0  # mid-switch: no window in front at all
    f.window_event(0)
    assert f.in_front
    front["hwnd"] = 2  # really left
    f.window_event(2)
    assert not f.in_front and f.last_exe == "explorer.exe"


def test_focus_starts_from_the_window_in_front_and_survives_errors():
    def boom(_):
        raise OSError("access denied")

    f = GameFocus(exe_of=lambda h: "starcitizen.exe", current=lambda: 7)
    f.start()
    assert f.in_front
    f.stop()
    assert not f.in_front
    g = GameFocus(exe_of=boom, current=lambda: 7)
    g.foreground_changed(7)
    assert not g.in_front


# ---- hotkeys ------------------------------------------------------------------------------


class Keys:
    def __init__(self):
        self.down = set()

    def __call__(self, vk):
        return vk in self.down


VK_H, VK_CTRL, VK_ALT = 0x48, 0x11, 0x12


def _hotkeys():
    keys, now = Keys(), {"t": 100.0}
    hk = Hotkeys(key_down=keys, clock=lambda: now["t"])
    return hk, keys, now


def test_key_checks_only_while_the_game_is_in_front_with_a_hotkey():
    hk, _, _ = _hotkeys()
    assert not hk.checking()
    unreg = hk.register("help", MOD_CONTROL | MOD_ALT, VK_H, lambda: None)
    assert not hk.checking()  # game not in front: Windows' hotkey only, no timer
    hk.focus_changed(True)
    assert hk.checking()
    unreg()
    assert not hk.checking()  # nothing registered: no timer


def test_key_check_fires_once_per_press_and_needs_the_modifiers():
    hk, keys, now = _hotkeys()
    fired = []
    hk.register("help", MOD_CONTROL | MOD_ALT, VK_H, lambda: fired.append(1))
    keys.down = {VK_H, VK_CTRL}  # Alt missing
    hk.check_keys()
    assert fired == []
    keys.down = {VK_H, VK_CTRL, VK_ALT}
    for _ in range(5):  # held down across several checks
        hk.check_keys()
        now["t"] += CHECK_MS / 1000
    assert fired == [1]
    keys.down = set()
    hk.check_keys()
    now["t"] += 1
    keys.down = {VK_H, VK_CTRL, VK_ALT}
    hk.check_keys()
    assert fired == [1, 1]


def test_key_check_asks_only_about_registered_keys_and_their_modifiers():
    """#587: the key check never asks about any other key."""
    asked = set()
    keys = Keys()

    def key_down(vk):
        asked.add(vk)
        return keys(vk)

    hk = Hotkeys(key_down=key_down, clock=lambda: 100.0)
    hk.register("help", MOD_CONTROL | MOD_ALT, VK_H, lambda: None)
    hk.focus_changed(True)
    for down in (set(), {VK_H}, {VK_H, VK_CTRL}, {VK_H, VK_CTRL, VK_ALT}):
        keys.down = down
        hk.check_keys()
    mods = MOD_CONTROL | MOD_ALT
    allowed = {VK_H} | {vk for flag, vks in MODIFIER_KEYS if flag & mods for vk in vks}
    assert asked and asked <= allowed


def test_same_press_from_windows_and_key_check_fires_once():
    hk, keys, now = _hotkeys()
    fired = []
    hk.register("help", MOD_CONTROL | MOD_ALT, VK_H, lambda: fired.append(1))
    hk_id = next(iter(hk._keys))
    hk.hotkey_message(hk_id)
    keys.down = {VK_H, VK_CTRL, VK_ALT}
    now["t"] += 0.05
    hk.check_keys()
    assert fired == [1]
    hk.hotkey_message(999)  # not ours
    assert fired == [1]


def test_a_failing_callback_is_contained():
    hk, keys, _ = _hotkeys()

    def boom():
        raise ValueError()

    hk.register("x", 0, VK_H, boom)
    keys.down = {VK_H}
    hk.check_keys()


def test_hotkeys_service_uses_game_focus_through_the_manager():
    focus = {}

    def make_focus():
        f = GameFocus(exe_of=lambda h: "starcitizen.exe" if h == 1 else "x.exe", current=lambda: 2)
        focus["f"] = f
        return f

    mgr = ServiceManager({"game_focus": make_focus, "hotkeys": Hotkeys})
    hk = mgr.acquire("hotkeys", "help")
    assert mgr.running() == {"hotkeys": {"help"}, "game_focus": {"service:hotkeys"}}
    focus["f"].foreground_changed(1)
    assert hk.game_in_front
    mgr.release("hotkeys", "help")
    assert mgr.running() == {}


def test_a_failed_dependency_leaves_nothing_running():
    class Broken:
        def start(self):
            raise OSError("no")

        def stop(self):
            pass

    mgr = ServiceManager({"game_focus": Broken, "hotkeys": Hotkeys})
    try:
        mgr.acquire("hotkeys", "help")
    except Exception:
        pass
    assert mgr.running() == {}


# ---- the message loop's portable path -----------------------------------------------------


def test_loop_runs_calls_and_idle_on_its_own_thread_then_stops():
    names = []
    loop = MessageLoop("t", on_start=lambda: names.append(threading.current_thread().name))
    loop.start()
    loop.call(lambda: names.append("call:" + threading.current_thread().name))
    assert _wait_for(lambda: "call:t" in names)
    ticks = []
    loop.set_idle(lambda: ticks.append(1), 10)
    assert _wait_for(lambda: len(ticks) >= 3)
    loop.set_idle(None, None)
    n = len(ticks)
    time.sleep(0.05)
    assert len(ticks) == n
    loop.stop()
    assert names[0] == "t"
