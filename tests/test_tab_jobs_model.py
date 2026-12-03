"""The Jobs tab's Qt-free part (src/utils/asop_tabs.py ``parse_jobs_tab`` and
``jobs_*``, docs/overlay-tabs/spec.md §1 Jobs, §3 W1, §4): the parser against
the contract's examples, panel rows and their order, every §4 state from
fixtures, the W1 client (path, Idempotency-Key, auditRef) and the refusal
words."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest

from src.utils import asop_home as h, asop_tabs as t
from src.utils.asop_link import AsopError, AsopSignedOut

pytestmark = pytest.mark.unit

FIX = Path(__file__).parent / "fixtures" / "asop"
JOBS = json.loads((FIX / "tabs" / "jobs.json").read_text(encoding="utf-8"))
SERVER = json.loads((FIX / "tabs" / "server" / "jobs.json").read_text(encoding="utf-8"))
SCOPES = json.loads((FIX / "home" / "me_t5.json").read_text())["scopes"]
ACCOUNT = {"token": "asopd_x", "username": "ryan", "discordId": "100000000000000001",
           "scopes": SCOPES + ["jobs:read", "jobs:write"]}


def data(name="posted_and_crewing"):
    return JOBS[name]["body"]["data"]


def tab(name="posted_and_crewing"):
    return t.parse_jobs_tab(data(name))


NOW = tab().server_now


def me(tier="viewer", jobs=True, guild="g919"):
    """/me with the fixtures' server (g919, Fleet 919) at *tier*."""
    return h.parse_me({"scopes": ACCOUNT["scopes"], "access": [
        {"guildId": guild, "name": "Fleet 919", "tag": "F919", "tier": tier,
         "modules": {"events": True, "loot": True, "jobs": jobs}}]})


def home_me(tier):
    return h.parse_me(json.loads((FIX / "home" / f"me_{tier}.json").read_text()))


def fetched(name="posted_and_crewing", age=0, **kw):
    return t.TabFetch(data=tab(name), loaded_at=NOW - timedelta(seconds=age), **kw)


def state(panel, fetch, access=None, account=ACCOUNT):
    rows = t.jobs_rows(fetch.data, panel, access)
    data_ = fetch.data
    return t.tab_panel_state(
        "jobs", account=account, access=access, fetch=fetch, rows=rows, now=NOW, panel=panel,
        hidden_by_server=data_.hidden_guilds if data_ else 0,
        unavailable_by_server=bool(data_ and data_.servers_unavailable))


class TestParser:
    def test_the_contract_example_parses(self):
        j = tab()
        assert j.server_now is not None
        assert [x.id for x in j.open] == ["j1", "j2", "j3"]
        assert [x.id for x in j.posted] == ["j4", "j5"]
        assert [x.id for x in j.crewing] == ["j6", "j7"]
        first = j.open[0]
        assert (first.title, first.reward, first.location, first.slots, first.taken,
                first.can_take, first.kind, first.guild_tag) == (
            "Haul to Area18", "25k aUEC", "Area18", 3, 1, True, "HAULING", "F919")
        assert first.web_url == "https://asop.f919.org/dashboard/servers/g919/jobs"
        assert [p.username for p in j.posted[0].crew] == ["Ava", "Cy"]

    def test_the_servers_example_parses(self):
        j = t.parse_jobs_tab(SERVER["data"])
        assert j.server_now is not None and j.hidden_guilds == 1
        assert j.posted[0].reward == "" and j.posted[0].location == ""
        # Only ASOP's own links are kept (asop_events._url); others are dropped.
        assert j.open[0].web_url == ""

    def test_empty(self):
        j = tab("all_empty")
        assert (j.open, j.posted, j.crewing, j.hidden_guilds) == ((), (), (), 2)

    @pytest.mark.parametrize("bad", [None, [], {}, {"serverNow": "nope"}])
    def test_not_an_answer(self, bad):
        assert t.parse_jobs_tab(bad) is None

    def test_malformed_rows_are_left_out(self):
        d = json.loads(json.dumps(data()))
        del d["open"][0]["title"]
        d["open"][1]["slots"] = 0
        d["open"][2]["kind"] = "PIRACY"  # unknown kind reads as OTHER
        d["posted"] = "x"
        j = t.parse_jobs_tab(d)
        assert [x.id for x in j.open] == ["j3"] and j.open[0].kind == "OTHER"
        assert j.posted == ()

    def test_take_only_when_open_and_can_take(self):
        d = json.loads(json.dumps(data()))
        d["open"][0]["status"] = "DONE"
        assert not t.parse_jobs_tab(d).open[0].can_take

    def test_registered_parser_is_this_one(self):
        assert t.TABS["jobs"].parse(data()) == tab()


