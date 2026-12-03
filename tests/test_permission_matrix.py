"""The permission matrix (spec §1.2, §5, §7 "Home"): tier T0 to T5 × panel ×
scope present or missing × module on or off → the state each Home panel
shows and the rows it shows.

Fixtures: ``tests/fixtures/asop/home``. The data answers are supersets (every
row of both servers, as if ASOP sent them all), so what shows here is the
app's own filtering by the tiers ``/me`` gave. Servers: Fleet 919 (``111``,
F919) and Night Owls (``222``, NOWL).

- T1: no ASOP server. T2: member on both. T3: viewer on Fleet 919, member on
  Night Owls. T4: as T3 but event creator on Fleet 919. T5: manager on Fleet
  919, viewer on Night Owls.
- "module off" turns Events and Loot off on Fleet 919 (players have no
  module switch).
"""

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.utils import asop_events
from src.utils import asop_home as h

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop" / "home"
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
L, R, S, N = h.LOCKED, h.READY, h.SIGNED_OUT, h.NEEDS_SCOPE


def _load(name):
    return json.loads((FIX / name).read_text())


# (tier, module) -> {panel: (state, row ids)}. Scope present.
EXPECTED = {
    ("T0", "on"): {"events": (S, ()), "loot": (S, ()), "players": (S, ())},
    ("T1", "on"): {"events": (L, ()), "loot": (L, ()), "players": (L, ())},
    ("T2", "on"): {"events": (R, ("e2", "e3")), "loot": (L, ()), "players": (L, ())},
    ("T3", "on"): {"events": (R, ("e1", "e2", "e3")), "loot": (R, ("r2", "r1", "r3")),
                   "players": (R, ("Ava", "Cy"))},
    ("T4", "on"): {"events": (R, ("e1", "e2", "e3")), "loot": (R, ("r2", "r1", "r3")),
                   "players": (R, ("Ava", "Cy"))},
    ("T5", "on"): {"events": (R, ("e1", "e2", "e3", "e4")),
                   "loot": (R, ("r4", "r1", "r2", "r3")),
                   "players": (R, ("Ava", "Cy", "Bo"))},
    ("T0", "off"): {"events": (S, ()), "loot": (S, ()), "players": (S, ())},
    ("T1", "off"): {"events": (L, ()), "loot": (L, ()), "players": (L, ())},
    ("T2", "off"): {"events": (R, ("e3",)), "loot": (L, ()), "players": (L, ())},
    ("T3", "off"): {"events": (R, ("e3",)), "loot": (L, ()), "players": (R, ("Ava", "Cy"))},
    ("T4", "off"): {"events": (R, ("e3",)), "loot": (L, ()), "players": (R, ("Ava", "Cy"))},
    ("T5", "off"): {"events": (R, ("e3", "e4")), "loot": (R, ("r4",)),
                    "players": (R, ("Ava", "Cy", "Bo"))},
}
TIERS = ("T0", "T1", "T2", "T3", "T4", "T5")


def _me(tier: str, module: str):
    me = _load(f"me_{tier.lower()}.json") if tier != "T0" else _load("me_t5.json")
    me = copy.deepcopy(me)
    if module == "off":
        for s in me["access"]:
            if s["guildId"] == "111":
                s["modules"] = {"events": False, "loot": False}
    return me


def _loot_as_asop_sends(me) -> dict:
    """loot.json as ASOP sends it to this person: ``delivered`` only on rolls
    of servers where they are an event creator or manager, else null."""
    data = copy.deepcopy(_load("loot.json"))
    tiers = {s["guildId"]: s["tier"] for s in me.get("access", [])}
    for r in data["rolls"]:
        if isinstance(r, dict) and tiers.get(r.get("guildId")) not in ("creator", "manager"):
            r["delivered"] = None
    return data


def _model(tier: str, module: str, scope: str):
    me = _me(tier, module)
    scopes = list(me["scopes"])
    if scope == "missing":
        scopes = [s for s in scopes if s not in h.PANEL_SCOPE.values()]
    account = None if tier == "T0" else {"token": "asopd_x", "username": me["username"],
                                        "discordId": me["discordId"], "scopes": scopes}
    access = None if tier == "T0" else h.parse_me(me)

    def fetched(data):
        return h.Fetch(data=data, loaded_at=NOW)

    return h.build_home(
        account=account, access=access,
        events=fetched(asop_events.parse_events(_load("events.json"))),
        loot=fetched(h.parse_loot(_loot_as_asop_sends(me))),
        players=fetched(h.parse_presence(_load("presence.json"))), now=NOW)


