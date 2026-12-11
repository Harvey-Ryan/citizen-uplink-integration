"""Chunk 4: the web host on real Windows with real WebView2. Runs in the Windows
"Web host" CI job (UPLINK_WEBVIEW2_LOADER set, a real Qt platform): the page loads
from its folder, a message goes there and back, and hiding suspends the page."""

import json
import os
import sys

import pytest

from src.uplink.webhost.host import LOADER_ENV

pytestmark = pytest.mark.skipif(
    sys.platform != "win32"
    or not os.environ.get(LOADER_ENV)
    or os.environ.get("QT_QPA_PLATFORM", "offscreen") == "offscreen",
    reason="needs Windows, the WebView2 loader and a real window",
)

PAGE = """<!doctype html><meta charset="utf-8"><title>host check</title>
<body style="background:#123">ok
<script>
chrome.webview.addEventListener('message', e => chrome.webview.postMessage({echo: e.data}));
chrome.webview.postMessage({loaded: location.href});
</script>"""


def test_page_loads_messages_round_trip_and_hiding_suspends(qapp, tmp_path):
    from src.uplink.webhost.host import WebHost
    from tests.event_loop import pump_until

    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text(PAGE, encoding="utf-8")
    host = WebHost(tmp_path / "site", host_name="app.check.local", user_data_dir=tmp_path / "wv2")
    got, failed = [], []
    host.message_received.connect(lambda text: got.append(json.loads(text)))
    host.failed.connect(failed.append)
    host.resize(480, 320)
    host.show()
    try:
        assert pump_until(lambda: host.state in ("ready", "failed"), 60), "WebView2 never started"
        assert failed == []
        assert pump_until(lambda: any("loaded" in m for m in got), 30), got
        assert got[0]["loaded"] == "https://app.check.local/index.html"
        host.post_json(json.dumps({"hi": 1}))
        assert pump_until(lambda: {"echo": {"hi": 1}} in got, 15), got
        host.hide()
        assert pump_until(lambda: host.suspended, 15), "hidden page was not suspended"
        host.show()
        assert pump_until(lambda: not host.suspended, 5)
    finally:
        host.close_view()
        host.deleteLater()
