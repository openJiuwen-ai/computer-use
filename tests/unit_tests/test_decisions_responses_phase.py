# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from computer_use.decisions import DecisionQuestion, DecisionRefusal, InvalidChoice, connect
from decisions_http_fixture import responses_reply


def message(text, phase=None):
    item = responses_reply(text)["output"][0]
    if phase is not None:
        item["phase"] = phase
    return item


def test_only_the_responses_final_choice_enters_history(decision_server):
    first = responses_reply("b")
    first["output"] = [message("Checking the list", "commentary"), message("b", "final_answer")]
    replies = iter([first, responses_reply("a")])
    config = decision_server("responses", lambda _: next(replies))
    question = DecisionQuestion("pick", "Which one?", {}, {"a": "First", "b": "Second"})
    with connect(config) as session:
        assert session.choose(question) == "b"
        assert session.choose(question) == "a"
    history = decision_server.requests[1].json["input"]
    assert [item for item in history if item["role"] == "assistant"] == [
        {"role": "assistant", "content": "b", "phase": "final_answer"}
    ]


@pytest.mark.parametrize("final_refusal", [False, True], ids=["commentary-only", "final-refusal"])
def test_responses_commentary_cannot_supply_a_choice(decision_server, final_refusal):
    response = responses_reply("a")
    response["output"] = [message("a", "commentary")]
    if final_refusal:
        final = message("", "final_answer")
        final["content"] = [{"type": "refusal", "refusal": "Declined"}]
        response["output"].append(final)
    config = decision_server("responses", lambda _: response)
    with connect(config) as session, pytest.raises(DecisionRefusal if final_refusal else InvalidChoice):
        session.choose(DecisionQuestion("pick", "Which one?", {}, {"a": "First", "b": "Second"}))
    assert len(decision_server.requests) == 1
