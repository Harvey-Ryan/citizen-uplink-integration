"""Chunk 9: ASOP help calls, the answers read and the requests sent."""

from src.utils import asop_help as ah


def _row(**kw):
    row = {
        "id": "c1",
        "username": "Toad",
        "kind": "medic",
        "system": "Stanton",
        "place": "Area18",
        "ship": "Cutlass",
        "handle": "Toad_1",
        "shard": "pub_1",
        "closedAt": None,
        "mine": False,
        "imOnIt": False,
        "onIt": [{"username": "Frog"}],
        "guildTags": ["F919"],
    }
    row.update(kw)
    return row


def test_parse_reads_calls_and_drops_bad_rows():
    state = ah.parse(
        {
            "mine": _row(id="m", mine=True),
            "calls": [_row(), {"x": 1}, "junk"],
            "serversUnavailable": True,
        }
    )
    assert state.mine.id == "m" and state.mine.mine
    assert [c.id for c in state.calls] == ["c1"]
    call = state.calls[0]
    assert (
        call.open and call.helpers == ("Frog",) and call.tags == ("F919",) and call.kind == "medic"
    )
    assert state.unavailable


def test_parse_unknown_kind_and_closed():
    call = ah.parse({"calls": [_row(kind="party", closedAt="2026-12-11T00:00:00Z")]}).calls[0]
    assert call.kind == "" and not call.open
    assert ah.parse(None).calls == []


def test_open_body():
    where = {
        "system": "Stanton",
        "place": "Area18",
        "ship": "Cutlass",
        "seenMinutes": 3,
        "shard": "pub_1",
    }
    assert ah.open_body(where, "fuel", "Toad_1") == {
        "kind": "fuel",
        "system": "Stanton",
        "place": "Area18",
        "ship": "Cutlass",
        "seenMinutes": 3,
        "shard": "pub_1",
        "handle": "Toad_1",
    }
    body = ah.open_body({"system": "Hurston"}, "nope", "Toad_1", show_name=False)
    assert body["system"] == "" and body["kind"] == "" and body["handle"] == ""
    assert "seenMinutes" not in body and "shard" not in body


def test_changed_fields_and_paths():
    sent = {"system": "Stanton", "place": "A", "ship": "S", "shard": "1"}
    assert ah.changed_fields(sent, {**sent, "place": "B", "seenMinutes": 1}) == {"place": "B"}
    assert ah.onit_path("abc") == "/help/abc/onit"
