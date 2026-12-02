"""The overlay's decoder reading ASOP's live signature list (D6).

Replays a real ``/api/game-tools/mining`` answer (4.10.3-LIVE, the same list
ASOP RockCrawler's tests use) through ``src/utils/asop_signatures.py`` and
checks the decoder, the corrections, the disk cache and the offline paths.
"""

import json
import time
from pathlib import Path

import pytest

from src.utils import asop_signatures as asop
from src.utils.mining_signatures import (
    BUILT_IN_ROWS,
    MINEABLE_RS_VALUES,
    ORE_SIGNATURES,
    SignatureMatch,
    decode_signature,
    set_signature_rows,
    signature_rows,
)

FIXTURE = Path(__file__).parent / "fixtures" / "asop" / "mining_4_10_3.json"


@pytest.fixture
def payload():
    return json.loads(FIXTURE.read_text("utf-8"))


@pytest.fixture(autouse=True)
def built_in_after():
    yield
    set_signature_rows(None)


class TestNames:
    @pytest.mark.parametrize(
        "rock,kind",
        [
            ("Gold (Ore)", "gold"),
            ("Raw Silicon", "silicon"),
            ("Raw Ice", "ice"),
            ("Hephaestanite (R)", "hephaestanite"),
            ("Aluminum (Ore)", "aluminium"),
            ("Savrilium (Ore)", "savrillium"),
            ("Quantainium (Raw)", "quantainium"),
            ("Stileron", "stileron"),
        ],
    )
    def test_ship_rocks_map_to_the_overlays_ore_keys(self, rock, kind):
        assert asop.ore_kind(rock) == kind

    def test_every_ship_ore_in_the_replay_is_a_known_key(self, payload):
        """Watched ores (stored as ORE_SIGNATURES keys) keep working."""
        sigs = asop.parse_mining(payload)
        ship = {asop.ore_kind(s["rock"]) for s in sigs if s["method"] == "ship"}
        assert ship == set(ORE_SIGNATURES)


class TestReplay:
    def test_ship_ores_decode_as_the_built_in_table_does(self, payload):
        set_signature_rows(asop.rows_from_signatures(asop.parse_mining(payload)))
        for ore, (base, most) in ORE_SIGNATURES.items():
            for n in range(1, most + 1):
                assert SignatureMatch(ore, n) in decode_signature(base * n), (ore, n)

    def test_asops_caps_still_explain_the_in_game_planet_readings(self, payload):
        """33,000 / 40,000 / 48,000 were confirmed in game (mining_signatures.py)."""
        set_signature_rows(asop.rows_from_signatures(asop.parse_mining(payload)))
        assert SignatureMatch("fps", 11) in decode_signature(33000)
        assert SignatureMatch("roc", 10) in decode_signature(40000)
        assert SignatureMatch("roc", 12) in decode_signature(48000)

    def test_salvage_hulls_read_as_salvage(self, payload):
        set_signature_rows(asop.rows_from_signatures(asop.parse_mining(payload)))
        assert decode_signature(1700) == [SignatureMatch("salvage", 1)]
        assert decode_signature(2400) == [SignatureMatch("salvage", 1)]
        # The Redeemer and one wreck are both 2,000: one match, not two.
        assert decode_signature(2000) == [SignatureMatch("salvage", 1)]
        # Wreckage stops at ASOP's 15, where the built-in table went to 30.
        assert SignatureMatch("salvage", 20) not in decode_signature(40000)

    def test_unknown_methods_are_left_out(self):
        rows = asop.rows_from_signatures(
            [{"rock": "X", "method": "laser", "signature": 999, "maxCluster": 1}]
        )
        assert rows == []

    def test_a_row_without_a_cap_takes_the_built_in_one(self):
        rows = asop.rows_from_signatures(
            [
                {
                    "rock": "Gold (Ore)",
                    "method": "ship",
                    "signature": 3585,
                    "maxCluster": None,
                }
            ]
        )
        assert rows == [("gold", 3585, 4)]

    def test_the_battaglia_tag_never_changes(self, payload):
        before = dict(MINEABLE_RS_VALUES)
        set_signature_rows([("gold", 1, 1)])
        assert MINEABLE_RS_VALUES == before

    def test_no_usable_row_falls_back_to_built_in(self):
        set_signature_rows([])
        assert signature_rows() == BUILT_IN_ROWS
        set_signature_rows([("gold", 0, 4)])
        assert signature_rows() == BUILT_IN_ROWS


