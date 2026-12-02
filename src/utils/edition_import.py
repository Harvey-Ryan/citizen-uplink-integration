"""ASOP Overlay's first run: copy an existing Smart Citizen install (D11).

ASOP Overlay keeps its own registry node and data folder, so a player moving
over from Smart Citizen would otherwise start from nothing: no game folder,
no string overrides, no owned blueprints. On the first start, and only then,
this copies:

* every Smart Citizen setting that an Export Settings backup would carry
  (``AppSettings.is_profile_excluded_key`` leaves out the data and cache
  folder overrides, window placement and one-shot markers), except a setting
  ASOP Overlay already has: the installer's choices (game folder, view mode,
  language, data folder) win;
* each channel folder of Smart Citizen's data folder (user.ini, its
  snapshots, backups, the cached base.ini and enhancement files) into ASOP
  Overlay's, never overwriting a file, and leaving the DataForge cache out
  (an extraction rebuilds it).

Smart Citizen itself is only read: its settings, files and install stay as
they were, and both apps can be used side by side. Portable builds skip all
of this (they never read the registry).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.utils import edition

logger = logging.getLogger(__name__)

# One-shot marker in ASOP Overlay's own settings. Starts with "_", so Export
# Settings never carries it (is_profile_excluded_key).
IMPORT_MARKER = "_edition/smart_citizen_import_done"


@dataclass(frozen=True)
class ImportResult:
    """What the first-run copy did."""
    settings_copied: int
    files_copied: int
    source_dir: Optional[Path]

    @property
    def anything(self) -> bool:
        return bool(self.settings_copied or self.files_copied)


class _NoSettings:
    """Smart Citizen's settings when it has none on this PC."""

    def value(self, key, default=None):
        return default

    def keys(self):
        return []


def _upstream_key_exists() -> bool:
    try:
        import winreg
    except ImportError:  # not Windows: QSettings creates nothing there to worry about
        return True
    path = rf"Software\{edition.UPSTREAM_ORG_NAME}\{edition.UPSTREAM_APP_NAME}"
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ))
        return True
    except OSError:
        return False


def _upstream_settings():
    """Smart Citizen's settings, read only. QSettings on Windows opens its key
    with create-or-open, so on a PC without Smart Citizen it is never asked:
    that would leave an empty Osiris DevWorks key behind."""
    if not _upstream_key_exists():
        return _NoSettings()
    from PyQt6.QtCore import QSettings
    return QSettings(edition.UPSTREAM_ORG_NAME, edition.UPSTREAM_APP_NAME)


def _keys(backend) -> list:
    if hasattr(backend, "allKeys"):
        return list(backend.allKeys())
    return list(backend.keys())


def upstream_data_dir(upstream, docs_base) -> Path:
    """Smart Citizen's data folder: its own override, else Documents\\Smart Citizen.
    *docs_base* is a callable, asked only when there is no override."""
    for key in ("user_data_dir", "UserDataDir"):
        value = upstream.value(key)
        if isinstance(value, str) and value.strip():
            return Path(os.path.expandvars(value.strip())).expanduser()
    return docs_base() / edition.UPSTREAM_DATA_FOLDER_NAME


def settings_to_copy(upstream, ours) -> dict:
    """Smart Citizen's settings that may travel, minus the ones ASOP Overlay has."""
    from src.utils.settings import AppSettings
    have = set(_keys(ours))
    values = {}
    for key in _keys(upstream):
        if key in have:
            continue
        value = upstream.value(key)
        if AppSettings.is_profile_excluded_key(key, value):
            continue
        values[key] = value
    return values


def copy_channel_folders(source: Path, dest: Path) -> int:
    """Copy each channel folder from Smart Citizen's data folder, never
    overwriting and leaving the DataForge cache trees behind."""
    from src.utils.user_ini_manager import _is_dataforge_cache, migrate_user_data_dir
    from src.utils.install_scanner import SC_CHANNELS
    copied = 0
    for channel in SC_CHANNELS:
        src = source / channel
        if not src.is_dir():
            continue
        copied += migrate_user_data_dir(
            src, dest / channel, move=False, exclude=_is_dataforge_cache
        )
    return copied


def import_from_smart_citizen(upstream=None) -> ImportResult:
    """Run the first-run copy once. Safe on every start: after the first run
    (whatever it found) the marker makes it a no-op. Never raises: a failure
    is logged and the app starts as a fresh install."""
    from src.utils.settings import AppSettings
    from src.utils import build_mode

    none = ImportResult(0, 0, None)
    if build_mode.IS_PORTABLE:
        return none
    ours = AppSettings.settings()
    if ours.value(IMPORT_MARKER, False, type=bool):
        return none
    settings_copied = files_copied = 0
    source_dir = None
    try:
        upstream = upstream if upstream is not None else _upstream_settings()
        values = settings_to_copy(upstream, ours)
        if values:
            settings_copied = AppSettings.import_values(values)
        source_dir = upstream_data_dir(upstream, AppSettings._resolve_docs_base)
        if source_dir.is_dir():
            files_copied = copy_channel_folders(source_dir, AppSettings.get_user_data_dir())
    except Exception as exc:  # never keep the app from starting
        logger.warning(f"Copying Smart Citizen's settings failed: {type(exc).__name__}: {exc}")
    ours.setValue(IMPORT_MARKER, True)
    ours.sync()
    if settings_copied or files_copied:
        logger.info(
            f"First run: copied {settings_copied} setting(s) and {files_copied} file(s) "
            f"from Smart Citizen ({source_dir})"
        )
    return ImportResult(settings_copied, files_copied, source_dir)
