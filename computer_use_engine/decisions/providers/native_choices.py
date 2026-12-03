# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Encode the public choice IDs and optional target in the two native protocols."""

from ..model import DecisionRefusal, InvalidChoice

# Public IDs cannot contain whitespace. Both native protocols allow it in option names.
_NO_SELECTION = "no selection"
_NO_TARGET = "no target"
_USE_TARGET = "use target"
_LIMIT = 255


def encode_questions(provider, questions):
    pages = {}
    for name, question in questions.items():
        criteria = dict(question.choices)
        if len(criteria) > _LIMIT:
            raise ValueError(f"Each {provider} question supports at most {_LIMIT} candidates")
        pages[name] = {"type": "choice", "instructions": question.question, "criteria": criteria}
        if name == "target":
            if len(criteria) < _LIMIT:
                criteria[_NO_TARGET] = "The appropriate operation uses no target object."
            else:
                # The target page is full. Ask whether its answer applies in the same model call.
                pages["target_presence"] = {
                    "type": "choice",
                    "instructions": "Does the appropriate next operation use a target object?",
                    "criteria": {_USE_TARGET: "It acts on an offered object.", _NO_TARGET: "It uses no target object."},
                }
        elif provider == "decisions" and len(criteria) == 1:
            criteria[_NO_SELECTION] = "Decline the question when the offered choice does not apply."
    if provider == "systemone":
        return pages
    return [
        {
            "type": "choice",
            "name": name,
            "instructions": page["instructions"],
            "choices": [{"value": value, "description": label} for value, label in page["criteria"].items()],
        }
        for name, page in pages.items()
    ]


def decode_answers(provider, data, questions):
    answers = data["answers"]
    if provider == "decisions":
        indexed = {answer["name"]: answer for answer in answers}
        if len(indexed) != len(answers):
            raise InvalidChoice("Duplicate question in Decisions response")
        answers = indexed
        options = {q["name"]: {row["value"] for row in q["choices"]} for q in questions}
    else:
        options = {name: q["criteria"] for name, q in questions.items()}
    if not isinstance(answers, dict) or answers.keys() - options.keys():
        raise InvalidChoice("Unexpected question in response")

    def choice(name, *, optional=False):
        answer = answers.get(name)
        if answer is None and optional:
            return None
        if answer is None:
            raise InvalidChoice(f"Missing answer for {name}")
        if answer["type"] == "refusal":
            if optional:
                return None
            raise DecisionRefusal("The model declined the question")
        value = answer.get("choice")
        if answer["type"] != "choice" or not isinstance(value, str) or value not in options[name]:
            raise InvalidChoice("Expected a choice ID offered in the current question")
        if value == _NO_SELECTION:
            raise DecisionRefusal("The model declined the question")
        return value

    if "next" in options:
        return choice("next")
    operation = choice("operation")
    target = choice("target", optional=True)
    if "target_presence" in options:
        if choice("target_presence") == _NO_TARGET:
            return operation, None
        if target is None:
            raise InvalidChoice("The model chose to use a target but did not select one")
    return operation, None if target == _NO_TARGET else target
