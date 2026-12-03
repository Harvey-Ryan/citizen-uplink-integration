"""The overlay tabs' examples against the pinned contract (docs/overlay-tabs/spec.md §2).

ASOP_Terminal's own example bodies (``packages/shared/openapi/examples/``)
are copied byte for byte to ``tests/fixtures/asop/tabs/server/<tab>.json``, so
both sides test the same examples: each is validated against its tab's 200
and fed to the parser hook. Every further example in
``tests/fixtures/asop/tabs/*.json`` (path, status, body) is validated against the response schema the pinned
``docs/overlay-tabs/desktop-tabs.json`` gives that path and status, with
``$ref`` resolved inside the file. The examples cover each branch the tabs
draw: a draft on my turn, delivered null and true and false, pending and
unread trades, posted and crewing jobs, the 404 ``not_enabled`` body (tab
switched off) and the 403 ``missing_scope`` body.

The PARSER HOOK below is where each tab branch adds its parser: until then
its rows are skipped with the reason, so this file stays the one place the
examples meet the app's parsers.

Needs ``jsonschema`` (requirements-dev.txt only; a dev/test dependency,
flagged in the spec's §7).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")
from referencing.jsonschema import DRAFT202012  # noqa: E402

from src.utils import asop_events, asop_tabs  # noqa: E402

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "docs" / "overlay-tabs" / "desktop-tabs.json"
FIXTURES = ROOT / "tests" / "fixtures" / "asop" / "tabs"
SERVER = FIXTURES / "server"   # ASOP_Terminal packages/shared/openapi/examples, unchanged
URI = "urn:asop:desktop-tabs"
TABS = ("events", "loot", "trades", "jobs")


def _contract() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def _examples():
    for tab in TABS:
        body = json.loads((SERVER / f"{tab}.json").read_text(encoding="utf-8"))
        yield pytest.param(tab, "server", {"path": f"/desktop/{tab}", "status": 200,
                                           "body": body}, id=f"{tab}-server")
    for tab in TABS:
        data = json.loads((FIXTURES / f"{tab}.json").read_text(encoding="utf-8"))
        for name, example in data.items():
            if not name.startswith("_"):
                yield pytest.param(tab, name, example, id=f"{tab}-{name}")


def _pointer(*parts: str) -> str:
    return "/".join(p.replace("~", "~0").replace("/", "~1") for p in parts)


@pytest.fixture(scope="module")
def registry():
    resource = referencing.Resource.from_contents(_contract(), default_specification=DRAFT202012)
    return referencing.Registry().with_resource(URI, resource)


def _validator(registry, path: str, method: str, status: int):
    responses = _contract()["paths"][path][method]["responses"]
    assert str(status) in responses, f"{method.upper()} {path} has no {status} in the contract"
    response = responses[str(status)]
    pointer = ["paths", path, method, "responses", str(status)]
    if "$ref" in response:  # a shared response (components/responses/Error, or another path's)
        pointer = response["$ref"].lstrip("#/").split("/")
        pointer = [p.replace("~1", "/").replace("~0", "~") for p in pointer]
    ref = f"{URI}#/{_pointer(*pointer, 'content', 'application/json', 'schema')}"
    return jsonschema.Draft202012Validator(
        {"$ref": ref}, registry=registry, format_checker=jsonschema.FormatChecker())


def test_the_contract_is_the_pinned_openapi_file():
    doc = _contract()
    assert doc["openapi"].startswith("3.1")
    for path in ("/desktop/events", "/desktop/loot", "/desktop/trades", "/desktop/jobs"):
        assert "get" in doc["paths"][path]
    # The scopes the tab registry asks for are the contract's.
    for tab in TABS:
        security = doc["paths"][f"/desktop/{tab}"]["get"]["security"]
        assert security == [{"desktopToken": [asop_tabs.TABS[tab].scope]}], tab


def test_every_tab_has_its_examples():
    for tab in TABS:
        names = {n for n in json.loads((FIXTURES / f"{tab}.json").read_text("utf-8"))
                 if not n.startswith("_")}
        assert "missing_scope" in names, tab
        # Events is not behind DESKTOP_TABS (it predates it): no 404 in the contract.
        assert ("not_enabled" in names) is (tab != "events"), tab


@pytest.mark.parametrize("tab, name, example", list(_examples()))
def test_example_matches_the_contract(registry, tab, name, example):
    validator = _validator(registry, example["path"], example.get("method", "get"),
                           example["status"])
    errors = sorted(validator.iter_errors(example["body"]), key=lambda e: list(e.path))
    assert not errors, "\n".join(f"{list(e.path)}: {e.message}" for e in errors[:5])


def test_a_broken_example_fails(registry):
    """The validator really checks: a missing field and a wrong enum fail."""
    data = json.loads((FIXTURES / "jobs.json").read_text("utf-8"))["posted_and_crewing"]
    body = json.loads(json.dumps(data["body"]))
    del body["data"]["open"][0]["canTake"]
    body["data"]["posted"][0]["kind"] = "PIRACY"
    validator = _validator(registry, "/desktop/jobs", "get", 200)
    assert len(list(validator.iter_errors(body))) >= 2


@pytest.mark.parametrize("tab, name, example", [
    p for p in _examples() if p.values[2]["status"] != 200])
def test_refusals_carry_the_code_the_app_reads(tab, name, example):
    """404 not_enabled hides the tab; 403 missing_scope is the needs-scope state."""
    from src.utils.asop_link import AsopError

    body = example["body"]
    exc = AsopError(example["status"], body["error"], body.get("code", ""))
    want = {"not_enabled": asop_tabs.NOT_ENABLED, "missing_scope": asop_tabs.NEEDS_PERMISSION}
    if body.get("code") in want:
        assert asop_tabs.outcome_of(exc) == want[body["code"]]


# ── PARSER HOOK (tab branches) ───────────────────────────────────────────────
# Each tab branch adds its parser's check here: the OK examples must parse to
# something (never None), with ``server_now`` set. Until a tab's parser is
# filled (asop_tabs.parse_<tab>_tab raises NotImplementedError) its rows skip.

PARSERS = {
    "events": asop_events.parse_events,
    "loot": asop_tabs.parse_loot_tab,       # tabs/loot
    "trades": asop_tabs.parse_trades_tab,   # tabs/trades
    "jobs": asop_tabs.parse_jobs_tab,       # tabs/jobs
}


@pytest.mark.parametrize("tab, name, example", [
    p for p in _examples()
    if p.values[2]["status"] == 200 and p.values[2]["path"].startswith("/desktop/")
    and p.values[2].get("method", "get") == "get"])
def test_example_parses(tab, name, example):
    try:
        parsed = PARSERS[tab](example["body"]["data"])
    except NotImplementedError as exc:
        pytest.skip(f"parser not built yet: {exc}")
    assert parsed is not None
    assert parsed.server_now is not None
