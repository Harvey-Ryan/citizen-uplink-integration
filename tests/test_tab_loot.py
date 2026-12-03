"""The overlay's Loot tab (docs/overlay-tabs/spec.md §1, §2, §4): the parser
against the contract's examples, the rows of each panel, the poll rule, every
panel state reached from the fixtures, and the page's order, row cap and
glyph-plus-word statuses. The write (W2) is in test_tab_loot_write.py."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.gui import tab_loot
from src.gui.tab_loot import GLYPH, LootPage, LootView
from src.utils import asop_home as h
from src.utils import asop_tabs
from src.utils.asop_link import AsopError, AsopSignedOut
from src.utils.asop_tabs import TabFetch
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
FIX = json.loads((ROOT / "tests/fixtures/asop/tabs/loot.json").read_text("utf-8"))
SERVER = json.loads((ROOT / "tests/fixtures/asop/tabs/server/loot.json").read_text("utf-8"))
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
SCOPES = ["loot:read", "loot:write", "events:read"]
ACCOUNT = {"token": "asopd_test", "username": "ryan", "scopes": SCOPES}
VIEWER = h.ServerAccess("g919", "Fleet 919", "F919", h.T3_VIEWER, True, True)
ACCESS = h.Access((VIEWER,), tuple(SCOPES))


def data(name: str) -> dict:
    return FIX[name]["body"]["data"]


def parsed(name: str) -> asop_tabs.LootTab:
    tab = asop_tabs.parse_loot_tab(data(name))
    assert tab is not None
    return tab


def loaded(name: str, age_s: int = 10, failed: bool = False) -> TabFetch:
    return TabFetch(data=parsed(name), loaded_at=NOW - timedelta(seconds=age_s), failed=failed)


def state(panel, rows=(), account=ACCOUNT, access=ACCESS, fetch=None):
    """One panel's state, as the page asks for it (the tab's own flags)."""
    fetch = fetch or loaded("my_turn")
    tab = fetch.data if isinstance(fetch.data, asop_tabs.LootTab) else None
    return asop_tabs.tab_panel_state(
        "loot", account=account, access=access, fetch=fetch, rows=list(rows), now=NOW,
        panel=panel, hidden_by_server=tab.hidden_guilds if tab else 0,
        unavailable_by_server=bool(tab and tab.servers_unavailable))


# ── Parser ───────────────────────────────────────────────────────────────────


class TestParser:
    def test_the_server_example_parses_whole(self):
        tab = asop_tabs.parse_loot_tab(SERVER["data"])
        assert tab.server_now == datetime(2026, 12, 3, 20, 15, tzinfo=timezone.utc)
        assert [d.session_id for d in tab.drafts] == [
            "clx7draft0001", "clx7draft0002", "clx7draft0003"]
        assert tab.drafts[0].my_turn and tab.drafts[0].picks_before_me == 0
        assert [i.name for i in tab.drafts[0].items_left] == [
            "P4-AR Rifle", "Quantanium", "ORC-mkX Armor Core"]
        assert tab.drafts[0].items_left[1].quality == 640
        assert tab.drafts[2].picks_before_me is None
        assert len(tab.wins) == 2 and tab.wins[0].mine
        assert tab.last_op.event_name == "Pyro salvage op" and len(tab.last_op.rows) == 3
        assert tab.last_op.rows[2].winner_name == "" and tab.last_op.rows[2].assigned_at is None
        assert [u.winner_name for u in tab.undelivered] == ["Kestrel"]
        assert tab.can_see_undelivered and tab.hidden_guilds == 1

    def test_what_poll_s_reads_is_there(self):
        tab = parsed("my_turn")
        assert tab.server_now is not None
        assert all(hasattr(d, "my_turn") and hasattr(d, "picks_before_me") for d in tab.drafts)

    @pytest.mark.parametrize("bad", [None, [], "x", {}, {"serverNow": "yesterday"}])
    def test_not_an_answer_is_none(self, bad):
        assert asop_tabs.parse_loot_tab(bad) is None

    def test_malformed_rows_are_left_out(self):
        raw = json.loads(json.dumps(data("my_turn")))
        raw["drafts"].insert(0, {"sessionId": "", "guildId": "g"})
        raw["drafts"][1]["itemsLeft"].append({"itemId": "", "name": "No id"})
        raw["wins"].append({"itemName": "   "})
        raw["undelivered"].append({"itemName": "x", "guildId": "g", "assignedAt": "soon"})
        tab = asop_tabs.parse_loot_tab(raw)
        assert len(tab.drafts) == 3 and len(tab.drafts[0].items_left) == 3
        assert len(tab.wins) == 1 and len(tab.undelivered) == 1

    def test_undelivered_is_dropped_unless_asop_says_the_reader_may_see_it(self):
        raw = json.loads(json.dumps(data("my_turn")))
        raw["canSeeUndelivered"] = False
        tab = asop_tabs.parse_loot_tab(raw)
        assert tab.undelivered == () and asop_tabs.loot_undelivered(tab) == []
        assert asop_tabs.loot_panels(tab) == ("turn", "wins", "last_op")
        assert asop_tabs.loot_panels(parsed("my_turn")) == asop_tabs.LOOT_PANELS

    def test_fetch_tab_uses_this_parser_and_learns_the_clock(self):
        clock = asop_tabs.asop_events.AsopClock()
        got = asop_tabs.fetch_tab("loot", "t", lambda m, p, token=None: data("my_turn"),
                                  clock=clock, pc_now=lambda: NOW)
        assert isinstance(got, asop_tabs.LootTab)
        assert asop_tabs.TABS["loot"].built


# ── Rows and order (spec §1: the first answer is the top row) ────────────────


class TestRows:
    def test_drafts_my_turn_first_then_by_picks_before_me(self):
        raw = json.loads(json.dumps(data("my_turn")))
        raw["drafts"].reverse()
        order = [d.session_id for d in asop_tabs.loot_drafts(asop_tabs.parse_loot_tab(raw))]
        assert order == ["ls1", "ls2", "ls3"]

    def test_the_turn_panel_top_row_says_your_turn(self):
        rows = tab_loot.turn_rows(parsed("my_turn"), can_pick=True)
        assert rows[0].primary == "Pyro salvage run"
        assert rows[0].badges == (f"{GLYPH['your_turn']} {tr('tab_loot.badge.your_turn')}",)
        items = rows[1:4]
        assert [r.primary for r in items] == ["P4-AR Rifle", "Quantanium", "Medpen"]
        assert all(r.action.startswith(tab_loot.ACT_PICK) for r in items)
        amount = f"{tr('tab_loot.quantity', n=12)} · {tr('tab_loot.quality', q=800)}"
        assert items[1].secondary == amount
        waiting = rows[4]
        assert waiting.badges == (f"{GLYPH['waiting']} {tr('tab_loot.badge.picks_before', n=2)}",)
        assert rows[5].badges == (f"{GLYPH['waiting']} {tr('tab_loot.badge.waiting')}",)

    def test_no_pick_while_one_is_being_sent(self):
        rows = tab_loot.turn_rows(parsed("my_turn"), can_pick=True, busy=True)
        assert not any(r.action for r in rows)

    def test_wins_are_this_week_newest_first(self):
        tab = parsed("waiting_open_op")
        assert asop_tabs.loot_wins(tab, NOW) == []  # 13 days old
        rows = tab_loot.win_rows(parsed("my_turn"), NOW)
        assert [r.primary for r in rows] == ["Hornet canopy"]
        assert rows[0].meta == tr("home.time.h_ago", n=22)

    def test_last_op_rows_mine_first_with_winner_and_you(self):
        rows = tab_loot.op_rows(parsed("my_turn"), NOW)
        assert [r.primary for r in rows] == ["Hornet canopy", "Laser repeater ×2", "Scrap ×40"]
        assert f"{GLYPH['you']} {tr('tab_loot.badge.you')}" in rows[0].badges
        assert rows[1].secondary == "Ava"
        assert rows[1].badges == (f"{GLYPH['not_delivered']} {tr('tab_loot.badge.not_delivered')}",)
        assert rows[2].secondary == tr("tab_loot.not_picked") and rows[2].badges == ()

    def test_undelivered_names_whom(self):
        rows = tab_loot.undelivered_rows(parsed("my_turn"), NOW)
        assert rows[0].primary == "Laser repeater ×2"
        assert rows[0].secondary.startswith("Ava")


# ── Polling (spec §2) ────────────────────────────────────────────────────────


class TestPolling:
    def test_30_s_on_my_turn_or_two_picks_away(self):
        assert asop_tabs.poll_s("loot", parsed("my_turn")) == 30
        assert asop_tabs.poll_s("loot", asop_tabs.parse_loot_tab(SERVER["data"])) == 30

    def test_120_s_otherwise(self):
        assert asop_tabs.poll_s("loot", parsed("waiting_open_op")) == 120
        assert asop_tabs.poll_s("loot", parsed("member_nothing_open")) == 120

    def test_read_only_while_the_tab_shows(self):
        f = loaded("my_turn", age_s=31)
        assert asop_tabs.tab_due("loot", f, NOW, visible=True)
        assert not asop_tabs.tab_due("loot", f, NOW, visible=False)
        slow = loaded("waiting_open_op", age_s=31)
        assert not asop_tabs.tab_due("loot", slow, NOW, visible=True)
        assert asop_tabs.tab_due("loot", loaded("waiting_open_op", age_s=120), NOW, visible=True)


# ── Every §4 state, from the fixtures ───────────────────────────────────────


def _outcome(status, code):
    exc = (AsopSignedOut if status == 401 else AsopError)(status, "x", code)
    return asop_tabs.outcome_of(exc)


class TestStates:
    def test_ready(self):
        rows = tab_loot.turn_rows(parsed("my_turn"), True)
        s = state("turn", rows)
        assert s.kind == h.READY and len(s.rows) == 3 and s.more == len(rows) - 3

    def test_empty_from_member_nothing_open(self):
        s = state("turn", fetch=loaded("member_nothing_open"))
        assert s.kind == h.EMPTY and s.servers_unavailable

    def test_loading(self):
        assert state("turn", fetch=TabFetch(in_flight=True)).kind == h.LOADING

    def test_error(self):
        assert state("turn", fetch=TabFetch(failed=True)).kind == h.ERROR

    def test_stale_after_five_minutes(self):
        s = state("wins", ["x"], fetch=loaded("my_turn", age_s=300))
        assert s.kind == h.STALE and not s.offline

    def test_offline_keeps_the_last_answer(self):
        f = asop_tabs.record(loaded("my_turn"), _outcome(0, ""), None, NOW)
        s = state("wins", ["x"], fetch=f)
        assert s.kind == h.STALE and s.offline and f.data is not None

    def test_expired(self):
        f = asop_tabs.record(TabFetch(), _outcome(401, ""), None, NOW)
        assert state("turn", fetch=f).kind == h.EXPIRED

    def test_needs_scope_from_the_missing_scope_example(self):
        body = FIX["missing_scope"]
        f = asop_tabs.record(TabFetch(), _outcome(body["status"], body["body"]["code"]), None, NOW)
        assert state("turn", fetch=f).kind == h.NEEDS_SCOPE
        no_scope = dict(ACCOUNT, scopes=["events:read"])
        assert state("turn", account=no_scope).kind == h.NEEDS_SCOPE

    def test_locked_for_a_member_without_the_viewer_role(self):
        member = h.Access((h.ServerAccess("g919", "Fleet 919", "F919", h.T2_MEMBER, True, True),))
        s = state("turn", access=member, fetch=loaded("member_nothing_open"))
        assert s.kind == h.LOCKED and s.locked[0].guild_id == "g919"

    def test_locked_for_an_outsider(self):
        """T1: none of the player's servers use ASOP."""
        s = state("turn", access=h.Access(()), fetch=loaded("member_nothing_open"))
        assert s.kind == h.LOCKED and s.outsider

    def test_module_off_everywhere_is_empty_with_the_hidden_note(self):
        s = state("turn", access=LOOT_OFF, fetch=nothing())
        assert s.kind == h.EMPTY and s.hidden == 1

    def test_signed_out(self):
        assert state("turn", account=None).kind == h.SIGNED_OUT

    def test_not_enabled_hides_the_tab(self):
        body = FIX["not_enabled"]
        f = asop_tabs.record(loaded("my_turn"), _outcome(body["status"], body["body"]["code"]),
                             None, NOW)
        assert f.not_enabled and not asop_tabs.tab_visible("loot", f)


