"""Chunk 1: module registry and service manager (docs/uplink/chunks/01-module-registry.md)."""

import json
import sys
import textwrap
import uuid
from pathlib import Path

import pytest

from src.uplink import modules as M
from src.uplink.services.manager import ServiceError, ServiceManager

ROOT = Path(__file__).resolve().parents[2]


class FakeStore:
    """QSettings' value/setValue/sync, in memory."""

    def __init__(self, values=None):
        self.values = dict(values or {})
        self.syncs = 0

    def value(self, key, default=None, type=None):
        v = self.values.get(key, default)
        return type(v) if type is not None and v is not None else v

    def setValue(self, key, value):
        self.values[key] = value

    def sync(self):
        self.syncs += 1


class FakeService:
    made = []

    def __init__(self):
        self.started = self.stopped = 0
        FakeService.made.append(self)

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1


class BrokenService(FakeService):
    def start(self):
        raise OSError("no device")


@pytest.fixture(autouse=True)
def _fresh():
    FakeService.made.clear()
    yield


# ---- the registry itself ------------------------------------------------------------------


def test_keys_unique_and_services_known():
    assert len(M.BY_KEY) == len(M.MODULES)
    for m in M.MODULES:
        for s in m.services:
            assert s in M.SERVICES, f"{m.key} needs unknown service {s}"


def test_sections_match_the_scope_map():
    scope = json.loads((ROOT / ".github" / "scope.json").read_text())
    for m in M.MODULES:
        assert m.section in scope["sections"], m.key


def test_built_entry_points_import():
    """Every entry point imports, except Anty's plug-in points before his code is there."""
    from src.uplink import plugs

    for m in M.MODULES:
        if m.entry and (m.entry not in plugs.ENTRIES.values() or plugs.installed(m.entry)):
            assert callable(M.load_factory(m.entry)), m.key
    for name, path in M.SERVICES.items():
        if path and (path not in plugs.FEEDS.values() or plugs.installed(path)):
            assert callable(M.load_factory(path)), name


def test_plug_points_match_the_registry():
    from src.uplink import plugs

    assert {k: M.BY_KEY[k].entry for k in plugs.ENTRIES} == plugs.ENTRIES
    assert {k: M.SERVICES[k] for k in plugs.FEEDS} == plugs.FEEDS
    sections = {k: M.BY_KEY[k].section for k in plugs.ENTRIES}
    assert sections == {"cockpit": "cockpit", "radio": "radio"}


def test_low_power_preset_matches_the_plan():
    assert {m.key for m in M.MODULES if m.low_power_off} == {
        "cockpit",
        "radio",
        "mining",
        "presence",
        "launcher",
    }


# ---- switches -----------------------------------------------------------------------------


def test_switches_default_and_persist():
    store = FakeStore()
    sw = M.ModuleSwitches(store)
    assert sw.is_on("events") and not sw.is_on("radio")
    sw.set("radio", True)
    assert store.values["module_radio"] is True and store.syncs == 1
    assert sw.is_on("radio")
    with pytest.raises(KeyError):
        sw.set("nope", True)


def test_low_power_switches_off_only_its_modules():
    sw = M.ModuleSwitches(FakeStore({"module_radio": True, "module_cockpit": True}))
    changed = sw.low_power()
    assert set(changed) == {"radio", "cockpit"}
    assert not sw.is_on("radio") and not sw.is_on("cockpit") and sw.is_on("events")


# ---- service manager ----------------------------------------------------------------------


def test_service_starts_on_first_user_and_stops_on_last():
    mgr = ServiceManager({"log": FakeService})
    a = mgr.acquire("log", "blueprints")
    b = mgr.acquire("log", "party")
    assert a is b and a.started == 1
    mgr.acquire("log", "party")  # idempotent per owner
    mgr.release("log", "blueprints")
    assert a.stopped == 0
    mgr.release("log", "party")
    assert a.stopped == 1 and mgr.running() == {}
    mgr.release("log", "party")  # idempotent
    assert a.stopped == 1


def test_service_unknown_unbuilt_or_broken():
    mgr = ServiceManager({"later": None, "bad": BrokenService})
    with pytest.raises(ServiceError):
        mgr.acquire("nope", "x")
    with pytest.raises(ServiceError):
        mgr.acquire("later", "x")
    with pytest.raises(ServiceError):
        mgr.acquire("bad", "x")
    assert mgr.running() == {}


