"""One login: ASOP website links opened from the app arrive signed in (Qt-free).

ASOP Overlay and the ASOP website share one Discord sign-in. When the app
opens an ASOP page (``/dashboard...`` or ``/tools...``) and the player is
signed in, it asks ASOP for a one-time code (``POST /api/desktop/web-link``,
scope ``web:link``) and opens ``/api/auth/desktop-link?code=...`` instead, so
the browser lands on the same page already signed in. The code works once,
for a minute.

Anything that goes wrong (ASOP switched it off, an older sign-in without
``web:link``, no network, a strange answer) opens the plain page instead:
this never stops a link from opening. As with the sign-in page, the address
the browser is sent to is built here, never taken from the server's answer.
"""

from __future__ import annotations

import logging
import re
import urllib.parse

from src.utils.asop_link import AsopError, request_json
from src.utils.asop_signatures import ASOP_BASE_URL

logger = logging.getLogger(__name__)

DESKTOP_LINK_URL = ASOP_BASE_URL + "/api/auth/desktop-link"
# Short: the player clicked and is waiting for a browser.
WEB_LINK_TIMEOUT_S = 5
_CODE_RE = re.compile(r"^asopw_[A-Za-z0-9_-]{43}$")
# The pages ASOP will land a link on (its safeReturnPath rule).
_PAGE_RE = re.compile(r"^/(?:dashboard|tools)(?:[/?#]|$)")
_BASE = urllib.parse.urlsplit(ASOP_BASE_URL)


def asop_page_path(url: str) -> str | None:
    """The path (with query and fragment) of *url* when it is an ASOP
    dashboard or tools page, else None."""
    try:
        parts = urllib.parse.urlsplit(url or "")
    except ValueError:
        return None
    if parts.scheme != _BASE.scheme or parts.netloc.lower() != _BASE.netloc.lower():
        return None
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    if parts.fragment:
        path += "#" + parts.fragment
    if not _PAGE_RE.match(path) or "//" in path or "\\" in path or len(path) > 512:
        return None
    return path


def signed_in_url(url: str, token: str | None, request=request_json) -> str:
    """*url*, or a one-time link that opens it signed in when that's possible.

    Never raises: every failure answers *url* itself."""
    path = asop_page_path(url)
    if not path or not token:
        return url
    try:
        data = request("POST", "/web-link", token=token, body={"path": path},
                       timeout=WEB_LINK_TIMEOUT_S)
    except AsopError as exc:
        # not_enabled (switched off), missing_scope (an older sign-in), offline...
        logger.info("ASOP: opening the page without signing in (%s)", exc.code or exc.status)
        return url
    except Exception as exc:  # noqa: BLE001 - a link must always open
        logger.warning("ASOP: web link failed (%s); opening the page as is", type(exc).__name__)
        return url
    code = data.get("code") if isinstance(data, dict) else None
    if not isinstance(code, str) or not _CODE_RE.match(code):
        return url
    return DESKTOP_LINK_URL + "?code=" + code