class TestCorrections:
    def test_members_fixes_change_the_value(self, payload):
        sigs = asop.parse_mining(payload)
        n = asop.apply_corrections(
            sigs,
            [
                {
                    "kind": "rock-signature",
                    "recordKey": "Gold (Ore)|ship",
                    "field": "signature",
                    "value": 3590,
                },
                {
                    "kind": "rock-signature",
                    "recordKey": "Beradom|roc",
                    "field": "maxCluster",
                    "value": 30,
                },
                {
                    "kind": "laser-power",
                    "recordKey": "Gold (Ore)|ship",
                    "field": "signature",
                    "value": 1,
                },
                {
                    "kind": "rock-signature",
                    "recordKey": "Nope|ship",
                    "field": "signature",
                    "value": 1,
                },
                {
                    "kind": "rock-signature",
                    "recordKey": "Tin (Ore)|ship",
                    "field": "signature",
                    "value": "x",
                },
                "junk",
            ],
        )
        assert n == 2
        gold = next(s for s in sigs if s["rock"] == "Gold (Ore)")
        assert gold["signature"] == 3590

    def test_fetch_applies_fixes_and_survives_without_them(self, payload):
        def get(url, timeout):
            if url == asop.MINING_URL:
                return payload
            return {
                "data": {
                    "corrections": [
                        {
                            "kind": "rock-signature",
                            "recordKey": "Gold (Ore)|ship",
                            "field": "signature",
                            "value": 3590,
                        }
                    ]
                }
            }

        table = asop.fetch_table(get_json=get)
        assert table["corrections"] == 1
        assert any(s["signature"] == 3590 for s in table["signatures"])

        def no_fixes(url, timeout):
            if url == asop.MINING_URL:
                return payload
            raise OSError("down")

        table = asop.fetch_table(get_json=no_fixes)
        assert table["corrections"] is None
        assert len(table["signatures"]) == len(payload["data"]["signatures"])

    def test_only_the_two_public_addresses_are_asked(self, payload):
        asked = []

        def get(url, timeout):
            asked.append(url)
            return payload if url == asop.MINING_URL else {"data": {"corrections": []}}

        asop.fetch_table(get_json=get)
        assert asked == [asop.MINING_URL, asop.CORRECTIONS_URL]
        assert all(u.startswith("https://") for u in asked)


class TestParse:
    @pytest.mark.parametrize(
        "bad",
        [
            None,
            {},
            {"data": None},
            {"data": {"signatures": []}},
            {"data": {"signatures": [{"rock": "X", "signature": 0}]}},
            {"data": {"signatures": [{"rock": 5, "signature": 10}]}},
        ],
    )
    def test_nothing_usable_raises(self, bad):
        with pytest.raises(ValueError):
            asop.parse_mining(bad)

    def test_malformed_rows_are_skipped(self):
        out = asop.parse_mining(
            {
                "data": {
                    "signatures": [
                        {
                            "rock": "Gold (Ore)",
                            "method": "ship",
                            "signature": 3585,
                            "maxCluster": 4,
                        },
                        {"rock": "Bad", "signature": "abc"},
                        "junk",
                    ]
                }
            }
        )
        assert [s["rock"] for s in out] == ["Gold (Ore)"]


class TestCacheAndOffline:
    def test_fetched_list_is_cached_and_used_while_fresh(self, payload, tmp_path):
        path = tmp_path / "sub" / asop.CACHE_FILE
        calls = []

        def fetch():
            calls.append(1)
            return asop.fetch_table(
                get_json=lambda u, t: payload if u == asop.MINING_URL else {}
            )

        table, source = asop.resolve_table(path, fetch=fetch)
        assert source == "asop" and path.exists()
        table, source = asop.resolve_table(path, fetch=fetch)
        assert source == "cache" and len(calls) == 1

    def test_offline_uses_an_old_cache(self, payload, tmp_path):
        path = tmp_path / asop.CACHE_FILE
        asop.save_cache(
            path,
            {
                "fetched_at": time.time() - 10 * asop.CACHE_FRESH_S,
                "signatures": asop.parse_mining(payload),
            },
        )

        def offline():
            raise OSError("no network")

        table, source = asop.resolve_table(path, fetch=offline)
        assert source == "cache" and table["signatures"]

    def test_offline_without_cache_keeps_the_built_in_table(self, tmp_path):
        def offline():
            raise OSError("no network")

        assert asop.resolve_table(tmp_path / asop.CACHE_FILE, fetch=offline) == (
            None,
            "builtin",
        )

    def test_a_broken_cache_reads_as_none(self, tmp_path):
        path = tmp_path / asop.CACHE_FILE
        path.write_text("{not json", "utf-8")
        assert asop.load_cache(path) is None
        path.write_text(json.dumps({"signatures": []}), "utf-8")
        assert asop.load_cache(path) is None

    def test_a_cache_from_the_future_is_not_fresh(self):
        assert not asop.cache_is_fresh({"fetched_at": time.time() + 3600})
        assert not asop.cache_is_fresh({"fetched_at": "x"})
        assert not asop.cache_is_fresh(None)
