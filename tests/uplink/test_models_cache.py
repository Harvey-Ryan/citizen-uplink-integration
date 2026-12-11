"""Toad's 3D models on demand (chunk 11): the list, links, checks and the cache."""

import json

from src.uplink import models_cache as mc
from src.uplink.web.bridge import ActionRouter

THM = b"\x1f\x8b" + b"ship-bytes"
GLB = b"glTF" + b"pilot-bytes"


class Calls:
    def __init__(self):
        self.jobs = []

    def run(self, fn):
        self.jobs.append(fn)

    def drain(self):
        while self.jobs:
            self.jobs.pop(0)()


class Asop:
    def __init__(self, models=None, link_error=None):
        self.models = models
        self.link_error = link_error
        self.seen = []

    def __call__(self, method, path, token=None):
        self.seen.append((method, path, token))
        if path == "/models":
            if self.models is None:
                raise RuntimeError("offline")
            return {"serverNow": "x", "models": self.models}
        if self.link_error:
            raise self.link_error
        return {"url": "https://bucket.example/" + path, "expiresAt": "x"}


def models(**over):
    m = {"v": 1, "ships": {"drak_cutlass_black": mc.size_hash(THM)}, "parts": {},
         "pilot": mc.size_hash(GLB), "items": {}, "rig": {}, "gear": {}}  # fmt: skip
    m.update(over)
    return m


def fetcher(tmp_path, asop, files=None, token="asopd_x", cap=mc.CACHE_CAP):
    files = files if files is not None else {}
    downloads = []

    def download(url):
        downloads.append(url)
        return files[url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1]]

    f = mc.ModelFetcher(Calls(), asop, lambda: token, root=tmp_path, download=download, cap=cap)
    return f, downloads


class Err(Exception):
    def __init__(self, status):
        self.status = status


def test_keys():
    assert mc.parse_key("ship:drak_cutlass_black") == ("ship", "drak_cutlass_black")
    assert mc.parse_key("item:m_cds_helmet_01") == ("item", "m_cds_helmet_01")
    assert mc.parse_key("pilot") == ("pilot", "pilot")
    for bad in ("ship:../x", "ship:DRAK", "pilot:x", "nope:x", None, 5, "ship"):
        assert mc.parse_key(bad) is None, bad
    assert mc.rel_path("ship", "x") == "ships/x.thm"
    assert mc.rel_path("pilot", "pilot") == "pilot/pilot.glb"


def test_a_model_is_fetched_checked_and_kept(tmp_path):
    asop = Asop(models())
    f, downloads = fetcher(tmp_path, asop, {"ship/drak_cutlass_black": THM})
    assert f.fetch("ship", "drak_cutlass_black") == mc.ARRIVED
    assert (tmp_path / "ships" / "drak_cutlass_black.thm").read_bytes() == THM
    assert [p for _, p, _ in asop.seen] == ["/models", "/models/ship/drak_cutlass_black"]
    # kept: no second link or download, and the list is read once per run
    assert f.fetch("ship", "drak_cutlass_black") == mc.ARRIVED
    assert len(downloads) == 1 and len(asop.seen) == 2


def test_not_in_the_list_is_not_asked_for(tmp_path):
    asop = Asop(models())
    f, downloads = fetcher(tmp_path, asop)
    assert f.fetch("ship", "rsi_nothing") == mc.MISSING
    assert downloads == [] and [p for _, p, _ in asop.seen] == ["/models"]


def test_a_wrong_download_is_not_kept(tmp_path):
    f, _ = fetcher(tmp_path, Asop(models()), {"ship/drak_cutlass_black": b"\x1f\x8bother"})
    assert f.fetch("ship", "drak_cutlass_black") == mc.FAILED
    f, _ = fetcher(tmp_path, Asop(None), {"pilot/pilot": b"not glb"})
    assert f.fetch("pilot", "pilot") == mc.FAILED
    assert not any(tmp_path.rglob("*.thm")) and not any(tmp_path.rglob("*.glb"))


def test_without_the_list_the_first_bytes_still_decide(tmp_path):
    f, _ = fetcher(tmp_path, Asop(None), {"pilot/pilot": GLB})
    assert f.fetch("pilot", "pilot") == mc.ARRIVED


def test_stale_models_are_dropped_when_the_list_arrives(tmp_path):
    old = tmp_path / "ships" / "drak_cutlass_black.thm"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"\x1f\x8bold")
    gone = tmp_path / "ships" / "gone_ship.thm"
    gone.write_bytes(b"\x1f\x8bx")
    f, downloads = fetcher(tmp_path, Asop(models()), {"ship/drak_cutlass_black": THM})
    assert f.fetch("ship", "drak_cutlass_black") == mc.ARRIVED
    assert old.read_bytes() == THM and not gone.exists() and len(downloads) == 1


def test_refusals_and_no_sign_in(tmp_path):
    f, _ = fetcher(tmp_path, Asop(models(), link_error=Err(429)))
    assert f.fetch("ship", "drak_cutlass_black") == mc.REFUSED
    f, _ = fetcher(tmp_path, Asop(models(), link_error=Err(0)))
    assert f.fetch("ship", "drak_cutlass_black") == mc.FAILED
    asop = Asop(models())
    f, _ = fetcher(tmp_path, asop, token=None)
    assert f.fetch("ship", "drak_cutlass_black") == mc.REFUSED and asop.seen == []


def test_the_cache_keeps_under_its_cap(tmp_path):
    import os

    ships = {f"s{i}": b"\x1f\x8b" + bytes([i]) * 100 for i in range(3)}
    m = models(ships={n: mc.size_hash(d) for n, d in ships.items()})
    f, _ = fetcher(
        tmp_path, Asop(m), {f"ship/s{i}": d for i, d in enumerate(ships.values())}, cap=250
    )
    for i in range(3):
        assert f.fetch("ship", f"s{i}") == mc.ARRIVED
        os.utime(tmp_path / "ships" / f"s{i}.thm", (1000 + i, 1000 + i))
    assert sorted(p.name for p in (tmp_path / "ships").iterdir()) == ["s1.thm", "s2.thm"]


def test_want_runs_once_per_key_on_the_calls_thread(tmp_path):
    f, downloads = fetcher(tmp_path, Asop(models()), {"ship/drak_cutlass_black": THM})
    got = []
    assert f.want("ship:drak_cutlass_black", lambda k, o: got.append((k, o)))
    assert f.want("ship:drak_cutlass_black", lambda k, o: got.append((k, o)))
    assert not f.want("ship:../x", lambda k, o: None)
    f._calls.drain()
    assert got == [("ship:drak_cutlass_black", mc.ARRIVED)] and len(downloads) == 1


def test_links_must_be_https():
    import pytest

    with pytest.raises(ValueError):
        mc._download("http://bucket.example/x")


def test_router_unregisters_one_action():
    r = ActionRouter(lambda k: True, lambda t: None)
    r.register("model", "party", lambda m: {"ok": True})
    r.register("soc", "party", lambda m: {"ok": True})
    r.unregister("model")
    r.register("model", "party", lambda m: {"ok": True})
    assert json.dumps(sorted(r._routes)) == '["model", "soc"]'


def test_the_page_maps_the_models_folder_only_with_the_party_module(tmp_path, monkeypatch):
    from src.uplink.web import page_host as P

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert mc.HOST not in P.extra_folders()
    folders = P.extra_folders(models=True)
    assert folders[mc.HOST] == tmp_path / "Smart Citizen" / "uplink-models"
    assert folders[mc.HOST].is_dir()
