# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Wire-level recovery and deadline contracts for a single Decisions conversation."""

import asyncio
import time

import httpx
import pytest
from computer_use.decisions import DecisionQuestion, InvalidChoice, connect
from computer_use.decisions.backend import open_session
from decisions_http_fixture import chat_reply

LENGTH_ERROR = (400, {"error": {"code": "context_length_exceeded"}})
JEV_LENGTH_ERROR = (400, {"detail": {"error_type": "max_tokens_exceeded"}})


def question(node):
    return DecisionQuestion(node, f"Pick {node}", {"screen": node}, {node: node})


def native_reply(provider, **choices):
    answers = {name: {"type": "choice", "choice": value} for name, value in choices.items()}
    if provider == "decisions":
        return {"answers": [dict(name=name, **answer) for name, answer in answers.items()]}
    return {"answers": answers}


@pytest.mark.parametrize("provider", ["decisions", "systemone"])
@pytest.mark.parametrize("recovery", ["accepted", "foreign_id", "still_too_long"])
def test_native_recovery_sends_current_pair_and_commits_only_accepted_segment(decision_server, provider, recovery):
    operation = question("click")
    target = DecisionQuestion("target", "Pick target", operation.context, {"row": "Current row"})
    length_error = JEV_LENGTH_ERROR if provider == "systemone" else LENGTH_ERROR
    if recovery == "still_too_long":
        rebuilt_reply = length_error
    else:
        rebuilt_reply = native_reply(provider, operation="click", target="row" if recovery == "accepted" else "old-row")
    replies = iter(
        [native_reply(provider, next="first"), length_error, rebuilt_reply, native_reply(provider, next="last")]
    )
    config = decision_server(provider, lambda _: next(replies))

    with connect(config) as model:
        assert model.choose(question("first")) == "first"
        if recovery == "accepted":
            assert model.choose_step(operation, target) == ("click", "row")
        elif recovery == "foreign_id":
            with pytest.raises(InvalidChoice):
                model.choose_step(operation, target)
        else:
            with pytest.raises(httpx.HTTPStatusError) as exc:
                model.choose_step(operation, target)
            assert exc.value.response.status_code == 400
        assert model.choose(question("last")) == "last"

    bodies = [request.json for request in decision_server.requests]
    assert len(bodies) == 4
    states = [body["state"] if provider == "systemone" else body["input"][0]["content"][0]["data"] for body in bodies]
    assert "previous_answers" not in states[0]
    previous = [{"first": "first"}]
    assert states[1]["previous_answers"] == previous
    assert states[2] == {key: value for key, value in states[1].items() if key != "previous_answers"}
    assert bodies[2]["questions"] == bodies[1]["questions"]
    assert states[3]["previous_answers"] == (
        [{"operation": "click", "target": "row"}] if recovery == "accepted" else previous
    )


@pytest.mark.parametrize(
    ("provider", "status", "detail"),
    [
        ("systemone", 400, {"error_type": "invalid_request"}),
        ("systemone", 400, "Unknown model"),
        ("systemone", 413, {"error_type": "max_tokens_exceeded"}),
        ("decisions", 400, {"error_type": "max_tokens_exceeded"}),
    ],
)
def test_unrelated_jev_error_does_not_replay_or_replace_history(decision_server, provider, status, detail):
    replies = iter(
        [native_reply(provider, next="first"), (status, {"detail": detail}), native_reply(provider, next="last")]
    )
    config = decision_server(provider, lambda _: next(replies))
    with connect(config) as model:
        assert model.choose(question("first")) == "first"
        with pytest.raises(httpx.HTTPStatusError) as exc:
            model.choose(question("bad"))
        assert exc.value.response.status_code == status
        assert exc.value.response.json() == {"detail": detail}
        assert model.choose(question("last")) == "last"

    assert len(decision_server.requests) == 3
    followup = decision_server.requests[-1].json
    state = followup["state"] if provider == "systemone" else followup["input"][0]["content"][0]["data"]
    assert state["previous_answers"] == [{"first": "first"}]


def test_recovery_spends_only_the_remaining_call_timeout(decision_server):
    replies = iter(
        [(0, chat_reply("first")), (0.30, LENGTH_ERROR), (0.30, chat_reply("slow")), (0, chat_reply("last"))]
    )

    def respond(_):
        delay, reply = next(replies)
        time.sleep(delay)
        return reply

    config = decision_server("chat", respond, timeout_ms=500)

    with connect(config) as model:
        assert model.choose(question("first")) == "first"
        with pytest.raises(TimeoutError):
            model.choose(question("slow"))
        assert model.choose(question("last")) == "last"

    bodies = [request.json["messages"] for request in decision_server.requests]
    assert len(bodies) == 4
    assert len(bodies[2]) == 2
    assert bodies[3][:-1] == bodies[1][:-1]
    assert bodies[3][-2] == {"role": "assistant", "content": "first"}


def test_call_expiring_in_conversation_queue_never_sends(decision_server):
    config = decision_server("chat", lambda _: chat_reply("queued"), timeout_ms=50)

    async def run():
        async with open_session(config) as model:
            await model._lock.acquire()
            release = asyncio.get_running_loop().call_later(0.20, model._lock.release)
            try:
                with pytest.raises(TimeoutError):
                    await model.choose(question("queued"))
            finally:
                release.cancel()
                if model._lock.locked():
                    model._lock.release()
            assert not decision_server.requests

    asyncio.run(run())
