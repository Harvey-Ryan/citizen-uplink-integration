"""Chunk 4: every WebView2 vtable index and interface id the host uses, checked
against Microsoft's own WebView2.h. Runs where WEBVIEW2_HEADER names the header
(the Windows "Web host" CI job fetches it with scripts/uplink/fetch_webview2.py)."""

import os
import re
from pathlib import Path

import pytest

from src.uplink.webhost import webview2 as wv
from src.uplink.webhost.com import guid

HEADER = os.environ.get("WEBVIEW2_HEADER")
pytestmark = pytest.mark.skipif(not HEADER, reason="WEBVIEW2_HEADER not set (Windows CI job)")


def _text():
    return Path(HEADER).read_text(encoding="utf-8", errors="replace")


def _vtable(text, iface):
    m = re.search(r"typedef struct %sVtbl\s*\{(.*?)END_INTERFACE" % re.escape(iface), text, re.S)
    assert m, f"{iface}Vtbl not found"
    return re.findall(r"\*\s*(\w+)\s*\)\s*\(", m.group(1))


def test_vtable_indices_match_the_header():
    text = _text()
    for iface, methods in wv.CHECKED_METHODS.items():
        names = _vtable(text, iface)
        for name, index in methods.items():
            assert (
                names.index(name) == index
            ), f"{iface}.{name}: header {names.index(name)}, ours {index}"


def test_interface_ids_match_the_header():
    text = _text()
    found = {
        name: guid(iid)
        for iid, name in re.findall(r'MIDL_INTERFACE\("([0-9A-Fa-f-]{36})"\)\s*(\w+)\s*:', text)
    }
    for name, iid in wv.CHECKED_IIDS.items():
        assert found.get(name) == iid, f"{name}: header {found.get(name)}, ours {iid}"


def test_enum_values_match_the_header():
    text = _text()
    for (enum_name, name), value in wv.CHECKED_ENUMS.items():
        m = re.search(r"typedef\s+enum\s+%s\s*\{(.*?)\}" % re.escape(enum_name), text, re.S)
        assert m, f"enum {enum_name} not found"
        current, values = -1, {}
        for entry in [e.strip() for e in m.group(1).split(",") if e.strip()]:
            key, _, rhs = entry.partition("=")
            num = re.fullmatch(r"\s*(\d+)\s*", rhs) if rhs else None
            current = int(num.group(1)) if num else current + 1
            values[key.strip()] = current
        assert values[name] == value, f"{name}: header {values[name]}, ours {value}"
