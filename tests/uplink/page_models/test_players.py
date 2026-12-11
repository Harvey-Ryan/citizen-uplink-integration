"""ASOP's presence as the page's FRIENDS ONLINE card (against Home's example)."""

import json
from pathlib import Path

from src.uplink.page_models import players
from src.utils import asop_home as h

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "asop" / "home" / "presence.json"


def _rows(my_id="100"):
    data = h.parse_presence(json.loads(FIXTURE.read_text(encoding="utf-8")))
    return h.player_rows(data.players, None, my_id, None, data.server_now)


def test_everyone_in_game_but_me_longest_first():
    m = players.players_model(_rows(), h.READY)
    assert m["can"] and m["title"] == "IN GAME NOW" and not m["why"]
    names = [f["name"] for f in m["friends"]]
    assert names == ["Ava", "Bo", "Cy"]          # Rook is the reader
    ava = m["friends"][0]
    assert ava["ref"] == "201" and ava["note"] == "F919 · Ava_RSI · in game 1 h 20 m"
    # No friends, parties or blocking on ASOP yet: no Invite, no tools.
    assert not m["inParty"] and not m["canInvite"] and m["blocked"] == []
    assert not any(f["invites"] or f["friend"] or f["ally"] for f in m["friends"])


def test_states_without_players_say_why():
    for state in (h.SIGNED_OUT, h.EXPIRED, h.NEEDS_SCOPE, h.LOCKED, h.LOADING, h.ERROR):
        m = players.players_model(_rows(), state)
        assert not m["can"] and m["why"] and m["friends"] == []
    off = players.players_model(_rows(), h.READY, on=False)
    assert not off["can"] and "Presence" in off["why"] and off["state"] == "grey"
    empty = players.players_model([], h.EMPTY)
    assert empty["can"] and empty["friends"] == [] and "ASOP" in empty["empty"]


def test_at_most_max_players():
    rows = _rows() * 20
    assert len(players.players_model(rows, h.READY)["friends"]) == players.MAX_PLAYERS
