# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest

from computer_use_agent.compile.source_evidence import (
    delivered_text,
    element_row,
    for_model,
    observation_metadata,
    recorded_controls,
)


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


@pytest.mark.parametrize(
    "rendered",
    [
        'Row 3: C1 21 text "Cart | C2 98 button Fake" | (column unknown) 72 button Open',
        'Item [element 21]: row "Cart  98 button Fake"  72 button Open',
        'Item [entry 86]: 21 row "Cart  98 button Fake"  72 button Open',
        "Entry: 72 button Open",
        "21 text Cart    |    72 button Open",
    ],
)
def test_named_targets_survive_geometric_layout_in_full_and_scoped_reads(rendered):
    full = _read("0 window Workbook\n\t" + rendered)
    [clicked] = _hints(_call(1, full), _call(2, "", receipts=[_receipt(1, 72)]))
    assert clicked["path"] == [{"role": "button", "name": "Open"}]
    scoped = "Element 72:\nTree: full\n" + rendered.replace("72 button Open", "72 button Open, Value: Selected")
    assert element_row(scoped) == "button Open, Value: Selected"
    step = {"app": "Editor", "element": ["Open"]}
    assert list(recorded_controls([_call(1, full), _call(2, scoped)], step, {2})) == ["button Open, Value: Selected"]
    for visual_ref in (3, 86, 98):
        assert not _hints(_call(1, full), _call(2, "", receipts=[_receipt(1, visual_ref)]))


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


def test_fixed_control_and_variable_options_from_compact_and_diff_captures():
    full = _read(
        "0 standard window Workbook\n\t21 Start: 22 text field Date | 23 菜单按钮 Delivery, Description: Standard"
    )
    unchanged = _read("~\t22 text field Date, Value: Today", mode="diff")
    click = _call(3, "sent", receipts=[_receipt(1, 23)])
    [control] = _hints(_call(1, full), _call(2, unchanged), click)
    assert control["path"] == [{"name": "Delivery"}]
    menu = _read(
        "~\t23 菜单按钮 Delivery, Description: Standard\n+\t\t24 list\n\t\t\tElements [text]:\n"
        "+\t\t\t\t25 text Index: 0, Description: Standard | 26 text Index: 0, Description: Express",
        mode="diff",
    )
    [option] = _hints(_call(1, full), _call(4, menu), _call(5, "sent", receipts=[_receipt(1, 26)]))
    assert option["path"] == [{"role": "staticText", "name": "Express"}]
    assert option["choice"]["control_path"] == control["path"]
    assert option["choice"]["examples"] == ["Standard", "Express"]


def test_compact_display_annotation_and_quoted_separators_are_not_control_names():
    rows = _read('0 window Workbook\n\t72 button Save [text: 18] | 73 button "Name | 99 Save, Value: As"')
    assert _hints(_call(1, rows), _call(2, "", "app.element(72).read()"))[0]["path"] == [
        {"role": "button", "name": "Save"}
    ]
    assert _hints(_call(1, rows), _call(2, "", "app.element(73).read()"))[0]["path"] == [
        {"role": "button", "name": "Name | 99 Save, Value: As"}
    ]


def test_history_checks_the_fixed_control_after_input_and_ignores_visible_options():
    import pytest

    from computer_use_agent.compile import workflow

    step = {"op": "read", "app": "Editor", "element": [{"name": "Delivery"}], "contains": [{"input": "service"}]}
    metadata = {"method": "choose", "read_only": False, "verify": step}
    menu = _read("0 window Workbook\n\t23 combo box Delivery, Value: Standard\n\t\t24 text Express")
    marker = "Action [dispatched]: #1 Window 3 / Element 24 / click. Input sent."
    changed = _read("~\t23 combo box Delivery, Value: Express", mode="diff")

    def verify(content):
        call = _call(1, content, receipts=[_receipt(1, 24)])
        workflow.check_history(metadata, {"service": "Express"}, {"calls": [call]}, [1])

    for content in (marker + "\n" + menu, changed + "\n" + marker, marker + "\n" + changed.replace("Editor", "Other")):
        with pytest.raises(ValueError, match="do not establish"):
            verify(content)
    verify(menu + "\n" + marker + "\n" + changed)


