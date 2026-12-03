"""The rebuilt overlay Events tab (src/gui/sco_events_page.py,
docs/overlay-tabs/spec.md §1, §4): every redesign §5 state from the contract
fixtures, the panels in question order, the row cap, status by glyph and
word, the change requests, no focus and accessible names."""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from src.gui import sco_events_page as sp
from src.gui.sco_events_page import EventsPage, EventsView
from src.gui.ui.components import Button, ListRow, Panel
from src.utils import asop_events as ev
from src.utils import asop_home as h
from src.utils.asop_link import AsopError
from src.utils.i18n import set_language, tr

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent / "fixtures" / "asop" / "tabs"
EXAMPLES = json.loads((FIXTURES / "events.json").read_text("utf-8"))
SERVER = json.loads((FIXTURES / "server" / "events.json").read_text("utf-8"))
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)  # the examples' serverNow
ACCOUNT = {"token": "t", "scopes": ["events:read", "events:write"]}
GLYPH_WORD = re.compile(r"^\S \w")


@pytest.fixture(autouse=True)
def english():
    set_language("english")


def _data(name: str) -> dict:
    return copy.deepcopy(EXAMPLES[name]["body"]["data"])


def _loaded(data: dict) -> ev.EventList:
    loaded = ev.parse_events(data)
    assert loaded is not None
    return loaded


def _view(data=None, now=NOW, age=timedelta(seconds=30), **kw) -> EventsView:
    """What MainWindow hands the page for *data* read *age* ago."""
    loaded = _loaded(data if data is not None else _data("next_op"))
    loaded_at = now - age
    kw.setdefault("account", ACCOUNT)
    kw.setdefault("state", ev.view_state(kw["account"], False, loaded, loaded_at, now,
                                         kw.get("failed", False)))
    return EventsView(events=loaded, loaded_at=loaded_at, **kw)


@pytest.fixture
def page(qapp):
    opened: list = []
    p = EventsPage(now=lambda: NOW, open_url=opened.append)
    p.opened = opened
    p.resize(360, 900)
    yield p
    p.deleteLater()


def _asked(page):
    got = []
    page.change_requested.connect(got.append)
    return got


def _kind(page, panel="next") -> str:
    """The state a panel shows: its StateMessage kind, "loading" or "rows"."""
    p = page.panels[panel]
    if not p.skeleton.isHidden():
        return "loading"
    if not p.state.isHidden():
        return p.state.kind
    return "rows" if p.rows else ""


# ── States (redesign §5, from the fixtures) ─────────────────────────────────


