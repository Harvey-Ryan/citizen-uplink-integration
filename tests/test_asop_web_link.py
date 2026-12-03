"""One login: ASOP pages opened from the app arrive signed in (#login)."""

import threading

import pytest

from src.utils import asop_web_link as wl
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.asop_signatures import ASOP_BASE_URL

CODE = "asopw_" + "A" * 43


class TestPagePath:
    @pytest.mark.parametrize("url,path", [
        (ASOP_BASE_URL + "/dashboard", "/dashboard"),
        (ASOP_BASE_URL + "/dashboard/servers/919/jobs", "/dashboard/servers/919/jobs"),
        (ASOP_BASE_URL + "/tools/mining?ore=quantanium", "/tools/mining?ore=quantanium"),
        (ASOP_BASE_URL + "/dashboard#x", "/dashboard#x"),
    ])
    def test_asop_pages(self, url, path):
        assert wl.asop_page_path(url) == path

    @pytest.mark.parametrize("url", [
        "", None, "https://evil.example/dashboard",
        ASOP_BASE_URL.replace("https", "http") + "/dashboard",
        ASOP_BASE_URL + "/api/me/delete", ASOP_BASE_URL + "/",
        ASOP_BASE_URL + "/dashboardx", ASOP_BASE_URL + "/dashboard//evil",
        ASOP_BASE_URL + "/dashboard\\..", ASOP_BASE_URL + "/dashboard/" + "a" * 600,
        "https://discord.com/channels/1/2",
    ])
    def test_everything_else(self, url):
        assert wl.asop_page_path(url) is None


class TestSignedInUrl:
    def test_asks_for_a_code_and_builds_the_link_itself(self):
        calls = []

        def request(method, path, token, body, timeout):
            calls.append((method, path, token, body, timeout))
            return {"code": CODE, "path": "/elsewhere", "url": "https://evil.example"}

        out = wl.signed_in_url(ASOP_BASE_URL + "/dashboard/jobs", "asopd_x", request=request)
        assert out == ASOP_BASE_URL + "/api/auth/desktop-link?code=" + CODE
        assert calls == [("POST", "/web-link", "asopd_x", {"path": "/dashboard/jobs"},
                          wl.WEB_LINK_TIMEOUT_S)]

    def test_no_token_or_not_an_asop_page_asks_nothing(self):
        def request(*a, **k):
            raise AssertionError("asked")
        assert wl.signed_in_url(ASOP_BASE_URL + "/dashboard", None, request=request) \
            == ASOP_BASE_URL + "/dashboard"
        assert wl.signed_in_url("https://discord.com/x", "asopd_x", request=request) \
            == "https://discord.com/x"

    @pytest.mark.parametrize("exc", [
        AsopError(404, "off", code="not_enabled"), AsopError(403, "old", code="missing_scope"),
        AsopError(0, "offline"), AsopSignedOut(401, "gone"), ValueError("odd"),
    ])
    def test_any_failure_opens_the_plain_page(self, exc):
        def request(*a, **k):
            raise exc
        url = ASOP_BASE_URL + "/dashboard"
        assert wl.signed_in_url(url, "asopd_x", request=request) == url

    @pytest.mark.parametrize("answer", [
        None, [], {}, {"code": 5}, {"code": "asopw_short"}, {"code": CODE + "&next=//evil"},
        {"code": "asopd_" + "A" * 43},
    ])
    def test_a_strange_answer_opens_the_plain_page(self, answer):
        url = ASOP_BASE_URL + "/tools"
        assert wl.signed_in_url(url, "asopd_x", request=lambda *a, **k: answer) == url


class TestOpener:
    def test_routes(self, qapp):
        from src.gui import asop_web_open as wo

        opened, resolved = [], []
        done = threading.Event()

        def resolve(url, token):
            resolved.append((url, token, threading.current_thread() is threading.main_thread()))
            done.set()
            return "https://signed.example/" + token

        opener = wo.AsopWebOpener(lambda: "asopd_t", resolve=resolve, open_url=opened.append)
        wo.install_opener(opener)
        try:
            wo.open_asop_url("https://discord.com/x")
            assert opened == ["https://discord.com/x"] and not resolved
            wo.open_asop_url(ASOP_BASE_URL + "/dashboard")
            assert done.wait(5)
            for _ in range(200):
                qapp.processEvents()
                if len(opened) == 2:
                    break
                threading.Event().wait(0.01)
            assert opened[-1] == "https://signed.example/asopd_t"
            assert resolved == [(ASOP_BASE_URL + "/dashboard", "asopd_t", False)]
            wo.open_asop_url("")
            assert len(opened) == 2
        finally:
            wo.install_opener(None)

    def test_signed_out_or_broken_token_opens_at_once(self, qapp):
        from src.gui import asop_web_open as wo

        def boom():
            raise RuntimeError("x")

        for token in (lambda: None, boom):
            opened = []
            opener = wo.AsopWebOpener(token, resolve=lambda *a: pytest.fail("asked"),
                                      open_url=opened.append)
            opener.open(ASOP_BASE_URL + "/dashboard")
            assert opened == [ASOP_BASE_URL + "/dashboard"]

    def test_without_an_opener_it_opens_as_is(self, monkeypatch):
        from src.gui import asop_web_open as wo
        opened = []
        monkeypatch.setattr(wo, "_open_in_browser", opened.append)
        wo.install_opener(None)
        wo.open_asop_url(ASOP_BASE_URL + "/dashboard")
        assert opened == [ASOP_BASE_URL + "/dashboard"]