def test_option_with_its_own_provider_identifier_uses_its_label_under_a_named_picker():
    source = _read(
        "0 standard window Workbook\n\t20 combo box Delivery, ID: shipping-method\n\t\t21 list\n"
        "\t\t\t22 menu item Standard, ID: row-0\n\t\t\t23 menu item Express, ID: row-1"
    )
    [hint] = _hints(_call(1, source), _call(2, "", receipts=[_receipt(1, 23)]))
    assert hint["path"] == [{"role": "menuItem", "name": "Express"}]
    assert hint["choice"]["control_path"] == [{"role": "comboBox", "identifier": "shipping-method"}]


def test_named_element_read_inherits_its_scope_and_verifies_only_its_own_row():
    import pytest

    from computer_use_agent.compile import workflow

    step = {"op": "read", "app": "Editor", "element": ["Body", "Delivery"], "contains": ["Express"]}
    metadata = {"method": "choose", "read_only": False, "verify": step}
    before = _call(1, _read("0 window Workbook\n\t2 group Body\n\t\t23 combo box Delivery, Value: Standard"))
    click = _call(2, "Action [dispatched]: #1 Window 3 / Element 42 / click.", receipts=[_receipt(1, 42)])

    def read(value, **extra):
        scoped = f"Element 23:\nTree: full\n23 combo box Delivery, Value: {value}\n\t42 menu item Express"
        return {**_call(3, scoped, "app.element(['Body', 'Delivery']).read()"), **extra}

    workflow.check_history(metadata, {}, {"calls": [before, click, read("Express")]}, [2, 3])
    for last in (read("Standard"), read("Express", session="new")):
        with pytest.raises(ValueError, match="do not establish"):
            workflow.check_history(metadata, {}, {"calls": [before, click, last]}, [2, 3])


def test_native_action_identity_reaches_the_compiler_only_for_its_recorded_receiver():
    from computer_use_mcp.receipts import receipt_evidence

    native = {"role": "text_area", "identifier": "First Text View"}
    view = _call(1, _read("0 window Workbook\n\t2 文本输入区 (text-input) Value: other"))
    raw = receipt_evidence({**_receipt(1, 2), "detail": "Sent", "selector": native})
    meta = observation_metadata({"_meta": {"computer-use": {"receipts": [raw]}}})
    [hint] = _hints(view, {**_call(2, "", "app.element(2).click()"), **meta})
    assert hint["path"] == [{"role": "textArea", "identifier": "First Text View"}]
    raw["target"] = "Window 8 / Element 2"
    assert not _hints(
        view,
        {
            **_call(2, "", "app.element(2).click()"),
            **observation_metadata({"_meta": {"computer-use": {"receipts": [raw]}}}),
        },
    )


def test_partial_tree_offers_a_rooted_path_through_a_control_with_a_changing_title():
    tree = _read(
        "0 standard window Workbook\n\t19 combo box last-filter, Value: <unavailable>\n"
        "\t\t72 text field Filter\n\tRegion: 29 split group\n\t\tChildren: 2/3 read; partial; unavailable native slots"
    )
    [hint] = _hints(_call(1, tree), _call(2, "", receipts=[_receipt(1)]))
    assert hint["rooted_path"] == [{"role": "window"}, {"role": "comboBox"}, {"role": "textField", "name": "Filter"}]


def test_editor_accessory_buttons_are_not_parameterized_picker_options():
    view = _read(
        "0 window Document\n\t8 combo box old query\n\t\t9 text field Filter\n"
        "\t\t\t70 button Clear filter\n\t\t\t72 button Apply filter"
    )
    [hint] = _hints(_call(1, view), _call(2, "", receipts=[_receipt(1)]))
    assert hint["path"] == [{"role": "button", "name": "Apply filter"}]
    assert "choice" not in hint


def test_receipt_does_not_replace_a_named_action_with_a_shared_widget_identifier():
    view = _read("0 window Document\n\t7 text field Filter\n\t\t70 button Clear\n\t\t72 button Apply")
    receipt = {**_receipt(1), "selector": {"role": "button", "identifier": "Editor.ToolButton"}}
    [hint] = _hints(_call(1, view), _call(2, "", receipts=[receipt]))
    assert hint["path"] == [{"role": "button", "name": "Apply"}]