class TestRows:
    def test_panels_are_in_the_spec_order(self):
        assert t.JOBS_PANELS == ("open", "posted", "crewing")

    def test_open_lists_only_what_i_can_take(self):
        assert [j.id for j in t.jobs_rows(tab(), "open", me())] == ["j1", "j2"]  # not j3
        d = json.loads(json.dumps(data()))
        d["open"][0]["canTake"] = False
        rows = t.jobs_rows(t.parse_jobs_tab(d), "open", me())
        assert [j.id for j in rows] == ["j2"]

    def test_the_top_answer_is_the_first_takeable_job(self):
        assert t.jobs_rows(tab(), "open", me())[0].title == "Haul to Area18"

    def test_open_rows_follow_the_tiers(self):
        assert t.jobs_rows(tab(), "open", me("member")) == []
        assert t.jobs_rows(tab(), "open", me(jobs=False)) == []
        assert t.jobs_rows(tab(), "open", me(guild="other")) == []
        # Discord did not list every server: ASOP's rows stand.
        busy = h.Access(me(guild="other").servers, servers_unavailable=True)
        assert len(t.jobs_rows(tab(), "open", busy)) == 2

    def test_own_rows_open_first(self):
        d = json.loads(json.dumps(data()))
        d["posted"].reverse()
        assert [j.id for j in t.jobs_rows(t.parse_jobs_tab(d), "posted", me())] == ["j4", "j5"]
        assert [j.id for j in t.jobs_rows(tab(), "crewing", me("member"))] == ["j6", "j7"]

    def test_fill_and_status_are_words(self):
        j = tab()
        assert t.jobs_fill(j.open[0]) == "1/3"
        assert (t.jobs_fill(j.posted[0]), t.jobs_status_key(j.posted[0])) == ("2/2", "full")
        assert t.jobs_status_key(j.open[0]) == "open"
        assert t.jobs_status_key(j.posted[1]) == "expired"
        assert t.jobs_status_key(j.crewing[1]) == "done"

    def test_leave_only_on_an_open_job_i_crew(self):
        j = tab()
        assert t.jobs_can_leave(j.crewing[0]) and not t.jobs_can_leave(j.crewing[1])
        assert not t.jobs_can_leave(j.open[0])

    def test_every_kind_has_a_text_glyph(self):
        from src.gui.ui import tokens
        glyphs = {k: tokens.GLYPH[f"job_{k.lower()}"] for k in t.JOB_KINDS}
        # One plain character each, never from an emoji block or with an
        # emoji presentation (✚ U+271A was dropped for that reason).
        assert all(len(g) == 1 and ord(g) < 0x2700 for g in glyphs.values()), glyphs
        assert len(set(glyphs.values())) == len(glyphs)
        assert tokens.GLYPH["ok"] == "✓"

    def test_more_goes_to_the_one_server_else_the_dashboard(self):
        rows = t.jobs_rows(tab(), "open", me())
        assert t.jobs_more_url(rows) == "https://asop.f919.org/dashboard/servers/g919/jobs"
        d = json.loads(json.dumps(data()))
        d["open"][1]["guildId"] = "g2"
        assert t.jobs_more_url(t.parse_jobs_tab(d).open) == ""
        assert t.jobs_more_url([]) == ""

    def test_a_write_answer_moves_the_job(self):
        took = t._job(JOBS["take_ok"]["body"]["data"]["job"])
        after = t.jobs_apply(tab(), took)
        assert after.crewing[0] == took and "j1" not in [j.id for j in after.open]
        left = t._job(JOBS["leave_ok"]["body"]["data"]["job"])
        after = t.jobs_apply(tab(), left)
        assert "j6" not in [j.id for j in after.crewing]
        assert after.open[0] == left  # takeable again
        assert t.jobs_apply(None, took) is None and t.jobs_apply(tab(), None) == tab()