class TestStates:
    def test_ready(self, page):
        page.set_view(_view())
        assert _kind(page) == "rows"
        assert page.panels["next"].freshness.text() == tr("ui_kit.updated_now")

    def test_loading(self, page):
        page.set_view(EventsView(state=ev.LOADING, account=ACCOUNT))
        assert _kind(page) == "loading"

    def test_empty(self, page):
        page.set_view(_view(_data("empty")))
        assert _kind(page) == "empty"
        assert page.panels["next"].state.title.text() == tr("sco.events_none")

    def test_error_when_nothing_was_ever_read(self, page):
        refresh = []
        page.refresh_requested.connect(lambda: refresh.append(1))
        page.set_view(EventsView(state=ev.OFFLINE, account=ACCOUNT, failed=True))
        assert _kind(page) == "error"
        page.panels["next"].state.action.click()
        assert refresh == [1]

    def test_stale_after_five_minutes(self, page):
        refresh = []
        page.refresh_requested.connect(lambda: refresh.append(1))
        page.set_view(_view(age=timedelta(minutes=5)))
        panel = page.panels["next"]
        assert panel.freshness.property("stale") is True
        assert panel.rows[0].property("stale") is True
        assert panel.footer.text() == tr("tabs.action.refresh")
        panel.footer.click()
        assert refresh == [1]

    def test_offline_shows_the_cached_answer(self, page):
        page.set_view(_view(age=timedelta(minutes=1), failed=True))
        panel = page.panels["next"]
        assert panel.rows
        local = (NOW - timedelta(minutes=1)).astimezone().strftime("%H:%M")
        assert panel.freshness.text().endswith(tr("ui_kit.offline_showing", time=local))

    def test_expired(self, page):
        asked = []
        page.sign_in_requested.connect(lambda: asked.append(1))
        page.set_view(EventsView(state=ev.SIGNED_OUT, expired=True))
        assert _kind(page) == "expired"
        page.panels["next"].state.action.click()
        assert asked == [1]

    def test_locked_names_the_role(self, page):
        member = h.ServerAccess("g1", "Fleet 919", "F919", h.T2_MEMBER, True, True)
        page.set_view(_view(_data("empty"), access=h.Access((member,))))
        assert _kind(page) == "locked"
        state = page.panels["next"].state
        assert "Fleet 919" in state.title.text()
        state.action.click()
        assert page.opened == [sp.DASHBOARD_URL + "/servers/g1"]

    def test_needs_scope_from_asops_answer(self, page):
        body = EXAMPLES["missing_scope"]["body"]
        refused = AsopError(EXAMPLES["missing_scope"]["status"], body["error"], body["code"])
        assert ev.is_missing_scope(refused)
        asked = []
        page.sign_in_requested.connect(lambda: asked.append(1))
        page.set_view(EventsView(state=ev.view_state(ACCOUNT, True, None, None, NOW),
                                 account=ACCOUNT))
        assert _kind(page) == "needs_scope"
        assert page.panels["next"].state.title.text() == tr("tabs.needs_scope.events")
        page.panels["next"].state.action.click()
        assert asked == [1]

    def test_signed_out(self, page):
        page.set_view(EventsView())
        assert _kind(page) == "signed_out"

    @pytest.mark.parametrize("state", [ev.SIGNED_OUT, ev.LOADING, ev.NEEDS_PERMISSION])
    def test_only_the_first_panel_shows_a_state(self, page, state):
        page.set_view(EventsView(state=state, account=None if state == ev.SIGNED_OUT else ACCOUNT))
        assert page.panels["roles"].isHidden() and page.panels["actions"].isHidden()


# ── Layout (spec §1, §4) ─────────────────────────────────────────────────────


