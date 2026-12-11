"""Chunk 4: the page bridge. Models out (coalesced, only what changed, held while
the page sleeps) and actions in (refused for a module that is off)."""

import json

from src.uplink.web.bridge import ActionRouter, ModelStore


class Clock:
    def __init__(self):
        self.queued = []

    def schedule(self, ms, fn):
        self.queued.append((ms, fn))

    def run(self):
        queued, self.queued = self.queued, []
        for _, fn in queued:
            fn()


def _store():
    sent, clock = [], Clock()
    return ModelStore(sent.append, clock.schedule, frame_ms=50), sent, clock


def test_changes_close_together_go_out_as_one_message():
    store, sent, clock = _store()
    store.set("ops", [1])
    store.set("social", {"a": 1})
    store.set("ops", [1, 2])
    assert len(clock.queued) == 1 and clock.queued[0][0] == 50  # one flush, one frame away
    clock.run()
    assert len(sent) == 1
    assert json.loads(sent[0]) == {"t": "m", "m": {"ops": [1, 2], "social": {"a": 1}}}


def test_an_unchanged_model_sends_nothing_and_queues_nothing():
    store, sent, clock = _store()
    store.set("ops", {"b": 1, "a": 2})
    clock.run()
    store.set("ops", {"a": 2, "b": 1})  # same value, other key order
    assert clock.queued == [] and len(sent) == 1


def test_a_change_undone_before_the_frame_sends_nothing():
    store, sent, clock = _store()
    store.set("ops", 1)
    clock.run()
    store.set("ops", 2)
    store.set("ops", 1)
    clock.run()
    assert len(sent) == 1


def test_asleep_holds_everything_then_sends_one_message_on_wake():
    store, sent, clock = _store()
    store.set_awake(False)
    store.set("ops", 1)
    store.set("social", 2)
    assert clock.queued == [] and sent == []  # no timer while asleep
    store.set_awake(True)
    clock.run()
    assert len(sent) == 1 and json.loads(sent[0])["m"] == {"ops": 1, "social": 2}


def test_a_reloaded_page_gets_every_model_again():
    store, sent, clock = _store()
    store.set("ops", 1)
    clock.run()
    store.resend_all()
    clock.run()
    assert json.loads(sent[1])["m"] == {"ops": 1}


def _router(on=("crew",)):
    replies = []
    router = ActionRouter(lambda key: key in on, replies.append)
    return router, replies


def test_an_action_runs_its_modules_handler_and_answers_by_id():
    router, replies = _router()
    router.register("crew.take", "crew", lambda msg: {"taken": msg["job"]})
    router.dispatch(json.dumps({"action": "crew.take", "id": 7, "job": "j1"}))
    assert json.loads(replies[0]) == {"type": "reply", "id": 7, "ok": True, "taken": "j1"}


def test_toad_uplinks_own_press_message_is_routed():
    router, replies = _router()
    got = []
    router.register("going", "crew", lambda msg: got.append(msg["arg"]))
    router.dispatch(json.dumps({"act": "going", "arg": "op1"}))
    assert got == ["op1"] and replies == []  # no id: nothing to answer


def test_an_action_for_a_module_that_is_off_is_refused_and_never_runs():
    router, replies = _router(on=())
    ran = []
    router.register("crew.take", "crew", lambda msg: ran.append(msg))
    router.dispatch(json.dumps({"action": "crew.take", "id": 1}))
    assert ran == []
    assert json.loads(replies[0])["error"] == "module_off"


def test_unknown_actions_bad_json_and_failures_are_answered_not_raised():
    router, replies = _router()
    router.register("crew.boom", "crew", lambda msg: 1 / 0)
    router.dispatch("not json")
    router.dispatch(json.dumps(["no", "action"]))
    router.dispatch(json.dumps({"action": "nope", "id": 1}))
    router.dispatch(json.dumps({"action": "crew.boom", "id": 2}))
    router.dispatch(json.dumps({"action": "crew.boom"}))  # no id: no answer
    assert [json.loads(r)["error"] for r in replies] == ["unknown_action", "failed"]


def test_a_module_switched_off_loses_its_routes():
    router, replies = _router()
    router.register("crew.take", "crew", lambda msg: None)
    router.unregister_module("crew")
    router.dispatch(json.dumps({"action": "crew.take", "id": 1}))
    assert json.loads(replies[0])["error"] == "unknown_action"
