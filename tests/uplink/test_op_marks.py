"""Op marks (chunk 10 part 3b): ASOP's ops, notices and hangouts in the game text."""

from datetime import datetime, timedelta, timezone

from src.uplink import game_words as gw
from src.uplink import op_marks as om

UTC = timezone.utc
NOW = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)  # a Thursday, 6 PM
W = {
    "places": {
        "keys": r"^(Stanton\d_\w+|(Stanton|Pyro|Nyx)_\w+_JPStation|Delamar_Levski)$",
        "systems": {"Stanton": "^Stanton", "Pyro": "^(Pyro|RR_)", "Nyx": "^(Nyx|Delamar)"},
        "mark": " ({tag} {when} OP)",
        "hangout_mark": " ({tag} HANGOUT)",
        "days_ahead": 7,
        "keep_hours": 3,
    },
    "menu": {
        "key": "Frontend_PU_Version",
        "line": "\\nToad Uplink | {events}",
        "event": "{time}: {name}",
        "join": " + ",
        "next": "\\nToad Uplink | Next: {day} {time}: {name}",
        "next_days": 7,
        "none": "\\nToad Uplink | No ops this week",
        "notice": "\\n{tag}: {notice}",
    },
}


def base():
    return {
        "Stanton1_L1": "HUR-L1 Green Glade Station",
        "Stanton2_Orison": "Orison",
        "Stanton_Pyro_JPStation": "Pyro Gateway",
        "Pyro_Stanton_JPStation": "Stanton Gateway",
        "Pyro_Ruin_x": "Ruin Station",
        "Stanton1_x": "Abc",  # too short to be a station
        "Frontend_PU_Version": "Star Citizen Alpha 4.5",
    }


def op(hours, name="Escort run", where="Orison", tag="Toads"):
    return om.Op(start=NOW + timedelta(hours=hours), name=name, where=where, tag=tag)


def ops(*o, notices=()):
    return om.Ops(now=NOW, ops=tuple(o), notices=tuple(notices), tz=UTC)


class TestPlaceMarks:
    def test_today_and_later_days(self):
        m = base()
        om.add_place_marks(m, W, ops(op(2), op(26, where="HUR-L1 Green Glade Station")))
        assert m["Stanton2_Orison"] == "Orison (TOADS 8PM OP)"
        assert m["Stanton1_L1"] == "HUR-L1 Green Glade Station (TOADS FRI 8PM OP)"

    def test_soonest_op_wins_a_station(self):
        m = base()
        om.add_place_marks(m, W, ops(op(5, tag="Late"), op(2, tag="Early")))
        assert m["Stanton2_Orison"] == "Orison (EARLY 8PM OP)"

    def test_window(self):
        m = base()
        om.add_place_marks(m, W, ops(op(-4), op(24 * 8)))
        assert m == base()
        om.add_place_marks(m, W, ops(op(-2)))
        assert m["Stanton2_Orison"] == "Orison (TOADS 4PM OP)"

    def test_system_named_in_the_place(self):
        m = base()
        om.add_place_marks(m, W, ops(op(1, where="Meet at Pyro Gateway (Stanton)")))
        assert m["Stanton_Pyro_JPStation"] == "Pyro Gateway (TOADS 7PM OP)"
        m = base()
        om.add_place_marks(m, W, ops(op(1, where="Pyro Gateway (Pyro)")))
        assert m["Stanton_Pyro_JPStation"] == "Pyro Gateway"

    def test_whole_words_and_unknown_places(self):
        m = base()
        om.add_place_marks(m, W, ops(op(1, where="Orisonville"), op(1, where="")))
        assert m == base()

    def test_hangout_where_no_op_is(self):
        note = om.OrgNotice(tag="Toads", notice="", until=None, hangout="Orison (Stanton)")
        m = base()
        om.add_place_marks(m, W, ops(notices=[note]))
        assert m["Stanton2_Orison"] == "Orison (TOADS HANGOUT)"
        m = base()
        om.add_place_marks(m, W, ops(op(1), notices=[note]))
        assert m["Stanton2_Orison"] == "Orison (TOADS 7PM OP)"

    def test_owner_text_is_made_safe(self):
        assert om.owner_text("  Meet <here> {now}\n100% ~ok 🐸 ") == "Meet here now 100 ok"


class TestMenu:
    def test_todays_ops(self):
        m = base()
        om.add_menu_line(m, W, ops(op(2, name="Escort"), op(3, name="Mining {x}"), op(30)))
        assert m["Frontend_PU_Version"] == (
            "Star Citizen Alpha 4.5\\nToad Uplink | 8 PM: Escort + 9 PM: Mining x"
        )

    def test_next_or_none(self):
        assert om.menu_text(W, ops(op(30, name="Raid"))) == "\\nToad Uplink | Next: Sat 12 AM: Raid"
        assert om.menu_text(W, ops(op(24 * 9))) == "\\nToad Uplink | No ops this week"

    def test_live_notices_only(self):
        live = om.OrgNotice(tag="TOAD", notice="Fight night\nFriday", until=NOW + timedelta(1),
                            hangout="")  # fmt: skip
        old = om.OrgNotice(tag="F919", notice="Old", until=NOW - timedelta(1), hangout="")
        text = om.menu_text(W, ops(notices=[live, old]))
        assert text == "\\nToad Uplink | No ops this week\\nTOAD: Fight night Friday"

    def test_minutes_in_clock(self):
        assert om.clock(datetime(2026, 1, 1, 0, 30)) == "12:30 AM"
        assert om.clock(datetime(2026, 1, 1, 13, 0)) == "1 PM"


class TestApplyAndSnapshot:
    def test_nothing_without_a_snapshot(self):
        m = base()
        assert om.apply(m, W, None) == {}
        assert m == base()

    def test_switch(self, monkeypatch):
        monkeypatch.setattr(gw, "words", lambda: W)
        m = base()
        gw.apply(m, {gw.FLAVOUR}, ops=ops(op(2)))
        assert m == base()
        gw.apply(m, {gw.OP_MARKS}, ops=ops(op(2)))
        assert m["Stanton2_Orison"].endswith("(TOADS 8PM OP)")
        assert "Toad Uplink | 8 PM" in m["Frontend_PU_Version"]

    def test_parse_org_notices(self):
        data = {"serverNow": "x", "servers": [
            {"guildId": "1", "tag": "", "name": "Toads", "notice": "Hi",
             "noticeUntil": "2026-12-12T00:00:00.000Z", "hangout": None}, 5]}  # fmt: skip
        (n,) = om.parse_org_notices(data)
        assert (n.tag, n.notice, n.hangout) == ("Toads", "Hi", "")
        assert n.until == datetime(2026, 12, 12, tzinfo=UTC)
        assert om.parse_org_notices([]) is None

    def test_snapshot_drops_ended_and_cancelled(self):
        class E:
            def __init__(self, name, phase):
                self.start, self.name, self.muster_point = NOW, name, "Orison"
                self.host_tag, self.host_name, self._phase = "", "Toads", phase

            def phase_at(self, now):
                return self._phase

        class L:
            events = (E("a", "live"), E("b", "ended"), E("c", "cancelled"), E("d", "upcoming"))

        snap = om.snapshot(L(), None, NOW)
        assert [o.name for o in snap.ops] == ["a", "d"]
        assert snap.ops[0].tag == "Toads" and snap.notices == ()
        assert om.snapshot(None, None, NOW) is None

    def test_bundled_words_have_places_and_menu(self):
        gw.words.cache_clear()
        w = gw.words()
        assert w["places"]["keys"] and w["menu"]["key"] == "Frontend_PU_Version"