class TestLayout:
    def test_panels_in_question_order(self, page):
        page.set_view(_view())
        box = page._box
        order = [box.itemAt(i).widget() for i in range(box.count())
                 if isinstance(box.itemAt(i).widget(), Panel)]
        assert [p.property("panel") for p in order] == list(sp.PANELS)
        assert [p.title.text() for p in order] == [
            tr("tab_events.next_op"), tr("tab_events.roles"), tr("tab_events.actions")]

    def test_one_freshness_line(self, page):
        page.set_view(_view())
        assert not page.panels["next"].freshness.isHidden()
        assert page.panels["roles"].freshness.isHidden()
        assert page.panels["actions"].freshness.isHidden()

    def test_the_next_op_is_the_top_row(self, page):
        page.set_view(_view())  # e1: soon, in as Pilot (e2's "live" is ASOP's word at 20:20)
        rows = page.panels["next"].rows
        assert rows[0].primary.text() == "Op e1 [F919]"
        assert rows[0].meta.text() == tr("sco.events_in_minutes", minutes=20)
        assert [b.text() for b in rows[0].badges] == [
            f"{sp.GLYPH_YES} {tr('tab_events.status_yes', role='Pilot')}"]
        assert [r.glyph.text() for r in rows[1:]] == [sp.GLYPH_MUSTER, sp.GLYPH_OBJECTIVE]
        assert "Area18 hangar 03" in rows[1].primary.text()
        assert "Salvage the wreck field" in rows[2].primary.text()

    def test_live_is_a_glyph_and_word_badge(self, qapp):
        now = NOW + timedelta(minutes=25)
        p = EventsPage(now=lambda: now, open_url=lambda u: None)
        p.set_view(_view(now=now))
        top = p.panels["next"].rows[0]
        assert top.badges[0].text() == f"{h_live()} {tr('sco.events_live')}"
        assert top.badges[0].property("tone") == "accent"
        assert top.secondary.text().startswith(tr("sco.events_live_now", time="")[:4])
        p.deleteLater()

    def test_countdown_and_my_role(self, qapp):
        now = datetime(2026, 12, 3, 20, 15, tzinfo=timezone.utc)  # the server example
        p = EventsPage(now=lambda: now, open_url=lambda u: None)
        p.set_view(_view(copy.deepcopy(SERVER["data"]), now=now))
        top = p.panels["next"].rows[0]
        assert top.primary.text() == "Pyro salvage op [F919]"
        assert top.meta.text() == tr("sco.events_in_minutes", minutes=10)
        texts = [b.text() for b in top.badges]
        assert f"{sp.GLYPH_YES} {tr('tab_events.status_yes', role='Salvage crew')}" in texts
        assert f"{sp.GLYPH_WAITING} {tr('tab_events.status_waitlist', place=1)}" in texts
        assert "Ops 1" in p.panels["next"].note.text()  # voice, starting within 30 min
        p.deleteLater()

    def test_rows_cap_at_three_and_more_opens_asop(self, page):
        data = _data("next_op")
        e1 = data["events"][0]
        e1["roles"] = [{"key": f"r{i}", "name": f"Role {i}", "count": 2, "taken": i % 3,
                        "waiting": 0, "forMe": True} for i in range(5)]
        data["events"] = [e1]
        page.set_view(_view(data))
        roles = page.panels["roles"]
        assert len(roles.rows) == 3
        assert roles.footer.text() == tr("tabs.more", n=2)
        roles.footer.click()
        assert page.opened == ["https://asop.f919.org/events/e1"]

    def test_open_roles_come_first(self, page):
        data = _data("next_op")
        data["events"] = [data["events"][0]]  # e1: Pilot full and mine, Gunner other server
        e = _loaded(data).events[0]
        assert [r.key for r in sp.roles_by_room(e)] == ["pilot", "gunner"]
        roles = [
            ev.EventRole("full", "Full", 1, 1, 0, True),
            ev.EventRole("open", "Open", 2, 0, 0, True),
            ev.EventRole("other", "Other", 2, 0, 0, False),
        ]
        e2 = type(e)(**{**e.__dict__, "roles": tuple(roles),
                        "mine": ev.Mine("none", None, None, None, None, None)})
        assert [r.key for r in sp.roles_by_room(e2)] == ["open", "full", "other"]

    def test_more_events_than_listed_opens_asop(self, page):
        data = _data("next_op")
        data["more"] = 4
        page.set_view(_view(data))
        panel = page.panels["next"]
        assert panel.footer.text() == tr("tabs.more", n=4)
        panel.footer.click()
        assert page.opened == [sp.DASHBOARD_URL]

    def test_status_is_glyph_and_word(self, page):
        page.set_view(_view())
        page._prev_btn.click()
        for _ in range(3):
            for key in ("next", "roles"):
                for row in page.panels[key].rows:
                    for badge in row.badges:
                        assert GLYPH_WORD.match(badge.text()), badge.text()
            page._next_btn.click()

    def test_stepping_through_the_events(self, page):
        page.set_view(_view())  # e1, e2, e3 as listed; e1 is the next op
        panel = page.panels["next"]
        assert panel.title.text() == tr("tab_events.next_op")
        assert not page._prev_btn.isEnabled() and page._next_btn.isEnabled()
        page._next_btn.click()
        assert panel.title.text() == tr("tab_events.op_of", n=2, total=3)
        page._next_btn.click()
        assert panel.rows[0].primary.text() == "Op e3 [F919]"
        assert not page._next_btn.isEnabled()
        page._prev_btn.click()
        page._prev_btn.click()
        assert panel.title.text() == tr("tab_events.next_op")
        assert panel.rows[0].primary.text() == "Op e1 [F919]"


