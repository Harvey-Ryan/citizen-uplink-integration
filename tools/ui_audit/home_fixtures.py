"""Fixture-driven Home and Login states, shared by the redesign capture
(capture_redesign.py), the visual regression test (tests/test_ui_visual.py)
and the keyboard walk (tests/test_ui_keyboard_walk.py).

Every Home state in spec §5 comes from the JSON in tests/fixtures/asop/home/
through the real parser and the real ``asop_home.build_home``, never from
hand-made panel states. Qt-free.
"""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timedelta, timezone

from src.utils import asop_events
from src.utils import asop_home as h
from src.utils import asop_session as s

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures" / "asop" / "home"
# The fixtures' serverNow.
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)


def load(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def account(me: str = "me_t5.json", scopes=None) -> dict:
    data = load(me)
    return {"token": "asopd_fixture", "username": data["username"],
            "discordId": data["discordId"], "scopes": list(scopes if scopes is not None
                                                          else data["scopes"])}


EVENTS = asop_events.parse_events(load("events.json"))
LOOT = h.parse_loot(load("loot.json"))
PRESENCE = h.parse_presence(load("presence.json"))
EMPTY_EVENTS = asop_events.EventList(NOW, ())
EMPTY_LOOT = h.LootList(NOW, ())
EMPTY_PRESENCE = h.PresenceList(NOW, ())


def fetch(data, age_s: int = 60, failed: bool = False, missing_scope: bool = False) -> h.Fetch:
    return h.Fetch(data=data, loaded_at=None if data is None else NOW - timedelta(seconds=age_s),
                   failed=failed, missing_scope=missing_scope)


# case -> (what it shows, per spec §5 / §1.2)
HOME_CASES = {
    "officer-t5": "T5 officer: every panel ready, delivered status shown",
    "organizer-t4": "T4 organizer in one server, member in the other",
    "partial-t3": "T3 viewer in one server, member in the other: rows + '1 server hidden' note",
    "lower-rank-t2": "T2 member everywhere: every panel locked, 'Open server on ASOP'",
    "outsider-t1": "T1: none of the player's servers use ASOP",
    "loading": "first fetch in flight, nothing cached: skeleton rows",
    "empty": "signed in, zero rows in every panel",
    "error": "fetch failed, nothing cached: 'Can't reach ASOP'",
    "stale": "data 15 min old: dimmed rows, stale freshness, Refresh",
    "stale-empty": "stale with nothing to show",
    "offline": "last fetch failed with data cached: 'Offline: showing HH:MM'",
    "needs-scope": "token lacks loot/presence scopes (pre-v1.69 token)",
    "discord-busy": "Discord would not list the servers (serversUnavailable)",
    "signed-out": "Home reached with no sign-in (after 'Use offline tools')",
    "expired": "a 401: 'Your session ended'",
}


def home_model(case: str, density: str = "comfortable") -> h.HomeModel:
    acct = account()
    access = h.parse_me(load("me_t5.json"))
    data = dict(events=fetch(EVENTS), loot=fetch(LOOT), players=fetch(PRESENCE))
    expired = False
    if case == "organizer-t4":
        access = h.parse_me(load("me_t4.json"))
    elif case == "partial-t3":
        access = h.parse_me(load("me_t3.json"))
    elif case == "lower-rank-t2":
        access = h.parse_me(load("me_t2.json"))
        data["events"] = fetch(EMPTY_EVENTS)
    elif case == "outsider-t1":
        access = h.parse_me(load("me_t1.json"))
    elif case == "loading":
        data = dict(events=fetch(None), loot=fetch(None), players=fetch(None))
    elif case == "empty":
        data = dict(events=fetch(EMPTY_EVENTS), loot=fetch(EMPTY_LOOT), players=fetch(EMPTY_PRESENCE))
    elif case == "error":
        data = dict(events=fetch(None, failed=True), loot=fetch(None, failed=True),
                    players=fetch(None, failed=True))
    elif case == "stale":
        data = dict(events=fetch(EVENTS, 900), loot=fetch(LOOT, 900), players=fetch(PRESENCE, 900))
    elif case == "stale-empty":
        data = dict(events=fetch(EMPTY_EVENTS, 900), loot=fetch(EMPTY_LOOT, 900),
                    players=fetch(EMPTY_PRESENCE, 900))
    elif case == "offline":
        data = dict(events=fetch(EVENTS, 30, failed=True), loot=fetch(LOOT, 30, failed=True),
                    players=fetch(PRESENCE, 30, failed=True))
    elif case == "needs-scope":
        acct = account(scopes=s.BASE_SCOPES)
    elif case == "discord-busy":
        access = h.parse_me(load("me_busy.json"))
        data["events"] = fetch(EMPTY_EVENTS)
    elif case in ("signed-out", "expired"):
        acct, access, expired = None, None, case == "expired"
    elif case != "officer-t5":
        raise KeyError(case)
    return h.build_home(account=acct, access=access, now=NOW, expired=expired,
                        density=density, **data)


# Login states (spec §5): name -> (login state, code, signed in, what it shows)
LOGIN_CASES = {
    "idle": (s.LOGIN_IDLE, "", False, "first screen with no sign-in"),
    "waiting-code": (s.LOGIN_WAITING, "ABCD-EFGH", False, "code shown, waiting for approval"),
    "waiting-no-code": (s.LOGIN_WAITING, "", False, "asking ASOP for a code"),
    "refused": (s.LOGIN_REFUSED, "", False, "the player refused on ASOP"),
    "code-expired": (s.LOGIN_CODE_EXPIRED, "", False, "the code ran out"),
    "unreachable": (s.LOGIN_UNREACHABLE, "", False, "ASOP could not be reached"),
    "expired": (s.LOGIN_EXPIRED, "", False, "a 401 sent the player back: note above the button"),
    "needs-scope": (s.LOGIN_NEEDS_SCOPE, "", True, "'Sign in again' for new scopes; 'Not now'"),
}

# Account page cases: name -> (username or None, me fixture or None, needs scope)
ACCOUNT_CASES = {
    "officer-t5": ("Rook", "me_t5.json", False),
    "outsider-t1": ("Rook", "me_t1.json", False),
    "discord-busy": ("Rook", "me_busy.json", False),
    "old-token": ("Rook", "me_t5.json", True),
    "signed-out": (None, None, False),
}


def show_login(view, case: str) -> None:
    """Put a LoginView in *case* (LOGIN_CASES)."""
    state, code, signed_in, _ = LOGIN_CASES[case]
    view.set_signed_in(signed_in)
    if state == s.LOGIN_WAITING and code:
        view.show_code(code, "https://asop.example/dashboard/link?code=" + code)
    else:
        view.set_state(state)


def show_account(view, case: str) -> None:
    name, me, needs_scope = ACCOUNT_CASES[case]
    view.set_account(name, h.parse_me(load(me)) if me else None, False, needs_scope=needs_scope)