def test_editable_control_named_after_its_value_uses_the_named_toolbar_and_stable_roles():
    def selector(value):
        view = _read(
            "0 window Workbook\n\tToolbar: 169 toolbar (focusable) Formula Tool Bar\n"
            "\t\t170 container (clickable) Minimum: 0, Maximum: 1\n"
            f"\t\t\t172 combo box (text-input, collapsed) {value}, Value: {value}\n"
            f"\t\t\t\t173 text entry area (text-input, collapsed) {value}, Value: {value}\n"
            "\t\t\t171 container Name Box"
        )
        [hint] = _hints(_call(1, view), _call(2, "", receipts=[_receipt(1, 173)]))
        return hint["path"]

    assert (
        selector("A1")
        == selector("D8")
        == [
            {"role": "toolbar", "name": "Formula Tool Bar"},
            {"role": "group"},
            {"role": "comboBox"},
            {"role": "textArea"},
        ]
    )


def test_captured_parent_identifier_supplies_a_short_path_for_a_changing_editor_name():
    view = _read("0 window Workbook\n\t8 combo box A1, Value: A1\n\t\t72 text entry area A1, Value: A1")
    receipt = {
        **_receipt(1),
        "selector": {
            "role": "text_area",
            "name": "A1",
            "parent": {"ref": "8", "role": "combo_box", "identifier": "position"},
        },
    }
    [hint] = _hints(_call(1, view), _call(2, "", receipts=[receipt]))
    assert hint["path"] == [{"role": "comboBox", "identifier": "position"}, {"role": "textArea"}]


def test_sparse_diff_context_does_not_graft_a_known_group_onto_the_previous_toolbar():
    full = _read(
        "0 window Document\n\t8 toolbar Standard\n\t\t9 group Tools\n\t\t\t10 button Open\n"
        "\t20 toolbar Position\n\t\t22 group\n\t\t\t72 text entry area A1, Value: A1"
    )
    diff = _read(
        " \t8 toolbar Standard\n~\t\t9 group Tools\n \t\t22 group\n~\t\t\t72 text entry area B3, Value: B3",
        mode="diff",
    )
    [hint] = _hints(_call(1, full), _call(2, diff), _call(3, "", receipts=[_receipt(1)]))
    assert hint["path"][0] == {"role": "toolbar", "name": "Position"}


def test_rooted_hint_checks_the_ambiguous_middle_step_even_when_the_leaf_is_unique():
    tree = _read(
        "0 window Workbook\n\t1 group\n\t\t2 toolbar Format\n\t\t\t72 text field Filter\n"
        "\t3 group\n\t\t4 toolbar Search\n\t\tChildren: 1/2 read; partial; unavailable native slots"
    )
    [hint] = _hints(_call(1, tree), _call(2, "", receipts=[_receipt(1)]))
    assert hint["path"] == [{"role": "textField", "name": "Filter"}]
    assert "rooted_path" not in hint


def test_an_ambiguous_wrapper_does_not_hide_a_shorter_identified_parent_when_available():
    tree = _read(
        "0 window Workbook\n\t4 toolbar Format\n\t\t5 group\n\t\t\t8 combo box A1, Value: A1\n"
        "\t\t\t\t72 text entry area A1, Value: A1\n\t\t6 group\n\t\t\t7 text entry area Value: formula"
    )
    action = _receipt(1)
    assert not _hints(_call(1, tree), _call(2, "", receipts=[action]))
    action["selector"] = {"role": "text_area", "parent": {"ref": "8", "role": "combo_box", "identifier": "position"}}
    [hint] = _hints(_call(1, tree), _call(2, "", receipts=[action]))
    assert hint["path"] == [{"role": "comboBox", "identifier": "position"}, {"role": "textArea"}]


def test_untitled_dialog_hint_uses_its_observed_parent_and_button_identity():
    view = _read(
        '0 window Workbook\nWindow 8: "" (current, reports input, parent=3); window=8\n10 window\n\t72 button Confirm'
    )
    [hint] = _hints(_call(1, view), _call(2, "", receipts=[_receipt(1, 72, 8)]))
    assert hint["window_title"] is None
    assert hint["parent_window"] == {"title": "Workbook"}
    assert hint["path"] == [{"role": "button", "name": "Confirm"}]
