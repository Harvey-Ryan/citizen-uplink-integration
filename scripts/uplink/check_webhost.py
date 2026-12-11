"""Chunk 4: the web host on real Windows with real WebView2. The page loads from
its folder, a message goes there and back, and hiding suspends the page.

    python scripts/uplink/check_webhost.py

Needs Windows, a real Qt platform and UPLINK_WEBVIEW2_LOADER naming the loader
DLL (the Windows "Web host" CI job sets all three). Exits 1 on any failure."""

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LIB_HOST = "lib.uplink-check.local"  # an extra folder, as three.js is served
PAGE = """<!doctype html><meta charset="utf-8"><title>host check</title>
<body style="background:#123">ok
<script>
chrome.webview.addEventListener('message', e => chrome.webview.postMessage({echo: e.data}));
chrome.webview.postMessage({loaded: location.href});
</script>
<script type="module">
import { word } from 'https://%s/lib.js';
chrome.webview.postMessage({lib: word});
</script>""" % LIB_HOST


def run(tmp):
    from PyQt6.QtWidgets import QApplication

    from src.uplink.webhost.host import WebHost
    from tests.event_loop import pump_until

    app = QApplication.instance() or QApplication([])
    site = tmp / "site"
    site.mkdir()
    (site / "index.html").write_text(PAGE, encoding="utf-8")
    lib = tmp / "lib"
    lib.mkdir()
    (lib / "lib.js").write_text("export const word = 'from the extra folder';", encoding="utf-8")

    def rewrite(text):  # as the app fills in run-time values (the radio's address in the CSP)
        return text.replace("{loaded: location.href}", "{loaded: location.href, rewritten: true}")

    host = WebHost(site, user_data_dir=tmp / "wv2", extra_folders={LIB_HOST: lib},
                   rewrite_page=rewrite)
    got, failed = [], []
    host.message_received.connect(lambda text: got.append(json.loads(text)))
    host.failed.connect(failed.append)
    host.resize(480, 320)
    host.show()
    steps = []

    def step(name, ok, detail=""):
        steps.append((name, bool(ok)))
        print(("ok   " if ok else "FAIL ") + name + (f"  {detail}" if not ok and detail else ""))
        return bool(ok)

    try:
        if not step("WebView2 started", pump_until(lambda: host.state in ("ready", "failed"), 60)):
            return 1
        if not step("no start-up failure", failed == [], failed):
            return 1
        if not step("page loaded", pump_until(lambda: any("loaded" in m for m in got), 30), got):
            return 1
        loaded = next(m for m in got if "loaded" in m)
        url = loaded["loaded"]
        step("start page served rewritten", loaded.get("rewritten") is True,
             f"{loaded}, requests seen: {host.resource_requests}")
        step("served from the mapped folder", url == f"https://{host.host_name}/index.html", url)
        lib_word = {"lib": "from the extra folder"}
        step("module loaded from an extra folder", pump_until(lambda: lib_word in got, 15), got)
        host.post_json(json.dumps({"hi": 1}))
        step("message round trip", pump_until(lambda: {"echo": {"hi": 1}} in got, 15), got)
        host.hide()
        step("hidden page suspended", pump_until(lambda: host.suspended, 15))
        host.show()
        step("shown page resumed", pump_until(lambda: not host.suspended, 5))
    finally:
        host.close_view()
        host.deleteLater()
        app.processEvents()
    return 0 if all(ok for _, ok in steps) else 1


def released(folder, seconds=20.0):
    """Closing the view ends WebView2's browser processes a moment later; until
    they go, they hold files in the data folder. True once it can be deleted,
    so a browser process left running after close_view() fails the check."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            shutil.rmtree(folder)
            return True
        except OSError:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.25)


def main():
    tmp = Path(tempfile.mkdtemp())
    result = run(tmp)
    ok = released(tmp)
    print(("ok   " if ok else "FAIL ") + "browser processes ended after close")
    return result if ok else 1


if __name__ == "__main__":
    sys.exit(main())