def _ids(panel: str, rows) -> tuple:
    if panel == "events":
        return tuple(r.event.id for r in rows)
    if panel == "loot":
        return tuple(r.roll.id for r in rows)
    return tuple(r.player.username for r in rows)


@pytest.mark.parametrize("module", ("on", "off"))
@pytest.mark.parametrize("scope", ("present", "missing"))
@pytest.mark.parametrize("panel", h.PANELS)
@pytest.mark.parametrize("tier", TIERS)
def test_matrix(tier, panel, scope, module):
    state = _model(tier, module, scope).panel(panel)
    want_state, want_rows = EXPECTED[(tier, module)][panel]
    if scope == "missing" and tier != "T0":
        want_state, want_rows = N, ()
    assert (state.kind, _ids(panel, state.rows)) == (want_state, want_rows)


@pytest.mark.parametrize("tier,want", [("T0", h.T0_SIGNED_OUT), ("T1", h.T1_OUTSIDER),
                                       ("T2", h.T2_MEMBER), ("T3", h.T3_VIEWER),
                                       ("T4", h.T4_ORGANIZER), ("T5", h.T5_OFFICER)])
def test_the_tier_that_names_the_player(tier, want):
    assert _model(tier, "on", "present").tier == want


def test_t1_says_no_server_uses_asop():
    for panel in h.PANELS:
        s = _model("T1", "on", "present").panel(panel)
        assert s.outsider and s.locked == ()


@pytest.mark.parametrize("panel", ("loot", "players"))
def test_t2_lock_names_the_server_and_the_role(panel):
    s = _model("T2", "on", "present").panel(panel)
    assert [x.name for x in s.locked] == ["Fleet 919", "Night Owls"]
    assert h.UNLOCKED_BY[panel] == "viewer"


def test_t2_still_sees_their_own_sign_ups_with_a_note():
    s = _model("T2", "on", "present").events
    assert s.note_locked == 2


def test_partial_lock_note_for_t3_t4():
    for tier in ("T3", "T4"):
        m = _model(tier, "on", "present")
        assert (m.events.note_locked, m.loot.note_locked, m.players.note_locked) == (1, 1, 1)
    m = _model("T5", "on", "present")
    assert (m.events.note_locked, m.loot.note_locked, m.players.note_locked) == (0, 0, 0)


def test_organizer_fill_only_for_t4_and_up():
    fills = {t: {r.event.id: r.fill for r in _model(t, "on", "present").events.rows}
             for t in ("T3", "T4", "T5")}
    assert fills["T3"] == {"e1": "", "e2": "", "e3": ""}
    assert fills["T4"] == {"e1": "3/4", "e2": "2/6", "e3": ""}
    assert fills["T5"] == {"e1": "3/4", "e2": "2/6", "e3": "", "e4": ""}


def test_not_delivered_where_asop_sends_delivered():
    """ASOP sends delivered to the host's event creators and managers only;
    the app shows "Not delivered" on every row where it is false."""
    assert not any(r.not_delivered for r in _model("T3", "on", "present").loot.rows)
    for tier in ("T4", "T5"):
        rows = _model(tier, "on", "present").loot.rows
        assert [r.roll.id for r in rows if r.not_delivered] == ["r1"], tier
    # T5 is only a viewer on Night Owls: r4 (delivered false there) comes as null.
    assert not next(r for r in _model("T5", "on", "present").loot.rows
                    if r.roll.id == "r4").not_delivered


def test_module_off_counts_hidden_servers():
    m = _model("T5", "off", "present")
    assert (m.events.hidden, m.loot.hidden, m.players.hidden) == (1, 1, 0)


def test_module_off_on_every_server_is_empty_not_locked():
    me = _me("T5", "off")
    for s in me["access"]:
        s["modules"] = {"events": False, "loot": False}
    access = h.parse_me(me)
    account = {"token": "x", "scopes": me["scopes"]}
    m = h.build_home(account=account, access=access,
                     events=h.Fetch(data=asop_events.parse_events(_load("events.json")),
                                    loaded_at=NOW),
                     loot=h.Fetch(data=h.parse_loot(_load("loot.json")), loaded_at=NOW),
                     players=h.Fetch(), now=NOW)
    assert (m.events.kind, m.events.hidden) == (h.EMPTY, 2)
    assert (m.loot.kind, m.loot.hidden) == (h.EMPTY, 2)
