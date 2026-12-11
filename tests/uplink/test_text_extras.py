"""Toad Uplink's extra game text (chunk 10), ported from Toad's textbuilder.

The cases mirror Toad Uplink pack 30's own tests (textbuilder/test_textbuilder.py)."""

import json

from src.uplink import text_extras as tx

ROUTE = " - ~mission(Location|Address) > ~mission(Destination|Address) <EM4>[100 Rep]</EM4>"
HAUL = "~mission(ReputationRank) Rank - ~mission(CargoGradeToken) Cargo Haul "
SHORT_HAUL = "~mission(ReputationRank) ~mission(CargoGradeToken) Haul"


def _put(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _haul_dicts():
    stock = {
        "Covalex_HaulCargo_AToB_title": HAUL,
        "RedWind_Mine_title": HAUL,
        "Other_title": "Other words",
    }
    merged = {
        "Covalex_HaulCargo_AToB_title": HAUL.rstrip() + ROUTE,
        "RedWind_Mine_title": HAUL.rstrip() + ROUTE,
        "Other_title": "Other words",
    }
    return stock, merged


class TestHaulingTitles:
    def test_title_shortened_route_and_tags_kept(self):
        stock, merged = _haul_dicts()
        n = tx.shorten_hauling(merged, stock, set(), {})
        assert merged["Covalex_HaulCargo_AToB_title"] == "Covalex " + SHORT_HAUL + ROUTE
        assert merged["RedWind_Mine_title"] == "Red Wind " + SHORT_HAUL + ROUTE
        assert n == 2

    def test_user_title_and_other_titles_untouched(self):
        stock, merged = _haul_dicts()
        n = tx.shorten_hauling(merged, stock, {"RedWind_Mine_title"}, {})
        assert n == 1
        assert merged["RedWind_Mine_title"] == HAUL.rstrip() + ROUTE
        assert merged["Other_title"] == "Other words"

    def test_trial_and_local_rules(self):
        stock = {"deadsaints_trial_title": "x", "Any_Local_title": "x"}
        merged = {
            "deadsaints_trial_title": "DEAD SAINTS - Trial Cargo Haul",
            "Any_Local_title": "Stanton Local Delivery Route <EM4>[XP]</EM4>",
        }
        tx.shorten_hauling(merged, stock, set(), {})
        assert merged["deadsaints_trial_title"] == "Dead Saints Trial Haul"
        assert merged["Any_Local_title"] == "Stanton Local Delivery <EM4>[XP]</EM4>"

    def test_non_title_keys_untouched(self):
        stock = {"Covalex_desc": HAUL}
        merged = {"Covalex_desc": HAUL}
        assert tx.shorten_hauling(merged, stock, set(), {}) == 0
        assert merged["Covalex_desc"] == HAUL


class TestMissileNames:
    def test_pairs_read_from_records(self, tmp_path):
        _put(
            tmp_path,
            "entities/scitem/ships/weapons/m.xml",
            '<E><Localization Name="@item_A" ShortName="@item_A_Short"/></E>',
        )
        _put(
            tmp_path,
            "entities/scitem/ships/weapons/same.xml",
            '<E><Localization Name="@item_B" ShortName="@item_b"/></E>',
        )
        _put(
            tmp_path,
            "entities/scitem/ships/weapons/none.xml",
            '<E><Localization Name="@LOC_EMPTY" ShortName="@item_C"/></E>',
        )
        _put(tmp_path, "entities/scitem/ships/weapons/broken.xml", "<E>")
        assert tx.missile_pairs(tmp_path) == [["item_A", "item_A_Short"]]

    def test_short_name_tagged_like_full_name(self):
        stock = {"item_A": "Arrow Missile", "item_A_Short": "Arrow"}
        merged = dict(stock, item_A="[IR-S1] Arrow Missile")
        data = {tx.MISSILE_NAMES: [["item_a", "ITEM_A_SHORT"]]}
        assert tx.fix_missile_shorts(merged, stock, set(), data) == 1
        assert merged["item_A_Short"] == "[IR-S1] Arrow"

    def test_left_alone_when_already_tagged_untagged_or_user_edited(self):
        stock = {"item_A": "Arrow Missile", "item_A_Short": "Arrow"}
        data = {tx.MISSILE_NAMES: [["item_A", "item_A_Short"]]}
        tagged = dict(stock, item_A="[IR-S1] Arrow Missile", item_A_Short="[S1] Arrow")
        assert tx.fix_missile_shorts(tagged, stock, set(), data) == 0
        assert tagged["item_A_Short"] == "[S1] Arrow"
        plain = dict(stock)
        assert tx.fix_missile_shorts(plain, stock, set(), data) == 0
        user = dict(stock, item_A="[IR-S1] Arrow Missile")
        assert tx.fix_missile_shorts(user, stock, {"item_A_Short"}, data) == 0
        assert user["item_A_Short"] == "Arrow"


class TestApply:
    def test_each_switch_changes_only_its_keys(self):
        stock = {"Covalex_X_title": HAUL, "item_A": "Arrow Missile", "item_A_Short": "Arrow"}
        start = dict(stock, Covalex_X_title=HAUL.rstrip() + ROUTE, item_A="[IR] Arrow Missile")
        data = {tx.MISSILE_NAMES: [["item_A", "item_A_Short"]]}
        both = dict(start)
        tx.apply(both, stock, (), data, tx.PARTS)
        for part, key in (
            (tx.HAULING_TITLES, "Covalex_X_title"),
            (tx.MISSILE_NAMES, "item_A_Short"),
        ):
            one = dict(start)
            tx.apply(one, stock, (), data, {part})
            changed = {k for k in one if one[k] != start[k]}
            assert changed == {key}
            assert one[key] == both[key]

    def test_nothing_switched_on_changes_nothing(self):
        stock, merged = _haul_dicts()
        before = dict(merged)
        assert tx.apply(merged, stock, (), {}, ()) == {"errors": []}
        assert merged == before

    def test_a_part_that_fails_is_left_out(self):
        stock, merged = _haul_dicts()
        summary = tx.apply(merged, stock, (), {}, tx.PARTS)
        assert summary[tx.HAULING_TITLES] == 2
        assert tx.MISSILE_NAMES not in summary
        assert summary["errors"][0].startswith(tx.MISSILE_NAMES)


class TestData:
    def test_write_then_read(self, tmp_path):
        rec = tmp_path / "records"
        _put(
            rec,
            "entities/scitem/ships/weapons/m.xml",
            '<E><Localization Name="@item_A" ShortName="@item_A_Short"/></E>',
        )
        out = tmp_path / "enh"
        out.mkdir()
        tx.write_data(rec, out)
        data = tx.read_data(out)
        assert data[tx.MISSILE_NAMES] == [["item_A", "item_A_Short"]]
        assert data["errors"] == []

    def test_missing_wrong_version_or_broken_file_reads_empty(self, tmp_path):
        assert tx.read_data(None) == {}
        assert tx.read_data(tmp_path) == {}
        (tmp_path / tx.DATA_FILE).write_text(json.dumps({"v": 999}), encoding="utf-8")
        assert tx.read_data(tmp_path) == {}
        (tmp_path / tx.DATA_FILE).write_text("{", encoding="utf-8")
        assert tx.read_data(tmp_path) == {}

    def test_missing_records_still_write_a_file(self, tmp_path):
        data = tx.build_data(tmp_path / "nowhere")
        assert data[tx.MISSILE_NAMES] == []
