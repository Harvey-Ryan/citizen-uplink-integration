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
        tx.write_data(tmp_path, rec, tmp_path / "no-base.ini", out)
        data = tx.read_data(out)
        assert data[tx.MISSILE_NAMES] == [["item_A", "item_A_Short"]]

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
        assert tx.ILLEGAL_GOODS not in data and tx.CONTRACT_DETAILS not in data
        assert [e.split(":")[0] for e in data["errors"]] == [tx.ILLEGAL_GOODS, tx.CONTRACT_DETAILS]


# ------------------------------------------------------------------ part 2

LB = "\\n"


def _guid_bytes(g: str) -> bytes:
    """The DataForge bytes dcb_reader.guid_from reads back as *g*."""
    import struct

    a, b, c, d, e = g.split("-")
    rest = bytes.fromhex(d + e)
    return (
        struct.pack("<H", int(c, 16))
        + struct.pack("<H", int(b, 16))
        + struct.pack("<I", int(a, 16))
        + bytes(reversed(rest))
    )


def _tiny_dcb(path, tags, resources):
    """A version 8 Game2.dcb with Tag records (name, child references), one
    ResourceType per resource and one record of another struct."""
    import struct

    text, blob = bytearray(), bytearray()

    def put(table, s):
        off = len(table)
        table.extend(s.encode() + b"\0")
        return off

    S_TAG, S_RES, S_OTHER = put(blob, "Tag"), put(blob, "ResourceType"), put(blob, "Other")
    P_NAME, P_KIDS, P_DISP = put(blob, "tagName"), put(blob, "children"), put(blob, "displayName")
    file_off = put(text, "libs/foundry/records/tagdatabase/tagdatabase.xml")
    structs = [
        (S_TAG, 0xFFFFFFFF, 2, 0, 0),
        (S_RES, 0xFFFFFFFF, 1, 2, 0),
        (S_OTHER, 0xFFFFFFFF, 1, 3, 0),
    ]
    props = [
        (P_NAME, 0, 0x000A, 0),
        (P_KIDS, 0, 0x0310, 1),
        (P_DISP, 0, 0x000D, 0),
        (P_NAME, 0, 0x000A, 0),
    ]
    refs, tag_data, records = bytearray(), bytearray(), []
    for i, (g, name, kids) in enumerate(tags):
        tag_data += struct.pack("<III", put(text, name), len(kids), len(refs) // 20)
        for k in kids:
            refs += b"\0\0\0\0" + _guid_bytes(k)
        records.append((0, g, i))
    res_data = bytearray()
    for i, (g, key) in enumerate(resources):
        res_data += struct.pack("<I", put(text, key))
        records.append((1, g, i))
    other = struct.pack("<I", put(text, "not a tag"))
    records.append((2, "0000000f-0000-0000-0000-00000000000f", 0))
    counts = dict.fromkeys(
        "struct prop enum mapping record bool int8 int16 int32 int64 uint8 uint16 uint32 "
        "uint64 single double guid string locale enumv strong weak reference enumopt".split(),
        0,
    )
    counts.update(struct=3, prop=4, mapping=3, record=len(records), reference=len(refs) // 20)
    out = bytearray(struct.pack("<ii", 0, 8) + b"\0" * 8)
    for n in counts:
        out += struct.pack("<i", counts[n])
    out += struct.pack("<II", len(text), len(blob))
    for s in structs:
        out += struct.pack("<IIHHI", *s)
    for p in props:
        out += struct.pack("<IHHHH", *p, 0)
    for m in ((len(tags), 0), (len(resources), 1), (1, 2)):
        out += struct.pack("<II", *m)
    for si, g, vi in records:
        out += struct.pack("<IIII", 0, file_off, 0, si) + _guid_bytes(g) + struct.pack("<HH", vi, 0)
    out += refs + text + blob + tag_data + res_data + other
    path.write_bytes(bytes(out))


def _g(i):
    return "{:08x}-0000-0000-0000-{:012x}".format(i, i)


class TestDcbTables:
    def test_tag_tree_and_resource_names(self, tmp_path):
        from src.uplink.dcb_reader import guid_from, read_tables

        assert guid_from(_guid_bytes("0123abcd-4567-89ef-0011-223344556677")) == (
            "0123abcd-4567-89ef-0011-223344556677"
        )
        dcb = tmp_path / "Game2.dcb"
        _tiny_dcb(
            dcb,
            [(_g(1), "AI", [_g(2)]), (_g(2), "Faction", [_g(3)]), (_g(3), "Pirate", [])],
            [(_g(9), "@items_commodities_y")],
        )
        tables = read_tables(dcb)
        assert tables["tags"] == {
            _g(1): ["AI", None],
            _g(2): ["Faction", _g(1)],
            _g(3): ["Pirate", _g(2)],
        }
        assert tables["resources"] == {_g(9): "items_commodities_y"}

    def test_write_tables_refuses_a_dcb_with_too_few_tags(self, tmp_path):
        import pytest

        dcb = tmp_path / "Game2.dcb"
        _tiny_dcb(dcb, [(_g(1), "AI", [])], [])
        with pytest.raises(RuntimeError):
            tx.write_tables(dcb, tmp_path)
        assert tx.read_tables(tmp_path) == {}

    def test_write_then_read_tables(self, tmp_path, monkeypatch):
        import src.uplink.dcb_reader as dr

        tags = {_g(i): ["T%d" % i, None] for i in range(1000)}
        monkeypatch.setattr(dr, "read_tables", lambda p: {"tags": tags, "resources": {}})
        tx.write_tables(tmp_path / "Game2.dcb", tmp_path)
        assert tx.read_tables(tmp_path)["tags"] == tags


def _law_records(rec):
    """Toad's own illegal goods fixture (textbuilder/test_textbuilder.py)."""
    g = [_g(i) for i in range(1, 6)]  # uee, arccorp, pyro a, pyro b, item x
    _put(
        rec,
        "lawsystem/jurisdictions/uee.xml",
        '<Jurisdiction.UEE __ref="{}" respectsParentJurisdictionLaws="1">'
        '<prohibitedGoods><Reference value="{}"/></prohibitedGoods><controlledSubstanceClasses>'
        '<ControlledSubstanceClass maxPossessionSCU="0.125"><resources>'
        '<Reference value="res-y"/></resources></ControlledSubstanceClass>'
        "</controlledSubstanceClasses></Jurisdiction.UEE>".format(g[0], g[4]),
    )
    _put(
        rec,
        "lawsystem/jurisdictions/stanton/arccorp.xml",
        '<Jurisdiction.ArcCorp __ref="{}" parentJurisdiction="{}" '
        'respectsParentJurisdictionLaws="1"><prohibitedResources><Reference value="res-y"/>'
        "</prohibitedResources></Jurisdiction.ArcCorp>".format(g[1], g[0]),
    )
    _put(
        rec,
        "lawsystem/jurisdictions/pyro/a.xml",
        '<Jurisdiction.A __ref="{}" respectsParentJurisdictionLaws="0"/>'.format(g[2]),
    )
    _put(
        rec,
        "lawsystem/jurisdictions/pyro/b.xml",
        '<Jurisdiction.B __ref="{}" respectsParentJurisdictionLaws="0"/>'.format(g[3]),
    )
    _put(
        rec,
        "entities/commodities/x.xml",
        '<EntityClassDefinition.X __ref="{}"><Components><SCItemPurchasableParams '
        'displayName="@items_commodities_x"/></Components></EntityClassDefinition.X>'.format(g[4]),
    )


class TestIllegalGoods:
    STOCK = {
        "items_commodities_x": "X",
        "items_commodities_x_desc": "About X.",
        "items_commodities_y": "Y",
        "items_commodities_y_desc": "About Y.",
    }

    def test_marked_with_where_and_strictest_rule_per_place(self, tmp_path):
        _law_records(tmp_path)
        tables = {"resources": {"res-y": "items_commodities_y"}}
        data = {tx.ILLEGAL_GOODS: tx._illegal(tmp_path, self.STOCK, tables)}
        merged = dict(self.STOCK)
        assert tx.add_illegal(merged, self.STOCK, set(), data) == 2
        assert merged["items_commodities_x"] == "X [!]"
        assert merged["items_commodities_x_desc"] == (
            "About X." + LB + LB + "<EM4>Illegal:</EM4> UEE space" + LB + "<EM4>Legal:</EM4> Pyro"
        )
        assert merged["items_commodities_y_desc"] == (
            "About Y."
            + LB
            + LB
            + "<EM4>Illegal:</EM4> ArcCorp"
            + LB
            + "<EM4>Controlled (carry max 0.125 SCU):</EM4> UEE space elsewhere"
            + LB
            + "<EM4>Legal:</EM4> Pyro"
        )

    def test_user_keys_and_a_second_run_mark_once(self, tmp_path):
        _law_records(tmp_path)
        data = {tx.ILLEGAL_GOODS: tx._illegal(tmp_path, self.STOCK, {})}
        merged = dict(self.STOCK, items_commodities_x="X [!]")
        tx.add_illegal(merged, self.STOCK, {"items_commodities_x_desc"}, data)
        assert merged["items_commodities_x"] == "X [!]"
        assert merged["items_commodities_x_desc"] == "About X."

    def test_missing_law_records_fail_the_part(self, tmp_path):
        import pytest

        with pytest.raises(FileNotFoundError):
            tx._illegal(tmp_path, self.STOCK, {})


class TestContractDetails:
    def test_cooldown_words(self):
        from src.uplink.text_records import cooldown_line

        assert cooldown_line([(False, 15, 15, True)]) == (
            "<EM4>Take again:</EM4> after finishing: in ~15 min | after abandoning: in ~15 min"
            " | after failing: yes"
        )
        line = cooldown_line([(False, None, "no", False), (False, 60, "no", False)])
        assert "after finishing: right away to ~1 h" in line
        assert "after abandoning: no" in line and "after failing: no" in line
        assert "never (once only)" in cooldown_line([(True, None, "no", False)])

    def _records(self, rec):
        _put(
            rec,
            "entities/spaceships/cutlass.xml",
            '<EntityClassDefinition.DRAK_Cutlass_Black><tags><Reference value="{}"/></tags>'
            '<Components><VehicleComponentParams vehicleName="@vehicle_cutlass"/></Components>'
            "</EntityClassDefinition.DRAK_Cutlass_Black>".format(_g(3)),
        )
        _put(
            rec,
            "contracts/contractgenerator/pirates.xml",
            "<ContractGenerator.Pirates><generators><Handler>"
            '<defaultAvailability hasPersonalCooldown="1" personalCooldownTime="15" '
            'canReacceptAfterAbandoning="1" abandonedCooldownTime="15" '
            'canReacceptAfterFailing="1"/><contracts><Contract><paramOverrides>'
            '<stringParamOverrides><ContractStringParam param="Description" '
            'value="@pirate_desc"/></stringParamOverrides><propertyOverrides>'
            '<MissionProperty missionVariableName="HostileShips"><value>'
            '<MissionPropertyValue_ShipSpawnDescriptions><SpawnDescription_ShipGroup Name="Wave1">'
            '<SpawnDescription_ShipOptions><SpawnDescription_Ship concurrentAmount="2"><tags>'
            '<tags><Reference value="{}"/></tags></tags></SpawnDescription_Ship>'
            "</SpawnDescription_ShipOptions></SpawnDescription_ShipGroup>"
            "</MissionPropertyValue_ShipSpawnDescriptions></value></MissionProperty>"
            "</propertyOverrides></paramOverrides></Contract>"
            '<Contract notForRelease="1"><paramOverrides><stringParamOverrides>'
            '<ContractStringParam param="Description" value="@dev_desc"/>'
            "</stringParamOverrides></paramOverrides></Contract>"
            "</contracts></Handler></generators></ContractGenerator.Pirates>".format(_g(3)),
        )

    TAGS = {_g(1): ["AI", None], _g(2): ["Faction", _g(1)], _g(3): ["Pirate", _g(2)]}
    STOCK = {
        "pirate_desc": "Kill pirates.",
        "dev_desc": "Dev.",
        "vehicle_cutlass": "Drake Cutlass Black",
        "vehicle_cutlass_short": "Cutlass Black",
    }

    def test_take_again_and_ships_to_expect(self, tmp_path):
        self._records(tmp_path)
        entries = tx._contracts(tmp_path, self.STOCK, {"tags": self.TAGS})
        assert set(entries) == {"pirate_desc"}
        merged = dict(self.STOCK)
        assert tx.add_contract_text(merged, self.STOCK, set(), {tx.CONTRACT_DETAILS: entries}) == 1
        assert merged["pirate_desc"] == (
            "Kill pirates."
            + LB
            + LB
            + "<EM3>MISSION DETAILS</EM3>"
            + LB
            + "<EM4>Take again:</EM4> after finishing: in ~15 min | after abandoning: in ~15 min"
            " | after failing: yes"
            + LB
            + LB
            + "<EM3>SHIPS TO EXPECT</EM3>"
            + LB
            + "<EM4>Wave 1 x2:</EM4> Cutlass Black"
        )

    def test_joins_an_existing_mission_details_section_and_skips_user_keys(self, tmp_path):
        self._records(tmp_path)
        entries = tx._contracts(tmp_path, self.STOCK, {"tags": self.TAGS})
        details = "Kill." + LB + LB + "<EM3>MISSION DETAILS</EM3>" + LB + "Rep: 5" + LB
        merged = dict(self.STOCK, pirate_desc=details)
        tx.add_contract_text(merged, self.STOCK, set(), {tx.CONTRACT_DETAILS: entries})
        assert merged["pirate_desc"].startswith(
            "Kill."
            + LB
            + LB
            + "<EM3>MISSION DETAILS</EM3>"
            + LB
            + "Rep: 5"
            + LB
            + "<EM4>Take again:</EM4>"
        )
        user = dict(self.STOCK)
        tx.add_contract_text(user, self.STOCK, {"pirate_desc"}, {tx.CONTRACT_DETAILS: entries})
        assert user["pirate_desc"] == "Kill pirates."

    def test_no_tag_tables_fails_the_part(self, tmp_path):
        import pytest

        with pytest.raises(LookupError):
            tx._contracts(tmp_path, self.STOCK, {})


class TestWriteData:
    def test_every_part_from_one_generation(self, tmp_path):
        rec = tmp_path / "forge" / "records"
        _law_records(rec)
        TestContractDetails()._records(rec)
        forge = tmp_path / "forge"
        tags = dict(TestContractDetails.TAGS)
        tags.update({_g(100 + i): ["T", None] for i in range(1000)})
        (forge / tx.TABLES_FILE).write_text(
            json.dumps({"v": tx.TABLES_VERSION, "tags": tags, "resources": {}}), encoding="utf-8"
        )
        base = tmp_path / "base.ini"
        stock = dict(TestIllegalGoods.STOCK, **TestContractDetails.STOCK)
        base.write_text("\n".join(f"{k}={v}" for k, v in stock.items()), encoding="utf-8")
        enh = tmp_path / "enh"
        enh.mkdir()
        tx.write_data(forge, rec, base, enh)
        data = tx.read_data(enh)
        assert data["errors"] == []
        assert data[tx.ILLEGAL_GOODS][0][0] == "items_commodities_x"
        assert "pirate_desc" in data[tx.CONTRACT_DETAILS]


class TestExtractionKeepsTheTables:
    """DataForgeExtractWorker reads the tables from the Game2.dcb its run kept."""

    @staticmethod
    def _run(folder, cache):
        from types import SimpleNamespace

        from src.gui.workers import DataForgeExtractWorker

        kept = SimpleNamespace(folder=folder) if folder else None
        stub = SimpleNamespace(_working_folder=kept, _cache_dir=cache)
        DataForgeExtractWorker._write_uplink_tables(stub)

    def test_tables_written_into_the_cache(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tx, "MIN_DCB_BYTES", 0)
        run = tmp_path / "run"
        (run / "Data").mkdir(parents=True)
        tags = [(_g(i), "T%d" % i, []) for i in range(1, 1001)]
        _tiny_dcb(run / "Data" / "Game2.dcb", tags, [(_g(5000), "@res")])
        cache = tmp_path / "cache"
        cache.mkdir()
        self._run(run, cache)
        tables = tx.read_tables(cache)
        assert len(tables["tags"]) == 1000
        assert tables["resources"] == {_g(5000): "res"}

    def test_no_kept_folder_or_a_stand_in_dcb_is_passed_over_quietly(self, tmp_path, caplog):
        import logging

        cache = tmp_path / "cache"
        cache.mkdir()
        run = tmp_path / "run"
        (run / "Data").mkdir(parents=True)
        (run / "Data" / "Game2.dcb").write_bytes(b"dcb")
        with caplog.at_level(logging.INFO):
            self._run(None, cache)
            self._run(run, cache)
        # The cache says it was read without tables, so the startup check
        # does not ask for another extraction at every start.
        tables = tx.read_tables(cache)
        assert tables["tags"] == {} and tables["none"] == "no Game2.dcb kept"
        assert not tx.cache_missing(cache, tx.PARTS)
        assert [r.levelno for r in caplog.records] == [logging.INFO, logging.INFO]

    def test_a_dcb_that_cannot_be_read_warns(self, tmp_path, caplog, monkeypatch):
        import logging

        monkeypatch.setattr(tx, "MIN_DCB_BYTES", 0)
        cache = tmp_path / "cache"
        cache.mkdir()
        run = tmp_path / "run"
        (run / "Data").mkdir(parents=True)
        (run / "Data" / "Game2.dcb").write_bytes(b"\0" * 10)
        with caplog.at_level(logging.INFO):
            self._run(run, cache)
        assert tx.read_tables(cache)["tags"] == {}
        assert not tx.cache_missing(cache, tx.PARTS)
        assert [r.levelno for r in caplog.records] == [logging.WARNING]


class TestBuildDataLogging:
    def test_missing_inputs_are_info_and_other_failures_warn(self, tmp_path, caplog, monkeypatch):
        import logging

        with caplog.at_level(logging.INFO, logger="src.uplink.text_extras"):
            tx.build_data(tmp_path)
        assert {r.levelno for r in caplog.records} == {logging.INFO}
        caplog.clear()
        monkeypatch.setattr(tx, "missile_pairs", lambda r: 1 / 0)
        with caplog.at_level(logging.INFO, logger="src.uplink.text_extras"):
            tx.build_data(tmp_path)
        assert [r.levelno for r in caplog.records if "missile" in r.getMessage()] == [
            logging.WARNING
        ]


class TestNotGeneratedYet:
    """A set or a cache made before chunk 10 has none of the facts: the startup
    check asks to make them (data_missing, cache_missing), and Apply leaves
    those parts out quietly meanwhile."""

    def test_data_missing(self, tmp_path):
        on = {tx.MISSILE_NAMES}
        assert tx.data_missing(tmp_path, on) is True
        assert tx.data_missing(tmp_path, {tx.HAULING_TITLES}) is False  # needs no facts
        assert tx.data_missing(tmp_path, ()) is False
        (tmp_path / tx.DATA_FILE).write_text(json.dumps({"v": 1}), encoding="utf-8")
        assert tx.data_missing(tmp_path, on) is True  # another version
        body = json.dumps({"v": tx.DATA_VERSION, "errors": ["missile_names: x"]})
        (tmp_path / tx.DATA_FILE).write_text(body, encoding="utf-8")
        # Generated, even with the part left out: generating again would not help.
        assert tx.data_missing(tmp_path, on) is False

    def test_cache_missing(self, tmp_path):
        assert tx.cache_missing(tmp_path, tx.PARTS) is True
        assert tx.cache_missing(tmp_path, {tx.MISSILE_NAMES, tx.HAULING_TITLES}) is False
        assert tx.cache_missing(None, tx.PARTS) is False
        tx.write_no_tables(tmp_path, "test")
        assert tx.cache_missing(tmp_path, tx.PARTS) is False

    def test_no_tables_leaves_the_contract_part_out(self, tmp_path):
        tx.write_no_tables(tmp_path, "test")
        data = tx.build_data(tmp_path / "records", {}, tx.read_tables(tmp_path))
        assert tx.CONTRACT_DETAILS not in data
        assert any(e.startswith(tx.CONTRACT_DETAILS) for e in data["errors"])

    def test_apply_leaves_facts_not_generated_out_at_info(self, caplog, monkeypatch):
        import logging

        stock, merged = _haul_dicts()
        with caplog.at_level(logging.INFO, logger="src.uplink.text_extras"):
            summary = tx.apply(merged, stock, (), {}, tx.PARTS)
        assert len(summary["errors"]) == 3
        assert {r.levelno for r in caplog.records} == {logging.INFO}
        caplog.clear()

        def broken(*_args):
            raise KeyError("a bug, not missing facts")

        monkeypatch.setitem(tx._RUNNERS, tx.MISSILE_NAMES, broken)
        with caplog.at_level(logging.INFO, logger="src.uplink.text_extras"):
            tx.apply(merged, stock, (), {}, {tx.MISSILE_NAMES})
        assert [r.levelno for r in caplog.records] == [logging.WARNING]
