"""Chunk 5: Toad Uplink's page messages answered on the Python side."""

import json
from pathlib import Path

from src.uplink.web import page_host as P


class Clock:
    def __init__(self):
        self.queued = []

    def schedule(self, ms, fn):
        self.queued.append((ms, fn))

    def run(self):
        queued, self.queued = self.queued, []
        for _, fn in queued:
            fn()


def _link(on=("crew",)):
    sent, clock = [], Clock()
    return P.PageLink(sent.append, clock.schedule, lambda key: key in on), sent, clock


def test_ready_gets_every_model_and_the_window_state_in_one_message():
    link, sent, clock = _link()
    link.models.set("ops", [1])
    link.ui["theme"] = "toad"
    link.on_message(json.dumps({"act": "ready", "arg": {"w": 800, "h": 600}}))
    assert json.loads(sent[-1]) == {
        "t": "all", "m": {"ops": [1]},
        "ui": {"theme": "toad", "page": "cockpit", "drawer": False},
    }
    clock.run()  # the queued frame has nothing left to send
    assert len(sent) == 1


def test_a_reload_gets_everything_again():
    link, sent, clock = _link()
    link.on_message('{"act": "ready"}')
    link.models.set("ops", [2])
    clock.run()
    link.on_message('{"act": "ready"}')
    assert json.loads(sent[-1])["m"] == {"ops": [2]}


def test_hidden_holds_changes_until_shown():
    link, sent, clock = _link()
    link.on_message('{"act": "ready"}')
    link.on_message('{"act": "vis", "arg": "hidden"}')
    link.models.set("ops", [3])
    clock.run()
    assert len(sent) == 1
    link.on_message('{"act": "vis", "arg": "visible"}')
    clock.run()
    assert json.loads(sent[-1]) == {"t": "m", "m": {"ops": [3]}}


def test_ui_changes_go_at_once_while_ready_and_wait_before():
    link, sent, _ = _link()
    link.set_ui(locked=True)
    assert sent == []
    link.on_message('{"act": "ready"}')
    link.set_ui(locked=False)
    assert json.loads(sent[-1]) == {"t": "ui", "ui": {"locked": False}}


def test_presses_go_to_their_module_and_page_errors_are_only_logged(caplog):
    link, _, _ = _link()
    got = []
    link.router.register("going", "crew", lambda msg: got.append(msg["arg"]))
    link.on_message('{"act": "going", "arg": "op1"}')
    link.on_message('{"act": "error", "arg": "boom @app.js:1"}')
    link.on_message("not json")
    assert got == ["op1"]
    assert "boom" in caplog.text


def test_the_page_and_its_shared_folders_exist_where_the_hosts_point():
    assert (P.page_folder() / "index.html").is_file()
    folders = P.extra_folders()
    assert (folders["three.toad.local"] / "build" / "three.module.js").is_file()
    assert (folders["fonts.toad.local"] / "bangers" / "Bangers-Regular.ttf").is_file()
    index = (P.page_folder() / "index.html").read_text(encoding="utf-8")
    for host in P.EXTRA_HOSTS:
        assert host in index or host in Path(P.page_folder() / "comic.css").read_text("utf-8")


def test_the_import_map_matches_the_pages_script_hash():
    import base64
    import hashlib
    import re

    index = (P.page_folder() / "index.html").read_text(encoding="utf-8")
    importmap = re.search(r'<script type="importmap">(.*?)</script>', index, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(importmap.encode("utf-8")).digest()).decode()
    assert f"'sha256-{digest}'" in index, "update the CSP hash after changing the import map"


def test_the_csp_names_the_radio_only_where_marked():
    from src.uplink.radio.config import CSP_MARK, csp_with_radio

    text = (P.page_folder() / "index.html").read_text(encoding="utf-8")
    assert text.count(CSP_MARK) == 3
    filled = csp_with_radio(text, "https://radio.example/x/")
    assert "media-src https://radio.example;" in filled
    assert "media-src ;" in csp_with_radio(text, "")  # no radio: may play from nowhere
    assert "ts.net" not in text


def test_the_radio_env_is_read_from_the_checkout_when_not_frozen():
    root = P.radio_folders()[0]
    assert (root / "src" / "uplink" / "web" / "page_host.py").is_file()


def test_a_page_that_cannot_start_says_why(qapp):
    from src.uplink.web.page_host import LOADER_MISSING, ToadPage, problem_text

    assert "fetch_webview2.py" in problem_text(LOADER_MISSING)
    assert "fetch_webview2.py" not in problem_text("WebView2 needs Windows")
    page = ToadPage(lambda key: False)
    try:
        assert page.problem.isHidden()
        page.host.failed.emit(LOADER_MISSING)
        assert not page.problem.isHidden() and page.host.isHidden()
        assert "couldn't start" in page.problem.text()
    finally:
        page.close_view()
        page.deleteLater()


def _press(link, act, arg=None):
    link.on_message(json.dumps({"act": act, "arg": arg}))


TAB_KEYS = ("cockpit", "ship", "onfoot", "ground", "mfd", "social", "ops", "calls", "settings")


def test_every_tab_switches_the_page_and_tells_the_page():
    link, sent, _ = _link()
    _press(link, "ready")
    for key in TAB_KEYS:
        _press(link, "page", key)
        assert link.ui["page"] == key
        assert json.loads(sent[-1]) == {"t": "ui", "ui": {"page": key}}
    assert not [s for s in sent if "unknown_action" in s]


def test_tabs_listed_by_the_page_are_all_handled():
    # every key in the page's own tab list (DEF_TABS in app.js) does something
    import re

    app = (Path(P.__file__).parent / "app.js").read_text(encoding="utf-8")
    block = app[app.index("const DEF_TABS"):]
    block = block[:block.index("];")]
    keys = set(re.findall(r"\[\s*'([a-z]+)'\s*,\s*'", block))
    assert keys, "DEF_TABS not found"
    assert keys - {"contracts"} <= P.PAGES


def test_flight_is_the_ship_page():
    link, _, _ = _link()
    _press(link, "page", "flight")
    assert link.ui["page"] == "ship"


def test_contracts_toggles_the_drawer_and_opens_on_cockpit_from_settings():
    link, _, _ = _link()
    _press(link, "page", "contracts")
    assert link.ui["drawer"] is True
    _press(link, "page", "contracts")
    assert link.ui["drawer"] is False
    _press(link, "page", "settings")
    _press(link, "page", "contracts")
    assert link.ui == {"page": "cockpit", "drawer": True}


def test_unknown_pages_change_nothing():
    link, sent, _ = _link()
    _press(link, "page", "nowhere")
    _press(link, "page", 5)
    assert link.ui["page"] == "cockpit" and not sent


def test_a_header_light_opens_settings():
    link, _, _ = _link()
    _press(link, "light", "radio")
    assert link.ui["page"] == "settings"
    _press(link, "page", "cockpit")
    _press(link, "light", "nope")
    assert link.ui["page"] == "cockpit"


def test_cockpit_lock_holds_the_page_until_unlocked():
    link, _, _ = _link()
    _press(link, "tool", "BLock")
    assert link.ui["locked"] is True
    _press(link, "page", "mfd")
    _press(link, "lockpress")
    assert link.ui["page"] == "cockpit"
    _press(link, "unlock")
    assert link.ui["locked"] is False
    _press(link, "page", "mfd")
    assert link.ui["page"] == "mfd"
