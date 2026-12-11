"""Chunk 4: the ctypes COM pieces and the host's behaviour off Windows."""

import ctypes
import sys
from ctypes import c_int, c_void_p

import pytest

from src.uplink.webhost import com
from src.uplink.webhost.com import HRESULT, ComObject, call, guid, query


def test_guid_round_trip():
    text = "{A0D6DF20-3B92-416D-AA0C-437A9C727857}"
    assert str(guid(text)) == text
    assert guid(text) == guid(text.lower().strip("{}"))
    with pytest.raises(ValueError):
        guid("nope")


def test_a_python_com_object_is_callable_through_its_vtable():
    seen = []
    iid = guid("{11111111-2222-3333-4444-555555555555}")
    obj = ComObject([iid], [(HRESULT, (c_int, c_int), lambda a, b: seen.append(a + b))])
    assert call(obj.ptr, 3, HRESULT, (c_int, c_int), 2, 3) == 0
    assert seen == [5]


def test_query_interface_answers_only_its_own_interfaces_and_counts_references():
    iid = guid("{11111111-2222-3333-4444-555555555555}")
    obj = ComObject([iid], [])
    got = query(obj.ptr, iid)
    assert got == obj.ptr and obj._refs == 1 and obj in ComObject._live
    assert query(obj.ptr, com.IID_IUnknown) == obj.ptr
    assert query(obj.ptr, guid("{99999999-0000-0000-0000-000000000000}")) == 0
    com.release(obj.ptr)
    com.release(obj.ptr)
    assert obj._refs == 0 and obj not in ComObject._live


def test_a_failing_callback_returns_e_fail_instead_of_raising_into_com():
    obj = ComObject([], [(HRESULT, (), lambda: 1 / 0)])
    assert call(obj.ptr, 3, HRESULT, ()) == com.E_FAIL


def test_a_null_pointer_is_refused():
    with pytest.raises(ValueError):
        call(0, 3, HRESULT, ())


def test_a_wide_string_out_value_is_read_and_freed():
    buf = ctypes.create_unicode_buffer('{"a":1}')
    freed = []
    assert com.wide_out_to_str(c_void_p(ctypes.addressof(buf)), freed.append) == '{"a":1}'
    assert len(freed) == 1
    assert com.wide_out_to_str(c_void_p(), freed.append) == "" and len(freed) == 1


def test_without_webview2_the_host_reports_why_and_drops_messages(qapp, tmp_path, monkeypatch):
    """Off Windows, or on Windows with no loader DLL found: no crash, one clear reason."""
    from src.uplink.webhost import host as host_module
    from src.uplink.webhost.host import WebHost

    monkeypatch.delenv(host_module.LOADER_ENV, raising=False)
    monkeypatch.setattr(host_module, "find_loader", lambda: None)
    host = WebHost(tmp_path)
    why = []
    host.failed.connect(why.append)
    host.post_json('{"queued": true}')
    assert host._queued == ['{"queued": true}']
    host.start()
    on_windows = sys.platform == "win32"
    expected = "WebView2Loader.dll not found" if on_windows else "WebView2 needs Windows"
    assert host.state == "failed" and why == [expected] and host._queued == []
    host.post_json("{}")  # dropped, no error
    host.close_view()
    assert host.state == "closed"


def test_the_start_page_is_served_through_the_rewrite(qapp, tmp_path):
    from src.uplink.webhost.host import WebHost

    page = "<html><head><meta content=\"script-src 'self'\"></head><p>CSP-HERE</p>"
    (tmp_path / "index.html").write_text(page, encoding="utf-8")
    host = WebHost(tmp_path, rewrite_page=lambda t: t.replace("CSP-HERE", "filled"))
    try:
        # Served from a host of its own (WebView2 never asks about folder-mapped
        # hosts), with its files still loaded from the folder's host.
        assert host.page_url() == f"https://start.{host.host_name}/index.html"
        files = f"https://{host.host_name}"
        assert host.rewritten_page().decode() == (
            f'<html><head><base href="{files}/"><meta content="script-src \'self\' {files}">'
            "</head><p>filled</p>"
        )
    finally:
        host.deleteLater()
