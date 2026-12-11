"""Fetch Microsoft's WebView2 SDK pieces the app needs: WebView2Loader.dll (x64) and WebView2.h.

    python scripts/uplink/fetch_webview2.py [--out assets/webview2]

The loader is a small redistributable DLL (Microsoft's WebView2 SDK licence allows
shipping it); the header is only for CI's interface check. Both come from the
pinned NuGet package below, downloaded from nuget.org, and the package's SHA-256
is checked when one is pinned. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "1.0.2903.40"
# From the first CI download of this version.
SHA256 = "ef128016dd1e51c59178c827ed5b8aa3322c57afa8675d930f8109505542ad74"
URL = f"https://www.nuget.org/api/v2/package/Microsoft.Web.WebView2/{VERSION}"
FILES = {
    "build/native/x64/WebView2Loader.dll": "WebView2Loader.dll",
    "build/native/include/WebView2.h": "WebView2.h",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(ROOT / "assets" / "webview2"))
    a = ap.parse_args(argv)
    with urllib.request.urlopen(URL, timeout=120) as resp:
        data = resp.read()
    digest = hashlib.sha256(data).hexdigest()
    print(f"Microsoft.Web.WebView2 {VERSION}: {len(data)} bytes, sha256 {digest}")
    if SHA256 and digest != SHA256:
        print("SHA-256 does not match the pinned value; nothing written.", file=sys.stderr)
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = set(z.namelist())
        for member, name in FILES.items():
            if member not in names:
                print(f"{member} is not in the package", file=sys.stderr)
                return 1
            (out / name).write_bytes(z.read(member))
            print(f"wrote {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