def h_live() -> str:
    from src.gui.ui import tokens

    return tokens.GLYPH["live"]


# ── Actions (existing logic) ─────────────────────────────────────────────────


class TestActions:
    def _pick(self, page, event_id, view=None):
        page.set_view(view or _view())
        for step in (page._prev_btn, page._prev_btn, page._next_btn, page._next_btn):
            if page._picked().id == event_id:
                break
            step.click()
        assert page._picked().id == event_id

    def test_a_role_row_asks_role_change(self, page):
        data = _data("next_op")
        data["events"][0]["mine"] = {"status": "none", "role": None, "waitlistRole": None}
        self._pick(page, "e1", _view(data))
        asked = _asked(page)
        rows = {r.primary.text(): r for r in page.panels["roles"].rows}
        assert not rows["Gunner"].actionable  # another server's role
        rows["Pilot"].activated.emit()  # full: its waitlist
        assert asked == [("g919", "e1", ev.WAITLIST, "pilot")]

    def test_buttons_send_the_same_changes(self, page):
        self._pick(page, "e3")  # waiting for Gunner, not on the roster
        asked = _asked(page)
        assert page._leave_btn.isHidden() and not page._leave_line_btn.isHidden()
        page._leave_line_btn.click()
        page._maybe_btn.click()
        assert asked == [("g919", "e3", ev.LEAVE_WAITLIST, None), ("g919", "e3", ev.MAYBE, None)]

    def test_no_roles_signs_up_without_one(self, page):
        self._pick(page, "e2")  # live, maybe, no roles
        assert page.panels["roles"].isHidden()
        asked = _asked(page)
        page._signup_btn.click()
        page._leave_btn.click()
        assert asked == [("g919", "e2", ev.YES, None), ("g919", "e2", ev.LEAVE, None)]

    def test_busy_asks_nothing(self, page):
        page.set_view(_view(busy=True))
        asked = _asked(page)
        page._maybe_btn.click()
        assert asked == [] and tr("sco.events_saving") in page.panels["actions"].note.text()

    def test_links(self, page):
        page.set_view(_view())
        page._thread_btn.click()
        page.open_asop.click()
        assert page.opened == ["https://discord.com/channels/1/2",
                               "https://asop.f919.org/events/e1"]


# ── Keyboard and accessibility (#523, spec §7) ───────────────────────────────


class TestFocusAndNames:
    @pytest.mark.parametrize("view", ["ready", "stale", "signed_out", "locked"])
    def test_no_widget_takes_focus(self, page, view):
        member = h.ServerAccess("g1", "Fleet 919", "F919", h.T2_MEMBER, True, True)
        page.set_view({
            "ready": _view(),
            "stale": _view(age=timedelta(minutes=6)),
            "signed_out": EventsView(),
            "locked": _view(_data("empty"), access=h.Access((member,))),
        }[view])
        for w in [page, *page.findChildren(QWidget)]:
            assert w.focusPolicy() == Qt.FocusPolicy.NoFocus, w

    def test_every_control_is_named(self, page):
        page.set_view(_view())
        page.show()
        page._prev_btn.click()
        for _ in range(3):
            controls = [w for w in page.findChildren(Button) if w.isVisible()]
            controls += [r for r in page.findChildren(ListRow) if r.isVisible() and r.actionable]
            assert controls
            for w in controls:
                assert w.accessibleName().strip(), w
            page._next_btn.click()
        assert page._prev_btn.accessibleName() == tr("tab_events.earlier_name")
        assert page._maybe_btn.accessibleName().endswith(page._picked().name)
        page.hide()

    def test_language_switch_keeps_the_titles(self, page):
        page.set_view(_view())
        page.retranslate_ui()
        assert page.panels["roles"].title.text() == tr("tab_events.roles")
        assert page._signup_btn.text() == tr("sco.events_sign_up")
