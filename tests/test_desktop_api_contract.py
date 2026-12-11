"""Every ASOP address the app calls is in the pinned desktop API contract.

ASOP_Terminal owns the contract (``packages/shared/openapi/desktop.json``, with
the overlay tab routes in ``desktop-tabs.json``) and checks its own routes and
answers against it. The app keeps a pinned copy of both in ``docs/api/``; CI's
``contract-drift`` job fails when the copy differs from ASOP's ``master``.

Here:
- ``APP_CALLS`` lists every call the app makes, by method and path, and each
  must be an operation of the pinned contract;
- the app's own path builders and constants must give those paths, so the
  table can't drift from the code;
- every ASOP path written in ``src/`` must be one of ``APP_CALLS``, so a new
  call can't be added without the table (and so without the contract).

Qt-free and offline.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from src.utils import (asop_error_reports, asop_events, asop_link, asop_presence, asop_tabs,
                       update_feed)

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "docs" / "api"
METHODS = ("get", "put", "post", "delete", "patch")

# (method, path under /api/desktop, where the app makes the call)
APP_CALLS = [
    ("POST", "/device/start", "asop_link.start_link"),
    ("POST", "/device/token", "asop_link.poll_link"),
    ("POST", "/sign-out", "asop_link.sign_out"),
    ("GET", "/me", "asop_home.fetch_me"),
    ("POST", "/web-link", "asop_web_link.signed_in_url"),
    ("GET", "/app/latest", "update_feed.feed_url"),
    ("PUT", "/blueprints", "asop_blueprint_sync"),
    ("GET", "/alerts", "workers.AsopAlertsWorker"),
    ("POST", "/alerts/ack", "workers.AsopAlertsWorker"),
    ("GET", "/alerts/stream", "asop_link.NoticeStream"),
    ("GET", "/events", "asop_events.fetch_events, asop_tabs.TABS"),
    ("PUT", "/guilds/{}/events/{}/rsvp", "asop_events.change_request"),
    ("DELETE", "/guilds/{}/events/{}/rsvp", "asop_events.change_request"),
    ("PUT", "/guilds/{}/events/{}/waitlist", "asop_events.change_request"),
    ("DELETE", "/guilds/{}/events/{}/waitlist", "asop_events.change_request"),
    ("GET", "/loot/recent", "asop_home.fetch_loot"),
    ("GET", "/presence", "asop_home.fetch_presence"),
    ("PUT", "/presence", "asop_presence"),
    ("GET", "/loot", "asop_tabs.TABS"),
    ("GET", "/trades", "asop_tabs.TABS"),
    ("GET", "/jobs", "asop_tabs.TABS"),
    ("POST", "/guilds/{}/jobs/{}/take", "asop_tabs.jobs_write_path"),
    ("POST", "/guilds/{}/jobs/{}/leave", "asop_tabs.jobs_write_path"),
    ("POST", "/guilds/{}/loot/sessions/{}/pick", "asop_tabs.loot_pick_path"),
    ("POST", "/errors", "asop_error_reports.ErrorReporter"),
    ("GET", "/roles", "uplink.roles.fetch_roles"),
    ("GET", "/models", "uplink.models_cache.ModelFetcher"),
    ("GET", "/models/{}/{}", "uplink.models_cache.ModelFetcher"),
    ("POST", "/models/uploads", "scripts/uplink/upload_models.py"),
    ("PUT", "/models/list", "scripts/uplink/upload_models.py"),
]
CALLED_PATHS = {path for _, path, _ in APP_CALLS}


def _template(path: str) -> str:
    """A path with its query dropped and every {param} written as {}."""
    return re.sub(r"\{[^}]*\}", "{}", path.split("?", 1)[0])


def _load(name: str) -> dict:
    return json.loads((API / name).read_text(encoding="utf-8"))


def _operations() -> set[tuple[str, str]]:
    """The pinned contract's operations as (METHOD, path under /api/desktop)."""
    desktop, tabs = _load("desktop.json"), _load("desktop-tabs.json")
    ops = set()
    for path, item in desktop["paths"].items():
        ref = item.get("$ref")
        if ref:
            assert ref.startswith("desktop-tabs.json#/paths/"), ref
            key = ref.split("#/paths/", 1)[1].replace("~1", "/").replace("~0", "~")
            item = tabs["paths"][key]
        assert path.startswith("/desktop/"), path
        for method in METHODS:
            if method in item:
                ops.add((method.upper(), _template(path[len("/desktop"):])))
    return ops


