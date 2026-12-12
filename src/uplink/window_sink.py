"""The app's side of Toad Uplink's window: the header lights, SETTINGS' tiles
and what their presses do, PIN and SCREEN (``web.window.WindowState`` hooks).

Toad's own window (``toad-uplink.ps1``: ``$CardList``, ``$SetTiles``,
``Get-WebUi``) showed four lights (GAME WORDS, DISCORD, LIVE DATA, TOAD RADIO)
and five groups of SETTINGS tiles. In the merged app the same places show
what this app has: the ASOP sign-in in place of Toad's Discord link, the
help module's key, HELP KIND and MY GAME NAME, the game text, the Cockpit and
Radio modules (Anty's: they show as not installed until they are), the app's
update check and who in the org sees you online. Tiles Toad had for things
this app does another way, or not at all yet (the launcher tab, MFD keys,
DEMO, the tray X, party sees, invites, Ko-fi), are left out.

Nothing here runs by itself: each value is worked out when the page asks
(a page switch, a press, the app saying something changed).
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from src.uplink.web.window import NoHooks

log = logging.getLogger(__name__)

# Toad's HELP KIND order and words ($KindInfo): "" = any help.
KIND_ORDER = ("", "medic", "backup", "fuel", "mining")
KIND_WORDS = {
    "": ("ANY HELP", "any"),
    "medic": ("MEDIC", "medic"),
    "backup": ("BACKUP", "backup"),
    "fuel": ("FUEL", "fuel"),
    "mining": ("MINING", "mining"),
}
MODULES_NOTE = "SETTINGS switches it on or off."
PRESS_NOTE = "Press to switch it on or off."


def _tile(key: str, label: str, sub: str, pic: str, state: str, tip: str) -> dict:
    return {
        "key": key,
        "label": label,
        "sub": sub,
        "pic": pic,
        "state": state,
        "tip": tip,
        "off": False,
    }


def _light(key: str, label: str, text: str, state: str, tip: str) -> dict:
    return {"key": key, "label": label, "text": text, "state": state, "tip": tip}


class WindowHooks(NoHooks):
    """*is_on(key)*: a module's switch; *installed(key)*: Cockpit's or Radio's
    code is in this build; *signed_in()*; *help_calls()*: the running help
    module or None; *open_page(key)*: "account", "tools" or "help";
    *toggle_module(key)*: switch a module (False when it can't be);
    *check_updates()*; *sharing()* / *set_sharing(on)*: who in the
    org sees you online; *words_applied()*: True / False, None with no game
    folder; *pin(on)*, *screens()*, *next_screen()*: the window; *settings*:
    ``AppSettings`` (MY GAME NAME is kept there)."""

    def __init__(
        self,
        *,
        is_on: Callable[[str], bool],
        installed: Callable[[str], bool],
        signed_in: Callable[[], bool],
        help_calls: Callable[[], object],
        open_page: Callable[[str], None],
        toggle_module: Callable[[str], bool],
        check_updates: Callable[[], None],
        sharing: Callable[[], bool],
        set_sharing: Callable[[bool], None],
        words_applied: Callable[[], Optional[bool]],
        pin: Callable[[bool], bool],
        screens: Callable[[], int],
        next_screen: Callable[[], bool],
        settings,
        version: str = "",
        stream_changed: Optional[Callable[[bool], None]] = None,
    ):
        self._is_on = is_on
        self._installed = installed
        self._signed_in = signed_in
        self._help_calls = help_calls
        self._open_page = open_page
        self._toggle_module = toggle_module
        self._check_updates = check_updates
        self._sharing = sharing
        self._set_sharing = set_sharing
        self._words_applied = words_applied
        self._pin = pin
        self._screens = screens
        self._next_screen = next_screen
        self._settings = settings
        self._version = version
        self._stream_changed = stream_changed

    # ---- the window keys ----------------------------------------------------------------------

    def pin(self, on: bool) -> bool:
        return self._pin(on)

    def screens(self) -> int:
        return self._screens()

    def next_screen(self) -> bool:
        return self._next_screen()

    def header(self) -> dict:
        return {"version": self._version, "linked": bool(self._signed_in())}

    # ---- the four lights ------------------------------------------------------------------------

    def lights(self) -> List[dict]:
        return [
            self._words_light(),
            self._asop_light(),
            self._module_light("cockpit"),
            self._module_light("radio"),
        ]

    def _words_light(self) -> dict:
        label = "GAME WORDS"
        if not self._is_on("game_words"):
            return _light(
                "words",
                label,
                "OFF",
                "grey",
                "GAME WORDS (Toad's words in the game) are off. " + MODULES_NOTE,
            )
        applied = self._words_applied()
        if applied is None:
            return _light(
                "words",
                label,
                "NO GAME",
                "amber",
                "Set your Star Citizen folder on Game Text > Config, then apply.",
            )
        if not applied:
            return _light(
                "words",
                label,
                "NOT APPLIED",
                "amber",
                "Your game text isn't applied yet: press Apply on Game Text "
                "(close Star Citizen first).",
            )
        return _light(
            "words",
            label,
            "APPLIED",
            "green",
            "Your game text, with Toad's words, is in the game.",
        )

    def _asop_light(self) -> dict:
        if self._signed_in():
            return _light(
                "discord",
                "ASOP",
                "SIGNED IN",
                "green",
                "Signed in to ASOP: help calls, parties, ops and the crew board work.",
            )
        return _light(
            "discord",
            "ASOP",
            "NOT SIGNED IN",
            "grey",
            "Sign in to ASOP (SETTINGS) for help calls, parties, ops and the crew board.",
        )

    def _module_light(self, key: str) -> dict:
        label, light = (
            ("LIVE DATA", "live") if key == "cockpit" else ("TOAD RADIO", "radio")
        )
        text, state, tip = self._module_state(key)
        return _light(light, label, text, state, tip)

    def _module_state(self, key: str) -> Tuple[str, str, str]:
        name = "Cockpit (live data from the game)" if key == "cockpit" else "Toad Radio"
        if not self._installed(key):
            return "NOT INSTALLED", "grey", f"{name} isn't in this version yet."
        if not self._is_on(key):
            return "OFF", "grey", f"{name} is off. " + MODULES_NOTE
        return "ON", "green", f"{name} is on. " + MODULES_NOTE

    # ---- SETTINGS -----------------------------------------------------------------------------

    def settings(self) -> List[dict]:
        groups = [
            (
                "asop",
                "ASOP AND HELP CALLS",
                "your sign-in, your help key, what your calls show",
                self._asop_tiles(),
            ),
            (
                "game",
                "THE GAME",
                "your game text, with Toad's words",
                self._game_tiles(),
            ),
            ("app", "THIS APP", "live data, toad radio, updates", self._app_tiles()),
            ("social", "SOCIALS", "parties, who sees you online", self._social_tiles()),
        ]
        return [
            {"id": gid, "title": title, "sub": sub, "tiles": tiles}
            for gid, title, sub, tiles in groups
        ]

    def _asop_tiles(self) -> List[dict]:
        if self._signed_in():
            tiles = [
                _tile(
                    "BLink",
                    "ASOP",
                    "SIGNED IN",
                    "link",
                    "green",
                    "Signed in to ASOP. Press to open your account (sign out there).",
                )
            ]
        else:
            tiles = [
                _tile(
                    "BLink",
                    "SIGN IN TO ASOP",
                    "WITH DISCORD",
                    "link",
                    "amber",
                    "Sign in to ASOP with Discord: help calls, parties, ops "
                    "and the crew board need it.",
                )
            ]
        help_calls = self._help_calls() if self._is_on("help") else None
        if help_calls is None:
            tiles.append(
                _tile(
                    "BHelp",
                    "HELP CALLS",
                    "OFF",
                    "help-off",
                    "grey",
                    "Help calls are off. " + PRESS_NOTE,
                )
            )
            return tiles + [self._stream_tile()]
        kind = getattr(help_calls.view, "kind", "")
        word, pic = KIND_WORDS.get(kind, KIND_WORDS[""])
        shown = self._settings.get_help_show_name()
        tiles += [
            _tile(
                "BHelp",
                "HELP KEY",
                "CTRL+ALT+H",
                "help",
                "red",
                "Ctrl+Alt+H calls your org for help from anywhere, in the game too. "
                "Press it again to close "
                "the call.",
            ),
            _tile(
                "BKind",
                "HELP KIND",
                word,
                "kind-" + pic,
                "red",
                "What your help calls ask for: any help, a medic, backup, fuel or mining help. "
                "Press for the next one.",
            ),
            _tile(
                "BName",
                "MY GAME NAME",
                "SHOWN ON HELP CALLS" if shown else "HIDDEN ON HELP CALLS",
                "name" if shown else "name-off",
                "green" if shown else "grey",
                "When you call for help, people answering see your in-game name "
                "until the call closes, so "
                "they can add you as a friend and join you. Press to hide it, or to show it again.",
            ),
            self._stream_tile(),
        ]
        return tiles

    def _stream_tile(self) -> dict:
        shown = self._settings.get_popups_on_stream()
        return _tile(
            "BStream",
            "POP-UPS",
            "SHOWN ON STREAM" if shown else "HIDDEN ON STREAM",
            "stream-shown" if shown else "stream",
            "amber" if shown else "green",
            "Pop-ups stay on your screen either way. HIDDEN ON STREAM: OBS, Discord's "
            "screen share and screenshots leave them out. Press to switch.",
        )

    def _game_tiles(self) -> List[dict]:
        on = self._is_on("game_words")
        return [
            _tile(
                "BWords",
                "GAME WORDS",
                "ON" if on else "OFF",
                "check" if on else "check-off",
                "green" if on else "grey",
                "Toad's words in the game text (flavour, division tags, the help hint), on or off. "
                "Apply on Game Text afterwards. Press to switch.",
            ),
            _tile(
                "BApply",
                "GAME TEXT",
                "APPLY AND CHECK",
                "apply",
                "green",
                "Opens Game Text: apply your text (and Toad's words) to the game, and check it.",
            ),
            _tile(
                "BReadme",
                "READ ME",
                "HELP, LOG AND LEGAL",
                "readme",
                "green",
                "What this app does, what it sends, and the log.",
            ),
        ]

    def _app_tiles(self) -> List[dict]:
        tiles = []
        for key, tile_key, label, pic in (
            ("cockpit", "BLive", "LIVE DATA", "live"),
            ("radio", "BRadio", "TOAD RADIO", "radio"),
        ):
            text, state, tip = self._module_state(key)
            tip = tip.replace(MODULES_NOTE, PRESS_NOTE)
            tiles.append(
                _tile(
                    tile_key,
                    label,
                    text,
                    pic if state == "green" else pic + "-off",
                    state,
                    tip,
                )
            )
        tiles.append(
            _tile(
                "BUpCheck",
                "CHECK FOR UPDATES",
                ("v" + self._version) if self._version else "",
                "update",
                "green",
                "Asks now whether a newer ASOP Overlay is out.",
            )
        )
        return tiles

    def _social_tiles(self) -> List[dict]:
        on = self._is_on("party")
        tiles = [
            _tile(
                "BSocial",
                "PARTIES",
                "ON" if on else "OFF",
                "socials" if on else "socials-off",
                "green" if on else "grey",
                (
                    "Parties, crew calls and emotes are on. "
                    if on
                    else "Parties are off. "
                )
                + PRESS_NOTE,
            )
        ]
        if self._is_on("presence"):
            sharing = self._sharing()
            tiles.append(
                _tile(
                    "BSeen",
                    "THE ORG SEES",
                    "ONLINE ONLY" if sharing else "OFF",
                    "seen" if sharing else "seen-off",
                    "green" if sharing else "grey",
                    "What the rest of the org sees on IN GAME NOW. ONLINE ONLY: your name while "
                    "you're in the game. OFF: you're off their lists. Press to switch.",
                )
            )
        return tiles

    # ---- a tile was pressed -------------------------------------------------------------------

    def press(self, key: str) -> Optional[tuple]:
        if key == "BLink":
            self._open_page("account")
        elif key == "BHelp":
            if not self._is_on("help"):
                return self._switch("help", "Help calls")
            return (
                "Ctrl+Alt+H calls for help from anywhere, even in the game. "
                "Press it again to close your "
                "call.",
                "green",
            )
        elif key == "BKind":
            return self._next_kind()
        elif key == "BName":
            return self._flip_name()
        elif key == "BStream":
            return self._flip_stream()
        elif key == "BApply":
            self._open_page("tools")
        elif key == "BReadme":
            self._open_page("help")
        elif key in ("BLive", "BRadio"):
            module = "cockpit" if key == "BLive" else "radio"
            if not self._installed(module):
                return self._module_state(module)[2], "amber"
            return self._switch(
                module, "Live data" if module == "cockpit" else "Toad Radio"
            )
        elif key == "BUpCheck":
            self._check_updates()
            return "Checking for updates...", "green"
        elif key == "BSocial":
            return self._switch("party", "Parties")
        elif key == "BWords":
            done = self._switch("game_words", "Game words")
            if done and done[1] == "green":
                done = (
                    done[0] + " Apply on Game Text to put that in the game.",
                    "green",
                )
            return done
        elif key == "BSeen":
            on = not self._sharing()
            self._set_sharing(on)
            return (
                "The org sees you while you're in the game."
                if on
                else "You're off the org's IN GAME NOW lists."
            ), "green"
        return None

    def _switch(self, module: str, name: str) -> tuple:
        on = not self._is_on(module)
        if not self._toggle_module(module):
            return f"{name} can't be switched here.", "amber"
        return f"{name}: {'on' if on else 'off'}.", "green"

    def _next_kind(self) -> Optional[tuple]:
        help_calls = self._help_calls() if self._is_on("help") else None
        if help_calls is None:
            return None
        kind = getattr(help_calls.view, "kind", "")
        nxt = (
            KIND_ORDER[(KIND_ORDER.index(kind) + 1) % len(KIND_ORDER)]
            if kind in KIND_ORDER
            else ""
        )
        help_calls.set_kind(nxt)
        return "Your help calls ask for: " + KIND_WORDS[nxt][0].lower() + ".", "green"

    def _flip_name(self) -> Optional[tuple]:
        shown = not self._settings.get_help_show_name()
        self._settings.set_help_show_name(shown)
        help_calls = self._help_calls() if self._is_on("help") else None
        if help_calls is not None and hasattr(help_calls, "set_show_name"):
            help_calls.set_show_name(shown)
        return (
            "Your help calls show your in-game name."
            if shown
            else "Your help calls leave your in-game name out."
        ), "green"

    def _flip_stream(self) -> tuple:
        shown = not self._settings.get_popups_on_stream()
        self._settings.set_popups_on_stream(shown)
        if self._stream_changed is not None:
            self._stream_changed(shown)
        return (
            "Pop-ups now show on streams and screenshots."
            if shown
            else "Streams and screenshots leave pop-ups out."
        ), ("amber" if shown else "green")


# ---- what the app gives the hooks -------------------------------------------------------------

_stamp_seen: Dict[str, Tuple[int, int, bool]] = {}


def words_applied(global_ini: Optional[Path]) -> Optional[bool]:
    """Whether *global_ini* (the game's text file) carries this app's apply
    stamp: read once per change of the file (its size and time)."""
    if global_ini is None:
        return None
    try:
        st = os.stat(global_ini)
    except OSError:
        return False if global_ini.parent.parent.is_dir() else None
    key = str(global_ini)
    seen = _stamp_seen.get(key)
    if seen and seen[:2] == (st.st_mtime_ns, st.st_size):
        return seen[2]
    from src.utils.install_scanner import _read_apply_stamp

    applied = bool(_read_apply_stamp(global_ini))
    _stamp_seen.clear()
    _stamp_seen[key] = (st.st_mtime_ns, st.st_size, applied)
    return applied


def set_on_top(widget, on: bool) -> bool:
    """PIN: keep *widget*'s window over the others. ``SetWindowPos`` rather
    than a Qt window flag, which would make the window again (and with it
    WebView2's)."""
    if sys.platform != "win32" or widget is None:
        return False
    import ctypes

    hwnd_topmost, hwnd_notopmost = -1, -2
    swp_nosize, swp_nomove, swp_noactivate = 0x1, 0x2, 0x10
    try:
        return bool(
            ctypes.windll.user32.SetWindowPos(
                ctypes.c_void_p(int(widget.winId())),
                ctypes.c_void_p(hwnd_topmost if on else hwnd_notopmost),
                0,
                0,
                0,
                0,
                swp_nosize | swp_nomove | swp_noactivate,
            )
        )
    except Exception:  # noqa: BLE001 - a window that went away: not pinned
        log.debug("PIN: SetWindowPos failed", exc_info=True)
        return False


def screen_count() -> int:
    from PyQt6.QtGui import QGuiApplication

    return len(QGuiApplication.screens())


def move_to_next_screen(widget) -> bool:
    """SCREEN: the window to the next screen, at the same place on it."""
    from PyQt6.QtGui import QGuiApplication

    screens = QGuiApplication.screens()
    here = widget.screen() if widget is not None else None
    if len(screens) < 2 or here not in screens:
        return False
    there = screens[(screens.index(here) + 1) % len(screens)]
    old, new = here.availableGeometry(), there.availableGeometry()
    maximized = widget.isMaximized()
    if maximized:
        widget.showNormal()
    frame = widget.frameGeometry()
    width, height = min(frame.width(), new.width()), min(frame.height(), new.height())
    x = new.x() + min(max(frame.x() - old.x(), 0), new.width() - width)
    y = new.y() + min(max(frame.y() - old.y(), 0), new.height() - height)
    widget.move(x, y)
    if maximized:
        widget.showMaximized()
    return True


__all__ = [
    "WindowHooks",
    "words_applied",
    "set_on_top",
    "screen_count",
    "move_to_next_screen",
]
