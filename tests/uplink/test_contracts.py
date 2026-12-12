"""The contracts module: Toad Uplink's Game.log contracts reader, its page model and sink."""

import re

import pytest

from src.uplink import contracts as ct
from src.uplink.contracts import LINE_PATTERN, ContractBook, Contracts
from src.uplink.modules import BY_KEY
from src.uplink.module_gates import PAGE_MODULES
from src.uplink.page_models import contracts as cm

MID = "9a44f2c1-1111-2222-3333-444455556666"
MID2 = "1b2c3d4e-aaaa-bbbb-cccc-ddddeeeeffff"
OBJ1 = "724c0000-0000-0000-0000-000000000001"
OBJ2 = "724c0000-0000-0000-0000-000000000002"
NONE = "00000000-0000-0000-0000-000000000000"


def _note(ts, text, mid=MID, oid="", n=1):
    return (
        f"<2026-12-12T{ts}.123Z> [Notice] <SHUDEvent_OnNotification> Added notification "
        f'"{text}: " [{n}] to queue. New queue size: 2, MissionId: [{mid}], ObjectiveId: [{oid}] '
        "[Team_CoreGameplayFeatures][Missions][Comms]"
    )


def _line(ts, text):
    return f"<2026-12-12T{ts}.456Z> [Notice] {text} [Team_CoreGameplayFeatures]"


ACCEPT = _note(
    "20:00:00",
    "Contract Accepted:  [ICC] Settle a Score <EM4>[BP]</EM4> <EM4>[1,500 Rep]</EM4>",
)
COMMS = _line(
    "20:00:01",
    "<CommsNotifications> SendCommsNotification +Missions.CommsNotifications.MissionAccept,"
    "Missions.MissionType.DefendShip,Missions.Organization.FoxwellEnforcement,"
    f"Missions.Organization.FoxwellEnforcement.Walton - [12345] - Mission: [{MID}], Player: Pilot",
)
STEP1 = _note("20:00:02", "New Objective: Go to Asteroid Mining Base", oid=OBJ1)
STEP1_DONE = _note(
    "20:05:00", "Objective Complete: Go to Asteroid Mining Base", oid=OBJ1
)
STEP2 = _note("20:05:01", "New Objective: Defend the Ship", oid=OBJ2)
DONE = _note("20:10:00", "Contract Complete:  Settle a Score <EM4>[BP]</EM4>")
BLUEPRINT = _note("20:10:02", "Received Blueprint: @item_NameFoo_Rifle", mid=NONE)
EARNED = _note("20:10:03", "You've Earned: MG Scrip", mid=NONE)
LOGIN = _line(
    "19:59:00",
    "<Legacy login response> [CIG-net] User Login Success - Handle[Toad_1] - Time[1]",
)


def _crew(ts, joined, who, mid=MID):
    kind = "Joined" if joined else "Left"
    return _line(
        ts, f"<Player{kind}> Player {kind.lower()} - mission_id {mid} - player_id {who}"
    )


def _book(*lines, item_name=lambda key: ""):
    book = ContractBook(item_name)
    for line in lines:
        book.feed(line)
    return book


@pytest.fixture
def utc_clock(monkeypatch):
    """Times shown in UTC, whatever the PC's zone (Windows has no time.tzset)."""
    from datetime import timezone

    from src.uplink.page_models import contracts as page

    monkeypatch.setattr(page, "CLOCK_ZONE", timezone.utc)


# ---------------------------------------------------------------- the words


def test_notice_words_lose_the_games_markup():
    body = "  Settle a Score <EM4>[BP]</EM4> <EM4>[100 Rep]</EM4>: "
    assert ct.note_text(body, 80) == "Settle a Score"
    assert ct.note_text("x" * 90, 10) == "x" * 9 + "…"
    assert ct.note_rewards(body) == ("blueprint", "100 rep")
    assert ct.note_rewards("<EM4>[BP?]</EM4>") == ()  # (a "maybe" isn't a reward)


def test_tags_carry_rep_blueprint_ace_and_division():
    tags = ct.note_tags(
        "[ICC] Run <EM4>[BP?]</EM4> <EM4>[ACE]</EM4> <EM4>[2,500 Rep]</EM4> [ICC]"
    )
    assert (tags.rep, tags.bp, tags.ace, tags.tags) == (2500, "maybe", "yes", ("ICC",))


# ---------------------------------------------------------------- the reader


