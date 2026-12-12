"""Toad Uplink's page inside Smart Citizen (merge chunk 5).

``ToadPage`` is the page as one Qt widget: the web host showing the page folder
(this folder) with three.js and the title font from ``third_party/`` under their
own made-up hosts, a ``ModelStore`` sending what the page draws and an
``ActionRouter`` taking its presses. The page's own life-cycle messages are
answered here:

- ``ready``: the page (re)loaded, so it gets every model and the window's
  state in one ``{"t": "all"}`` message;
- ``vis``: shown or hidden (minimised, tucked into the tray), so nothing is sent
  while nobody can see it, and everything that changed goes when it shows;
- ``error``: a script error on the page, logged.

Every other press goes to the module that registered it (``router``).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.uplink.radio.config import csp_with_radio, radio_url
from src.uplink.web.bridge import ActionRouter, ModelStore
from src.uplink.web.page_theme import css_reader, themed_page
from src.utils.resource_path import get_resource_path

log = logging.getLogger(__name__)

PAGE_HOST = "app.toad.local"
# The app's own folders under their own made-up hosts (index.html's import map
# and comic.css name them; nothing leaves the PC).
EXTRA_HOSTS = {"three.toad.local": "third_party/three", "fonts.toad.local": "third_party/fonts"}
LIFECYCLE = ("ready", "vis", "error")


def page_folder() -> Path:
    return Path(get_resource_path("src/uplink/web"))


def radio_folders() -> tuple:
    """Where a ``.env`` with the radio address may sit: beside the program
    (the build writes it there) and, from source, the checkout's root."""
    import sys

    if getattr(sys, "frozen", False):
        return (Path(sys.executable).parent,)
    return (Path(__file__).resolve().parents[3],)


def extra_folders(models: bool = False) -> Dict[str, Path]:
    """The made-up hosts' folders; with *models* (the party module on) also
    the cache it fills with Toad's 3D models on demand (``models_cache``)."""
    folders = {host: Path(get_resource_path(rel)) for host, rel in EXTRA_HOSTS.items()}
    if models:
        from src.uplink.models_cache import HOST, cache_root

        try:
            root = cache_root()
            root.mkdir(parents=True, exist_ok=True)
            folders[HOST] = root
        except Exception as exc:  # noqa: BLE001 - the page still works, without 3D models
            log.warning("Toad page: no folder for 3D models (%s)", exc)
    return folders


# The page's tabs (Toad's PageInfo; FLIGHT's key is "ship") and the header's
# other presses, which change the window's state rather than a module's.
PAGES = frozenset(("cockpit", "onfoot", "ship", "ground", "mfd", "social", "ops", "calls", "settings"))
PAGE_ALIASES = {"flight": "ship"}
LIGHTS = frozenset(("words", "discord", "live", "radio"))
WINDOW_ACTS = frozenset(("page", "light", "tool", "unlock", "lockpress"))


class PageLink:
    """The page's side of the bridge without Qt widgets (tested on its own).

    *send* posts one JSON text to the page; *schedule(ms, fn)* runs fn once later."""

    def __init__(self, send: Callable[[str], None], schedule, is_on: Callable[[str], bool]):
        self._send = send
        self.models = ModelStore(send, schedule)
        self.router = ActionRouter(is_on, send)
        self.ui: Dict[str, Any] = {"page": "cockpit", "drawer": False}
        self.ready = False

    def set_ui(self, **values: Any) -> None:
        """The window's own state the page reads (``S.ui``); sent at once while ready."""
        self.ui.update(values)
        if self.ready:
            self.models.flush()
            self._send(json.dumps({"t": "ui", "ui": values}, sort_keys=True))

    def _window_act(self, act: str, arg: Any) -> None:
        """The header's own presses (tabs, lights, COCKPIT LOCK), as Toad's window did."""
        if act == "unlock":
            if self.ui.get("locked"):
                self.set_ui(locked=False)
            return
        if self.ui.get("locked"):
            return  # (lockpress: the page already says how to unlock)
        if act == "tool" and arg == "BLock":
            self.set_ui(locked=True)
        elif act == "light" and arg in LIGHTS:
            self.set_ui(page="settings")
        elif act == "page" and isinstance(arg, str):
            page = PAGE_ALIASES.get(arg, arg)
            if page == "contracts":
                # CONTRACTS is the drawer; from SETTINGS it opens on COCKPIT
                if self.ui.get("page") == "settings":
                    self.set_ui(page="cockpit", drawer=True)
                else:
                    self.set_ui(drawer=not self.ui.get("drawer"))
            elif page in PAGES:
                self.set_ui(page=page)

    def on_message(self, text: str) -> None:
        try:
            msg = json.loads(text)
        except ValueError:
            return
        act = msg.get("act") if isinstance(msg, dict) else None
        if act == "ready":
            self.ready = True
            self.models.set_awake(True)
            self.models.send_all(ui=self.ui)
        elif act == "vis":
            self.models.set_awake(msg.get("arg") == "visible")
        elif act == "error":
            log.warning("Toad page: %s", str(msg.get("arg"))[:300])
        elif act in WINDOW_ACTS:
            self._window_act(act, msg.get("arg"))
        elif act is not None:
            self.router.dispatch(text)


LOADER_MISSING = "WebView2Loader.dll not found"


def problem_text(why: str) -> str:
    """What the page shows when WebView2 can't start (*why* from ``WebHost.failed``)."""
    text = "The Toad Uplink page couldn't start: " + why + "."
    if why == LOADER_MISSING:
        text += ("\n\nRunning from source? Fetch WebView2 once with"
                 " python scripts/uplink/fetch_webview2.py, then open the app again.")
    return text


class ToadPage(QWidget):
    """The page as a widget. WebView2 starts on first show (``WebHost``)."""

    def __init__(self, is_on: Callable[[str], bool], parent: Optional[QWidget] = None,
                 user_data_dir: Optional[Path] = None, theme: str = "toad"):
        super().__init__(parent)
        from src.uplink.webhost.host import WebHost

        # The radio's address (Anty's routing) comes from .env or the
        # environment, never the repo; the page's CSP names its origin only
        # while the Radio module is on.
        radio = radio_url(radio_folders()) if is_on("radio") else ""
        # The app's theme recolours the page from outside its files
        # (page_theme.py); a theme change builds the page again.
        self.theme = theme
        read_css, css_cache = css_reader(page_folder()), {}
        self.host = WebHost(
            page_folder(), host_name=PAGE_HOST, user_data_dir=user_data_dir,
            extra_folders=extra_folders(models=is_on("party")),
            rewrite_page=lambda text: csp_with_radio(
                themed_page(text, theme, read_css, css_cache), radio))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.host)
        self.link = PageLink(self.host.post_json, _schedule, is_on)
        self.link.set_ui(radio={"base": radio, "vol": 60, "station": "rockblock"})
        self.host.message_received.connect(self.link.on_message)
        self.host.suspended_changed.connect(lambda s: self.link.models.set_awake(not s))
        # WebView2 that can't start leaves an empty panel: say why instead.
        self.problem = QLabel(self)
        self.problem.setObjectName("toadPageProblem")
        self.problem.setWordWrap(True)
        self.problem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.problem.hide()
        layout.addWidget(self.problem)
        self.host.failed.connect(self._show_problem)

    def _show_problem(self, why: str) -> None:
        self.host.hide()
        self.problem.setText(problem_text(why))
        self.problem.show()

    def close_view(self) -> None:
        self.host.close_view()


def _schedule(ms: int, fn: Callable[[], None]) -> None:
    QTimer.singleShot(ms, fn)
