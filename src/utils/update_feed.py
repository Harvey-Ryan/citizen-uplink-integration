"""ASOP Overlay's signed update feed.

ASOP serves the newest release of each channel at
``GET {ASOP}/api/desktop/app/latest?app=asop-overlay&channel=<channel>`` as::

    {"manifest": "<base64 of the manifest's UTF-8 JSON>",
     "signature": "<base64 Ed25519 signature of those exact bytes>",
     "keyId": "<which key signed it>"}

or ``{"release": null}`` when the channel has nothing published. The
manifest is written and signed by the release workflow
(``scripts/sign_update_manifest.py``) with a private key held only as a
GitHub Actions secret, so neither ASOP nor GitHub can change what the app
installs: the app checks the signature against the public keys built in
here, then the manifest's own fields, and the download against its size and
SHA-256 (``app_updater.AppUpdateDownloadWorker``). A missing or bad signature
is an error, never an offer.

Keys: ``TRUSTED_KEYS`` may hold more than one, so a new key can ship in a
release signed with the old one before the old one is retired.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import urllib.parse
from dataclasses import dataclass
from typing import Optional

from src.utils import edition
from src.utils.asop_signatures import ASOP_BASE_URL

APP_ID = "asop-overlay"
DEFAULT_CHANNEL = "stable"
CHANNELS = ("stable", "beta")
MAX_FEED_BYTES = 256 * 1024
MANIFEST_VERSION = 1

# keyId -> raw 32-byte Ed25519 public key, base64.
# "ryan-1" is the maintainer's release key: its private half is held offline
# and as the ASOP_OVERLAY_SIGNING_KEY secret on the fork (key id in
# ASOP_OVERLAY_SIGNING_KEY_ID). To rotate, add the new key here, ship a
# release signed with the old one, then sign with the new one and drop the old.
TRUSTED_KEYS = {
    "ryan-1": "wdee61mfwtspXzZAB90Gy6JNGzO10l0TlGvIOV/yoZU=",
}

# Installers are only fetched from the fork's GitHub releases. The SHA-256 is
# signed, so this is a second fence, not the first.
ALLOWED_DOWNLOAD_PREFIXES = (
    "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/",
)

_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class FeedError(Exception):
    """The feed, its signature, or a download did not check out."""


@dataclass(frozen=True)
class Release:
    version: str
    channel: str
    url: str
    size: int
    sha256: str
    notes: str
    notes_url: str


def feed_url(channel: str = DEFAULT_CHANNEL) -> str:
    query = urllib.parse.urlencode({"app": APP_ID, "channel": channel})
    return f"{ASOP_BASE_URL}/api/desktop/app/latest?{query}"


def is_sha256(text: str) -> bool:
    return isinstance(text, str) and bool(_SHA256_RE.fullmatch(text))


def check_download_url(url: str) -> None:
    """Refuses any URL but an https .exe under one of ALLOWED_DOWNLOAD_PREFIXES.
    The URL is parsed, not only compared as text: no user, port, query,
    fragment, backslash, percent-escape or dot segment can carry it elsewhere."""
    bad = FeedError("installer URL is not one of ASOP Overlay's releases")
    if not isinstance(url, str) or any(c in url for c in "\\%?#@") or any(
        ord(c) <= 32 or ord(c) >= 127 for c in url
    ):
        raise bad
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.port is not None or parts.username or parts.password:
        raise bad
    if any(seg in (".", "..") for seg in parts.path.split("/")):
        raise bad
    if not url.lower().startswith(tuple(p.lower() for p in ALLOWED_DOWNLOAD_PREFIXES)):
        raise bad
    if not parts.path.lower().endswith(".exe"):
        raise FeedError("installer URL does not name an .exe")


def _b64(text, what: str) -> bytes:
    if not isinstance(text, str):
        raise FeedError(f"update feed has no {what}")
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise FeedError(f"update feed {what} is not base64") from None


def verify_signature(manifest_bytes: bytes, signature: bytes, key_id: str,
                     trusted_keys: Optional[dict] = None) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    keys = TRUSTED_KEYS if trusted_keys is None else trusted_keys
    public = keys.get(key_id) if isinstance(key_id, str) else None
    if public is None:
        raise FeedError("update feed is signed with a key this version doesn't trust")
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public))
        key.verify(signature, manifest_bytes)
    except InvalidSignature:
        raise FeedError("update feed signature is not valid") from None


def parse_manifest(manifest: dict, channel: str) -> Release:
    """Check a signature-verified manifest's fields."""
    if not isinstance(manifest, dict):
        raise FeedError("update manifest is not an object")
    if manifest.get("manifestVersion") != MANIFEST_VERSION:
        raise FeedError("update manifest version is not supported")
    if manifest.get("app") != APP_ID:
        raise FeedError("update manifest is for another app")
    if manifest.get("channel") != channel:
        raise FeedError("update manifest is for another channel")
    version = manifest.get("version")
    if edition.parse_edition_version(version) is None:
        raise FeedError("update manifest version is not an ASOP Overlay version")
    url = manifest.get("url")
    check_download_url(url)
    size = manifest.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or not (0 < size <= 2 * 1024 ** 3):
        raise FeedError("update manifest size is not valid")
    sha256 = manifest.get("sha256")
    if not is_sha256(sha256):
        raise FeedError("update manifest SHA-256 is not valid")
    notes = manifest.get("notes") or ""
    notes_url = manifest.get("notesUrl") or ""
    if not isinstance(notes, str) or not isinstance(notes_url, str):
        raise FeedError("update manifest notes are not text")
    if notes_url and not notes_url.startswith("https://"):
        notes_url = ""
    return Release(version, channel, url, size, sha256, notes[:20000], notes_url)


def verify_feed(payload, channel: str = DEFAULT_CHANNEL,
                trusted_keys: Optional[dict] = None) -> Optional[Release]:
    """The checked release in an ASOP feed answer, or None when the channel
    has nothing published. Raises FeedError for anything that fails a check."""
    if not isinstance(payload, dict):
        raise FeedError("update feed answer is not an object")
    if "release" in payload and payload["release"] is None and "manifest" not in payload:
        return None
    manifest_bytes = _b64(payload.get("manifest"), "manifest")
    signature = _b64(payload.get("signature"), "signature")
    verify_signature(manifest_bytes, signature, payload.get("keyId"), trusted_keys)
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise FeedError("update manifest is not JSON") from None
    return parse_manifest(manifest, channel)
