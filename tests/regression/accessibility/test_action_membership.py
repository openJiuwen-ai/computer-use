# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Repeated controls keep their own actionable references, exceptions and evidence."""

import json

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.native.semantics import action_for_intent
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_read_incremental_context import captured
from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import keypad_observation, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def keypad(engine, *, exception=None, split=False):
    raw = keypad_observation({})
    source = "windows.uia"
    if split:
        root = raw["nodes"][0]
        root["properties"][-1] = uia_relation("RawViewChildren", ["left", "right"])
        for side, members in (("left", "01234"), ("right", "56789")):
            raw["nodes"].append({
                "id": side, "source": source, "nativeType": "IUIAutomationElement", "kind": "element",
                "properties": [
                    property_row(source, "ControlType", provider_value("ControlType.Group")),
                    property_row(source, "Name", provider_value(side)),
                    uia_relation("RawViewParent", ["root"]), uia_relation("RawViewChildren", list(members)),
                ],
            })
    for item in raw["nodes"]:
        if not item["id"].isdigit():
            continue
        props = item["properties"]
        if split:
            props[3] = uia_relation("RawViewParent", ["left" if int(item["id"]) < 5 else "right"])
        change = exception if item["id"] == "4" else None
        props.append(property_row(source, "IsEnabled", provider_value(change != "disabled")))
        if change == "unknown":
            continue
        actions = [{"name": "Invoke.Invoke"}]
        if change == "extra":
            actions.append({"name": "Toggle.Toggle"})
        if change == "none":
            actions = []
        props.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
    return document(engine, raw)


def test_repeated_buttons_declare_the_exact_native_action_once(native_read):
    snap, doc = keypad(native_read)
    assert "Secondary Actions [elements 1–10]: Invoke.Invoke" in doc.text
    assert doc.text.count("Invoke.Invoke") == 1
    for ref in range(1, 11):
        assert f"{ref} button Key-{ref - 1}" in doc.text
        assert snap.refs[str(ref)] == str(ref - 1)
        assert "Invoke.Invoke" in CapturedElementDetails.from_document(doc)(ref).text


@pytest.mark.parametrize("case", ["disabled", "unknown", "none", "extra"])
def test_capability_changes_do_not_spread_to_neighbours(native_read, case):
    before, after = keypad(native_read), keypad(native_read, exception=case)
    assert before[0].refs == after[0].refs
    peers = "Secondary Actions [elements 1–4, 6–10]: Invoke.Invoke"
    assert peers in after[1].text and peers in delta(before, after)
    assert "Secondary Actions [elements 1–10]: Invoke.Invoke" in delta(after, before)
    if case == "extra":
        assert "5 button Key-4, Secondary Actions: Invoke.Invoke, Toggle.Toggle" in delta(before, after)
    if case == "unknown":
        assert "5 button Key-4, Action list: incomplete" in delta(before, after)
    if case == "disabled":
        assert "disabled" in delta(before, after)


def test_identical_commands_in_independent_regions_keep_separate_owners(native_read):
    snap, doc = keypad(native_read, split=True)
    lines = [line for line in doc.text.splitlines() if "Secondary Actions [elements" in line]
    assert len(lines) == 2
    for first, last in (("0", "4"), ("5", "9")):
        refs = f"{snap.aliases[first]}–{snap.aliases[last]}"
        assert any(f"[elements {refs}]: Invoke.Invoke" in line for line in lines)


def outline(*, exception=None, omitted=-1, siblings=None):
    source = "windows.uia"
    raw = keypad_observation({})
    keys = list("0123456789")
    if siblings is not None:
        keys = keys[:len(siblings) + 1]
        raw["nodes"] = [item for item in raw["nodes"] if not item["id"].isdigit() or item["id"] in keys]
    raw["nodes"][0]["properties"][-1] = uia_relation("RawViewChildren", ["branch"])
    raw["nodes"].append({
        "id": "branch", "source": source, "nativeType": "IUIAutomationElement", "kind": "element",
        "properties": [
            property_row(source, "ControlType", provider_value("ControlType.TreeItem")),
            property_row(source, "Name", provider_value("Project")),
            uia_relation("RawViewParent", ["root"]), uia_relation("RawViewChildren", keys),
        ],
    })
    for item in raw["nodes"]:
        if not item["id"].isdigit():
            continue
        props = item["properties"]
        props[1] = property_row(source, "ControlType", provider_value("ControlType.TreeItem"))
        props[3] = uia_relation("RawViewParent", ["branch"])
        del props[2]
        props.append(property_row(source, "SelectionItem.IsSelected", provider_value(item["id"] == "2")))
        actions = [
            {"name": "SelectionItem.Select"}, {"name": "SelectionItem.AddToSelection"},
            {"name": "SelectionItem.RemoveFromSelection"}, {"name": "ExpandCollapse.Collapse"},
            {"name": "ExpandCollapse.Expand"},
        ]
        if item["id"] == exception:
            actions.pop(omitted)
        elif siblings is not None:
            actions = [actions[i] for i in siblings[int(item["id"]) - 1]]
        props.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
    return raw


