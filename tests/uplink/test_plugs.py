"""The Radio and Cockpit sockets (src/uplink/plugs.py) and the contract Anty's code must pass."""

import logging
import threading

import pytest

from src.uplink import modules as M
from src.uplink import plugs
from src.uplink.plugs_fake import FakeRadioFeed, FakeTelemetry
from src.uplink.services.manager import ServiceManager, load_factory
from tests.uplink.test_modules import FakeStore


def test_the_fakes_meet_the_contract():
    assert plugs.check_feed(FakeTelemetry, "telemetry", run_s=0.35) == []
    assert plugs.check_feed(FakeRadioFeed, "radio_feed", run_s=0.35) == []


def test_plug_in_feeds_meet_the_contract_once_there():
    """Anty's feeds, checked as soon as each file exists (none yet = nothing to check)."""
    for kind, path in sorted(plugs.FEEDS.items()):
        if plugs.installed(path):
            assert plugs.check_feed(load_factory(path), kind) == [], path


def test_plug_in_modules_meet_the_contract_once_there():
    fakes = {"telemetry": FakeTelemetry, "radio_feed": FakeRadioFeed}
    for key, path in sorted(plugs.ENTRIES.items()):
        if not plugs.installed(path):
            continue
        services = {}
        for name in M.BY_KEY[key].services:
            svc = fakes[name]() if name in fakes else object()
            if hasattr(svc, "start"):
                svc.start()
            services[name] = svc
        try:
            assert plugs.check_module(load_factory(path), services, key) == [], path
        finally:
            for svc in services.values():
                if hasattr(svc, "stop"):
                    svc.stop()


class _ThreadInInit(FakeTelemetry):
    def __init__(self):
        super().__init__()
        self._t = threading.Thread(target=lambda: self._stop.wait(0.3), daemon=True)
        self._t.start()


class _LeavesThread(FakeTelemetry):
    def stop(self):
        self._stop.set()
        self._thread = None  # forgets to join, and the thread outlives stop()
        self._linger = threading.Thread(target=lambda: threading.Event().wait(3.5), daemon=True)
        self._linger.start()


class _BadVitals(FakeTelemetry):
    def _frame(self, n):
        return {"health": 0.5, "oxygen": 140}


class _NotJson(FakeTelemetry):
    def _frame(self, n):
        return {"when": object()}


class _Chatty(FakeTelemetry):
    def _frame(self, n):
        logging.getLogger("chatty").info("token asopd_abc for 123456789012345678")
        return {"t": n}


class _NoStations(FakeRadioFeed):
    def stations(self):
        return ["rockblock"]


@pytest.mark.parametrize(
    "factory,kind,says",
    [
        (_ThreadInInit, "telemetry", "__init__ started a thread"),
        (_LeavesThread, "telemetry", "threads still running after stop()"),
        (_BadVitals, "telemetry", "whole per cent"),
        (_NotJson, "telemetry", "must be JSON"),
        (_Chatty, "telemetry", "looks personal"),
        (_NoStations, "radio_feed", "stations()"),
        (lambda: object(), "telemetry", "no start()"),
    ],
)
def test_the_contract_catches(factory, kind, says):
    problems = plugs.check_feed(factory, kind, run_s=0.3)
    assert any(says in p for p in problems), problems


def test_a_plug_in_module_is_not_built_until_its_code_is_there():
    from tests.gui_window import QuietService

    store = FakeStore()
    switches = M.ModuleSwitches(store)
    switches.set("radio", True)
    switches.set("cockpit", True)
    host = M.ModuleHost(switches, ServiceManager({name: QuietService for name in M.SERVICES}))
    res = host.apply()
    assert "radio" in res.not_built and "cockpit" in res.not_built
    assert "radio" not in res.failed and host.handle("radio") is None
    host.stop_all()


def test_a_missing_feed_keeps_its_module_off(monkeypatch):
    """Anty's module file there but his feed not yet: still not built, nothing starts."""
    real = plugs.installed
    monkeypatch.setattr(M, "installed", lambda path: path == plugs.ENTRIES["radio"] or real(path))
    services = ServiceManager(dict(M.SERVICES))
    switches = M.ModuleSwitches(FakeStore())
    switches.set("radio", True)
    host = M.ModuleHost(
        switches,
        services,
        modules=[M.BY_KEY["radio"]],
        loader=lambda p: pytest.fail("must not load"),
    )
    assert "radio" in host.apply().not_built
    assert services.running() == {}


class _Handle:
    def __init__(self, ctx):
        self.feed = ctx.service("radio_feed")
        self.closed = 0

    def stop(self):
        pass

    def attach_page(self, page):
        page.link.router.register("radio", "radio", lambda msg: None)
        page.link.models.set("radio", {"now": self.feed.latest()})

        def close():
            self.closed += 1
            page.link.router.unregister_module("radio")

        return close


def test_check_module_and_page_closers():
    feed = FakeRadioFeed()
    assert plugs.check_module(_Handle, {"radio_feed": feed}, "radio") == []

    class Leaky(_Handle):
        def attach_page(self, page):
            page.link.router.register("radio", "radio", lambda msg: None)
            return lambda: None

    assert any(
        "left on the page" in p for p in plugs.check_module(Leaky, {"radio_feed": feed}, "radio")
    )
    assert plugs.check_module(lambda ctx: object(), {}, "radio") == [
        "radio: start(ctx) must return a handle with stop()"
    ]

    handle = _Handle(plugs._Ctx({"radio_feed": feed}))

    class Broken:
        def attach_page(self, page):
            raise RuntimeError("boom")

    page = plugs._Page()
    closers = plugs.page_closers({"radio": handle, "cockpit": Broken(), "help": handle}, page)
    assert len(closers) == 1 and "radio" in page.link.router.actions
    plugs.close_all(closers)
    assert handle.closed == 1 and page.link.router.actions == {}