def test_every_app_call_is_in_the_contract():
    ops = _operations()
    missing = [(m, p, where) for m, p, where in APP_CALLS if (m, p) not in ops]
    assert missing == [], "calls the pinned docs/api/desktop.json does not have"


def test_the_pinned_tab_routes_resolve():
    """desktop.json points at desktop-tabs.json for the tab routes: both are pinned together."""
    assert len(_operations()) >= 25


class TestTheCodeGivesThePathsInTheTable:
    def test_sign_in_and_sign_out(self):
        seen = []

        def request(method, path, **_):
            seen.append((method, path))
            if path == "/device/start":
                return {"deviceCode": "d", "userCode": "ABCD-EFGH", "interval": 5, "expiresIn": 600}
            return {"token": "asopd_x", "deviceId": "1", "scopes": [], "discordId": "1", "username": "u"}

        asop_link.start_link("PC", "3.0.0", request=request)
        asop_link.poll_link("d", request=request)
        asop_link.sign_out("t", request=request)
        assert seen == [("POST", "/device/start"), ("POST", "/device/token"), ("POST", "/sign-out")]

    def test_event_changes(self):
        got = {(m, _template(re.sub(r"/guilds/[^/]+/events/[^/]+", "/guilds/{}/events/{}", p)))
               for m, p, _ in (asop_events.change_request("g", "e", c, "r") for c in asop_events.CHANGES)}
        assert got <= {(m, p) for m, p, _ in APP_CALLS}
        assert len(got) == 4

    def test_tab_reads_and_writes(self):
        assert {s.path for s in asop_tabs.TABS.values()} == {"/events", "/loot", "/trades", "/jobs"}
        for action in asop_tabs.JOB_WRITES:
            path = asop_tabs.jobs_write_path(action, "g", "j")
            assert re.sub(r"/guilds/g/jobs/j/", "/guilds/{}/jobs/{}/", path) in CALLED_PATHS

        class Draft:
            guild_id, session_id = "g", "s"
        assert asop_tabs.loot_pick_path(Draft) == "/guilds/g/loot/sessions/s/pick"

    def test_constants(self):
        assert asop_link.STREAM_PATH in CALLED_PATHS
        assert asop_presence.PATH in CALLED_PATHS
        assert asop_error_reports.PATH in CALLED_PATHS
        url = urlsplit(update_feed.feed_url())
        assert url.path == "/api/desktop/app/latest"
        assert asop_link.DESKTOP_API_URL.endswith("/api/desktop")


# Paths in src/ that start with one of these heads are ASOP desktop calls.
_HEADS = sorted({p.split("/")[1] for p in CALLED_PATHS} | {"api"}, key=len, reverse=True)
_HEAD = "/(?:%s)(?![\\w-])" % "|".join(map(re.escape, _HEADS))
# A string (f-strings included) that starts with a head; the other quote may appear inside.
_LITERAL = re.compile(r'"(%s[^"\n]*)"|\'(%s[^\'\n]*)\'' % (_HEAD, _HEAD))


def _written_paths():
    for path in sorted((ROOT / "src").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for m in _LITERAL.finditer(text):
            literal = m.group(1) or m.group(2)
            line = text.count("\n", 0, m.start()) + 1
            yield f"{path.relative_to(ROOT).as_posix()}:{line}", literal


def _covered(literal: str) -> bool:
    if literal.startswith("/api/"):
        if not literal.startswith("/api/desktop"):
            return True  # a website page, not the desktop API
        literal = literal[len("/api/desktop"):] or "/"
        if literal == "/":
            return True
    t = _template(literal).rstrip("/")
    parts = t.split("/")
    for called in CALLED_PATHS:
        c = called.split("/")
        # A literal is a call, or the start of one that is built in pieces.
        if len(parts) <= len(c) and all(a == b or a == "{}" or b == "{}" for a, b in zip(parts, c)):
            return True
    return False


def test_every_asop_path_in_the_code_is_a_listed_call():
    stray = [(where, lit) for where, lit in _written_paths() if not _covered(lit)]
    assert stray == [], "add the call to APP_CALLS (and to ASOP's contract first)"
