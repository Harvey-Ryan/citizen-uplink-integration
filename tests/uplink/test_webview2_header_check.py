"""Chunk 4: the header checker reads vtables, interface ids and enums the way
WebView2.h writes them, and reports each mismatch (the real header is checked
on Windows CI by scripts/uplink/check_webview2_header.py)."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "uplink" / "check_webview2_header.py"
spec = importlib.util.spec_from_file_location("check_webview2_header", SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

HEADER = """
    MIDL_INTERFACE("A0D6DF20-3B92-416D-AA0C-437A9C727857")
    ICoreWebView2_3 : public ICoreWebView2_2
    typedef struct ICoreWebView2Vtbl
    {
        BEGIN_INTERFACE
        HRESULT ( STDMETHODCALLTYPE *QueryInterface )( ICoreWebView2 * This);
        ULONG ( STDMETHODCALLTYPE *AddRef )( ICoreWebView2 * This);
        ULONG ( STDMETHODCALLTYPE *Release )( ICoreWebView2 * This);
        HRESULT ( STDMETHODCALLTYPE *get_Settings )( ICoreWebView2 * This);
        END_INTERFACE
    } ICoreWebView2Vtbl;
typedef /* [v1_enum] */
enum COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND
    {
        COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY = 0,
        COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_ALLOW,
        COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS
    } COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND;
"""


def test_vtable_order_is_read_from_the_header():
    assert check.vtable(HEADER, "ICoreWebView2") == [
        "QueryInterface",
        "AddRef",
        "Release",
        "get_Settings",
    ]
    assert check.vtable(HEADER, "ICoreWebView2Missing") is None


def test_enum_values_count_on_from_the_last_number():
    values = check.enum_values(HEADER, "COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND")
    assert values["COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS"] == 2


def test_each_mismatch_is_reported(monkeypatch):
    monkeypatch.setattr(check.wv, "CHECKED_METHODS", {"ICoreWebView2": {"get_Settings": 4}})
    monkeypatch.setattr(check.wv, "CHECKED_IIDS", {"ICoreWebView2_3": check.wv.IID_ICoreWebView2_3})
    monkeypatch.setattr(check.wv, "CHECKED_ENUMS", {})
    assert check.problems(HEADER) == ["ICoreWebView2.get_Settings: header 3, ours 4"]
