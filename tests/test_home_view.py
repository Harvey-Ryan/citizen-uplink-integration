"""HomeView offscreen (src/gui/home_view.py, spec §2, §5): every panel state in
both densities draws the right StateMessage kind and texts, rows, freshness
and footer; buttons and rows ask through ``action_requested``/``open_event``;
the compact (overlay) view never takes keyboard focus; the comfortable view
goes to columns at 1200 px. Also AccountView and the HomeFeed's polling rule
(paused with no Home showing, no heartbeat while signed out)."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QBoxLayout, QWidget

from src.gui.account_view import AccountView
from src.gui.home_view import COLUMNS_MIN_W, HomeView
from src.utils import asop_events
from src.utils import asop_home as h
from src.utils.i18n import tr

FIX = Path(__file__).parent / "fixtures" / "asop" / "home"
NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)


def _load(name):
    return json.loads((FIX / name).read_text())


ME = _load("me_t5.json")
ACCOUNT = {"token": "asopd_x", "username": "Rook", "discordId": "100", "scopes": ME["scopes"]}
EVENTS = asop_events.parse_events(_load("events.json"))
LOOT = h.parse_loot(_load("loot.json"))
PRESENCE = h.parse_presence(_load("presence.json"))


def f(data, age=60, failed=False, ms=False):
    return h.Fetch(data=data, loaded_at=None if data is None else NOW - timedelta(seconds=age),
                   failed=failed, missing_scope=ms)


def model(case: str, density: str):
    access = h.parse_me(ME)
    account = ACCOUNT
    expired = False
    full = dict(events=f(EVENTS), loot=f(LOOT), players=f(PRESENCE))
    data = {
        "ready": full,
        "loading": dict(events=f(None), loot=f(None), players=f(None)),
        "error": dict(events=f(None, failed=True), loot=f(None, failed=True),
                      players=f(None, failed=True)),
        "stale": dict(events=f(EVENTS, 900), loot=f(LOOT, 900), players=f(PRESENCE, 900)),
        "stale_empty": dict(events=f(asop_events.EventList(NOW, ()), 900),
                            loot=f(h.LootList(NOW, ()), 900),
                            players=f(h.PresenceList(NOW, ()), 900)),
        "empty": dict(events=f(asop_events.EventList(NOW, ())), loot=f(h.LootList(NOW, ())),
                      players=f(h.PresenceList(NOW, ()))),
        "needs_scope": dict(events=f(None, ms=True), loot=f(None, ms=True),
                            players=f(None, ms=True)),
    }.get(case, full)
    if case in ("signed_out", "expired"):
        account, access, expired = None, None, case == "expired"
    if case == "locked":
        access = h.parse_me(_load("me_t2.json"))
        data = dict(full, events=f(asop_events.EventList(NOW, ())))
    if case == "outsider":
        access = h.parse_me(_load("me_t1.json"))
    if case == "partial":
        access = h.parse_me(_load("me_t3.json"))
    return h.build_home(account=account, access=access, now=NOW, expired=expired,
                        density=density, **data)


# (case) -> {panel: (StateMessage kind, title, action text)}; None: rows show.
P = h.PANELS
STATES = {
    "loading": {p: ("loading", None, None) for p in P},
    "error": {p: ("error", tr("home.state.error"), tr("home.action.retry")) for p in P},
    "signed_out": {p: ("signed_out", tr("home.state.signed_out"), tr("home.action.sign_in"))
                   for p in P},
    "expired": {p: ("expired", tr("home.state.expired"), tr("home.action.sign_in")) for p in P},
    "needs_scope": {p: ("needs_scope", tr(f"home.{p}.needs_scope"),
                        tr("home.action.sign_in_again")) for p in P},
    "outsider": {p: ("locked", tr("home.state.outsider"), tr("home.action.open_asop"))
                 for p in P},
    "locked": {"loot": ("locked", "Fleet 919 shows loot to its viewer role",
                        tr("home.action.open_server")),
               "players": ("locked", "Fleet 919 shows who is in game to its viewer role",
                           tr("home.action.open_server")),
               "events": ("locked", "Fleet 919 shows events to its viewer role",
                          tr("home.action.open_server"))},
    "empty": {"events": ("empty", "No ops in the next 7 days", tr("home.action.open_asop")),
              "loot": ("empty", "No loot rolled this week", ""),
              "players": ("empty", "Nobody is in game", tr("home.action.share"))},
    "stale_empty": {"events": ("stale", "No ops in the next 7 days", tr("home.action.refresh")),
                    "loot": ("stale", "No loot rolled this week", tr("home.action.refresh")),
                    "players": ("stale", "Nobody is in game", tr("home.action.refresh"))},
}
DENSITIES = ("comfortable", "compact")


def make_view(qapp, density):
    view = HomeView(density, in_overlay=density == "compact")
    view.resize(1000 if density == "comfortable" else 380, 900)
    return view


@pytest.mark.parametrize("density", DENSITIES)
@pytest.mark.parametrize("case", sorted(STATES))
def test_state_messages(qapp, case, density):
    view = make_view(qapp, density)
    view.set_model(model(case, density))
    for name, (kind, title, action) in STATES[case].items():
        panel = view.panels[name]
        assert panel.rows == []
        if kind == "loading":
            assert not panel.skeleton.isHidden() and panel.state.isHidden()
            continue
        assert not panel.state.isHidden()
        assert panel.state.kind == kind, name
        assert panel.state.title.text() == title
        assert panel.state.action.text() == action
        assert panel.state.action.isHidden() == (not action)


def _day_time(name):
    """The date Home shows for the fixture op *name* (zone and format are the
    test machine's, so worked out the same way)."""
    from src.gui.sco_events_page import format_day_time
    return format_day_time(next(e for e in EVENTS.events if e.name == name).start, NOW)


@pytest.mark.parametrize("density", DENSITIES)
def test_ready_rows_freshness_and_footers(qapp, density):
    view = make_view(qapp, density)
    view.set_model(model("ready", density))
    limit = h.MAX_ROWS[density]
    ev, loot, pl = (view.panels[p] for p in P)
    assert [r.primary.text() for r in ev.rows] == ["Mining op", "Cargo run", "Owl patrol",
                                                   "Owl raid"][:limit]
    assert [b.text() for b in ev.rows[0].badges] == ["Live"]
    # The Home view says which badge is Live; only that one takes the accent.
    assert [b.property("tone") for b in ev.rows[0].badges] == ["accent"]
    assert {b.property("tone") for r in loot.rows for b in r.badges} <= {"neutral"}
    assert ev.rows[1].glyph.text() == "✓" and ev.rows[1].meta.text() == _day_time("Cargo run")
    assert ev.rows[1].secondary.text() == "Going · F919"
    assert loot.rows[1].badges[0].text() == "Not delivered"
    assert pl.rows[0].meta.text() == "for 1 h 20"
    assert pl.rows[0].badges[0].text() == "Your op"
    for p in (ev, loot, pl):
        assert p.freshness.text() == "Updated 1 min ago"
        assert p.freshness.property("stale") is False
    assert ev.footer.text() == "Open ASOP" and loot.footer.text() == "Open loot on ASOP"
    assert pl.footer.text() == "Show me as in game"
    if density == "compact":
        assert ev.note.text() == "+1 more"


@pytest.mark.parametrize("density", DENSITIES)
def test_stale_rows_are_dimmed_with_a_refresh(qapp, density):
    view = make_view(qapp, density)
    view.set_model(model("stale", density))
    for p in P:
        panel = view.panels[p]
        assert panel.rows and all(r.primary.property("muted") for r in panel.rows)
        assert panel.freshness.property("stale") is True
        assert panel.freshness.text().startswith("⏱ Stale: updated 15 min ago")
        assert panel.footer.text() == "Refresh"


def test_offline_freshness(qapp):
    view = make_view(qapp, "comfortable")
    m = h.build_home(account=ACCOUNT, access=h.parse_me(ME), events=f(EVENTS, 30, failed=True),
                     loot=f(LOOT), players=f(PRESENCE), now=NOW)
    view.set_model(m)
    local = (NOW - timedelta(seconds=30)).astimezone().strftime("%H:%M")
    assert view.panels["events"].freshness.text() == f"⏱ Offline: showing {local}"


@pytest.mark.parametrize("density", DENSITIES)
def test_partial_lock_note(qapp, density):
    view = make_view(qapp, density)
    view.set_model(model("partial", density))
    assert "1 server hidden: needs a role" in view.panels["loot"].note.text()


@pytest.mark.parametrize("density", DENSITIES)
def test_actions_ask_with_their_keys(qapp, density):
    view = make_view(qapp, density)
    asked, opened = [], []
    view.action_requested.connect(lambda p, k: asked.append((p, k)))
    view.open_event.connect(lambda g, e: opened.append((g, e)))
    view.set_model(model("error", density))
    view.panels["loot"].state.action.click()
    view.set_model(model("locked", density))
    view.panels["players"].state.action.click()
    view.set_model(model("needs_scope", density))
    view.panels["events"].state.action.click()
    view.set_model(model("ready", density))
    view.panels["events"].footer.click()
    view.panels["players"].footer.click()
    view.panels["events"].rows[1].activated.emit()
    assert asked == [("loot", "retry"), ("players", "open_server:111"),
                     ("events", "sign_in_again"), ("events", "open_asop"),
                     ("players", "share")]
    assert opened == [("111", "e2")]


ALL_CASES = sorted(STATES) + ["ready", "stale", "partial"]


@pytest.mark.parametrize("case", ALL_CASES)
def test_compact_never_takes_focus(qapp, case):
    view = make_view(qapp, "compact")
    view.set_model(model(case, "compact"))
    view.show()
    takers = [w for w in [view, *view.findChildren(QWidget)]
              if w.focusPolicy() != Qt.FocusPolicy.NoFocus]
    assert takers == []
    view.close()


def test_comfortable_controls_take_focus(qapp):
    view = make_view(qapp, "comfortable")
    view.set_model(model("ready", "comfortable"))
    assert view.panels["events"].footer.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert view.panels["events"].rows[0].focusPolicy() == Qt.FocusPolicy.StrongFocus


def test_columns_at_1200_stacked_below(qapp):
    view = make_view(qapp, "comfortable")
    view.set_model(model("ready", "comfortable"))
    view.resize(COLUMNS_MIN_W - 1, 800)
    view.show()
    qapp.processEvents()
    assert view._box.direction() == QBoxLayout.Direction.TopToBottom
    view.resize(COLUMNS_MIN_W, 800)
    qapp.processEvents()
    assert view._box.direction() == QBoxLayout.Direction.LeftToRight
    compact = make_view(qapp, "compact")
    compact.resize(1600, 800)
    compact.show()
    qapp.processEvents()
    assert compact._box.direction() == QBoxLayout.Direction.TopToBottom
    view.close()
    compact.close()


def test_a_redraw_with_nothing_new_keeps_the_rows(qapp):
    view = make_view(qapp, "comfortable")
    view.set_model(model("ready", "comfortable"))
    rows = list(view.panels["loot"].rows)
    view.set_model(model("ready", "comfortable"))
    assert view.panels["loot"].rows == rows


def test_retranslate_keeps_the_texts(qapp):
    view = make_view(qapp, "comfortable")
    view.set_model(model("error", "comfortable"))
    view.retranslate_ui()
    assert view.panels["loot"].title.text() == "Loot rolls"
    assert view.panels["loot"].state.title.text() == "Can't reach ASOP"


# ── AccountView ─────────────────────────────────────────────────────────────


def test_account_view(qapp):
    view = AccountView()
    sharing, signed_out = [], []
    view.sharing_changed.connect(sharing.append)
    view.sign_out_requested.connect(lambda: signed_out.append(True))
    view.set_account("Rook", h.parse_me(ME), False)
    assert view.name.text() == "Signed in to ASOP as Rook"
    assert [(r.primary.text(), r.meta.text()) for r in view.server_rows] == [
        ("Fleet 919", "Officer"), ("Night Owls", "Viewer")]
    assert view.server_rows[0].secondary.text() == "Events on · Loot on"
    assert not view.share.isChecked() and view.share.isEnabled()
    view.share.click()
    assert sharing == [True]
    view.sign_out.click()
    assert signed_out == [True]
    # Drawing what is saved sends nothing back.
    view.set_account("Rook", h.parse_me(ME), False)
    assert sharing == [True]


def test_account_view_signed_out_and_old_token(qapp):
    view = AccountView()
    view.set_account(None, None, False)
    assert view.sign_out.isHidden() and not view.share.isEnabled()
    view.set_account("Rook", h.parse_me(ME), False, needs_scope=True)
    assert not view.share.isEnabled()
    assert view.share_hint.text() == tr("home.account.share_needs_scope")
    view.set_account("Rook", h.parse_me(_load("me_t1.json")), False)
    assert view.server_rows[0].text() == tr("home.state.outsider")


# ── Discord busy (ASOP's serversUnavailable) ────────────────────────────────


@pytest.mark.parametrize("density", DENSITIES)
def test_discord_busy_reads_as_busy_not_outsider(qapp, density):
    view = make_view(qapp, density)
    view.set_model(h.build_home(
        account=ACCOUNT, access=h.parse_me(_load("me_busy.json")), now=NOW, density=density,
        events=f(asop_events.EventList(NOW, ())), loot=f(LOOT), players=f(PRESENCE)))
    for name in P:
        st = view.panels[name].state
        assert st.kind == "error", name
        assert st.title.text() == "Discord is busy"
        assert st.body.text() == tr("home.state.discord_busy_body")
        assert st.action.text() == tr("home.action.retry")
        assert tr("home.state.outsider") not in (st.title.text(), st.body.text())
        assert view.panels[name].note.isHidden()
    acted = []
    view.action_requested.connect(lambda p, k: acted.append((p, k)))
    view.panels["loot"].state.action.click()
    assert acted == [("loot", "retry")]


def test_some_servers_unknown_shows_a_note_under_the_rows(qapp):
    view = make_view(qapp, "comfortable")
    partial = h.Access(h.parse_me(ME).servers, tuple(ME["scopes"]), servers_unavailable=True)
    view.set_model(h.build_home(account=ACCOUNT, access=partial, now=NOW,
                                events=f(EVENTS), loot=f(LOOT), players=f(PRESENCE)))
    for name in P:
        panel = view.panels[name]
        assert panel.rows and not panel.note.isHidden()
        assert tr("home.note.servers_unavailable") in panel.note.text()


def test_account_view_discord_busy(qapp):
    view = AccountView()
    view.set_account("Rook", h.parse_me(_load("me_busy.json")), False)
    texts = [r.text() for r in view.server_rows]
    assert texts == [tr("home.account.discord_busy")]
    assert tr("home.state.outsider") not in texts
    partial = h.Access(h.parse_me(ME).servers, (), servers_unavailable=True)
    view.set_account("Rook", partial, False)
    assert view.server_rows[-1].text() == tr("home.note.servers_unavailable")
    assert [r.primary.text() for r in view.server_rows[:-1]] == ["Fleet 919", "Night Owls"]


@pytest.mark.parametrize("density", DENSITIES)
def test_event_rows_show_the_date_not_a_count(qapp, density):
    """Ryan's test build: an op two days out said only "in 2 d", the
    organiser's "10/39" sign-up count read like a date, and in the overlay a
    long op name pushed the start out of the row. Now the trailing text is
    the date and time (Ryan: "Show the date"), and there's no count badge."""
    from dataclasses import replace

    from src.gui.sco_events_page import format_day_time

    view = make_view(qapp, density)
    e = replace(EVENTS.events[0], name="The Siege of Lazarus & the Long Night " * 2,
                start=NOW + timedelta(hours=50))
    row = h.EventRow(e, False, 50 * 60, "10/39")
    primary, secondary, meta, _glyph, badges, _ids = view._row_spec("events", row, NOW)
    assert meta == format_day_time(e.start, NOW)
    assert badges == ()
    soon = h.EventRow(replace(e, start=NOW + timedelta(minutes=90)), False, 90, "")
    assert view._row_spec("events", soon, NOW)[2] == format_day_time(soon.event.start, NOW)
    # Drawn in a narrow overlay row, the date keeps its room.
    drawn = view._make_row("events", (primary, secondary, meta, "", badges, None), False)
    drawn.resize(140, drawn.sizeHint().height())  # narrower than everything wants
    drawn.show()
    qapp.processEvents()
    assert drawn.meta.width() >= drawn.meta.fontMetrics().horizontalAdvance(meta)
    drawn.close()


def test_hidden_note_names_each_server_once():
    """"1 server hidden: needs a role · 1 server hidden" was one server: ASOP's
    hidden count includes the ones that need a role."""
    view = HomeView(density="compact", in_overlay=True)
    one = h.PanelState("events", h.READY, rows=("r",), locked=("s",), hidden=1)
    assert view._note(one) == tr("home.note.locked_one", n=1)
    two = h.PanelState("events", h.READY, rows=("r",), locked=("s",), hidden=2)
    assert view._note(two) == " · ".join(
        [tr("home.note.locked_one", n=1), tr("home.note.hidden_one", n=1)])
