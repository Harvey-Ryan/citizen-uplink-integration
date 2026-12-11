"""Chunk 9: where the player is, from Game.log lines (what a help call says)."""

from datetime import datetime, timezone

from src.uplink import where as w

T0 = "<2026-12-11T18:00:00.000Z>"
T5 = "<2026-12-11T18:05:00.000Z>"
T9 = "<2026-12-11T18:09:00.000Z>"
NOW = datetime(2026, 12, 11, 18, 10, tzinfo=timezone.utc)


def test_shard_handle_place_and_ship():
    where = w.Where()
    where.feed(
        f"{T0} [Notice] <Join PU> address[x] port[y] shard[pub_euw1b_1234_100] locationId[1]"
    )
    where.feed(f"{T0} User Login Success - Handle[Toad_Pilot] - Time[1]")
    where.feed(f"{T5} <RequestLocationInventory> Player[x] requested Location[RR_HUR_LEO]")
    where.feed(f"{T5} <Vehicle Control Flow> ClearDriver: 'DRAK_Cutlass_Black_1234567' [x]")
    names = {"vehicle_namedrak_cutlass_black": "*Drake Cutlass Black [CRK]"}
    now = where.now(names, NOW)
    assert now == {
        "system": "Stanton",
        "place": "Everus Harbor",
        "ship": "Drake Cutlass Black",
        "seenMinutes": 5,
        "shard": "pub_euw1b_1234_100",
    }
    assert where.handle == "Toad_Pilot"


def test_a_planet_seen_after_the_place_wins():
    where = w.Where()
    where.feed(f"{T0} <RequestLocationInventory> Location[RR_HUR_LEO]")
    where.feed(f"{T9} <InvalidateAllTerrainCells> Planet OOC_Stanton_2b_Daymar")
    now = where.now({}, NOW)
    assert now["place"] == "near Daymar" and now["system"] == "Stanton" and now["seenMinutes"] == 1


def test_update_shard_id_and_bad_handles():
    where = w.Where()
    where.feed(f"{T0} <Update Shard Id> New Shard Id: pub_use1c_77")
    where.feed(f"{T0} User Login Success - Handle[not a handle!] - Time[1]")
    assert where.shard == "pub_use1c_77" and where.handle == ""


def test_nothing_known_is_empty():
    assert w.Where().now({}, NOW) == {
        "system": "",
        "place": "",
        "ship": "",
        "seenMinutes": None,
        "shard": "",
    }


def test_resolve_place_kinds():
    assert w.resolve_place("RR_JP_StantonPyro", {}) == w.Place("Pyro Gateway", "Stanton")
    assert w.resolve_place("rr_cru_l4", {}).name == "CRU-L4 station"
    assert w.resolve_place("Outpost_PAF_Stanton1b_Ruptura_2", {}).name == "PAF Ruptura (Aberdeen)"
    assert w.resolve_place("12345", {}) == w.Place()
    assert (
        w.resolve_place("stanton2_orison", {"stanton2_orison": "Orison City"}).name == "Orison City"
    )


def test_resolve_ship_without_names():
    assert w.resolve_ship("AEGS_Avenger_Titan", {}) == "Aegis Avenger Titan"


def test_read_names(tmp_path):
    ini = tmp_path / "base.ini"
    ini.write_text(
        "﻿vehicle_NameDRAK_Cutlass_Black=Drake Cutlass Black\nother=x\n"
        "RR_HUR_LEO=Everus Harbor\n",
        encoding="utf-8",
    )
    names = w.read_names(ini)
    assert names == {
        "vehicle_namedrak_cutlass_black": "Drake Cutlass Black",
        "rr_hur_leo": "Everus Harbor",
    }
    assert w.read_names(None) == {} and w.read_names(tmp_path / "missing.ini") == {}