# ── The page ─────────────────────────────────────────────────────────────────


@pytest.fixture
def page(qapp):
    p = LootPage()
    p.resize(360, 900)
    yield p
    p.deleteLater()


def view(fetch=None, account=ACCOUNT, can_pick=True, busy=False, access=ACCESS):
    return LootView(account, access, fetch or loaded("my_turn"), NOW, can_pick, busy)


# Loot switched off in the only server (module off everywhere).
LOOT_OFF = h.Access((h.ServerAccess("g919", "Fleet 919", "F919", h.T3_VIEWER, True, False),),
                    tuple(SCOPES))


def nothing() -> TabFetch:
    """What ASOP answers a player whose servers all have Loot off: nothing."""
    raw = dict(data("member_nothing_open"), serversUnavailable=False)
    return TabFetch(data=asop_tabs.parse_loot_tab(raw), loaded_at=NOW)


MEMBER = h.Access((h.ServerAccess("g919", "Fleet 919", "F919", h.T2_MEMBER, True, True),))


def all_badges(page):
    for panel in page.panels.values():
        for row in panel.rows:
            yield from (b.text() for b in row.badges)


class TestPage:
    def test_panels_follow_the_questions(self, page):
        assert list(page.panels) == ["turn", "wins", "last_op", "undelivered"]
        box = page._box
        at = [box.indexOf(page.panels[k]) for k in page.panels]
        assert at == sorted(at)
        assert [page.panels[k].title.text() for k in ("turn", "wins", "undelivered")] == [
            tr("tab_loot.panel.turn"), tr("tab_loot.panel.wins"), tr("tab_loot.panel.undelivered")]

    def test_only_the_first_panel_has_a_freshness_line(self, page):
        page.set_view(view())
        assert not page.panels["turn"].freshness.isHidden()
        assert all(page.panels[k].freshness.isHidden() for k in ("wins", "last_op"))

    def test_three_rows_then_more(self, page):
        page.set_view(view())
        turn = page.panels["turn"]
        assert len(turn.rows) == 3
        assert turn.rows[0].primary.text() == "Pyro salvage run"
        assert turn.footer.text() == tr("tabs.more", n=3) and not turn.footer.isHidden()
        urls = []
        page.open_url.connect(urls.append)
        turn.footer_action.emit()
        assert urls == [tab_loot.dashboard_url() + "/servers/g919/events/ev1/loot"]

    def test_the_last_op_is_named(self, page):
        page.set_view(view())
        assert page.panels["last_op"].title.text() == tr("tab_loot.panel.last_op_named",
                                                         event="Hangar op")

    def test_not_delivered_only_when_asop_allows(self, page):
        page.set_view(view())
        assert not page.panels["undelivered"].isHidden()
        assert len(page.panels["undelivered"].rows) == 1
        page.set_view(view(loaded("waiting_open_op")))
        assert page.panels["undelivered"].isHidden()

    def test_every_status_is_a_glyph_and_a_word(self, page):
        page.set_view(view())
        badges = list(all_badges(page))
        assert badges
        glyphs = set(GLYPH.values())
        for text in badges:
            glyph, _, word = text.partition(" ")
            assert glyph in glyphs and re.search(r"\w", word), text

    def test_each_state_draws(self, page):
        cases = {
            h.LOADING: view(TabFetch(in_flight=True)),
            h.ERROR: view(TabFetch(failed=True)),
            h.EMPTY: view(loaded("member_nothing_open")),
            h.SIGNED_OUT: view(account=None),
            h.NEEDS_SCOPE: view(TabFetch(missing_scope=True)),
            h.EXPIRED: view(TabFetch(expired=True)),
        }
        for kind, v in cases.items():
            page.set_view(v)
            turn = page.panels["turn"]
            if kind == h.LOADING:
                assert not turn.skeleton.isHidden()
            else:
                assert turn.state.kind == kind and not turn.state.isHidden(), kind
        page.set_view(view(loaded("member_nothing_open")))
        assert page.panels["turn"].state.title.text() == tr("tab_loot.empty.turn")

    def test_locked_draws_with_its_server(self, page):
        page.set_view(view(loaded("member_nothing_open"), access=MEMBER))
        msg = page.panels["turn"].state
        assert msg.kind == h.LOCKED and not msg.isHidden()
        assert msg.title.text() == tr("tabs.state.locked", server="Fleet 919",
                                      role=tr("tabs.role.viewer"))

    def test_an_outsider_draws_locked(self, page):
        page.set_view(view(loaded("member_nothing_open"), access=h.Access(())))
        msg = page.panels["turn"].state
        assert msg.kind == h.LOCKED and msg.title.text() == tr("tabs.state.outsider")

    def test_module_off_everywhere_draws_empty_with_the_hidden_note(self, page):
        page.set_view(view(nothing(), access=LOOT_OFF))
        msg = page.panels["turn"].state
        assert msg.kind == h.EMPTY and msg.title.text() == tr("tab_loot.empty.turn")
        assert msg.body.text() == tr("tabs.note.hidden", n=1)

    def test_more_counts_what_asop_left_out(self, page):
        """``itemsLeftCount`` beyond ``itemsLeft`` and the last op's ``more``
        join the page's own overflow."""
        raw = json.loads(json.dumps(data("my_turn")))
        raw["drafts"][0]["itemsLeftCount"] = len(raw["drafts"][0]["itemsLeft"]) + 4
        raw["lastOp"]["more"] = 6
        tab = asop_tabs.parse_loot_tab(raw)
        page.set_view(view(TabFetch(data=tab, loaded_at=NOW)))
        assert page.panels["turn"].footer.text() == tr("tabs.more", n=3 + 4)
        own = max(0, len(tab.last_op.rows) - 3)
        assert page.panels["last_op"].footer.text() == tr("tabs.more", n=own + 6)

    def test_more_opens_the_loot_page_built_from_ids(self, page):
        raw = json.loads(json.dumps(data("my_turn")))
        raw["lastOp"].update(more=2, eventId=None, sessionId="ls 9/x", guildId="g/9")
        page.set_view(view(TabFetch(data=asop_tabs.parse_loot_tab(raw), loaded_at=NOW)))
        urls = []
        page.open_url.connect(urls.append)
        page.panels["last_op"].footer_action.emit()
        assert urls == [tab_loot.dashboard_url() + "/servers/g%2F9/loot/sessions/ls%209%2Fx"]

    def test_needs_scope_names_loot(self, page):
        page.set_view(view(TabFetch(missing_scope=True)))
        assert page.panels["turn"].state.title.text() == tr("tabs.needs_scope.loot")

    def test_offline_shows_the_last_answer_and_when(self, page):
        page.set_view(view(loaded("my_turn", age_s=10, failed=True)))
        line = page.panels["turn"].freshness
        at = (NOW - timedelta(seconds=10)).astimezone().strftime("%H:%M")
        assert line.text().endswith(tr("ui_kit.offline_showing", time=at))
        assert len(page.panels["turn"].rows) == 3  # still the cached rows, dimmed

    def test_stale_after_five_minutes_says_so(self, page):
        page.set_view(view(loaded("my_turn", age_s=360)))
        assert page.panels["turn"].freshness.property("stale")

    def test_nothing_takes_focus(self, page):
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QWidget
        page.set_view(view())
        page.panels["turn"].rows[1].activated.emit()
        assert page.confirm_row is not None  # the confirm row and its buttons too
        takers = [w for w in [page, *page.findChildren(QWidget)]
                  if w.focusPolicy() != Qt.FocusPolicy.NoFocus]
        assert takers == []

    def test_no_raw_colours_or_sizes(self):
        source = (ROOT / "src/gui/tab_loot.py").read_text("utf-8")
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b\d+px\b|rgba?\(|setStyleSheet|QColor", source)