def test_service_factory_path_is_imported_only_when_needed(tmp_path, monkeypatch):
    pkg = _write_pkg(
        tmp_path,
        f"svc_lazy_{uuid.uuid4().hex[:8]}",
        "class S:\n    def start(self): pass\n    def stop(self): pass\n",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    mgr = ServiceManager({"s": f"{pkg}.mod:S"})
    assert f"{pkg}.mod" not in sys.modules
    mgr.acquire("s", "x")
    assert f"{pkg}.mod" in sys.modules


# ---- the host -----------------------------------------------------------------------------


def _write_pkg(tmp_path, name, body):
    d = tmp_path / name
    d.mkdir()
    (d / "__init__.py").write_text("")
    (d / "mod.py").write_text(textwrap.dedent(body))
    return name


MOD_BODY = """
    STARTED = []
    class Handle:
        def __init__(self, ctx): self.ctx = ctx; self.stopped = False
        def stop(self): self.stopped = True
    def start(ctx):
        h = Handle(ctx); STARTED.append(h); return h
"""


def _host(tmp_path, monkeypatch, store, services=None, extra=()):
    pkg = _write_pkg(tmp_path, f"fake_mods_{uuid.uuid4().hex[:8]}", MOD_BODY)
    monkeypatch.syspath_prepend(str(tmp_path))
    mods = (
        M.Module("a", "A", True, "", ("log",), entry=f"{pkg}.mod:start"),
        M.Module("b", "B", False, "", ("log", "net"), entry=f"{pkg}.mod:start"),
        M.Module("c", "C", True, "", (), entry=None),
    ) + tuple(extra)
    mgr = ServiceManager(services or {"log": FakeService, "net": FakeService})
    sw = M.ModuleSwitches(store, mods)
    return M.ModuleHost(sw, mgr, mods), sw, mgr, pkg, mods


def test_off_module_is_never_imported_and_holds_nothing(tmp_path, monkeypatch):
    store = FakeStore({"module_a": False})
    host, sw, mgr, pkg, mods = _host(tmp_path, monkeypatch, store)
    res = host.apply()
    assert res.started == [] and res.not_built == ["c"]
    assert f"{pkg}.mod" not in sys.modules
    assert mgr.running() == {} and FakeService.made == []
    assert M.imported_while_off(sw, mods) == []


def test_switching_on_and_off_at_run_time(tmp_path, monkeypatch):
    store = FakeStore()
    host, sw, mgr, pkg, _ = _host(tmp_path, monkeypatch, store)
    assert host.apply().started == ["a"]
    assert mgr.running() == {"log": {"a"}}
    sw.set("b", True)
    assert host.apply().started == ["b"]
    assert mgr.running() == {"log": {"a", "b"}, "net": {"b"}}
    assert len(FakeService.made) == 2  # one log reader shared by a and b
    sw.set("a", False)
    sw.set("b", False)
    res = host.apply()
    assert sorted(res.stopped) == ["a", "b"]
    assert mgr.running() == {} and all(s.stopped == 1 for s in FakeService.made)
    handles = sys.modules[f"{pkg}.mod"].STARTED
    assert all(h.stopped for h in handles)
    assert host.apply().started == [] and host.apply().stopped == []  # nothing to do twice


def test_context_gives_only_declared_services(tmp_path, monkeypatch):
    host, sw, mgr, pkg, _ = _host(tmp_path, monkeypatch, FakeStore())
    host.apply()
    ctx = sys.modules[f"{pkg}.mod"].STARTED[0].ctx
    assert ctx.service("log") is mgr.get("log")
    with pytest.raises(ServiceError):
        ctx.service("net")


def test_failed_start_releases_services_and_reports(tmp_path, monkeypatch):
    store = FakeStore()
    host, sw, mgr, pkg, _ = _host(
        tmp_path, monkeypatch, store, services={"log": FakeService, "net": BrokenService}
    )
    sw.set("b", True)
    res = host.apply()
    assert res.started == ["a"] and "b" in res.failed and "net" in res.failed["b"]
    assert mgr.running() == {"log": {"a"}}  # b's hold on log was given back


def test_unbuilt_service_keeps_module_off(tmp_path, monkeypatch):
    host, *_ = _host(tmp_path, monkeypatch, FakeStore(), services={"log": FakeService})  # no "net"
    host._switches.set("b", True)
    assert "b" in host.apply().not_built


def test_stop_all_on_close(tmp_path, monkeypatch):
    host, sw, mgr, *_ = _host(tmp_path, monkeypatch, FakeStore())
    host.apply()
    host.stop_all()
    assert host.running() == [] and mgr.running() == {}


def test_real_registry_starts_only_modules_with_an_entry_point():
    """Help calls, parties (chunk 9) and contracts are the real registry's modules
    with an entry point that are on by default; every other module waits for its
    own (``not_built``) or is off."""
    from tests.gui_window import QuietService

    services = ServiceManager({name: QuietService for name in M.SERVICES})
    host = M.ModuleHost(M.ModuleSwitches(FakeStore()), services)
    res = host.apply()
    assert res.started == ["help", "party", "contracts"] and res.failed == {}
    assert host.handle("help") is not None and host.handle("party") is not None
    assert host.handle("contracts") is not None
    assert host.handle("loot") is None
    host.stop_all()
    assert host.handle("help") is None and services.running() == {}