def tree(engine, *, exception=None):
    return document(engine, outline(exception=exception))


def test_nested_tree_shares_full_command_sets_and_keeps_selection_local(native_read):
    before, after = tree(native_read), tree(native_read, exception="4")
    first, last, selected, changed = (before[0].aliases[key] for key in ("0", "9", "2", "4"))
    text = before[1].text
    shared, = [line for line in text.splitlines() if f"Secondary Actions [elements {first}–{last}]" in line]
    assert "SelectionItem.RemoveFromSelection" in shared and "ExpandCollapse.Expand" in shared
    row, = [line for line in text.splitlines() if "Key-2" in line]
    assert f"{selected} " in row and "selected" in row
    assert "more actions" not in text
    diff = delta(before, after)
    assert f"[elements {changed}]: no longer shared" in diff and "Key-4" in diff
    assert "ExpandCollapse.Expand" not in CapturedElementDetails.from_document(after[1])(int(changed)).text


@pytest.mark.parametrize("siblings", [None, (), ((0,), (1,), (2,)), ((0, 1, 2, 3, 4),) * 2])
def test_peer_command_exception_is_identifiable_even_when_only_the_last_key_changes(native_read, siblings):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        for omitted in (0, 2, 0):
            raw = outline(exception="0", omitted=omitted, siblings=siblings)
            aliases = {item["id"]: str(i) for i, item in enumerate(raw["nodes"])}
            frame = captured(native_read, source, raw, aliases)
            text = presenter.text(frame)
            presenter.delivered(frame)
            assert "Key-0" in text
            line, = [line for line in text.splitlines() if "Key-0" in line]
            assert f"{aliases['0']} row Key-0" in line
            assert ("SelectionItem.Select" in line) == (omitted != 0)
            assert ("SelectionItem.RemoveFromSelection" in line) == (omitted != 2)
            assert "2 more actions" not in line
            assert presenter.text(captured(native_read, source, raw, aliases)) == "Tree: unchanged"
    finally:
        presenter.close()


def named_control(engine, platform, role, names):
    raw = observation(platform)
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value(role)
    fields[1]["value"] = provider_value("Apply")
    actions = provider_value([{"name": name} for name in names])
    fields.append(property_row("toolkit", "actions", actions, read={"complete": True}))
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    snapshot = NativeSnapshot.number(frame.capture("window", ["nativeActionIntents"]), {"root": "0"})
    return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("window",))


@pytest.mark.parametrize("platform,role,primary,extra", [
    ("windows", "ControlType.CheckBox", "Toggle.Toggle", "Invoke.Invoke"),
    ("windows", "ControlType.MenuItem", "ExpandCollapse.Expand", "Invoke.Invoke"),
    ("windows", "ControlType.RadioButton", "SelectionItem.Select", "Invoke.Invoke"),
    ("linux", "entry", "click", "activate"),
    ("linux", "push button", "press", "activate"),
    ("linux", "push button", "click", "press"),
])
def test_click_does_not_hide_a_different_named_invocation(native_read, platform, role, primary, extra):
    original = named_control(native_read, platform, role, [primary])
    for names in ([extra, primary], [primary, extra]):
        assert action_for_intent(platform, role, names, True, "click") == primary
        changed = named_control(native_read, platform, role, names)
        assert original[0].refs == changed[0].refs == {"0": "root"}
        assert extra in changed[0].numbered.element_details("0", [])
        for text in (changed[1].text, delta(original, changed)):
            assert "0 " in text and "Apply" in text and extra in text
        assert "Apply" in delta(changed, original)
        assert delta(changed, changed) == "Tree: unchanged"


@pytest.mark.parametrize("platform,role,primary,other", [
    ("windows", "ControlType.SplitButton", "Invoke.Invoke", "ExpandCollapse.Expand"),
    ("windows", "ControlType.Button", "Invoke.Invoke", "Toggle.Toggle"),
    ("linux", "push button", "click", "activate"),
    ("linux", "push button", "CLICK", "activate"),
])
def test_removing_invoke_can_change_the_click_command(native_read, platform, role, primary, other):
    names = [other, primary]
    assert action_for_intent(platform, role, names, True, "click") == primary
    assert action_for_intent(platform, role, [other], True, "click") == other
    both = named_control(native_read, platform, role, names)
    only = named_control(native_read, platform, role, [other])
    for text in (both[1].text, delta(only, both)):
        assert primary in text and other in text
    assert "Apply" in delta(both, only)
    assert primary not in only[0].numbered.element_details("0", [])


def test_scrolling_is_not_a_competing_activation(native_read):
    names = ["ScrollItem.ScrollIntoView", "Invoke.Invoke"]
    snapshot, display = named_control(native_read, "windows", "ControlType.Button", names)
    assert "Invoke.Invoke" not in display.text
    assert "Invoke.Invoke" in snapshot.numbered.element_details("0", [])
