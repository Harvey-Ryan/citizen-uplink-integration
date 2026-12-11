"""Chunk 4: check every WebView2 vtable index, interface id and enum value the
host uses against Microsoft's own WebView2.h.

    python scripts/uplink/check_webview2_header.py build/webview2/WebView2.h

Exits 1 and lists each mismatch. The Windows "Web host" CI job runs it after
scripts/uplink/fetch_webview2.py fetches the header."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.uplink.webhost import webview2 as wv  # noqa: E402
from src.uplink.webhost.com import guid  # noqa: E402


def vtable(text, iface):
    m = re.search(r"typedef struct %sVtbl\s*\{(.*?)END_INTERFACE" % re.escape(iface), text, re.S)
    if not m:
        return None
    return re.findall(r"\*\s*(\w+)\s*\)\s*\(", m.group(1))


def enum_values(text, enum_name):
    # MIDL writes "typedef /* [v1_enum] */ \n enum NAME { ... }": comments may sit between.
    pattern = r"typedef\s+(?:/\*.*?\*/\s*)*enum\s+%s\s*\{(.*?)\}" % re.escape(enum_name)
    m = re.search(pattern, text, re.S)
    if not m:
        return None
    current, values = -1, {}
    for entry in [e.strip() for e in m.group(1).split(",") if e.strip()]:
        key, _, rhs = entry.partition("=")
        num = re.fullmatch(r"\s*(\d+)\s*", rhs) if rhs else None
        current = int(num.group(1)) if num else current + 1
        values[key.strip()] = current
    return values


def problems(text):
    out = []
    for iface, methods in wv.CHECKED_METHODS.items():
        names = vtable(text, iface)
        if names is None:
            out.append(f"{iface}Vtbl not found")
            continue
        for name, index in methods.items():
            if name not in names:
                out.append(f"{iface}.{name} not found")
            elif names.index(name) != index:
                out.append(f"{iface}.{name}: header {names.index(name)}, ours {index}")
    found = {
        name: guid(iid)
        for iid, name in re.findall(r'MIDL_INTERFACE\("([0-9A-Fa-f-]{36})"\)\s*(\w+)\s*:', text)
    }
    for name, iid in wv.CHECKED_IIDS.items():
        if found.get(name) != iid:
            out.append(f"{name}: header {found.get(name)}, ours {iid}")
    for (enum_name, name), value in wv.CHECKED_ENUMS.items():
        values = enum_values(text, enum_name)
        if values is None:
            out.append(f"enum {enum_name} not found")
        elif values.get(name) != value:
            out.append(f"{name}: header {values.get(name)}, ours {value}")
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    found = problems(Path(argv[1]).read_text(encoding="utf-8", errors="replace"))
    for line in found:
        print("MISMATCH", line)
    checked = sum(len(m) for m in wv.CHECKED_METHODS.values())
    checked += len(wv.CHECKED_IIDS) + len(wv.CHECKED_ENUMS)
    print(f"{checked} checked, {len(found)} mismatched")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
