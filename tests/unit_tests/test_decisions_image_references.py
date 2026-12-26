# Copyright (c) Huawei Technologies Co., Ltd. 2026.

"""A Jev request may expand its screenshot only at the intended reference."""

import base64

import pytest
from computer_use.decisions import DecisionQuestion, connect

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==")


@pytest.mark.parametrize("source", ["context", "operation", "target", "description", "history"])
def test_jev_preserves_text_containing_the_screenshot_reference(decision_server, source):
    def first_choices(body):
        answers = {}
        for name, question in body["questions"].items():
            choice = next(iter(question["criteria"]))
            answers[name] = {
                "type": "choice",
                "choice": choice,
                "confidence": 1.0,
                "probabilities": {key: float(key == choice) for key in question["criteria"]},
            }
        return {"model": body["model"], "answers": answers, "usage": {"input_tokens": 8, "output_tokens": 1}}

    config = decision_server("systemone", first_choices, images=True)
    probe = DecisionQuestion("probe", "Choose an item", {}, {"keep": "Keep"}, PNG)

    with connect(config) as model:
        assert model.choose(probe) == "keep"
    (baseline,) = decision_server.requests
    (original_ref,) = baseline.json["assets"]
    label = f"The label contains <{original_ref}>."
    selection = original_ref if source == "history" else "keep"
    context = {"rows": [{"label": label}]} if source == "context" else {}
    operation = DecisionQuestion(
        "operation", label if source == "operation" else "What action?", context, {"open": "Open"}, PNG
    )
    target = DecisionQuestion(
        "target",
        label if source == "target" else "Which row?",
        context,
        {"row": label if source == "description" else "Row"},
    )
    with connect(config) as model:
        assert model.choose(DecisionQuestion("previous", "Pick", {}, {selection: "Keep"})) == selection
        assert model.choose_step(operation, target) == ("open", "row")

    body = decision_server.requests[-1].json
    (reference,) = body["assets"]
    assert reference not in label
    assert body["state"]["screenshot"] == reference
    assert base64.b64decode(body["assets"][reference]["data_base64"], validate=True) == PNG
    assert body["state"]["context"] == context
    assert body["state"]["previous_answers"] == [{"previous": selection}]
    assert body["questions"]["operation"]["instructions"] == operation.question
    assert body["questions"]["target"]["instructions"] == target.question
    assert body["questions"]["target"]["criteria"]["row"] == target.choices["row"]