class TestStates:
    """Every §4 state from fixtures (redesign §5 vocabulary)."""

    def test_ready(self):
        s = state("open", fetched(), me())
        assert s.kind == h.READY and s.rows[0].title == "Haul to Area18"

    def test_loading(self):
        assert state("open", t.TabFetch(in_flight=True), me()).kind == h.LOADING

    def test_empty_with_hidden_servers(self):
        s = state("open", fetched("all_empty"), me())
        assert s.kind == h.EMPTY and s.hidden == 2

    def test_error(self):
        assert state("posted", t.TabFetch(failed=True), me()).kind == h.ERROR

    def test_stale_at_ten_minutes(self):
        assert state("posted", fetched(age=599), me()).kind == h.READY
        assert state("posted", fetched(age=600), me()).kind == h.STALE

    def test_offline_keeps_the_cached_answer(self):
        s = state("posted", fetched(age=30, failed=True), me())
        assert s.kind == h.STALE and s.offline and s.rows

    def test_expired(self):
        assert state("open", t.TabFetch(expired=True), me()).kind == h.EXPIRED

    def test_signed_out(self):
        assert state("open", t.TabFetch(), None, account=None).kind == h.SIGNED_OUT

    def test_needs_scope(self):
        no_jobs = dict(ACCOUNT, scopes=SCOPES)
        assert state("open", fetched(), me(), account=no_jobs).kind == h.NEEDS_SCOPE
        assert state("open", fetched(missing_scope=True), me()).kind == h.NEEDS_SCOPE

    @pytest.mark.parametrize("tier", ["t1", "t2"])
    def test_locked_for_t1_and_t2(self, tier):
        s = state("open", fetched("all_empty"), home_me(tier))
        assert s.kind == h.LOCKED
        if tier == "t1":
            assert s.outsider
        else:
            assert s.locked and s.locked[0].name

    def test_module_off_everywhere(self):
        s = state("open", fetched("all_empty"), me(jobs=False))
        assert s.kind == h.EMPTY and s.hidden == 2

    def test_not_enabled_hides_the_tab(self):
        f = t.record(t.TabFetch(), t.NOT_ENABLED)
        assert not t.tab_visible("jobs", f)
        exc = AsopError(404, "off", "not_enabled")
        assert t.outcome_of(exc) == t.NOT_ENABLED

    def test_three_rows_then_more(self):
        d = json.loads(json.dumps(data()))
        d["open"] = d["open"] * 3  # 6 takeable (j3 never counts)
        f = t.TabFetch(data=t.parse_jobs_tab(d), loaded_at=NOW)
        s = state("open", f, me())
        assert len(s.rows) == 3 and s.more == 3

    def test_polling_is_120s(self):
        assert t.poll_s("jobs") == 120
        f = fetched()
        assert not t.tab_due("jobs", f, NOW + timedelta(seconds=110), visible=True)
        assert t.tab_due("jobs", f, NOW + timedelta(seconds=120), visible=True)
        assert not t.tab_due("jobs", f, NOW + timedelta(seconds=500), visible=False)


class FakeRequest:
    def __init__(self, answer=None, exc=None):
        self.calls, self.answer, self.exc = [], answer, exc

    def __call__(self, method, path, token=None, body=None, headers=None, **_):
        self.calls.append((method, path, token, body, headers))
        if self.exc is not None:
            raise self.exc
        return self.answer


