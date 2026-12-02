"""Write and sign ASOP Overlay's update manifest (see src/utils/update_feed.py).

Run by the release workflow after the installer is built:

    python scripts/sign_update_manifest.py \
        --installer dist/ASOPOverlay-3.0.1-asop.2-Setup.exe \
        --version 3.0.1-asop.2 --channel stable \
        --url https://github.com/<repo>/releases/download/v3.0.1-asop.2/ASOPOverlay-3.0.1-asop.2-Setup.exe \
        --notes-url https://github.com/<repo>/releases/tag/v3.0.1-asop.2 \
        --notes-file notes.md --out asop-overlay-stable.json

The private key comes from the ASOP_OVERLAY_SIGNING_KEY environment variable
(base64 of the raw 32-byte Ed25519 seed) and never touches the disk. The key
id comes from ASOP_OVERLAY_SIGNING_KEY_ID (default "test-1"). The script
checks its own output with the app's verifier before it writes it, so a key
the app doesn't trust fails the release instead of the players' updates.

    python scripts/sign_update_manifest.py --new-key

prints a new key pair: the private half for the secret, the public half for
``update_feed.TRUSTED_KEYS``.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.utils import update_feed  # noqa: E402


def new_key() -> None:
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    seed = key.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())
    public = key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    print("private (secret ASOP_OVERLAY_SIGNING_KEY):", base64.b64encode(seed).decode())
    print("public (update_feed.TRUSTED_KEYS):", base64.b64encode(public).decode())


def build_feed(*, installer: Path, version: str, channel: str, url: str,
               notes: str, notes_url: str, seed_b64: str, key_id: str) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    data = installer.read_bytes()
    manifest = {
        "manifestVersion": update_feed.MANIFEST_VERSION,
        "app": update_feed.APP_ID,
        "channel": channel,
        "version": version,
        "url": url,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "notes": notes,
        "notesUrl": notes_url,
    }
    manifest_bytes = json.dumps(manifest, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed_b64, validate=True))
    feed = {
        "manifest": base64.b64encode(manifest_bytes).decode("ascii"),
        "signature": base64.b64encode(key.sign(manifest_bytes)).decode("ascii"),
        "keyId": key_id,
    }
    # The app's own check, so an untrusted key or a bad field fails here.
    update_feed.verify_feed(feed, channel=channel)
    return feed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--new-key", action="store_true")
    ap.add_argument("--installer", type=Path)
    ap.add_argument("--version")
    ap.add_argument("--channel", default=update_feed.DEFAULT_CHANNEL, choices=update_feed.CHANNELS)
    ap.add_argument("--url")
    ap.add_argument("--notes-url", default="")
    ap.add_argument("--notes-file", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    if args.new_key:
        new_key()
        return 0
    missing = [n for n in ("installer", "version", "url", "out") if not getattr(args, n)]
    if missing:
        ap.error("missing: " + ", ".join("--" + n for n in missing))
    seed = os.environ.get("ASOP_OVERLAY_SIGNING_KEY", "").strip()
    if not seed:
        print("ASOP_OVERLAY_SIGNING_KEY is not set", file=sys.stderr)
        return 2
    notes = args.notes_file.read_text(encoding="utf-8") if args.notes_file else ""
    feed = build_feed(
        installer=args.installer, version=args.version, channel=args.channel, url=args.url,
        notes=notes, notes_url=args.notes_url, seed_b64=seed,
        key_id=os.environ.get("ASOP_OVERLAY_SIGNING_KEY_ID", "test-1").strip() or "test-1",
    )
    args.out.write_text(json.dumps(feed, indent=2) + "\n", encoding="utf-8")
    print(f"Signed {args.channel} manifest for {args.version} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
