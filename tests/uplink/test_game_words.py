"""Game words (chunk 10 part 3): Toad pack 30's org words on the game text."""

import pytest

from src.uplink import game_words as gw

W = {
    "help": {"keys": "press {keys} to call C.R.O.A.K.", "none": "call C.R.O.A.K. in Discord.",
             "hotkey": "Ctrl+Alt+H"},
    "lines": [
        {"key": "Marker_Party", "mode": "replace", "text": "Spacetoad"},
        {"key": "hud_green", "mode": "append", "text": "\\nWelcome back"},
        {"key": "loading", "mode": "prepend", "text": "Toads: "},
        {"key": "downed", "mode": "append", "text": "\\nSpacetoads: {help}"},
    ],
    "division_tag": "[{tag}] ",
    "division_note": "[{tag}] {short} runs these.\\n\\n",
    "divisions": {
        "cable": {"tag": "ICC", "name": "Interstellar Cable Co", "short": "ICC Co"},
        "void": {"tag": "VOID", "name": "V.O.I.D. Ore", "short": "V.O.I.D."},
    },
    "families": [
        {"id": "esc", "division": "cable", "keys": ["^Eckhart_EscortShips_"]},
        {"id": "all_eckhart", "division": "void", "keys": ["^Eckhart_"]},
    ],
    "ships": {
        "name_keys": "^vehicle_name(?!.*_short$)",
        "division_mark": " [{tag}]",
        "divisions": {"void": ["Drake Golem", "Golem OX Edition"], "cable": ["Drake Golem OX"]},
    },
}  # fmt: skip


def base():
    return {
        "Marker_Party": "Party member",
        "HUD_GREEN": "Entering green zone",
        "loading": "Loading",
        "downed": "You are down",
        "Eckhart_EscortShips_title": "Protect the convoy",
        "Eckhart_EscortShips_desc": "Escort them.",
        "Eckhart_EscortShips_desc_extra": "More.",
        "Eckhart_Ambush_title": "Ambush",
        "Other_title": "Untouched",
        "vehicle_name_golem": "*Drake Golem\\n",
        "vehicle_name_golemox": "Drake Golem OX",
        "vehicle_name_golem_short": "Golem",
        "vehicle_name_cutter": "Drake Cutter",
    }


class TestLines:
    def test_modes_and_case(self):
        m = base()
        gw.add_lines(m, W, {gw.FLAVOUR}, False)
        assert m["Marker_Party"] == "Spacetoad"
        assert m["HUD_GREEN"] == "Entering green zone\\nWelcome back"
        assert m["loading"] == "Toads: Loading"
        assert m["downed"] == "You are down"  # the help hint is its own switch

    @pytest.mark.parametrize(
        "help_on, words",
        [(True, "press Ctrl+Alt+H to call C.R.O.A.K."), (False, "call C.R.O.A.K. in Discord.")],
    )
    def test_help_hint_follows_the_help_module(self, help_on, words):
        m = base()
        gw.add_lines(m, W, {gw.HELP_HINT}, help_on)
        assert m["downed"] == "You are down\\nSpacetoads: " + words
        assert m["Marker_Party"] == "Party member"

    def test_unknown_mode_is_refused(self):
        bad = dict(W, lines=[{"key": "loading", "mode": "swap", "text": "x"}])
        with pytest.raises(ValueError):
            gw.add_lines(base(), bad, {gw.FLAVOUR}, False)

    def test_missing_key_is_skipped(self):
        m = {"other": "x"}
        assert gw.add_lines(m, W, set(gw.PARTS), True) == 0
        assert m == {"other": "x"}


class TestDivisionTags:
    def test_first_family_wins_and_notes_follow_titles(self):
        m = base()
        gw.add_division_tags(m, W)
        assert m["Eckhart_EscortShips_title"] == "[ICC] Protect the convoy"
        assert m["Eckhart_Ambush_title"] == "[VOID] Ambush"
        assert m["Eckhart_EscortShips_desc"] == "[ICC] ICC Co runs these.\\n\\nEscort them."
        assert m["Eckhart_EscortShips_desc_extra"].startswith("[ICC] ICC Co runs these.")
        assert m["Other_title"] == "Untouched"

    def test_ship_marks_longest_match_keeps_star_and_break(self):
        m = base()
        gw.add_ship_marks(m, W)
        assert m["vehicle_name_golem"] == "*Drake Golem [VOID]\\n"
        assert m["vehicle_name_golemox"] == "Drake Golem OX [ICC]"
        assert m["vehicle_name_golem_short"] == "Golem"
        assert m["vehicle_name_cutter"] == "Drake Cutter"

    def test_name_must_end_at_a_word_end(self):
        m = {"vehicle_name_x": "Drake Golemite"}
        gw.add_ship_marks(m, W)
        assert m["vehicle_name_x"] == "Drake Golemite"


class TestApply:
    def test_each_switch_changes_only_its_keys(self, monkeypatch):
        monkeypatch.setattr(gw, "words", lambda: W)
        stock = base()
        changed = {}
        for part in gw.PARTS:
            m = base()
            gw.apply(m, {part}, help_on=True)
            changed[part] = {k for k in m if m[k] != stock[k]}
        assert changed[gw.FLAVOUR] == {"Marker_Party", "HUD_GREEN", "loading"}
        assert changed[gw.HELP_HINT] == {"downed"}
        assert "vehicle_name_golem" in changed[gw.DIVISION_TAGS]
        assert not changed[gw.DIVISION_TAGS] & (changed[gw.FLAVOUR] | changed[gw.HELP_HINT])

    def test_nothing_on_changes_nothing(self):
        m = base()
        assert gw.apply(m, ["hauling_titles"]) == {}
        assert m == base()

    def test_bundled_words_load_and_hold_no_links(self):
        gw.words.cache_clear()
        w = gw.words()
        assert w["lines"] and w["families"] and w["ships"]["divisions"]
        text = repr(w).lower()
        assert "discord.gg" not in text and "discord.com" not in text and "http" not in text
        m = {"Hints_ActorStatusDownedEnter": "Down"}
        gw.apply(m, set(gw.PARTS), help_on=True)
        assert m["Hints_ActorStatusDownedEnter"].endswith("press Ctrl+Alt+H to call C.R.O.A.K.")
