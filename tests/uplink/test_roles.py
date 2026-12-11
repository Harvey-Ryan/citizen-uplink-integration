"""Chunk 6: Discord roles from ASOP mapped to what the app lets a player do."""

import pytest

from src.uplink import roles as R
from src.utils import asop_home as H


def _server(gid, tier="member", tag="F919"):
    return H.ServerAccess(guild_id=gid, name=gid, tag=tag, tier=H.TIER_OF[tier],
                          events=True, loot=True)


def _roles(**servers):
    return R.RoleList({gid: tuple(R.Role(i, n) for i, n in rs) for gid, rs in servers.items()})


RULES = R.RoleRules.from_json({
    "g1": {"member": ["Spacetoad"], "allies": {"Fleet Ally": "Fleet 919"}},
    "junk": "ignored",
})


def test_the_answer_is_read_and_malformed_rows_dropped():
    got = R.parse_roles({
        "serverNow": "2026-12-11T00:00:00Z",
        "servers": [
            {"guildId": "g1", "roles": [{"id": "r1", "name": "Officer"}, {"id": 5}, "x"]},
            {"guildId": 7},
        ],
        "serversUnavailable": True,
    })
    assert got.servers == {"g1": (R.Role("r1", "Officer"),)}
    assert got.servers_unavailable is True
    assert R.parse_roles({"servers": "no"}) is None


def test_fetch_asks_the_roles_route_with_the_token():
    asked = []

    def request(method, path, token=None):
        asked.append((method, path, token))
        return {"servers": [], "serversUnavailable": False}

    assert R.fetch_roles("tok", request).servers == {}
    assert asked == [("GET", "/roles", "tok")]
    with pytest.raises(ValueError):
        R.fetch_roles("tok", lambda *a, **k: None)


def test_a_member_role_makes_a_member_by_name_ignoring_case():
    access = H.Access((_server("g1"),))
    p = R.permissions(access, _roles(g1=[("r9", "SPACETOAD")]), RULES)
    assert p.can_use and not p.officer
    assert p.standings[0].org == "F919" and not p.standings[0].ally


def test_an_ally_role_wins_and_names_the_org():
    access = H.Access((_server("g1"),))
    p = R.permissions(access, _roles(g1=[("a1", "Fleet Ally"), ("r9", "Spacetoad")]), RULES)
    assert p.standings[0].ally and p.standings[0].org == "Fleet 919"


def test_no_counting_role_means_no_use_and_no_officer_buttons():
    access = H.Access((_server("g1"),))
    p = R.permissions(access, _roles(g1=[("x", "Visitor")]), RULES)
    assert not p.can_use and not p.officer


def test_officers_come_from_asops_tier_and_only_in_their_server():
    access = H.Access((_server("g1", "creator"), _server("g2", "viewer", "HST")))
    p = R.permissions(access, _roles(g1=[], g2=[]), RULES)
    assert p.officer and p.officer_in("g1") and not p.officer_in("g2")
    # g2 has no rules: everyone ASOP lists there may use the app as its member.
    assert [s.org for s in p.standings] == ["F919", "HST"]


def test_a_server_without_roles_from_asop_is_left_out_never_guessed():
    access = H.Access((_server("g1", "manager"),))
    p = R.permissions(access, R.RoleList({}, servers_unavailable=True), RULES)
    assert not p.can_use and not p.officer
