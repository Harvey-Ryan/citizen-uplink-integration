"""Toad Uplink's 3D models on demand (merge chunk 11).

The page draws ships and the pilot from ``https://models.toad.local/...``,
which WebView2 maps to :func:`cache_root`. A model it can't load makes it ask
the app once a minute (act ``model``: ``ship:<name>``, ``item:<name>`` or
``pilot``). :class:`ModelFetcher` then, on the shared ``asop_calls`` thread:

1. reads ASOP's model list once per run (``GET /models``, v1.78.0): each
   model's size and hash. Cached files that no longer match it are deleted, so
   the page asks for the new one;
2. asks ASOP for a short-lived link to that one model
   (``GET /models/<kind>/<name>``) and downloads it straight from the bucket;
3. keeps it only when its first bytes, size and hash are right, written in
   one step, and tells the page (``{"t": "model", "key": ...}``).

The cache stays under :data:`CACHE_CAP` (oldest files go first). A cold start
downloads nothing. Which model is asked for is never logged.

No Qt import, so this runs (and is tested) anywhere.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

log = logging.getLogger(__name__)

HOST = "models.toad.local"
MODEL_MAX = 16 * 1024 * 1024  # Toad's MODEL_MAX: no model is bigger
CACHE_CAP = 512 * 1024 * 1024  # every model today is about 216 MB
LINK_TIMEOUT_S = 60
_NAME = re.compile(r"^[a-z0-9_]{1,100}$")

# kind -> (folder under the cache = the page's URL path, file ending, first bytes, list group)
KINDS: Dict[str, Tuple[str, str, bytes, str]] = {
    "ship": ("ships", ".thm", b"\x1f\x8b", "ships"),
    "parts": ("ships", ".parts.json", b"{", "parts"),
    "pilot": ("pilot", ".glb", b"glTF", "pilot"),
    "item": ("pilot/items", ".glb", b"glTF", "items"),
    "rig": ("pilot/rig", ".glb", b"glTF", "rig"),
    "gear": ("gear", ".glb", b"glTF", "gear"),
}

# What a fetch ended with (for the page and the tests).
ARRIVED, MISSING, REFUSED, FAILED = "arrived", "missing", "refused", "failed"


def cache_root() -> Path:
    """Where the models are kept: local app data, never the synced Documents folder."""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "Smart Citizen" / "uplink-models"
    from src.utils.settings import AppSettings

    return AppSettings.get_user_data_dir() / "uplink-models"


def parse_key(key) -> Optional[Tuple[str, str]]:
    """The page's ``ship:<name>``, ``item:<name>`` or ``pilot`` as (kind, name)."""
    if key == "pilot":
        return "pilot", "pilot"
    if not isinstance(key, str) or ":" not in key:
        return None
    kind, name = key.split(":", 1)
    if kind not in KINDS or kind == "pilot" or not _NAME.match(name):
        return None
    return kind, name


def rel_path(kind: str, name: str) -> str:
    folder, ext, _magic, _group = KINDS[kind]
    return f"{folder}/{name}{ext}"


def size_hash(data: bytes) -> str:
    """Toad's model-list value: size, then the first 16 hex of the SHA-256."""
    return f"{len(data)}-{hashlib.sha256(data).hexdigest()[:16]}"


def listed(models: Optional[dict], kind: str, name: str) -> Optional[str]:
    """The list's size-hash for one model, "" when the list doesn't have it, None without a list."""
    if models is None:
        return None
    group = models.get(KINDS[kind][3])
    if kind == "pilot":
        return group if isinstance(group, str) else ""
    return group.get(name, "") if isinstance(group, dict) else ""


def _download(url: str, limit: int = MODEL_MAX, timeout: float = LINK_TIMEOUT_S) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("a model link must be https")
    req = urllib.request.Request(url, headers={"User-Agent": "SmartCitizen-Uplink"})
    with urllib.request.urlopen(req, timeout=timeout) as res:  # noqa: S310 - https only
        data = res.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the model is too big")
    return data


