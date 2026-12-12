"""ASOP Overlay: ASOP's own edition of Smart Citizen.

Everything that tells this edition apart from upstream Smart Citizen lives
here, so the rest of the code reads one name and upstream changes merge with
few conflicts. ASOP Overlay installs beside Smart Citizen without touching it:
its own installer identity, registry node, data folder, cache folder and
update feed. A first run copies the settings and string overrides of an
existing Smart Citizen install (``edition_import.py``); nothing is ever
written back to Smart Citizen's folders or registry.

The installer (``installer.iss``), the PyInstaller spec, ``build_exe.py`` and
the release workflow carry the same names; ``tests/test_edition.py`` keeps
them in step.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# ── Names ────────────────────────────────────────────────────────────────
PRODUCT_NAME = "ASOP Overlay"
# QSettings organisation + application: HKCU\Software\ASOP\ASOP Overlay.
ORG_NAME = "ASOP"
APP_NAME = PRODUCT_NAME
# Folder name under Documents (user data) and %LOCALAPPDATA% (DataForge cache).
DATA_FOLDER_NAME = PRODUCT_NAME
# The frozen program, ASOPOverlay.exe, and the installer's file name prefix.
EXE_BASENAME = "ASOPOverlay"
# Windows taskbar grouping (SetCurrentProcessExplicitAppUserModelID).
APP_USER_MODEL_ID = "ASOP.Overlay"
# Where the installer writes sc_directory (and every other value it sets).
INSTALLER_REG_PATH = rf"Software\{ORG_NAME}\{APP_NAME}"
# Sent as the User-Agent's product token and as the ASOP device-link label.
USER_AGENT_PRODUCT = EXE_BASENAME

# ── Upstream Smart Citizen, read only by the first-run copy ──────────────
UPSTREAM_PRODUCT_NAME = "Smart Citizen"
UPSTREAM_ORG_NAME = "Osiris DevWorks"
UPSTREAM_APP_NAME = "Smart Citizen"
UPSTREAM_DATA_FOLDER_NAME = "Smart Citizen"
UPSTREAM_REPO_URL = "https://github.com/Osiris-DevWorks/smart-citizen"

# ── Version ──────────────────────────────────────────────────────────────
# ASOP_VERSION.TXT holds "<Smart Citizen version>-asop.<build>", e.g.
# 3.0.1-asop.1. VERSION.TXT stays upstream's version so upstream merges
# don't conflict; the build number counts ASOP releases on top of it.
EDITION_VERSION_FILE = "ASOP_VERSION.TXT"
_EDITION_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-asop\.(\d+)$", re.IGNORECASE)


def _base_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent


def get_edition_version() -> str:
    """The ASOP Overlay version, e.g. ``3.0.1-asop.1``.

    Falls back to Smart Citizen's own version with build 0 when the file is
    missing, so a broken build still compares lower than any real release
    and is offered the next update.
    """
    path = _base_path() / EDITION_VERSION_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
        if parse_edition_version(text) is not None:
            return text
    except OSError:
        pass
    from src.utils.version import get_version
    return f"{get_version()}-asop.0"


def parse_edition_version(text: str):
    """``(major, minor, patch, build)`` for ``3.0.1-asop.4``, else None.

    Unparseable input is None, never "equal": the updater treats it as
    "can't compare" and offers nothing.
    """
    if not isinstance(text, str):
        return None
    match = _EDITION_VERSION_RE.match(text.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def is_newer_edition(latest: str, current: str) -> bool:
    """True only when both parse and *latest* is strictly newer."""
    lt = parse_edition_version(latest)
    ct = parse_edition_version(current)
    if lt is None or ct is None:
        return False
    return lt > ct


# ── Wording ──────────────────────────────────────────────────────────────
# UI strings and the in-app docs keep upstream's text and swap the product
# name when they load, so upstream wording changes need no edits here.
# Only ASOP and Toad Uplink branding shows: no key keeps upstream's name.
REBRAND_KEEP_KEYS: frozenset = frozenset()
# Keys whose upstream text is upstream's own branding, replaced outright in
# every language (proper names, so not translated).
REBRAND_OVERRIDES = {
    "branding.tagline": "ASOP \u00b7 TOAD UPLINK",
}
_REBRAND_PAIRS = (
    ("Smart Citizen Overlay", PRODUCT_NAME),
    ("SMART CITIZEN", PRODUCT_NAME.upper()),
    ("Smart Citizen", PRODUCT_NAME),
    # The Chinese translations' name for upstream.
    ("\u667a\u6167\u516c\u6c11", PRODUCT_NAME),
)


def rebrand_text(text: str) -> str:
    """Swap Smart Citizen's name for this edition's in user-facing text."""
    if not isinstance(text, str):
        return text
    for old, new in _REBRAND_PAIRS:
        text = text.replace(old, new)
    return text


def built_on_markdown() -> str:
    """The credit About shows under its title (Ryan, 2026-12-12), linked to
    upstream's repo. Added after the rebrand, so the name stays."""
    return (
        f"Built on [{UPSTREAM_PRODUCT_NAME}]({UPSTREAM_REPO_URL}), "
        f"created by {UPSTREAM_ORG_NAME}."
    )


def edition_notice_markdown() -> str:
    """The one line at the end of Legal that the Apache License 2.0 asks
    for (section 4): where the code came from."""
    return (
        f"\n\n---\n\nContains code from [{UPSTREAM_PRODUCT_NAME}]({UPSTREAM_REPO_URL}) by "
        f"{UPSTREAM_ORG_NAME}, used under the Apache License 2.0.\n"
    )
