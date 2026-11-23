# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from computer_use_agent.compile.source_evidence import delivered_text, for_model, observation_metadata


def _call(number, content, code="app.read()", *, receipts=(), error=False, session=None):
    return {
        "code": code,
        "content": content,
        "progress": {"executionId": number, "completion": "finished", "receipts": list(receipts)},
        "is_error": error,
        **({"session": session} if session else {}),
    }


def _read(body, mode="full", window=3):
    return f'App: "Editor".\nTree: {mode}\nWindow {window}: "Workbook"; window={window}\n{body}'


def _receipt(number, ref=72, window=3):
    return {"number": number, "status": "dispatched", "intent": "click", "target": f"Window {window} / Element {ref}"}


def _hints(*calls):
    return for_model({"calls": list(calls)})["calls"][-1].get("target_hints", [])


def test_source_path_from_prior_compact_observation_and_real_receipt():
    before = _read(
        "0 standard window Workbook\n\t2 group Footer\n\t\tElements [button]:\n"
        "\t\t\t71 Cancel\n\t\t\t72 Save\n\t3 group Header\n\t\t89 button Save"
    )
    calls = [_call(2, before), _call(3, "Input sent", "app.element(ref).click()", receipts=[_receipt(1)])]
    [hint] = _hints(*calls)
    assert hint["path"] == [{"role": "group", "name": "Footer"}, {"role": "button", "name": "Save"}]
    assert (hint["observation_execution_id"], hint["app"], hint["window_title"]) == (2, "Editor", "Workbook")


def test_only_pre_action_observations_are_used_and_input_values_are_not_names():
    before = _read('1 standard window Workbook\n\t72 text field (text-input) Value: "secret", ID: target-name')
    after = _read("1 standard window Workbook\n\t72 button Later")
    receipt = _receipt(1)
    marker = "Action [dispatched]: #1 Window 3 / Element 72 / click. Input sent."
    [hint] = _hints(_call(7, before + "\n" + marker + "\n" + after, "app.element(72).click()", receipts=[receipt]))
    assert hint["path"] == [{"role": "textField", "identifier": "target-name"}]
    assert not _hints(_call(7, marker + "\n" + after, "app.element(72).click()", receipts=[receipt]))


def test_ambiguous_removed_out_of_scope_and_failed_calls_have_no_hints():
    act = _call(3, "", "app.element(72).click()", receipts=[_receipt(1)])
    first = _call(1, _read("0 window Workbook\n\t72 button Save\n\t73 button Save"))
    assert not _hints(first, act)
    previous = _call(1, _read("0 window Workbook\n\t72 button Save"))
    assert not _hints(previous, _call(2, _read("Removed element IDs: 72", mode="diff")), act)
    assert not _hints(previous, _call(2, _read("0 window Workbook\n\t84 button Cancel")), act)
    assert not _hints(previous, _call(2, "", "app.element(72).click()", receipts=[_receipt(1, window=8)]))
    assert not _hints(previous, {**act, "is_error": True})
    assert not _hints({**previous, "session": "one"}, {**act, "session": "two"})


def test_details_readback_exposes_native_role_and_identifier():
    before = _read("0 standard window Workbook\n\t72 按钮 保存")
    before += (
        '\nCaptured element 72:\n\nSource: {}\n72 native element\n\t"role": "button"\n\t"identifier": "SaveAction"'
    )
    [hint] = _hints(_call(8, before), _call(9, "", "app.element(target=72).read_text()"))
    assert hint["path"] == [{"role": "button", "identifier": "SaveAction"}]


def test_compiler_keeps_complete_source_and_reuses_duplicate_prompt_text():
    large = _read("1 window Workbook\n" + "\n".join(f"\t{i} button Name-{i}" for i in range(2, 1220)))
    signal = "original result in the middle"
    large = large[:12000] + signal + large[12000:]
    raw = {"content": [{"type": "text", "text": large}], "_meta": {"computer-use": {"logPath": "log-a"}}}
    assert delivered_text(raw) == large
    assert observation_metadata(raw)["session"]
    evidence = {"calls": [_call(1, large), _call(2, large)], "answer": "Done"}
    compact = for_model(evidence)
    assert compact["calls"][0]["content_length"] == len(large)
    assert signal not in compact["calls"][0]["content"]
    drilldown = for_model(evidence, expand={1: signal})
    assert signal in drilldown["calls"][0]["content"]
    assert len(drilldown["calls"][0]["content"]) < 16500
    assert len(str(compact["calls"][1])) < 500
    assert evidence["calls"][1]["content"] == large


def test_model_can_request_the_missing_middle_of_an_execution():
    import asyncio
    import json
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import pytest

    from computer_use_agent.compile.compiler import _infer

    needle = "display=23"
    evidence = {"calls": [_call(31, "a" * 22000 + needle + "b" * 22000)], "answer": "Finished"}
    inspect = SimpleNamespace(content='{"inspect":[{"execution_id":31,"find":"display"}]}')
    decision = SimpleNamespace(content='{"unsupported":"example decision"}')
    model = SimpleNamespace(invoke=AsyncMock(side_effect=[inspect, decision]))
    assert asyncio.run(_infer(model, evidence)) == {"unsupported": "example decision"}
    messages = [json.loads(call.args[0][-1]["content"]) for call in model.invoke.call_args_list]
    assert needle not in messages[0]["calls"][0]["content"] and needle in messages[1]["calls"][0]["content"]
    assert messages[1]["inspected_execution_ids"] == [31]
    model.invoke = AsyncMock(side_effect=[inspect, inspect])
    with pytest.raises(ValueError, match="compilation decision"):
        asyncio.run(_infer(model, evidence))
    assert model.invoke.await_count == 2


def test_single_window_header_and_compressed_identifier_are_resolved():
    source = (
        'Window 4: "Basic", App: "Calculator" (window scope). Reuse the existing App handle for this exact window.\n'
        "Tree: full\n0 standard window Basic\nID prefix (prepend to ID suffix): calculator.\n"
        "\t44 button ID suffix: add"
    )
    [hint] = _hints(_call(1, source), _call(2, "", "app.element(44).click()", receipts=[_receipt(1, 44, 4)]))
    assert hint["app"] == "Calculator" and hint["window_title"] == "Basic"
    assert hint["path"] == [{"role": "button", "identifier": "calculator.add"}]


def test_returned_structured_result_is_preserved_with_bounded_model_excerpts():
    raw = {"structuredContent": {"observed": "read-back:" + "1" * 20000}}
    call = {**_call(1, "done"), **observation_metadata(raw)}
    [summary] = for_model({"calls": [call]})["calls"]
    assert summary["reported_result_length"] > 20000
    assert "read-back:" in summary["reported_result_excerpt"]
    assert call["reported_result"] == raw["structuredContent"]