def test_a_whole_contract_from_accept_to_its_rewards():
    names = {"item_namefoo_rifle": "Foo Rifle"}
    book = _book(
        LOGIN,
        ACCEPT,
        COMMS,
        _crew("20:00:03", True, "201"),
        _crew("20:00:04", True, "202"),
        STEP1,
        STEP1_DONE,
        STEP2,
        _crew("20:06:00", False, "202"),
        DONE,
        BLUEPRINT,
        EARNED,
        item_name=names.get,
    )
    view = book.view(True)
    (c,) = view.contracts
    assert (c.name, c.state, c.rep, c.bp, c.tags) == (
        "Settle a Score",
        "done",
        1500,
        "yes",
        ("ICC",),
    )
    assert c.rewards == ("blueprint",)  # (the last notice's rewards)
    assert (c.giver, c.kind, c.crew, c.crew_most) == ("Foxwell", "Defend Ship", 1, 2)
    assert [(s.text, s.state) for s in c.steps] == [
        ("Go to Asteroid Mining Base", "done"),
        ("Defend the Ship", "left"),  # (still open when the contract ended)
    ]
    assert c.blueprints == ("Foo Rifle",) and c.earned == ("MG Scrip",)
    assert [(r.name, r.contract) for r in view.blueprints] == [
        ("Foo Rifle", "Settle a Score")
    ]
    assert view.notices and view.english


def test_offers_and_shared_contracts_are_left_out():
    book = _book(_note("20:00:00", "Contract Accepted: Someone Else's", mid=NONE))
    assert book.view(True).contracts == ()
    book = _book(_note("20:00:00", "Contract Available: An Offer"))
    assert book.view(True).contracts == ()


def test_a_notice_that_runs_onto_the_next_line():
    cut = (
        "<2026-12-12T20:05:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "
        '"Objective Complete: Go to Asteroid Mining Base'
    )
    rest = (
        f'<2026-12-12T20:05:00.001Z> : " [66] to queue. New queue size: 2, MissionId: [{MID}], '
        f"ObjectiveId: [{OBJ1}]"
    )
    book = _book(ACCEPT, STEP1, cut, rest)
    assert book.view(True).contracts[0].steps[0].state == "done"
    untimed = f'  : " [67] to queue. New queue size: 2, MissionId: [{MID}], ObjectiveId: [{OBJ1}]'
    book = _book(ACCEPT, STEP1, cut, untimed)
    assert book.view(True).contracts[0].steps[0].state == "done"
    book = _book(
        ACCEPT, STEP1, cut, COMMS, rest
    )  # (any other line between: the cut is lost)
    assert book.view(True).contracts[0].steps[0].state == "open"


def test_mission_ended_any_language_and_abandoned_by_the_player_only():
    ended = _line(
        "20:20:00",
        f"<MissionEnded> Received MissionEnded push message for: mission_id {MID} - "
        "mission_state MISSION_STATE_FAILED",
    )
    assert _book(ACCEPT, ended).view(True).contracts[0].state == "failed"

    def abandon(who):
        return _line(
            "20:20:00",
            f"<EndMission> Ending mission for player. MissionId[{MID}] Player[{who}] "
            "PlayerId[2012] CompletionType[Abandon] Reason[x]",
        )

    assert (
        _book(LOGIN, ACCEPT, abandon("toad_1")).view(True).contracts[0].state
        == "dropped"
    )
    assert (
        _book(LOGIN, ACCEPT, abandon("Mate_2")).view(True).contracts[0].state
        == "active"
    )
    assert (
        _book(ACCEPT, abandon("Toad_1")).view(True).contracts[0].state == "active"
    )  # (no login)


def test_a_contract_seen_first_by_its_step_and_a_repeated_step():
    book = _book(STEP1, STEP1)
    (c,) = book.view(True).contracts
    assert (
        c.name == ""
        and len(c.steps) == 1
        and c.objective == "Go to Asteroid Mining Base"
    )


def test_a_non_english_game_is_told_apart():
    book = _book(_note("20:00:00", "Contrato aceptado: Algo"))
    view = book.view(True)
    assert view.notices and not view.english and view.contracts == ()


def test_the_oldest_finished_contract_goes_first_past_the_cap():
    lines = []
    for i in range(ct.CONTRACT_MAX + 1):
        mid = f"{i:08x}-1111-2222-3333-444455556666"
        lines.append(_note("20:00:00", f"Contract Accepted: Job {i}", mid=mid))
        if i == 5:
            lines.append(_note("20:00:01", f"Contract Complete: Job {i}", mid=mid))
    names = {c.name for c in _book(*lines).view(True).contracts}
    assert len(names) == ct.CONTRACT_MAX and "Job 5" not in names and "Job 0" in names


def test_steps_past_the_cap_drop_the_oldest_finished():
    lines = [ACCEPT]
    for i in range(ct.STEP_MAX + 1):
        oid = f"724c0000-0000-0000-0000-{i:012d}"
        lines.append(_note("20:01:00", f"New Objective: Step {i}", oid=oid))
        if i == 3:
            lines.append(_note("20:01:01", f"Objective Complete: Step {i}", oid=oid))
    steps = [s.text for s in _book(*lines).view(True).contracts[0].steps]
    assert len(steps) == ct.STEP_MAX and "Step 3" not in steps