class TestWrite:
    def test_paths(self):
        assert t.jobs_write_path("take", "g919", "j1") == "/guilds/g919/jobs/j1/take"
        assert t.jobs_write_path("leave", "g 1", "a/b") == "/guilds/g%201/jobs/a%2Fb/leave"
        with pytest.raises(AssertionError):
            t.jobs_write_path("close", "g", "j")

    @pytest.mark.parametrize("example, action, ref", [
        ("take_ok", "take", "cmiq7kq2x0001s60h3d9f2a1b"),
        ("leave_ok", "leave", "cmiq9qx4z0002s60h8b1c4e7d")])
    def test_sends_the_key_and_reads_the_audit_ref(self, example, action, ref):
        req = FakeRequest(JOBS[example]["body"]["data"])
        key = t.new_idempotency_key()
        got, job = t.jobs_write(action, "g919", "j1", "asopd_x", key, req)
        assert got == ref and job is not None
        method, path, token, body, headers = req.calls[0]
        assert (method, path, token, body) == ("POST", f"/guilds/g919/jobs/j1/{action}",
                                               "asopd_x", None)
        assert headers == {"Idempotency-Key": key}
        assert re.fullmatch(r"[A-Za-z0-9-]{8,64}", key)

    def test_an_answer_without_audit_ref_is_refused(self):
        with pytest.raises(ValueError):
            t.jobs_write("take", "g", "j", "tok", "k" * 8, FakeRequest({"serverNow": "x"}))

    @pytest.mark.parametrize("example, word", [
        ("take_full", "job_full"), ("take_already_taken", "already_taken"),
        ("take_gone", "gone"), ("take_rate_limited", "rate_limited"),
        ("take_missing_scope", "missing_scope"), ("leave_not_on_crew", "not_on_crew"),
        ("take_not_found", "gone"), ("take_writes_off", "not_enabled")])
    def test_refusal_codes_map_to_words(self, example, word):
        body = JOBS[example]["body"]
        exc = AsopError(JOBS[example]["status"], body["error"], body["code"])
        req = FakeRequest(exc=exc)
        with pytest.raises(AsopError) as raised:
            t.jobs_write("take", "g", "j", "tok", "k" * 8, req)
        assert t.jobs_refusal(raised.value) == word

    def test_other_failures(self):
        assert t.jobs_refusal(AsopError(0, "no network")) == "offline"
        assert t.jobs_refusal(AsopError(500, "boom")) == "failed"
        assert t.jobs_refusal(ValueError("x")) == "failed"
        assert t.jobs_refusal(AsopError(403, "HTTP 403")) == "failed"  # no body
        assert t.jobs_refusal(AsopSignedOut(401, "Unauthorized")) == "expired"

    @pytest.mark.parametrize("example, words", [
        ("take_forbidden", "Forbidden"),
        ("take_board_off", "The job board is switched off in this server."),
        ("take_own", "That's your own job."),
        ("take_busy", "That request is still being handled. Try again in a moment.")])
    def test_a_4xx_without_a_code_shows_asops_words(self, example, words):
        body = JOBS[example]["body"]
        assert "code" not in body and 400 <= JOBS[example]["status"] < 500
        exc = AsopError(JOBS[example]["status"], body["error"], body.get("code", ""))
        assert t.jobs_refusal(exc) == t.JOB_REFUSED_SERVER
        assert t.jobs_refusal_text(exc) == words

    def test_a_5xx_says_failed(self):
        body = JOBS["_take_server_error"]["body"]
        exc = AsopError(JOBS["_take_server_error"]["status"], body["error"])
        assert t.jobs_refusal(exc) == "failed"

    def test_asops_words_are_redacted_and_trimmed(self):
        exc = AsopError(409, "Token asopd_" + "a" * 40 + " is\n bad " + "x" * 200)
        text = t.jobs_refusal_text(exc)
        assert "asopd_[hidden]" in text and "a" * 40 not in text
        assert "\n" not in text and len(text) <= t.JOB_TEXT_MAX and text.endswith("…")

    def test_every_refusal_word_has_english_text(self):
        from src.utils.i18n import tr
        for word in set(t.JOB_REFUSALS.values()) | {"offline", "failed", "expired"}:
            key = f"tab_jobs.refused.{word}"
            assert tr(key) != key, word

    def test_write_scope(self):
        assert t.jobs_can_write(ACCOUNT)
        assert not t.jobs_can_write(dict(ACCOUNT, scopes=["jobs:read"]))
        assert t.WRITE_SCOPE["jobs"] == "jobs:write"
