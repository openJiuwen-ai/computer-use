# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Blind evaluations compare what reached the client, with a fixed denominator."""

import json

import pytest


def delivered(text):
    return {
        "input": {"sha256": "source-digest"},
        "refs": {"3": "original"},
        "client": text,
        "retained": ["old", text],
        "full": "undelivered raw text",
    }


QUESTION = {
    "id": "amount",
    "frame": 0,
    "question": "Read the amount.",
    "answer": [3, "17", "read"],
}


def test_prompts_are_blind_repeatable_and_keep_only_delivered_context():
    from manual.observation_choices import prepare

    versions = {"old-sdk": [delivered("short A")], "candidate-sdk": [delivered("short B")]}
    prompts, key = prepare(versions, [QUESTION], seed=77)
    assert (prompts, key) == prepare(versions, [QUESTION], seed=77)
    assert len(prompts) == len(key) == 2
    assert {row["history"][-1] for row in prompts} == {"short A", "short B"}
    assert all(row["history"][0] == "old" for row in prompts)
    assert all(set(row) == {"id", "question", "history"} for row in prompts)
    content = json.dumps(prompts)
    assert all(term not in content for term in ("old-sdk", "candidate-sdk", "undelivered", "original", '"17"'))


@pytest.mark.parametrize("field", ["input", "refs"])
def test_reject_unpaired_source_or_aliases(field):
    from manual.observation_choices import prepare

    second = delivered("another")
    second[field] = {}
    with pytest.raises(ValueError, match="paired"):
        prepare({"A": [delivered("one")], "B": [second]}, [QUESTION], seed=1)


def test_invalid_or_missing_answers_remain_failures_and_retries_cannot_replace_first_choice():
    from manual.observation_choices import prepare, score

    versions = {name: [delivered(name)] for name in ("A", "B", "C", "D")}
    prompts, key = prepare(versions, [QUESTION], seed=234)
    replies = [
        {"id": row["id"], "text": text}
        for row, text in zip(prompts, ('[3,"17","read"]', '[true,"17","read"]', "maybe"))
    ]
    rows = score(key, replies)
    assert len(rows) == 4
    assert sum(row["correct"] for row in rows) == 1
    assert sum(row["missing"] for row in rows) == 1
    assert sum(row["valid"] for row in rows) == 1
    with pytest.raises(ValueError, match="duplicate"):
        score(key, [*replies, replies[0]])


def test_same_source_with_mismatched_driver_capabilities_is_not_a_pair():
    from manual.observation_choices import prepare

    second = delivered("another")
    second["input"]["capabilities"] = ["nativeActionIntents"]
    with pytest.raises(ValueError, match="paired"):
        prepare({"A": [delivered("one")], "B": [second]}, [QUESTION], seed=1)


@pytest.mark.parametrize("field,reply", [("target", "3"), ("state", "17"), ("action", "read")])
def test_one_requested_field_blinds_and_scores_only_that_field(field, reply):
    from manual.observation_choices import prepare, score

    versions = {"old": [delivered("A")], "new": [delivered("B")]}
    direct = {"target": "Which cell?", "state": "How much?", "action": "Which step?"}
    questions = [dict(QUESTION, prompts=direct)]
    prompts, key = prepare(versions, questions, seed=3, field=field)
    together, _ = prepare(versions, questions, seed=3)
    assert {q["question"] for q in prompts} == {direct[field]}
    assert {q["question"] for q in together} == {QUESTION["question"]}
    assert not {q["id"] for q in prompts}.intersection(q["id"] for q in together)
    assert {tuple(p["history"]) for p in prompts} == {("old", "A"), ("old", "B")}
    assert all(set(p) == {"id", "history", "question"} for p in prompts)
    rows = score(key, [{"id": prompts[0]["id"], "text": reply}])
    assert sum(row["correct"] for row in rows) == 1 and sum(row["missing"] for row in rows) == 1
    for row in rows:
        assert row[field] == row["correct"]
        assert all(row[name] is None for name in direct if name != field)


@pytest.mark.parametrize(
    "field,expected,answers",
    [
        ("target", None, ["null", "false", "None", "null because it is missing"]),
        ("target", 3, ["3", "3.0", "03", "3\n4"]),
        ("state", "", ['""', "", "unknown", '" "']),
        ("state", "unknown", ["unknown", '""', "Unknown", "0"]),
        ("state", "two words", ["two words", "two", '"two words"', "two\nwords"]),
        ("action", "click", ["click", "clicked", '["click"]', 'click\nread']),
    ],
)
def test_direct_answers_remain_literal_and_include_malformed_replies(field, expected, answers):
    from manual.observation_choices import prepare, score

    versions = {str(i): [delivered("example")] for i in range(len(answers))}
    answer = list(QUESTION["answer"])
    answer[("target", "state", "action").index(field)] = expected
    questions = [dict(QUESTION, answer=answer)]
    prompts, key = prepare(versions, questions, seed=2, field=field)
    assert all(row["question"] == QUESTION["question"] for row in prompts)
    rows = score(key, [{"id": r["id"], "text": value} for r, value in zip(prompts, answers, strict=True)])
    assert len(rows) == len(answers) and not any(row["missing"] for row in rows)
    assert [row["id"] for row in rows if row["correct"]] == [prompts[0]["id"]]