def test_no_game_no_contracts_and_reset_forgets():
    book = _book(ACCEPT)
    assert book.view(False) == ct.ContractsView()
    book.reset()
    assert book.view(True).contracts == ()


def test_only_the_lines_it_reads_get_past_the_pattern():
    rx = re.compile(LINE_PATTERN)
    for line in (ACCEPT, COMMS, STEP1, DONE, LOGIN, _crew("1", True, "2"), BLUEPRINT):
        assert rx.search(line)
    assert not rx.search(
        "<2026-12-12T20:00:00.000Z> [Notice] <AttachmentReceived> Player[x]"
    )


# ---------------------------------------------------------------- the page model


def test_the_page_model_is_toads(utc_clock):
    book = _book(
        ACCEPT, COMMS, _crew("20:00:03", True, "1"), _crew("20:00:04", True, "2"), STEP1
    )
    book.feed(_note("20:00:05", "Contract Accepted: Second Job", mid=MID2))
    book.feed(_note("20:30:00", "Contract Failed: Second Job", mid=MID2))
    model = cm.contracts_model(book.view(True))
    first, second = model["rows"]
    assert first["head"] == "Settle a Score" and first["state"] == "green"
    assert first["line"] == "Go to Asteroid Mining Base  ·  blueprint  ·  1,500 rep"
    assert [c["t"] for c in first["chips"]] == [
        "Foxwell",
        "ICC",
        "1500 REP EST.",
        "BLUEPRINT ON PAY",
        "2 ON IT",
    ]
    assert first["meta"] == "taken 8:00 PM · 0 of 1 steps done"
    assert first["next"] == "Go to Asteroid Mining Base"
    assert first["steps"] == [
        {"t": "Go to Asteroid Mining Base", "st": "now", "when": "now"}
    ]
    assert second["state"] == "red" and second["line"] == "failed  ·  8:30 PM"
    assert second["meta"] == "failed 8:30 PM · took 30 min"
    assert model["totals"] == {"done": 0, "failed": 1, "rep": 0, "bps": 0}
    assert model["state"] == "green" and cm.active_count(model) == 1


def test_rewards_list_newest_first_with_the_contract_they_came_from(utc_clock):
    names = {"item_namefoo_rifle": "Foo Rifle"}
    lone = _note("21:00:00", "Received Blueprint: Bar Pistol", mid=NONE)
    book = _book(ACCEPT, DONE, BLUEPRINT, EARNED, lone, item_name=names.get)
    model = cm.contracts_model(book.view(True))
    assert model["blueprints"] == [
        {
            "name": "Bar Pistol",
            "from": "contract unknown",
            "when": "9:00 PM",
            "unknown": True,
        },
        {
            "name": "Foo Rifle",
            "from": "Settle a Score",
            "when": "8:10 PM",
            "unknown": False,
        },
    ]
    assert model["pickup"] == [
        {"name": "MG Scrip", "from": "Settle a Score", "when": "8:10 PM"}
    ]
    (row,) = model["rows"]
    assert row["chips"][-1]["t"] == "+1500 REP EST." and model["totals"]["rep"] == 1500
    assert row["got"] == [
        {"t": "Blueprint: Foo Rifle", "k": "bp"},
        {"t": "You earned: MG Scrip (pick it up at home)", "k": "earn"},
    ]


def test_the_empty_texts():
    assert cm.contracts_model(None, on=False)["empty"] == cm.EMPTY_OFF
    assert cm.contracts_model(ct.ContractsView())["empty"] == cm.EMPTY_NO_GAME
    view = ct.ContractsView(game=True, notices=True, english=False)
    assert cm.contracts_model(view)["empty"] == cm.EMPTY_NOT_ENGLISH
    model = cm.contracts_model(ct.ContractsView(game=True))
    assert (
        model["empty"] == cm.EMPTY_NONE
        and model["rows"] == []
        and model["totals"] is None
    )


# ---------------------------------------------------------------- the module


class _GameLog:
    def __init__(self):
        self.subs = []

    def subscribe(self, cb, pattern=None, *, backlog=False, on_top=None):
        entry = (cb, pattern, backlog, on_top)
        self.subs.append(entry)
        return lambda: self.subs.remove(entry)


class _GameWatch:
    def __init__(self, running=False):
        self.running, self.listeners = running, []

    def subscribe(self, cb):
        self.listeners.append(cb)
        cb(self.running)
        return lambda: self.listeners.remove(cb)

    def set(self, running):
        self.running = running
        for cb in list(self.listeners):
            cb(running)


