# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Calculator methods must correspond to recorded display evidence and verified results."""

import pytest

from computer_use_agent.compile import calculator


def source(expression="17 + 25", value="42", *, write=True):
    targets = 'Window 7: "计算器", App: "计算器"; computer.app(\'instance:abc\').read(window=7).\n'
    prior = {
        "code": 'app = computer.app("com.apple.calculator"); print(app.read().text)',
        "content": targets + "Region: 9 滚动区 编辑字段\n  10 text ‎0",
        "progress": {"completion": "finished", "executionId": 10},
        "is_error": False,
    }
    observed = {
        "code": (
            'app.type_text("17+25"); app.press_key("Return"); print(app.read().text)'
            if write
            else "print(app.read().text)"
        ),
        "content": targets + f"Region: 9 滚动区 编辑字段\n  34 text ‎{value}",
        "progress": {
            "completion": "finished",
            "executionId": 11,
            "receipts": [{"status": "dispatched"}] if write else [],
        },
        "is_error": False,
    }
    return {"request": f"用计算器算 {expression}" if write else "读一下计算器上的数", "calls": [prior, observed]}


def test_proposal_uses_last_independent_calculator_display():
    assert calculator.proposal(source(value="0")) is None
    assert calculator.proposal(source(value="‎41")) is None
    proposal = calculator.proposal(source())
    assert (proposal["package"], proposal["method"]) == ("calculator", "calculate")
    assert proposal["inputs"]["operator"]["value"] == "+"
    assert calculator.proposal(source(value="−7", write=False))["method"] == "read_display"
    stale = source(value="42")
    stale["calls"][-1]["content"] = 'Window 7: "计算器", App: "计算器"\n42 button 42'
    assert calculator.proposal(stale) is None


def test_revision_accepts_negative_and_preserves_original_fixture():
    original = calculator.proposal(source())
    revision = calculator.proposal(
        source(),
        revision={
            "id": "calculator.calculate",
            "previous": original,
            "instruction": "让上次的方法支持负数",
        },
    )
    assert original["code"] != revision["code"]
    cases = calculator.admission_cases(revision)
    assert any(case["left"] < 0 for case in cases)
    assert {"left": 17, "operator": "+", "right": 25} in cases
    assert calculator.admission_cases(original) == [{"left": 17, "operator": "+", "right": 25}]


@pytest.mark.parametrize(
    ("observed", "returned", "accepted"),
    [
        ("‎42", 42, True),
        ("42", 17, False),
        ("17", 17, False),
        ("42", True, False),
        ("42+0", 42, False),
    ],
)
def test_calculator_oracle_checks_observation_return_and_inputs(observed, returned, accepted):
    proposal = calculator.proposal(source())
    assert (
        calculator.verify_result(proposal, {"left": 17, "operator": "+", "right": 25}, observed, returned) == accepted
    )


def test_actual_revision_bytes_pass_old_and_new_cases_and_fail_a_stale_return(tmp_path):
    import asyncio

    from computer_use_agent.compile.library import Library

    library = Library(tmp_path)
    evidence = source()
    original = calculator.proposal(evidence)
    revision = calculator.proposal(
        evidence, revision={"id": "calculator.calculate", "previous": original, "instruction": "support negatives"}
    )
    artifact, metadata, _ = library.function_draft(library.record_source(evidence), revision, read_only=False)
    rows = asyncio.run(calculator.check_revision(artifact, metadata, revision))
    assert [row["value"] for row in rows] == [42, -9, 9]
    # This one returns the old successful number even when the desktop now displays -9.
    old_answer = {
        **revision,
        "code": revision["code"].replace("return _integer(_display(app, window, DISPLAY))", "return 42"),
    }
    wrong, metadata, _ = library.function_draft(library.record_source(evidence), old_answer, read_only=False)
    with pytest.raises(ValueError, match="regression failed"):
        asyncio.run(calculator.check_revision(wrong, metadata, old_answer))


def test_app_level_window_rendering_and_changed_display_line_are_source_evidence():
    record = source()
    observed = record["calls"][-1]
    observed["content"] = (
        'App: "计算器".\nImage: Window 0\nTree: diff\nWindow 0: "计算器" (current, reports input); window=0\n'
        " + 8 button 17\n\tRegion: 5 滚动区 编辑字段\n~\t\t6 text ‎42"
    )
    assert calculator.proposal(record)["method"] == "calculate"


def test_explicit_compile_scope_selects_only_the_display_step():
    evidence = source()
    partial = calculator.proposal({**evidence, "instruction": "只把读取显示值这一步编译"})
    assert partial["method"] == "read_display"
    assert partial["source_execution_ids"] == [11]
    assert not partial["inputs"]
    assert calculator.proposal({**evidence, "instruction": "编译计算并把结果复制到备忘录"}) is None
    assert calculator.proposal({"request": "读取当前工作簿", "calls": []}) is None


def test_stale_display_equal_to_expected_does_not_confirm_new_input(tmp_path):
    import asyncio
    from types import SimpleNamespace

    from computer_use_agent.compile import workflow
    from computer_use_agent.compile.library import Library

    # The Calculator has ignored typing, so a coincidentally correct zero is stale.
    class IgnoreExpression(calculator._CaseDesktop):
        def type_text(self, value, *, window):
            return SimpleNamespace(status="dispatched")

    evidence = source()
    method = calculator.proposal(evidence)
    library = Library(tmp_path)
    artifact, metadata, _ = library.function_draft(library.record_source(evidence), method, read_only=False)
    desktop = IgnoreExpression(metadata["verify"], 704)
    parameters = {"left": 0, "operator": "+", "right": 0, workflow.SCOPE: artifact.definition["id"]}
    result = asyncio.run(workflow._run(desktop, artifact, parameters, metadata))
    assert desktop.text == "0"
    assert desktop.submits == 0
    assert result["status"] != "succeeded"
    assert result["effect"] == "unknown"
    assert "requested expression" in result["detail"]


@pytest.mark.parametrize(
    "request_text", ["把刚才的任务编译一下。", "请编译", "整理成函数", "Save that as a reusable method."]
)
def test_whole_task_compile_paraphrases_preserve_recorded_profile(request_text):
    assert calculator.proposal({**source(), "instruction": request_text})["method"] == "calculate"
