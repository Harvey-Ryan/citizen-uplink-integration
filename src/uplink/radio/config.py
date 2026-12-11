"""Where the radio streams from: Anty's routing, never written in the repo.

The address comes from the ``UPLINK_RADIO_URL`` environment variable: set on
the PC, or in a ``.env`` file beside the app (a source checkout's root, or the
installed app's folder, where the build writes it from a repository secret).
``.env`` is git-ignored. Without it the radio shows "No station to play".

The page's Content-Security-Policy names the address's origin, filled in when
the page is served (``csp_with_radio``), so the page may play only from there.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

ENV_NAME = "UPLINK_RADIO_URL"
ENV_FILE = ".env"
# index.html's CSP marks where the radio's origin goes.
CSP_MARK = "{{RADIO_ORIGIN}}"


def read_env_file(path: Path) -> dict:
    """KEY=VALUE lines; blank lines, # comments and surrounding quotes ignored."""
    out = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def radio_url(folders: tuple = (), environ=os.environ) -> str:
    """The radio's base address ending in ``/``, or "" when none is set or it
    isn't an https address. The environment wins over ``.env`` files, which are
    read in the order given."""
    raw = environ.get(ENV_NAME, "")
    for folder in folders:
        if raw:
            break
        raw = read_env_file(Path(folder) / ENV_FILE).get(ENV_NAME, "")
    parts = urlsplit(raw.strip())
    if parts.scheme != "https" or not parts.hostname:
        return ""
    url = raw.strip()
    return url if url.endswith("/") else url + "/"


def origin_of(url: str) -> Optional[str]:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else None


def csp_with_radio(page_text: str, url: str) -> str:
    """The page with the radio's origin where its CSP says ``{{RADIO_ORIGIN}}``
    (nothing there when no radio is set, so the page may play from nowhere)."""
    return page_text.replace(CSP_MARK, origin_of(url) or "")
