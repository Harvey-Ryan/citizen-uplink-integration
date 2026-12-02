"""The owned-blueprint upload journal (D3, ``asop_blueprint_sync``).

ASOP is a stand-in request that records each batch and answers as
``PUT /api/desktop/blueprints`` does (a receipt per batch id).
"""

import json

import pytest

from src.utils import asop_blueprint_sync as bs
from src.utils.asop_link import AsopError, AsopSignedOut

pytestmark = pytest.mark.unit

T1, T2 = "2026-12-01T10:00:00.000Z", "2026-12-01T11:00:00.000Z"


class Asop:
    def __init__(self):
        self.batches = []
        self.fail_next = None

    def __call__(self, method, path, token=None, body=None):
        assert (method, path, token) == ("PUT", "/blueprints", "asopd_t")
        if self.fail_next is not None:
            exc, self.fail_next = self.fail_next, None
            raise exc
        self.batches.append(body)
        return {
            "batchId": body["batchId"],
            "applied": len(body["changes"]),
            "stale": 0,
            "unresolved": 0,
            "rejected": [],
        }


def _ids():
    n = iter(range(1000))
    return lambda: f"00000000-0000-4000-8000-{next(n):012d}"


def _sync(path, asop, owned, account="42", when=T1, source="MANUAL", ids=None):
    return bs.sync(
        path, "asopd_t", account, owned, source, request=asop, when=when, new_id=ids or _ids()
    )


def _same(*names):
    return {n: n for n in names}


class TestNote:
    def test_the_first_sync_uploads_the_whole_set_as_import(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        totals = _sync(path, asop, _same("Arrowhead", "Karna"))
        changes = asop.batches[0]["changes"]
        assert totals["sent"] == 2 and totals["pending"] == 0
        assert {c["name"] for c in changes} == {"Arrowhead", "Karna"}
        assert all(
            c["owned"]
            and c["source"] == "IMPORT"
            and c["channel"] == "LIVE"
            and c["changedAt"] == T1
            for c in changes
        )

    def test_later_syncs_send_only_the_difference(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        _sync(path, asop, _same("Arrowhead", "Karna"))
        _sync(path, asop, _same("Karna", "Gallant"), when=T2, source="LOG")
        changes = {c["name"]: c for c in asop.batches[1]["changes"]}
        assert changes["Gallant"]["owned"] is True and changes["Gallant"]["source"] == "LOG"
        assert changes["Arrowhead"]["owned"] is False and changes["Arrowhead"]["changedAt"] == T2
        assert "Karna" not in changes

    def test_nothing_changed_sends_nothing(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        _sync(path, asop, _same("Karna"))
        assert _sync(path, asop, _same("Karna"))["sent"] == 0
        assert len(asop.batches) == 1

    def test_a_newer_change_replaces_one_not_yet_sent(self):
        state = bs.empty_state("42")
        state["baseline"] = []
        bs.note_owned(state, _same("Karna"), T1)
        bs.note_owned(state, _same(), T2)
        assert state["pending"] == [
            {
                "name": "Karna",
                "displayName": "Karna",
                "owned": False,
                "changedAt": T2,
                "source": "MANUAL",
                "channel": "LIVE",
            }
        ]

    def test_the_shown_name_travels_as_display_name(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        _sync(path, asop, {"Karna Rifle": "Rifle Karna"})
        assert asop.batches[0]["changes"][0]["displayName"] == "Rifle Karna"


class TestTheWatermark:
    def test_a_failed_upload_is_sent_again_under_the_same_id(self, tmp_path):
        asop, path, ids = Asop(), tmp_path / bs.STATE_FILE, _ids()
        asop.fail_next = AsopError(0, "offline")
        with pytest.raises(AsopError):
            _sync(path, asop, _same("Karna"), ids=ids)
        kept = json.loads(path.read_text("utf-8"))["inflight"]
        assert kept["changes"][0]["name"] == "Karna"
        _sync(path, asop, None, ids=ids)
        assert asop.batches[0]["batchId"] == kept["batchId"]
        assert json.loads(path.read_text("utf-8"))["inflight"] is None

    def test_signed_out_keeps_the_batch(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        asop.fail_next = AsopSignedOut(401, "gone")
        with pytest.raises(AsopSignedOut):
            _sync(path, asop, _same("Karna"))
        assert json.loads(path.read_text("utf-8"))["inflight"]

    def test_a_batch_asop_refuses_as_malformed_is_dropped(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        asop.fail_next = AsopError(400, "Send batchId")
        totals = _sync(path, asop, _same("Karna"))
        assert totals["rejected"] == 1
        assert json.loads(path.read_text("utf-8"))["inflight"] is None

    def test_big_sets_go_in_batches_of_500(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        names = _same(*(f"BP {i:04d}" for i in range(1203)))
        totals = _sync(path, asop, names)
        assert [len(b["changes"]) for b in asop.batches] == [500, 500, 203]
        assert len({b["batchId"] for b in asop.batches}) == 3
        assert totals["sent"] == 1203 and totals["applied"] == 1203

    def test_another_account_starts_again(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        _sync(path, asop, _same("Karna"), account="42")
        _sync(path, asop, _same("Karna"), account="99")
        assert len(asop.batches) == 2
        assert asop.batches[1]["changes"][0]["source"] == "IMPORT"

    def test_a_broken_journal_starts_again(self, tmp_path):
        path = tmp_path / bs.STATE_FILE
        path.write_text("{nope", "utf-8")
        assert bs.load_state(path, "42") == bs.empty_state("42")


class TestNames:
    NAMES_BY_KEY = {"item_name_karna": "Rifle Karna", "item_name_gallant": "Gallant"}
    ENGLISH = {"Karna Rifle": ("item_name_karna",), "Gallant Rifle": ("item_name_gallant",)}

    def test_loaded_names_go_as_their_english_names(self):
        out = bs.names_for_asop({"Rifle Karna", "Unknown Thing"}, self.NAMES_BY_KEY, self.ENGLISH)
        assert out == {"Karna Rifle": "Rifle Karna", "Unknown Thing": "Unknown Thing"}

    def test_english_loaded_sends_names_as_shown(self):
        assert bs.names_for_asop({"Gallant"}, self.NAMES_BY_KEY, None) == {"Gallant": "Gallant"}

    def test_a_language_switch_changes_nothing_on_asop(self, tmp_path):
        asop, path = Asop(), tmp_path / bs.STATE_FILE
        _sync(path, asop, bs.names_for_asop({"Karna Rifle"}, {}, None))
        spanish = bs.names_for_asop({"Rifle Karna"}, self.NAMES_BY_KEY, self.ENGLISH)
        assert _sync(path, asop, spanish)["sent"] == 0

    def test_the_english_table_is_the_one_straight_in_cache(self):
        tables = {
            "/d/LIVE/cache/lang/spanish/base.ini": ((1, 2), {"x": ("k",)}),
            "/d/LIVE/cache/base.ini": ((1, 2), self.ENGLISH),
            "": (None, {}),
        }
        assert bs.english_table_of(tables) is self.ENGLISH
        assert (
            bs.english_table_of({"/d/LIVE/cache/lang/german/base.ini": ((1, 2), {"x": ()})}) is None
        )
