"""scripts/uplink/upload_models.py: the model uploaders' way in (ASOP v1.79.0)."""

import gzip
import importlib.util
from pathlib import Path

import pytest

from src.uplink.models_cache import size_hash
from src.utils import asop_link

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "uplink" / "upload_models.py"


def _load():
    spec = importlib.util.spec_from_file_location("upload_models", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


up = _load()
THM = gzip.compress(b"ship")
GLB = b"glTF" + b"\0" * 20


def _folder(tmp_path: Path) -> Path:
    root = tmp_path / "models"
    (root / "ships").mkdir(parents=True)
    (root / "pilot" / "items").mkdir(parents=True)
    (root / "gear").mkdir()
    (root / "ships" / "drak_cutlass_black.thm").write_bytes(THM)
    (root / "ships" / "drak_cutlass_black.parts.json").write_bytes(b'{"p":1}')
    (root / "ships" / "Bad Name.thm").write_bytes(THM)
    (root / "ships" / "not_gzip.thm").write_bytes(b"plain")
    (root / "pilot" / "pilot.glb").write_bytes(GLB)
    (root / "pilot" / "items" / "helmet_a.glb").write_bytes(GLB + b"x")
    (root / "gear" / "readme.txt").write_text("not a model")
    return root


def test_scan_builds_toads_list_and_skips_bad_files(tmp_path):
    listing, files, skipped = up.scan(_folder(tmp_path))
    assert listing == {
        "v": 1,
        "ships": {"drak_cutlass_black": size_hash(THM)},
        "parts": {"drak_cutlass_black": size_hash(b'{"p":1}')},
        "pilot": size_hash(GLB),
        "items": {"helmet_a": size_hash(GLB + b"x")},
        "rig": {},
        "gear": {},
    }
    assert {(k, n) for k, n, _p, _v in files} == {
        ("ship", "drak_cutlass_black"),
        ("parts", "drak_cutlass_black"),
        ("pilot", "pilot"),
        ("item", "helmet_a"),
    }
    assert len(skipped) == 2  # the bad name and the file that isn't gzip


class FakeAsop:
    def __init__(self, remote=None, refuse=False):
        self.remote = remote
        self.refuse = refuse
        self.calls = []
        self.signed_out = False

    def __call__(self, method, path, token=None, body=None, **_kw):
        self.calls.append((method, path, body))
        if path == "/device/delete" or path.startswith("/devices"):
            self.signed_out = True
            return {}
        if path == "/models":
            if self.remote is None:
                raise asop_link.AsopError(503, "no list", "unavailable")
            return {"models": self.remote}
        if self.refuse:
            raise asop_link.AsopError(403, "no", "not_uploader")
        if path == "/models/uploads":
            return {
                "uploads": [
                    {"kind": f["kind"], "name": f["name"], "url": f"https://b.example/{f['name']}"}
                    for f in body["files"]
                ]
            }
        if path == "/models/list":
            return {"counts": {"ships": len(body["list"]["ships"])}}
        return {}


def _login():
    return {"token": "asopd_x"}


def test_uploads_only_new_or_changed_files_then_the_list(tmp_path, monkeypatch):
    folder = _folder(tmp_path)
    signed_out = []
    monkeypatch.setattr(asop_link, "sign_out", lambda token, request=None: signed_out.append(token))
    remote = {
        "v": 1,
        "ships": {"drak_cutlass_black": size_hash(THM)},
        "pilot": "1-0000000000000000",
    }
    asop = FakeAsop(remote)
    puts = []
    got = up.upload(
        folder,
        request=asop,
        put=lambda url, data: puts.append((url, data)),
        login=_login,
        say=lambda *_: None,
    )
    assert got == {"models": 4, "uploaded": 3}
    asked = [c for c in asop.calls if c[1] == "/models/uploads"][0][2]["files"]
    assert {(f["kind"], f["name"]) for f in asked} == {
        ("parts", "drak_cutlass_black"),
        ("pilot", "pilot"),
        ("item", "helmet_a"),
    }
    assert {f["size"] for f in asked if f["kind"] == "pilot"} == {len(GLB)}
    assert ("https://b.example/pilot", GLB) in puts
    # the list goes last, after every file
    assert asop.calls[-1][1] == "/models/list"
    assert signed_out == ["asopd_x"]


def test_dry_run_uploads_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(asop_link, "sign_out", lambda token, request=None: None)
    asop = FakeAsop(None)  # no list on ASOP yet: everything is new
    puts = []
    got = up.upload(
        _folder(tmp_path),
        dry_run=True,
        request=asop,
        put=lambda *a: puts.append(a),
        login=_login,
        say=lambda *_: None,
    )
    assert got == {"models": 4, "uploaded": 0}
    assert puts == []
    assert [c[1] for c in asop.calls] == ["/models"]


def test_a_refused_uploader_still_signs_out(tmp_path, monkeypatch):
    signed_out = []
    monkeypatch.setattr(asop_link, "sign_out", lambda token, request=None: signed_out.append(token))
    with pytest.raises(asop_link.AsopError):
        up.upload(
            _folder(tmp_path),
            request=FakeAsop(None, refuse=True),
            put=lambda *a: None,
            login=_login,
            say=lambda *_: None,
        )
    assert signed_out == ["asopd_x"]


def test_put_file_only_sends_to_https():
    with pytest.raises(ValueError):
        up.put_file("http://b.example/x", b"1")
