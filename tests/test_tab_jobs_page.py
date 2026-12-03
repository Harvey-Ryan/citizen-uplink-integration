"""The overlay's Jobs tab in Qt (src/gui/tab_jobs.py, docs/overlay-tabs/spec.md §1 Jobs,
§3 W1, §4): panels in the spec's order, at most three rows then "+N more", the fill
and status as glyph and word, Take and Leave behind a ConfirmRow (cancel, lapse, a
fresh Idempotency-Key per confirm, nothing from a hotkey), the needs-scope line,
auditRef and refusal words in the result line, and JobsFeed's reads and writes
(polling 120 s, refetch after a write, 401, the tab switched off on ASOP)."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QWidget

from src.gui import tab_jobs as tj
from src.gui import tab_page as tp
from src.utils import asop_events, asop_home as h, asop_tabs as t
from src.utils.i18n import tr

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop"
JOBS = json.loads((FIX / "tabs" / "jobs.json").read_text(encoding="utf-8"))
SCOPES = json.loads((FIX / "home" / "me_t5.json").read_text())["scopes"]
ACCOUNT = {"token": "asopd_x", "username": "ryan", "discordId": "100000000000000001",
           "scopes": SCOPES + ["jobs:read", "jobs:write"]}


def tab(name="posted_and_crewing", mutate=None):
    data = json.loads(json.dumps(JOBS[name]["body"]["data"]))
    if mutate:
        mutate(data)
    return t.parse_jobs_tab(data)


NOW = tab().server_now
ACCESS = h.parse_me({"scopes": ACCOUNT["scopes"], "access": [
    {"guildId": "g919", "name": "Fleet 919", "tag": "F919", "tier": "viewer",
     "modules": {"jobs": True}}]})


def states(data=None, account=ACCOUNT, access=ACCESS, fetch=None):
    fetch = fetch or t.TabFetch(data=data if data is not None else tab(), loaded_at=NOW)
    out = {}
    for key in t.JOBS_PANELS:
        rows = t.jobs_rows(fetch.data, key, access)
        out[key] = t.tab_panel_state(
            "jobs", account=account, access=access, fetch=fetch, rows=rows, now=NOW,
            panel=key, hidden_by_server=fetch.data.hidden_guilds if fetch.data else 0)
    return out


def more_urls(data, access=ACCESS):
    return {k: t.jobs_more_url(t.jobs_rows(data, k, access)) for k in t.JOBS_PANELS}


@pytest.fixture
def page(qapp):
    p = tj.JobsPage()
    p.resize(360, 900)
    p.set_model(states(), ACCESS, True)
    yield p
    p.deleteLater()


def capture(signal):
    got = []
    signal.connect(lambda *a: got.append(a))
    return got


def row_of(page, panel, title):
    return next(r for r in page.panels[panel].rows if r.primary.text() == title)


def badges(row):
    return [b.text() for b in row.badges]


class TestLayout:
    def test_panels_answer_the_questions_in_order(self, page):
        assert list(page.panels) == ["open", "posted", "crewing"]
        assert [p.title.text() for p in page.panels.values()] == [
            tr("tab_jobs.panel.open"), tr("tab_jobs.panel.posted"),
            tr("tab_jobs.panel.crewing")]
        box = page._box
        order = [box.itemAt(i).widget() for i in range(box.count())
                 if box.itemAt(i).widget() in page.panels.values()]
        assert order == list(page.panels.values())

    def test_one_freshness_line_under_the_first_panel(self, page):
        assert not page.panels["open"].freshness.isHidden()
        assert page.panels["posted"].freshness.isHidden()

    def test_the_top_row_is_the_first_job_i_can_take(self, page):
        first = page.panels["open"].rows[0]
        assert first.primary.text() == "Haul to Area18"
        assert badges(first) == ["1/3", tr("tab_jobs.badge.take")]
        assert first.glyph.text() == tj.kind_glyph("HAULING") == "▤"
        assert "25k aUEC" in first.secondary.text() and "Area18" in first.secondary.text()

    def test_open_lists_only_jobs_i_can_take(self, page):
        # VHRT at Yela has canTake false: never in "Open jobs you can take".
        assert [r.primary.text() for r in page.panels["open"].rows] == [
            "Haul to Area18", "Quantanium run"]

    def test_status_is_a_word_never_colour_alone(self, page):
        full = row_of(page, "posted", "Escort my Hull C")
        assert badges(full) == ["2/2", tr("tab_jobs.status.full")]
        # Two badges: the time leads the secondary text (TabPage.FOLD_META).
        assert full.secondary.text().endswith(tr("tab_jobs.crew", names="Ava, Cy"))
        assert full.meta.isHidden() and full.secondary.text().startswith("Tonight")
        assert badges(row_of(page, "posted", "Wreck at CRU-L1")) == [
            "0/4", tr("tab_jobs.status.expired")]
        crewing = row_of(page, "crewing", "Rescue beacon")
        assert badges(crewing) == ["1/2", tr("tab_jobs.status.open"),
                                   tr("tab_jobs.badge.leave")]
        assert badges(row_of(page, "crewing", "Armor batch")) == [
            "3/3", tr("tab_jobs.status.done")]

    def test_three_rows_then_more(self, page):
        many = tab(mutate=lambda d: d.update(open=d["open"] * 3))
        page.set_model(states(many), ACCESS, True, more_urls=more_urls(many))
        panel = page.panels["open"]
        assert len(panel.rows) == 3
        # 6 takeable rows (the untakeable copies never count): 3 shown, 3 more.
        assert panel.footer.text() == tr("tabs.more", n=3) and not panel.footer.isHidden()
        urls = capture(page.open_url)
        panel.footer_action.emit()
        assert urls == [("https://asop.f919.org/dashboard/servers/g919/jobs",)]

    def test_more_from_several_servers_goes_to_the_dashboard(self, page):
        def two_servers(d):
            other = [dict(j, guildId="g2", webUrl="https://asop.f919.org/dashboard/servers/g2/jobs")
                     for j in d["open"]]
            d["open"] = d["open"] * 2 + other
        many = tab(mutate=two_servers)
        access = h.parse_me({"scopes": ACCOUNT["scopes"], "access": [
            {"guildId": g, "name": g, "tier": "viewer", "modules": {"jobs": True}}
            for g in ("g919", "g2")]})
        urls_by_panel = more_urls(many, access)
        assert urls_by_panel["open"] == ""
        page.set_web_url("https://asop.f919.org/dashboard")
        page.set_model(states(many, access=access), access, True, more_urls=urls_by_panel)
        urls = capture(page.open_url)
        page.panels["open"].footer_action.emit()
        assert urls == [("https://asop.f919.org/dashboard",)]

    def test_nothing_takes_the_keyboard(self, page):
        page.request_write("open", "take", tab().open[0])
        widgets = [page, *page.findChildren(QWidget)]
        assert all(w.focusPolicy() == Qt.FocusPolicy.NoFocus for w in widgets
                   if w.isVisibleTo(page) or w is page), [
            w for w in widgets if w.focusPolicy() != Qt.FocusPolicy.NoFocus]

    def test_retranslate(self, page):
        page.panels["open"].title.setText("x")
        page.retranslate_ui()
        assert page.panels["open"].title.text() == tr("tab_jobs.panel.open")


class TestStates:
    @pytest.mark.parametrize("kind, fetch, account, access", [
        (h.LOADING, t.TabFetch(), ACCOUNT, ACCESS),
        (h.ERROR, t.TabFetch(failed=True), ACCOUNT, ACCESS),
        (h.EXPIRED, t.TabFetch(expired=True), ACCOUNT, ACCESS),
        (h.SIGNED_OUT, t.TabFetch(), None, None),
        (h.NEEDS_SCOPE, t.TabFetch(missing_scope=True), ACCOUNT, ACCESS),
    ])
    def test_each_state_draws(self, page, kind, fetch, account, access):
        s = states(account=account, access=access, fetch=fetch)
        assert {x.kind for x in s.values()} == {kind}
        page.set_model(s, access, True)
        panel = page.panels["open"]
        if kind == h.LOADING:
            assert not panel.skeleton.isHidden()
        else:
            assert panel.state.kind == kind
        if kind == h.NEEDS_SCOPE:
            assert panel.state.title.text() == tr("tabs.needs_scope.jobs")

    def test_empty_lines_are_the_tabs_own(self, page):
        page.set_model(states(tab("all_empty")), ACCESS, True)
        for key in t.JOBS_PANELS:
            assert page.panels[key].state.title.text() == tr(f"tab_jobs.empty.{key}")

    @pytest.mark.parametrize("tier", ["t1", "t2"])
    def test_locked(self, page, tier):
        access = h.parse_me(json.loads((FIX / "home" / f"me_{tier}.json").read_text()))
        page.set_model(states(tab("all_empty"), access=access), access, True)
        # In no ASOP server (t1) still says so; only servers it can't see
        # (t2) is plainly empty, naming none (Ryan).
        assert page.panels["open"].state.kind == (h.LOCKED if tier == "t1" else h.EMPTY)

    def test_module_off_says_nothing_of_the_servers(self, page):
        off = h.parse_me({"access": [{"guildId": "g919", "name": "Fleet 919", "tier": "viewer",
                                      "modules": {"jobs": False}}]})
        page.set_model(states(tab("all_empty"), access=off), off, True)
        assert page.panels["open"].state.kind == h.EMPTY
        assert page.panels["open"].state.body.text() == ""

    def test_stale_and_offline(self, page):
        old = t.TabFetch(data=tab(), loaded_at=NOW - timedelta(seconds=600), failed=True)
        s = states(fetch=old)
        assert s["open"].kind == h.STALE and s["open"].offline
        page.set_model(s, ACCESS, True)
        assert page.panels["open"].rows  # the cached answer still shows


class TestWrites:
    def test_take_asks_first_naming_job_and_server(self, page):
        sent = capture(page.write_requested)
        row_of(page, "open", "Haul to Area18").activated.emit()
        assert sent == []
        confirm = page.confirm_row
        assert confirm is not None
        assert confirm.question.primary.text() == tr(
            "tab_jobs.confirm.take", title="Haul to Area18", server="Fleet 919")
        assert "Haul to Area18" in confirm.question.primary.text()
        assert "Fleet 919" in confirm.question.primary.text()
        assert confirm.confirm.text() == tr("tab_jobs.confirm.take_button")
        assert confirm.focusPolicy() == Qt.FocusPolicy.NoFocus and not confirm.hasFocus()

    def test_confirm_sends_with_a_fresh_key_each_time(self, page):
        sent = capture(page.write_requested)
        row_of(page, "open", "Haul to Area18").activated.emit()
        page.confirm_row.confirm.click()
        assert len(sent) == 1
        action, guild, job, key = sent[0]
        assert (action, guild, job) == ("take", "g919", "j1")
        assert re.fullmatch(r"[A-Za-z0-9-]{8,64}", key)
        assert page.busy and page.result_kind == "sending"
        # A second click while one is out does nothing.
        row_of(page, "open", "Quantanium run").activated.emit()
        assert page.confirm_row is None
        page.write_done("take", True, "7KQ2")
        row_of(page, "open", "Haul to Area18").activated.emit()
        page.confirm_row.confirm.click()
        assert len(sent) == 2 and sent[1][3] != key

    def test_cancel_sends_nothing(self, page):
        sent = capture(page.write_requested)
        row_of(page, "open", "Haul to Area18").activated.emit()
        page.confirm_row.cancel.click()
        assert sent == [] and page.confirm_row is None and not page.busy

    def test_lapse_sends_nothing(self, page):
        sent, cancelled = capture(page.write_requested), capture(page.write_cancelled)
        page.request_write("open", "take", tab().open[0])
        page.confirm_row._timer.timeout.emit()  # the 10 s lapse
        assert sent == [] and len(cancelled) == 1 and page.confirm_row is None
        assert tp.CONFIRM_LAPSE_MS == 10_000

    def test_enter_confirms_and_esc_cancels_only_on_the_row(self, page):
        sent = capture(page.write_requested)
        page.request_write("open", "take", tab().open[0])
        page.confirm_row.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                                                 Qt.KeyboardModifier.NoModifier))
        assert sent == []
        page.request_write("open", "take", tab().open[0])
        page.confirm_row.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                                 Qt.KeyboardModifier.NoModifier, "", True))
        assert sent == []  # a held key does nothing
        page.confirm_row.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                                 Qt.KeyboardModifier.NoModifier))
        assert len(sent) == 1

    def test_leave_asks_first(self, page):
        sent = capture(page.write_requested)
        row_of(page, "crewing", "Rescue beacon").activated.emit()
        assert page.confirm_row.question.primary.text() == tr(
            "tab_jobs.confirm.leave", title="Rescue beacon", server="Fleet 919")
        page.confirm_row.confirm.click()
        assert sent[0][:3] == ("leave", "g919", "j6")

    def test_no_take_without_can_take_and_no_leave_on_a_closed_job(self, page):
        j = tab()
        page.request_write("open", "take", j.open[2])        # canTake false
        page.request_write("crewing", "leave", j.crewing[1])  # DONE
        assert page.confirm_row is None

    def test_a_row_without_a_write_opens_the_job(self, page):
        urls = capture(page.open_url)
        row_of(page, "posted", "Escort my Hull C").activated.emit()
        assert urls == [("https://asop.f919.org/dashboard/servers/g919/jobs",)]
        assert page.confirm_row is None

    def test_scope_missing_names_it_and_drops_the_actions(self, page):
        page.set_model(states(), ACCESS, can_write=False, scope_missing=True)
        sent, asked = capture(page.write_requested), capture(page.action_requested)
        urls = capture(page.open_url)
        haul = row_of(page, "open", "Haul to Area18")
        assert badges(haul) == ["1/3"]
        assert tr("tab_jobs.badge.leave") not in badges(row_of(page, "crewing", "Rescue beacon"))
        haul.activated.emit()
        assert sent == [] and page.confirm_row is None and urls  # opens the website
        assert page.scope_row.primary.text() == tr("tab_jobs.needs_write_scope")
        assert tr("tab_jobs.needs_write_scope") == "Sign in again to take jobs from the overlay"
        page.scope_row.activated.emit()
        assert asked[-1] == ("open", tp.ACT_SIGN_IN_AGAIN)
        # Asked directly (never from a row then), it still names it.
        page.request_write("open", "take", tab().open[0])
        assert page.result_row.primary.text() == tr("tab_jobs.needs_write_scope")
        page.set_model(states(), ACCESS, True)
        assert page.scope_row is None

    def test_writes_off_drops_the_actions_quietly(self, page):
        page.set_model(states(), ACCESS, can_write=False)
        assert page.scope_row is None
        assert badges(row_of(page, "open", "Haul to Area18")) == ["1/3"]

    def test_an_unchanged_model_moves_only_the_freshness_line(self, page):
        before = page.redraws
        rows = list(page.panels["open"].rows)
        later = t.TabFetch(data=tab(), loaded_at=NOW)
        s = states(fetch=later)
        s = {k: h.PanelState(**{**v.__dict__, "age_s": 90}) for k, v in s.items()}
        assert page.set_model(s, ACCESS, True) is False
        assert page.redraws == before and page.panels["open"].rows == rows
        assert page.panels["open"].freshness.text()
        changed = tab(mutate=lambda d: d["open"][0].update(taken=2))
        assert page.set_model(states(changed), ACCESS, True) is True
        assert page.redraws == before + 1

    def test_success_shows_the_audit_ref(self, page):
        page.request_write("open", "take", tab().open[0])
        page.confirm_row.confirm.click()
        page.write_done("take", True, "7KQ2")
        assert page.result_row.primary.text() == "Taken. Ref 7KQ2"
        assert page.result_row.glyph.text() == tp.RESULT_GLYPH["ok"] and not page.busy
        page.write_done("leave", True, "9QX4")
        assert page.result_row.primary.text() == "Left. Ref 9QX4"

    @pytest.mark.parametrize("word", ["job_full", "already_taken", "not_on_crew", "gone",
                                      "rate_limited", "not_enabled", "bad_request",
                                      "offline", "failed", "expired"])
    def test_refusals_in_words(self, page, word):
        page.write_done("take", False, word)
        text = page.result_row.primary.text()
        assert text == tr(f"tab_jobs.refused.{word}") and not text.startswith("tab_jobs.")
        assert page.result_row.glyph.text() == tp.RESULT_GLYPH["refused"]

    def test_offline_says_it_is_checking(self, page):
        page.write_done("take", False, "offline")
        assert page.result_row.primary.text() == "Can't reach ASOP. Checking again…"

    def test_bad_request_shows_asops_words(self, page):
        # ASOP PR #139: an Idempotency-Key reused for another change.
        words = "That Idempotency-Key was used for a different change."
        page.write_done("take", False, "bad_request", words)
        assert page.result_row.primary.text() == words
        page.write_done("take", False, "bad_request", "")
        assert page.result_row.primary.text() == tr("tab_jobs.refused.bad_request")

    def test_a_4xx_without_a_code_shows_asops_words(self, page):
        page.write_done("take", False, t.JOB_REFUSED_SERVER, "That's your own job.")
        assert page.result_row.primary.text() == "That's your own job."
        page.write_done("take", False, t.JOB_REFUSED_SERVER, "")
        assert page.result_row.primary.text() == tr("tab_jobs.refused.failed")

    def test_expired_offers_sign_in(self, page):
        asked = capture(page.action_requested)
        page.write_done("take", False, "expired")
        assert page.result_row.primary.text() == tr("tab_jobs.refused.expired")
        assert page.result_row.primary.text() != tr("tab_jobs.refused.failed")
        page.result_row.activated.emit()
        assert asked[-1] == ("open", tp.ACT_SIGN_IN)

    def test_a_refused_scope_turns_writes_off(self, page):
        page.write_done("take", False, "missing_scope")
        assert not page.can_write
        assert page.result_row.primary.text() == tr("tab_jobs.refused.missing_scope")

    def test_the_result_line_goes(self, page):
        page.write_done("take", True, "7KQ2")
        page._result_timer.timeout.emit()
        assert page.result_row is None and tp.RESULT_MS > 0

    def test_hiding_the_tab_drops_the_confirm(self, page):
        page.show()
        cancelled = capture(page.write_cancelled)
        page.request_write("open", "take", tab().open[0])
        page.hide()
        assert page.confirm_row is None and len(cancelled) == 1


# ── JobsFeed ─────────────────────────────────────────────────────────────────


class FakeWorker(QObject):
    finished = pyqtSignal(str, object)
    made: list = []

    def __init__(self, token):
        super().__init__()
        self.args, self.started = (token,), False
        FakeWorker.made.append(self)

    def start(self):
        self.started = True

    def wait(self, *_):
        return True


class FakeWriter(QObject):
    finished = pyqtSignal(bool, str, object)
    made: list = []

    def __init__(self, token, action, guild, job, key):
        super().__init__()
        self.args, self.started = (token, action, guild, job, key), False
        FakeWriter.made.append(self)

    def start(self):
        self.started = True

    def wait(self, *_):
        return True


class Usage:
    def __init__(self):
        self.writes = []

    def write(self, action, result):
        self.writes.append((action, result))


class Window(QObject):
    def __init__(self):
        super().__init__()
        self._asop_account = dict(ACCOUNT)
        self.reaped, self.signed_out, self.sessions, self.sign_ins = [], 0, [], 0
        self._sco_overlay = None

    def _reap_worker(self, w):
        self.reaped.append(w)

    def _asop_signed_out_remotely(self):
        self.signed_out += 1
        self._asop_account = None

    def _on_session_changed(self, reason=""):
        self.sessions.append(reason)

    def _on_asop_sign_in(self):
        self.sign_ins += 1


@pytest.fixture
def feed(qapp):
    FakeWorker.made, FakeWriter.made = [], []
    w = Window()
    f = tj.JobsFeed(w, fetch_worker=FakeWorker, write_worker=FakeWriter, access=lambda: ACCESS)
    p = tj.JobsPage()
    f.register(p)
    p.show()
    f._sync_timer()
    yield f, p, w
    f.stop_for_close()
    p.deleteLater()


class TestFeed:
    def test_reads_when_shown_then_draws(self, feed):
        f, p, _w = feed
        assert FakeWorker.made and FakeWorker.made[0].started
        assert p.panels["open"].skeleton.isVisibleTo(p.panels["open"])
        FakeWorker.made[0].finished.emit(t.OK, tab())
        assert p.panels["open"].rows[0].primary.text() == "Haul to Area18"
        assert p.web_url and not p.open_asop.isHidden()

    def test_polls_every_120s_only_while_shown(self, feed, monkeypatch):
        f, p, _w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        clock = {"now": f.fetch.loaded_at + timedelta(seconds=60)}
        monkeypatch.setattr(asop_events.CLOCK, "now", lambda: clock["now"])
        f._tick()
        assert len(FakeWorker.made) == 1
        clock["now"] += timedelta(seconds=60)
        f._tick()
        assert len(FakeWorker.made) == 2
        assert f._timer.interval() == tj.TICK_MS
        FakeWorker.made[1].finished.emit(t.OK, tab())
        p.hide()
        clock["now"] += timedelta(seconds=600)
        f._tick()
        assert len(FakeWorker.made) == 2 and not f._timer.isActive()

    def test_write_then_refetch_and_audit_ref(self, feed):
        f, p, w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        usage = Usage()
        w._sco_overlay = type("O", (), {"usage": usage, "drawer": None})()
        row_of(p, "open", "Haul to Area18").activated.emit()
        p.confirm_row.confirm.click()
        writer = FakeWriter.made[0]
        assert writer.started and writer.args[:4] == ("asopd_x", "take", "g919", "j1")
        assert writer.args[4] == p.last_key
        job = t._job(JOBS["take_ok"]["body"]["data"]["job"])
        assert job is not None and job.mine == "crew"
        writer.finished.emit(True, "7KQ2", job)
        assert p.result_row.primary.text() == "Taken. Ref 7KQ2"
        assert len(FakeWorker.made) == 2 and FakeWorker.made[1].started  # refetch
        # The answer's job row shows at once, before the read answers.
        assert f.fetch.data.crewing[0] == job
        assert "j1" not in [j.id for j in f.fetch.data.open]
        assert row_of(p, "crewing", "Haul to Area18")
        assert usage.writes == [("job_take", "ok")]
        assert writer in w.reaped

    def test_refusal_then_refetch(self, feed):
        f, p, _w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        row_of(p, "open", "Haul to Area18").activated.emit()
        p.confirm_row.confirm.click()
        FakeWriter.made[0].finished.emit(False, "job_full", "This job already has its crew.")
        assert p.result_row.primary.text() == tr("tab_jobs.refused.job_full")
        assert FakeWorker.made[-1].started and len(FakeWorker.made) == 2

    def test_missing_write_scope_holds_until_a_new_sign_in(self, feed):
        f, p, w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        row_of(p, "open", "Haul to Area18").activated.emit()
        p.confirm_row.confirm.click()
        FakeWriter.made[0].finished.emit(False, "missing_scope", "")
        FakeWorker.made[-1].finished.emit(t.OK, tab())
        assert not p.can_write
        w._asop_account = dict(ACCOUNT, token="asopd_new")
        f.refresh()
        assert p.can_write

    def test_no_write_scope_in_the_sign_in(self, feed):
        f, p, w = feed
        w._asop_account = dict(ACCOUNT, scopes=SCOPES + ["jobs:read"])
        f.refresh()
        FakeWorker.made[-1].finished.emit(t.OK, tab())
        row_of(p, "open", "Haul to Area18").activated.emit()
        assert p.confirm_row is None and FakeWriter.made == []
        assert p.scope_row.primary.text() == "Sign in again to take jobs from the overlay"
        p.scope_row.activated.emit()
        assert w.sessions and w.sessions[-1]

    def test_401_signs_out(self, feed):
        f, _p, w = feed
        FakeWorker.made[0].finished.emit(t.SIGNED_OUT_OUTCOME, None)
        assert w.signed_out == 1

    def test_a_write_401_signs_out(self, feed):
        f, p, w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        p.request_write("open", "take", tab().open[0])
        p.confirm_row.confirm.click()
        FakeWriter.made[0].finished.emit(False, "expired", "")
        assert w.signed_out == 1 and not p.busy
        assert p.result_row.primary.text() == tr("tab_jobs.refused.expired")

    def test_not_enabled_hides_the_section_until_a_new_token(self, feed, monkeypatch):
        f, p, w = feed

        class Drawer:
            def __init__(self):
                self.off = set()

            def set_tab_server_off(self, tab, off):
                (self.off.add if off else self.off.discard)(tab)

        drawer = Drawer()
        w._sco_overlay = type("O", (), {"usage": None, "drawer": drawer})()
        FakeWorker.made[0].finished.emit(t.NOT_ENABLED, None)
        assert drawer.off == {"jobs"} and not t.tab_visible("jobs", f.fetch)
        p.hide()  # the drawer hid the section
        f._sync_timer()
        # One single shot at the /me interval, no 5 s ticks and no redraws.
        assert f._timer.isActive() and f._timer.isSingleShot()
        assert f._timer.interval() == h.POLL_S["me"] * 1000
        drawn = p.redraws
        clock = {"now": f.fetch.tried_at + timedelta(seconds=h.POLL_S["me"])}
        monkeypatch.setattr(asop_events.CLOCK, "now", lambda: clock["now"])
        f._tick()
        assert len(FakeWorker.made) == 2 and p.redraws == drawn
        FakeWorker.made[1].finished.emit(t.NOT_ENABLED, None)
        assert drawer.off == {"jobs"} and f._timer.isSingleShot()
        # A new sign-in: the section comes back and polling resumes.
        w._asop_account = dict(ACCOUNT, token="asopd_new")
        f.refresh()
        assert drawer.off == set() and not f.fetch.not_enabled
        p.show()
        f._sync_timer()
        assert f._timer.isActive() and not f._timer.isSingleShot()
        assert f._timer.interval() == tj.TICK_MS
        assert FakeWorker.made[-1].started and FakeWorker.made[-1].args == ("asopd_new",)

    def test_not_enabled_then_on_again_shows_it(self, feed):
        f, _p, w = feed
        drawer = type("D", (), {"calls": [], "set_tab_server_off":
                                lambda self, tab, off: self.calls.append((tab, off))})()
        w._sco_overlay = type("O", (), {"usage": None, "drawer": drawer})()
        FakeWorker.made[0].finished.emit(t.NOT_ENABLED, None)
        f._start()
        FakeWorker.made[-1].finished.emit(t.OK, tab())
        assert drawer.calls[-1] == ("jobs", False) and ("jobs", True) in drawer.calls

    def test_a_401_shows_a_switched_off_tab_again(self, feed):
        f, _p, w = feed
        drawer = type("D", (), {"calls": [], "set_tab_server_off":
                                lambda self, tab, off: self.calls.append((tab, off))})()
        w._sco_overlay = type("O", (), {"usage": None, "drawer": drawer})()
        FakeWorker.made[0].finished.emit(t.NOT_ENABLED, None)
        f._start()
        FakeWorker.made[-1].finished.emit(t.SIGNED_OUT_OUTCOME, None)
        assert drawer.calls[-1] == ("jobs", False) and w.signed_out == 1

    def test_a_tick_redraws_only_on_a_change(self, feed, monkeypatch):
        f, p, _w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        drawn = p.redraws
        clock = {"now": f.fetch.loaded_at + timedelta(seconds=30)}
        monkeypatch.setattr(asop_events.CLOCK, "now", lambda: clock["now"])
        f._tick()
        clock["now"] += timedelta(seconds=30)
        f._tick()
        assert p.redraws == drawn

    def test_a_read_asked_during_a_read_is_not_dropped(self, feed):
        f, _p, _w = feed
        f._start()  # one is running already
        assert len(FakeWorker.made) == 1 and f.read_again
        FakeWorker.made[0].finished.emit(t.OK, tab())
        assert len(FakeWorker.made) == 2 and FakeWorker.made[1].started
        FakeWorker.made[1].finished.emit(t.OK, tab())
        assert len(FakeWorker.made) == 2 and not f.read_again

    def test_a_write_offline_reads_at_once(self, feed):
        f, p, _w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        p.request_write("open", "take", tab().open[0])
        p.confirm_row.confirm.click()
        FakeWriter.made[0].finished.emit(False, "offline", "")
        assert p.result_row.primary.text() == "Can't reach ASOP. Checking again…"
        assert len(FakeWorker.made) == 2 and FakeWorker.made[1].started

    def test_writes_off_drops_the_actions_until_the_me_interval(self, feed, monkeypatch):
        f, p, w = feed
        FakeWorker.made[0].finished.emit(t.OK, tab())
        p.request_write("open", "take", tab().open[0])
        p.confirm_row.confirm.click()
        FakeWriter.made[0].finished.emit(False, "not_enabled", "")
        FakeWorker.made[-1].finished.emit(t.OK, tab())
        assert not p.can_write and p.scope_row is None
        assert badges(row_of(p, "open", "Haul to Area18")) == ["1/3"]
        clock = {"now": asop_events.CLOCK.now() + timedelta(seconds=h.POLL_S["me"])}
        monkeypatch.setattr(asop_events.CLOCK, "now", lambda: clock["now"])
        f.refresh()
        assert p.can_write
        # A new sign-in clears it too.
        f.writes_off_at = clock["now"]
        f.refresh()
        assert not p.can_write
        w._asop_account = dict(ACCOUNT, token="asopd_new")
        f.refresh()
        assert p.can_write

    def test_actions(self, feed, monkeypatch):
        f, _p, w = feed
        opened = []
        monkeypatch.setattr("src.gui.asop_web_open.QDesktopServices.openUrl", lambda u: opened.append(u.toString()))
        f.on_action("open", tp.ACT_SIGN_IN)
        f.on_action("open", tp.ACT_OPEN_SERVER + "g919")
        assert w.sign_ins == 1 and opened[-1].endswith("/servers/g919/jobs")
        FakeWorker.made[0].finished.emit(t.OK, tab())
        f.on_action("open", tp.ACT_RETRY)
        assert len(FakeWorker.made) == 2

    def test_close_stops(self, feed):
        f, _p, _w = feed
        f.stop_for_close()
        f.refresh(fetch=True)
        assert not f._timer.isActive() and len(FakeWorker.made) == 1


class TestNoWriteFromAHotkey:
    def test_the_tab_hotkey_opens_jobs_and_writes_nothing(self, qapp):
        from src.gui.sco_overlay import ScoOverlay
        overlay = ScoOverlay()
        overlay.set_reader(None)
        page = overlay.drawer.jobs_page
        page.set_model(states(), ACCESS, True)
        sent = capture(page.write_requested)
        overlay.drawer.show()
        assert "jobs" in overlay.drawer.shown_sections()
        overlay.toggle_tab("jobs")
        assert overlay.drawer.open_section_name() == "jobs"
        assert page.confirm_row is None and sent == []
        overlay.toggle_tab("jobs")
        assert sent == []
        overlay.drawer.hide()
        overlay.deleteLater()

    def test_the_drawer_page_never_takes_focus(self, qapp):
        from src.gui.sco_overlay import ScoOverlay
        overlay = ScoOverlay()
        page = overlay.drawer.jobs_page
        assert page.focusPolicy() == Qt.FocusPolicy.NoFocus
        assert all(w.focusPolicy() == Qt.FocusPolicy.NoFocus
                   for w in page.findChildren(QWidget))
        overlay.deleteLater()

    def test_writes_go_only_through_write_confirmed(self):
        src = Path(tj.__file__).read_text(encoding="utf-8")
        assert src.count("self.write_requested.emit(") == 1
        body = src.split("def _on_confirmed", 1)[1].split("def ", 1)[0]
        assert "write_requested.emit" in body


class TestRealDrawer:
    def test_not_enabled_hides_jobs_and_a_new_token_brings_it_back(self, qapp):
        from src.gui.sco_overlay import ScoOverlay
        FakeWorker.made, FakeWriter.made = [], []
        overlay = ScoOverlay()
        w = Window()
        w._sco_overlay = overlay
        f = tj.JobsFeed(w, fetch_worker=FakeWorker, write_worker=FakeWriter,
                        access=lambda: ACCESS)
        f.register(overlay.drawer.jobs_page)
        overlay.drawer.set_sections(["home", "events", "jobs"])
        f._start()
        FakeWorker.made[-1].finished.emit(t.NOT_ENABLED, None)
        assert "jobs" not in overlay.drawer.shown_sections()
        overlay.drawer.set_sections(["home", "events", "jobs"])  # settings can't undo it
        assert "jobs" not in overlay.drawer.shown_sections()
        w._asop_account = dict(ACCOUNT, token="asopd_new")
        f.refresh()
        assert "jobs" in overlay.drawer.shown_sections()
        f.stop_for_close()
        overlay.deleteLater()