@pytest.mark.parametrize("field", [None, "target"])
def test_pair_same_recorded_node_across_permuted_sdk_numbers_without_changing_the_denominator(field):
    from manual.observation_choices import prepare, score

    base = dict(delivered("3 Same / 8 Same"), refs={"3": "first", "8": "second"})
    other = dict(delivered("3 Same"), refs={"3": "second", "8": "first"})
    other["targets"] = {"prepared": ["3"], "unobserved": [], "outside_window": []}
    versions = {"a": [base], "b": [other]}
    prompts, key = prepare(versions, [QUESTION], seed=8, field=field)
    answers = {row["version"]: row for row in key.values()}
    assert answers["a"]["answer"] == [3, "17", "read"] and answers["b"]["answer"] == [8, "17", "read"]
    assert answers["b"]["prepared_target"] is False
    assert all("first" not in json.dumps(prompt) and "second" not in json.dumps(prompt) for prompt in prompts)
    wrong = "3" if field else '[3,"17","read"]'
    results = score(key, [{"id": token, "text": wrong} for token in key])
    assert len(results) == 2 and [row["version"] for row in results if row["correct"]] == ["a"]
    assert QUESTION["answer"] == [3, "17", "read"]


def test_select_reference_run_by_source_identity_even_if_neither_compared_run_uses_its_numbers():
    from manual.observation_choices import prepare

    reference = [delivered("answer recorded here")]
    versions = {name: [dict(delivered(name), refs={name: "original"})] for name in ("0", "7")}
    prompts, key = prepare(versions, [QUESTION], seed=7, reference=reference)
    assert {task["version"]: task["answer"][0] for task in key.values()} == {"0": 0, "7": 7}
    assert "answer recorded here" not in json.dumps(prompts)
    reference[0]["input"]["sha256"] = "other source"
    with pytest.raises(ValueError, match="paired"):
        prepare(versions, [QUESTION], seed=7, reference=reference)


@pytest.mark.parametrize("refs", [{"3": "other"}, {"3": "original", "8": "original"}])
def test_reject_target_substitution_and_duplicate_source_alias_even_if_the_title_is_identical(refs):
    from manual.observation_choices import prepare

    first = delivered("Same")
    other = dict(first, refs=refs)
    with pytest.raises(ValueError):
        prepare({"a": [first], "b": [other]}, [QUESTION], seed=6)


@pytest.mark.parametrize("change", ["question", "history", "origin", "capabilities", "alias"])
def test_same_seed_cannot_score_another_prompt_or_binding(change):
    from manual.observation_choices import prepare, score

    versions = {v: [dict(delivered(v), refs={"3": "a", "4": "b"})] for v in ("A", "B")}
    _, key = prepare(versions, [QUESTION], seed=3)
    old = [{"id": token, "text": '[3,"17","read"]'} for token in key]
    question = dict(QUESTION)
    if change == "question":
        question["question"] = "Read a different amount."
    elif change == "history":
        versions["A"][0]["retained"][0] = "different prior context"
    elif change == "alias":
        versions["A"][0]["refs"] = {"3": "b", "4": "a"}
    else:
        for frames in versions.values():
            if change == "origin":
                frames[0]["input"]["sha256"] = "other"
            else:
                frames[0]["input"]["capabilities"] = ["new"]
    _, new_key = prepare(versions, [question], seed=3)
    with pytest.raises(ValueError, match="Unknown"):
        score(new_key, old)


@pytest.mark.parametrize("field", [None, "target"])
def test_summary_shows_equal_totals_with_different_lost_targets_and_missing_answers(field):
    from manual.observation_choices import paired_summary, prepare, score

    reports = {"0": [delivered("A")], "1": [dict(delivered("B"), refs={"7": "original"})]}
    questions = [dict(QUESTION, id=name) for name in ("old", "new", "both", "missing")]
    _, key = prepare(reports, questions, seed=9, field=field)
    replies = []
    for token, item in key.items():
        name, version = item["task"], item["version"]
        if name == "missing" and version == "1":
            continue
        right = name == "both" or (name, version) in {("old", "0"), ("new", "1")}
        expected = item["answer"] if field is None else item["answer"][0]
        replies.append({"id": token, "text": json.dumps(expected) if right else "missing?"})
    rows = score(key, replies)
    report = paired_summary(rows, "0")
    assert report["baseline"] == "0" and report["tasks"] == 4
    before, after = (report["versions"][v] for v in ("0", "1"))
    assert before["correct"] == after["correct"] == 2
    assert before["invalid"] == 2 and after["invalid"] == after["missing"] == 1
    assert after["gained"] == ["new"] and after["lost"] == ["old"]
    assert after["target"] == 2 and after["state"] == (2 if field is None else None)
    assert paired_summary(rows[::-1], "1")["versions"]["0"]["lost"] == ["new"]
    with pytest.raises(ValueError):
        paired_summary(rows[:-1], "0")
    with pytest.raises(ValueError):
        paired_summary(rows + rows[:1], "0")


def test_paired_summary_rejects_mixed_metrics_or_mismatched_expected_state():
    from manual.observation_choices import paired_summary, prepare, score

    versions = {v: [delivered("same")] for v in ("0", "1")}
    _, first = prepare(versions, [QUESTION], seed=4)
    _, second = prepare(versions, [dict(QUESTION, id="name")], field="target", seed=4)
    rows = score(first, [])
    with pytest.raises(ValueError):
        paired_summary(rows + score(second, []), "0")
    rows[1]["answer"] = [3, "19", "read"]
    with pytest.raises(ValueError):
        paired_summary(rows, "0")
