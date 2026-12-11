"""Put Toad Uplink's 3D models on ASOP, from the PC that has them.

For the people who look after the models (AntyChrist first). ASOP keeps them
in a private bucket and hands the app short-lived links (ASOP v1.78.0); this
script is the only way in (ASOP v1.79.0). Nobody needs the bucket's keys:

1. You sign in to ASOP once per run, the same way the app does (a code you
   approve in the browser). Only Discord ids ASOP lists as model uploaders
   (``MODELS_UPLOADERS`` on ASOP's server) may upload; anyone else is refused.
2. The script reads your models folder (Toad's ``api\\models`` layout:
   ``ships\\<name>.thm``, ``ships\\<name>.parts.json``, ``pilot\\pilot.glb``,
   ``pilot\\items\\<name>.glb``, ``pilot\\rig\\<name>.glb``,
   ``gear\\<name>.glb``) and works out each file's size and hash, the way
   Toad's server did.
3. It compares that with ASOP's list and uploads only new or changed files,
   each through a link that takes exactly that file's size.
4. Then it sends the new list, so apps never see a list naming a file that
   isn't there yet. Files you removed drop out of the list.
5. It signs out again.

Usage::

    python scripts/uplink/upload_models.py <models folder> [--dry-run]

``--dry-run`` signs in, compares and prints what it would upload, and changes
nothing. Run it from a source checkout (``pip install -r requirements.txt``
not needed: standard library only).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.uplink.models_cache import KINDS, MODEL_MAX, size_hash  # noqa: E402
from src.utils import asop_link  # noqa: E402

BATCH = 200  # ASOP's MODEL_UPLOAD_BATCH
NAME_OK = __import__("re").compile(r"^[a-z0-9_]{1,100}$")
MAX_NAME = {"ship": 80, "parts": 80, "item": 100, "rig": 100, "gear": 100}
PUT_TRIES = 3

LocalFile = Tuple[str, str, Path, str]  # kind, name, path, size-hash


def _entry(path: Path, magic: bytes) -> Optional[Tuple[str, bytes]]:
    try:
        if path.stat().st_size > MODEL_MAX:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < len(magic) or not data.startswith(magic):
        return None
    return size_hash(data), data


def scan(folder: Path) -> Tuple[dict, List[LocalFile], List[str]]:
    """The model list for *folder* (ASOP's list.json shape), every file in it,
    and the files left out (with why)."""
    listing: dict = {
        "v": 1,
        "ships": {},
        "parts": {},
        "pilot": "",
        "items": {},
        "rig": {},
        "gear": {},
    }
    files: List[LocalFile] = []
    skipped: List[str] = []
    pilot = folder / "pilot" / "pilot.glb"
    if pilot.is_file():
        got = _entry(pilot, KINDS["pilot"][2])
        if got:
            listing["pilot"] = got[0]
            files.append(("pilot", "pilot", pilot, got[0]))
        else:
            skipped.append(f"{pilot}: not a model file (or over 16 MB)")
    for kind, (sub, ext, magic, group) in KINDS.items():
        if kind == "pilot":
            continue
        where = folder / Path(sub)
        if not where.is_dir():
            continue
        for path in sorted(where.iterdir()):
            fn = path.name
            if not fn.endswith(ext) or not path.is_file():
                continue
            name = fn[: -len(ext)]
            # ships\<name>.parts.json also ends with .json, never with .thm: no overlap.
            if not NAME_OK.match(name) or len(name) > MAX_NAME[kind]:
                skipped.append(f"{path}: the name must be lower-case letters, digits and _")
                continue
            got = _entry(path, magic)
            if not got:
                skipped.append(f"{path}: not a model file (or over 16 MB)")
                continue
            listing[group][name] = got[0]
            files.append((kind, name, path, got[0]))
    return listing, files, skipped


def listed_value(remote: Optional[dict], kind: str, name: str) -> str:
    if not remote:
        return ""
    group = remote.get(KINDS[kind][3])
    if kind == "pilot":
        return group if isinstance(group, str) else ""
    return group.get(name, "") if isinstance(group, dict) else ""


def changed(files: List[LocalFile], remote: Optional[dict]) -> List[LocalFile]:
    return [f for f in files if listed_value(remote, f[0], f[1]) != f[3]]


def put_file(url: str, data: bytes, opener=urllib.request.urlopen) -> None:
    if not url.startswith("https://"):
        raise ValueError("an upload link must be https")
    last: Exception = RuntimeError("not tried")
    for attempt in range(PUT_TRIES):
        req = urllib.request.Request(url, data=data, method="PUT")
        req.add_header("Content-Length", str(len(data)))
        try:
            with opener(req, timeout=300) as res:  # noqa: S310 - https only, from ASOP
                res.read()
            return
        except (urllib.error.URLError, OSError) as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise last


def sign_in(
    request=asop_link.request_json, say=print, open_page=webbrowser.open, sleep=time.sleep
) -> dict:
    start = asop_link.start_link("Model upload script", "upload_models", request=request)
    url = asop_link.link_page_url(start["userCode"])
    say(f"Approve this sign-in on ASOP: {url}  (code {start['userCode']})")
    try:
        open_page(url)
    except Exception:  # noqa: BLE001 - the address is printed anyway
        pass
    deadline = time.monotonic() + start["expiresIn"]
    while time.monotonic() < deadline:
        sleep(start["interval"])
        state, got = asop_link.poll_link(start["deviceCode"], request=request)
        if state == asop_link.LINK_OK:
            return got
        if state != asop_link.LINK_PENDING:
            raise SystemExit(f"Sign-in {state}: {got}")
    raise SystemExit("The sign-in code ran out. Run the script again.")


def remote_list(token: str, request=asop_link.request_json) -> Optional[dict]:
    try:
        data = request("GET", "/models", token=token)
    except asop_link.AsopError as exc:
        if exc.status == 503:  # no list in the bucket yet
            return None
        raise
    return (data or {}).get("models")


def upload(
    folder: Path,
    dry_run: bool = False,
    request=asop_link.request_json,
    put: Callable[[str, bytes], None] = put_file,
    login: Callable[[], dict] = None,
    say=print,
) -> Dict[str, int]:
    listing, files, skipped = scan(folder)
    for why in skipped:
        say(f"skipped {why}")
    if not files:
        raise SystemExit(f"No models found under {folder}.")
    account = (login or (lambda: sign_in(request=request, say=say)))()
    token = account["token"]
    try:
        remote = remote_list(token, request=request)
        todo = changed(files, remote)
        say(f"{len(files)} models here, {len(todo)} new or changed.")
        if dry_run:
            for kind, name, _p, _v in todo:
                say(f"  would upload {kind} {name}")
            return {"models": len(files), "uploaded": 0}
        done = 0
        for i in range(0, len(todo), BATCH):
            batch = todo[i : i + BATCH]
            data = {(f[0], f[1]): f[2].read_bytes() for f in batch}
            asks = [{"kind": k, "name": n, "size": len(data[(k, n)])} for k, n, _p, _v in batch]
            links = request("POST", "/models/uploads", token=token, body={"files": asks})
            for up in links["uploads"]:
                put(up["url"], data[(up["kind"], up["name"])])
                done += 1
            say(f"uploaded {done} of {len(todo)}")
        wrote = request("PUT", "/models/list", token=token, body={"list": listing})
        say(f"ASOP's model list now holds: {wrote.get('counts')}")
        return {"models": len(files), "uploaded": done}
    finally:
        try:
            asop_link.sign_out(token, request=request)
        except asop_link.AsopError:
            pass


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path, help="the models folder (Toad's api\\models)")
    ap.add_argument("--dry-run", action="store_true", help="compare and print, change nothing")
    args = ap.parse_args(argv)
    if not args.folder.is_dir():
        ap.error(f"not a folder: {args.folder}")
    try:
        upload(args.folder, dry_run=args.dry_run)
    except asop_link.AsopError as exc:
        if getattr(exc, "code", "") == "not_uploader":
            print("ASOP says this account isn't a model uploader. Ask Ryan to add you.")
        else:
            print(f"ASOP: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())
