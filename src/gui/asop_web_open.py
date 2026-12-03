"""Opens ASOP website pages from the app, signed in when it can (one login).

``open_asop_url(url)`` is what every "Open on ASOP" button calls. With an
opener installed (MainWindow installs one with the signed-in token), an ASOP
dashboard or tools page is opened through a one-time link
(``asop_web_link.signed_in_url``), asked for on a short-lived thread so the
click never waits on the network; the browser is opened on the GUI thread
when the answer is in. Any other address, or no sign-in, opens at once.
Without an opener (tests, a window not built yet) it opens the page as is.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices

from src.utils import asop_web_link


def _open_in_browser(url: str) -> None:
    if url:
        QDesktopServices.openUrl(QUrl(url))


class AsopWebOpener(QObject):
    """Turns ASOP page links into signed-in ones; lives on the GUI thread."""

    _ready = pyqtSignal(str)

    def __init__(self, token: Callable[[], Optional[str]],
                 resolve=asop_web_link.signed_in_url,
                 open_url: Callable[[str], None] = _open_in_browser, parent=None):
        super().__init__(parent)
        self._token = token
        self._resolve = resolve
        self._open = open_url
        # Emitted from the worker thread, delivered (queued) on this object's thread.
        self._ready.connect(self._open)

    def open(self, url: str) -> None:
        if not url:
            return
        token = None
        if asop_web_link.asop_page_path(url):
            try:
                token = self._token()
            except Exception:  # noqa: BLE001 - no token is just a plain link
                token = None
        if not token:
            self._open(url)
            return
        threading.Thread(target=self._fetch, args=(url, token),
                         name="AsopWebLink", daemon=True).start()

    def _fetch(self, url: str, token: str) -> None:
        try:
            target = self._resolve(url, token)
        except Exception:  # noqa: BLE001 - signed_in_url never raises; belt and braces
            target = url
        self._ready.emit(target or url)


_opener: Optional[AsopWebOpener] = None


def install_opener(opener: Optional[AsopWebOpener]) -> None:
    """Set (or with None, clear) the opener ``open_asop_url`` uses."""
    global _opener
    _opener = opener


def open_asop_url(url: str) -> None:
    """Open *url*: ASOP pages signed in when an opener is installed."""
    if not url:
        return
    if _opener is not None:
        _opener.open(url)
    else:
        _open_in_browser(url)