class ModelFetcher:
    """Fetches one model at a time on the ``asop_calls`` thread (*calls*)."""

    def __init__(
        self,
        calls,
        request: Callable,
        token_fn: Callable[[], Optional[str]],
        root: Optional[Path] = None,
        download: Callable[[str], bytes] = _download,
        cap: int = CACHE_CAP,
    ):
        self._calls = calls
        self._request = request
        self._token_fn = token_fn
        self._root = root
        self._download = download
        self._cap = cap
        self._lock = threading.Lock()
        self._busy: set = set()
        self._models: Optional[dict] = None  # ASOP's list, read once per run

    @property
    def root(self) -> Path:
        if self._root is None:
            self._root = cache_root()
        return self._root

    def want(self, key, done: Callable[[str, str], None]) -> bool:
        """Fetch the page's *key* (one fetch per key at a time); *done(key, outcome)* runs
        on the asop_calls thread. False for a key that can't be a model."""
        parsed = parse_key(key)
        if parsed is None:
            return False
        with self._lock:
            if key in self._busy:
                return True
            self._busy.add(key)

        def job():
            try:
                outcome = self.fetch(*parsed)
            finally:
                with self._lock:
                    self._busy.discard(key)
            done(key, outcome)

        self._calls.run(job)
        return True

    # ---- on the asop_calls thread ---------------------------------------------------------

    def fetch(self, kind: str, name: str) -> str:
        token = self._token_fn()
        if not token:
            return REFUSED
        try:
            models = self._read_list(token)
            want = listed(models, kind, name)
            if want == "":
                return MISSING
            path = self.root / rel_path(kind, name)
            if path.is_file() and (want is None or _file_hash(path) == want):
                return ARRIVED
            link = self._request("GET", f"/models/{kind}/{name}", token=token)
            data = self._download(str((link or {}).get("url", "")))
        except Exception as exc:  # noqa: BLE001 - offline, off, capped: the page asks again later
            status = getattr(exc, "status", None)
            log.info("Toad models: a model was not fetched (%s)", status or type(exc).__name__)
            return REFUSED if status in (401, 403, 404, 429) else FAILED
        if not data.startswith(KINDS[kind][2]) or (want is not None and size_hash(data) != want):
            log.warning("Toad models: a download was not the model the list names; not kept")
            return FAILED
        self._write(path, data)
        self._trim()
        return ARRIVED

    def _read_list(self, token: str) -> Optional[dict]:
        if self._models is None:
            try:
                answer = self._request("GET", "/models", token=token) or {}
            except (
                Exception
            ) as exc:  # noqa: BLE001 - fetch without the list; hashes are checked next run
                log.info(
                    "Toad models: the model list was not read (%s)", getattr(exc, "status", exc)
                )
                return None
            models = answer.get("models")
            if isinstance(models, dict):
                self._models = models
                self._drop_stale(models)
        return self._models

    def _drop_stale(self, models: dict) -> None:
        """Delete cached models the list no longer has, or has in a newer copy."""
        for kind, (folder, ext, _m, _g) in KINDS.items():
            base = self.root / folder
            if not base.is_dir():
                continue
            for path in base.glob("*" + ext):
                name = path.name[: -len(ext)]
                if kind == "ship" and path.name.endswith(".parts.json"):
                    continue
                if not _NAME.match(name) and kind != "pilot":
                    continue
                want = listed(models, kind, name)
                if want is not None and _file_hash(path) != want:
                    _unlink(path)

    def _write(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, path)

    def _trim(self) -> None:
        files = [p for p in self.root.rglob("*") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        for p in sorted(files, key=lambda f: f.stat().st_mtime):
            if total <= self._cap:
                break
            total -= p.stat().st_size
            _unlink(p)


def _file_hash(path: Path) -> str:
    try:
        return size_hash(path.read_bytes())
    except OSError:
        return ""


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass
