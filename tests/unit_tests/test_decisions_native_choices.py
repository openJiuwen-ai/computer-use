# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the actual native choice limits and optional answers over HTTP."""

import pytest
from computer_use.decisions import DecisionQuestion, DecisionRefusal, InvalidChoice, connect


def question(node, choices):
    return DecisionQuestion(node, f"Choose the {node}", {"task": "Choose the next action"}, choices)


def wire_choices(provider, body):
    if provider == "decisions":
        pages = {q["name"]: [c["value"] for c in q["choices"]] for q in body["questions"]}
        assert all(2 <= len(options) <= 255 for options in pages.values())
    else:
        pages = {name: list(q["criteria"]) for name, q in body["questions"].items()}
        assert all(1 <= len(options) <= 255 for options in pages.values())
    assert all(len(options) == len(set(options)) for options in pages.values())
    return pages


def reply(provider, pages, selections):
    answers = {}
    for name, choice in selections.items():
        if choice is None:
            answers[name] = {"type": "refusal"}
            continue
        probabilities = {key: float(key == choice) for key in pages[name]}
        if provider == "decisions":
            probabilities = [{"value": k, "probability": v} for k, v in probabilities.items()]
        answers[name] = {"type": "choice", "choice": choice, "confidence": 1, "probabilities": probabilities}
    if provider == "decisions":
        answers = [dict(name=name, **answer) for name, answer in reversed(answers.items())]
    return {"model": "fixture", "answers": answers, "usage": {"input_tokens": 10, "output_tokens": 1}}


def test_openai_single_candidate_can_be_selected_or_declined(decision_server):
    public_id = "no_selection"
    choices = {public_id: "A real choice"}
    requested = question("single", choices)
    selections = iter(("real", "helper", "refusal", "real"))

    def respond(body):
        pages = wire_choices("decisions", body)
        [helper] = set(pages["next"]) - choices.keys()
        method = next(selections)
        selected = {"real": public_id, "helper": helper, "refusal": None}[method]
        return reply("decisions", pages, {"next": selected})

    with connect(decision_server("decisions", respond, max_choices=1)) as model:
        assert model.choose(requested) == public_id
        for _ in range(2):
            with pytest.raises(DecisionRefusal):
                model.choose(requested)
        assert model.choose(requested) == public_id
    assert decision_server.requests[-1].json["input"][0]["content"][0]["data"]["previous_answers"] == [
        {"single": public_id}
    ]


@pytest.mark.parametrize("provider", ["decisions", "systemone"])
def test_native_paired_choice_can_select_no_target_and_a_real_target(decision_server, provider):
    target = question("target", {"no_target": "A real object, despite its name"})
    operations = iter(("wait", "open"))

    def respond(body):
        pages = wire_choices(provider, body)
        [helper] = set(pages["target"]) - target.choices.keys()
        op = next(operations)
        assert op in pages["operation"]
        return reply(provider, pages, {"operation": op, "target": helper if op == "wait" else "no_target"})

    with connect(decision_server(provider, respond, max_choices=1)) as model:
        for op, expected in (("wait", None), ("open", "no_target")):
            assert model.choose_step(question("operation", {op: op}), target) == (op, expected)
    body = decision_server.requests[-1].json
    state = body["state"] if provider == "systemone" else body["input"][0]["content"][0]["data"]
    assert state["previous_answers"] == [{"operation": "wait", "target": None}]


@pytest.mark.parametrize("provider", ["decisions", "systemone"])
def test_full_native_target_question_retains_every_choice_and_absence(decision_server, provider):
    objects = {f"t{i}": str(i) for i in range(255)}
    actions = question("operation", {"open": "Open", "wait": "Wait"})
    targets = question("target", objects)
    strategy = iter(("open", "wait", "missing", "foreign", "unoffered", "foreign_target", "missing_target", "refused"))

    def respond(body):
        pages = wire_choices(provider, body)
        assert set(pages["target"]) == objects.keys()
        [presence] = pages.keys() - {"operation", "target"}
        move = next(strategy)
        selected = {"operation": "wait" if move == "wait" else "open", "target": "t254"}
        if move != "missing":
            selected[presence] = {"wait": "no target", "foreign": "invented"}.get(move, "use target")
        if move == "unoffered":
            selected["target"] = "no target"
        if move == "foreign_target":
            selected.update(target="invented", **{presence: "no target"})
        if move == "missing_target":
            del selected["target"]
        if move == "refused":
            selected["target"] = None
        return reply(provider, pages, selected)

    with connect(decision_server(provider, respond, max_choices=255)) as model:
        assert model.choose_step(actions, targets) == ("open", "t254")
        assert model.choose_step(actions, targets) == ("wait", None)
        for _ in range(6):
            with pytest.raises(InvalidChoice):
                model.choose_step(actions, targets)
    assert len(decision_server.requests) == 8


@pytest.mark.parametrize("provider", ["decisions", "systemone"])
def test_native_question_rejects_protocol_overflow_before_http(decision_server, provider):
    choices = {f"v{i}": str(i) for i in range(256)}
    config = decision_server(provider, lambda body: {}, max_choices=256)
    with connect(config) as model, pytest.raises(ValueError, match="255"):
        model.choose(question("option", choices))
    assert not decision_server.requests