def test_the_module_reads_the_log_only_while_the_game_runs():
    log, watch = _GameLog(), _GameWatch(False)
    mod = Contracts(log, watch)
    told = []
    mod.listen(lambda: told.append(1))
    mod.start()
    assert log.subs == [] and not mod.view.game
    watch.set(True)
    ((feed, pattern, backlog, on_top),) = log.subs
    assert pattern == LINE_PATTERN and backlog
    assert len(told) == 1 and mod.view.game
    for line in (ACCEPT, STEP1, STEP2):
        feed(line)
    # (one notice for the three lines: nobody is told again until the view is read)
    assert len(told) == 2
    assert [c.name for c in mod.view.contracts] == ["Settle a Score"]
    feed(LOGIN)  # (changes nothing on the page: nobody is told)
    assert len(told) == 2
    feed(DONE)
    assert len(told) == 3 and mod.view.contracts[0].state == "done"
    on_top()  # (a new game's log)
    assert mod.view.contracts == ()
    watch.set(False)
    assert log.subs == [] and mod.view == ct.ContractsView()
    watch.set(True)
    mod.stop()
    assert log.subs == [] and watch.listeners == []


def test_the_module_is_listed_on_by_default_with_the_page():
    module = BY_KEY["contracts"]
    assert module.default_on and module.entry == "src.uplink.contracts:start"
    assert set(module.services) == {"game_log", "game_watch"}
    assert "contracts" in PAGE_MODULES


def test_start_takes_its_services_from_the_context():
    log, watch = _GameLog(), _GameWatch(True)
    services = {"game_log": log, "game_watch": watch}
    mod = ct.start(type("Ctx", (), {"service": staticmethod(services.__getitem__)})())
    assert len(log.subs) == 1
    mod.stop()
    assert log.subs == []


def test_a_blueprint_key_is_named_from_the_english_text(tmp_path, monkeypatch):
    from src.utils.settings import AppSettings

    base = tmp_path / "base.ini"
    base.write_text(
        "item_NameFoo_Rifle,P=Foo Rifle\nitem_NameBar=Bar\n", encoding="utf-8"
    )
    monkeypatch.setattr(
        AppSettings, "get_base_ini_leaf", staticmethod(lambda lang: base)
    )
    lookup = ct.english_item_name_reader()
    assert lookup("item_namefoo_rifle") == "Foo Rifle" and lookup("item_namenone") == ""
    book = _book(
        _note("20:00:00", "Received Blueprint: @item_NameNone_Gun", mid=NONE),
        item_name=lookup,
    )
    assert book.view(True).blueprints[0].name == "None Gun"


# ---------------------------------------------------------------- the sink


class _Models:
    def __init__(self):
        self.sent = {}

    def set(self, name, value):
        self.sent[name] = value


def test_the_sink_sets_the_model_when_told_and_stops_listening(qapp):
    from types import SimpleNamespace

    from src.uplink.contracts_sink import MODEL, ContractsSink

    page = SimpleNamespace(link=SimpleNamespace(models=_Models()))
    log, watch = _GameLog(), _GameWatch(True)
    mod = Contracts(log, watch)
    mod.start()
    sink = ContractsSink(page, mod, lambda key: True)
    try:
        assert page.link.models.sent[MODEL]["empty"] == cm.EMPTY_NONE
        log.subs[0][0](ACCEPT)  # (told: the queued signal is direct on one thread)
        assert page.link.models.sent[MODEL]["rows"][0]["head"] == "Settle a Score"
        sink.close()
        assert mod._listeners == []
        off = ContractsSink(page, None, lambda key: True)
        assert page.link.models.sent[MODEL]["empty"] == cm.EMPTY_OFF
        off.deleteLater()
    finally:
        sink.deleteLater()
        mod.stop()


# ---------------------------------------------------------------- with the real reader


def test_started_mid_game_it_shows_the_whole_game_then_a_new_game_starts_again(
    tmp_path,
):
    import os

    from tests.uplink.test_game_log import _service, _start, _step

    log = tmp_path / "Game.log"
    log.write_text("\n".join([LOGIN, ACCEPT, "noise", STEP1, ""]), encoding="utf-8")
    svc, made = _service(log)
    watch = _GameWatch(True)
    _start(svc, made)
    mod = Contracts(svc, watch)
    mod.start()  # (the app started while the game runs: the earlier lines come too)
    with open(log, "a", encoding="utf-8") as f:
        f.write(STEP1_DONE + "\n")
    _step(made[0])
    (c,) = mod.view.contracts
    assert c.name == "Settle a Score" and [s.state for s in c.steps] == ["done"]

    os.replace(
        log, tmp_path / "old.log"
    )  # (a new game: the game moves the old log away)
    log.write_text(_note("21:00:00", "Contract Accepted: Next Game", mid=MID2) + "\n")
    _step(made[0])
    assert [c.name for c in mod.view.contracts] == ["Next Game"]
    mod.stop()
    svc.stop()
