# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Repeated native descriptions can move together while every command remains on its cell."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import replace
from regression.accessibility.test_table_visible_rows import ax_table
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value, value

COMMANDS = {
    "activate": "Activates the cell",
    "edit": "Opens a widget for editing the contents of this cell",
    "expand or contract": "Expands or contracts the row that contains this cell",
}


def node(token, role, children, commands=None):
    source = "linux.atspi"
    evidence = {"relation": True, "state": "complete", "certainty": "confirmed", "total": len(children)}
    items = [value({"ref": child}, "AtspiAccessible") for child in children]
    props = [
        property_row(source, "role", value(role)),
        property_row(source, "name", value(token)),
        property_row(
            source,
            "children",
            value({"items": items}, "AtspiAccessible[]"),
            read={"complete": True, "details": [[key, value(item)] for key, item in evidence.items()]},
        ),
    ]
    if commands is not None:
        catalogue = [{"name": key, "description": description} for key, description in commands.items()]
        props.append(property_row("toolkit", "actions", provider_value(catalogue), read={"complete": True}))
    return {"id": token, "source": source, "kind": "element", "nativeType": "AtspiAccessible", "properties": props}


def cells(engine, *, exception=COMMANDS, count=6, changed=(2,)):
    raw = observation("linux")
    members = [f"Cell-{i}" for i in range(count)]
    raw["nodes"] = [node("root", "frame", ["table"]), node("table", "table", members)]
    raw["nodes"].extend(
        node(token, "table cell", [], exception if i in changed else COMMANDS) for i, token in enumerate(members)
    )
    return document(engine, raw)


def test_same_complete_catalogue_shares_explanations_and_keeps_every_key_in_place(native_read):
    snap, doc = cells(native_read)
    text = render_document(doc, public_api=True)
    assert "Action descriptions [elements 2–7]" in text
    assert "Presentation fallback" not in text
    for description in COMMANDS.values():
        assert text.count(description) == 1
    for i in range(6):
        ref = snap.aliases[f"Cell-{i}"]
        line = next(line for line in text.splitlines() if f"{ref} cell Cell-{i}" in line)
        for key in COMMANDS:
            assert key in line
            assert key in snap.numbered.element_details(ref, [])
    assert delta((snap, doc), cells(native_read)) == "Tree: unchanged"


def test_one_changed_or_unknown_catalogue_keeps_its_local_evidence(native_read):
    original = cells(native_read)
    detail = "Editing this value requires approval"
    changed = cells(native_read, exception={**COMMANDS, "edit": detail})
    missing = cells(native_read, exception=None)
    for sample in (changed, missing):
        text = render_document(sample[1], public_api=True)
        assert "Action descriptions [elements 2, 3, 5–7]" in text
        assert sample[0].aliases == original[0].aliases
    assert detail in delta(original, changed)
    assert "4 cell Cell-2" in delta(original, changed)
    assert "<unavailable>" in delta(original, missing)


def test_short_single_catalogue_stays_inline(native_read):
    text = render_document(cells(native_read, count=1)[1], public_api=True)
    assert "Action descriptions" not in text
    assert COMMANDS["edit"] in text


def test_rejoining_cell_after_spill_does_not_repeat_the_other_members(native_read):
    note = "Review this entry first"
    old, before = cells(native_read, exception={**COMMANDS, "edit": note})
    new, after = cells(native_read)
    data = ComparisonDocument.capture(before).spill_data()
    assert note not in str(data) and COMMANDS["edit"] not in str(data)
    plan = plan_document_diff(
        ComparisonDocument.from_spill_data(data),
        after,
        old.refs,
        new.refs,
        coverage=(document_coverage(before), document_coverage(after)),
    )
    change = render_document(after, plan, public_api=True)
    assert "Action descriptions [elements 4]:" in change
    assert COMMANDS["edit"] in change and "4 cell Cell-2" in change and note not in change
    assert change == delta((old, before), (new, after))


def test_two_cells_changing_groups_keep_both_current_declarations(native_read):
    note = "Reviews the proposed changes, then allows editing this cell"
    edited = {**COMMANDS, "edit": note}
    before = cells(native_read, exception=edited, count=12, changed=range(6, 12))
    after = cells(native_read, exception=edited, count=12, changed=(5, 7, 8, 9, 10, 11))
    change = delta(before, after)
    first = next(line for line in change.splitlines() if "Action descriptions [elements 2–6, 8]" in line)
    second = next(line for line in change.splitlines() if "Action descriptions [elements 7, 9–13]" in line)
    assert COMMANDS["edit"] in first and note not in first
    assert note in second and COMMANDS["edit"] not in second
    assert "no longer shared" not in change


def test_exception_outside_the_normal_summary_limit_stays_next_to_its_command(native_read):
    original = cells(native_read)
    command = "expand or contract"
    note = "Only opens attached records"
    modified = cells(native_read, exception={**COMMANDS, command: note})
    for text in (render_document(modified[1], public_api=True), delta(original, modified)):
        line = next(line for line in text.splitlines() if "4 cell Cell-2" in line)
        assert note in line and command in line


def editor_catalogues(
    engine, *, description="查看对应的项目", complete=True, state=None, name="Package-4", shared="查看对应的项目"
):
    raw = ax_table([f"r{i}" for i in range(7)], count=7)
    for i in range(7):
        parent, editor = f"c{i}0", f"edit{i}"
        replace(raw, parent, ax_relation("AXChildren", [editor]))
        actions = [
            {"name": "AXOpen", "description": description if i == 4 else shared},
            {"name": "AXShowMenu", "description": "显示菜单"},
            {"name": "AXConfirm", "description": "确认"},
        ]
        field = macos_node(editor, "AXTextField", "", children=[])
        field["properties"].extend(
            [
                ax_field("AXValue", name if i == 4 else f"Package-{i}"),
                ax_relation("AXParent", [parent]),
                property_row("toolkit", "actions", provider_value(actions), read={"complete": i != 4 or complete}),
            ]
        )
        if i == 4 and state is not None:
            field["properties"].append(state)
        raw["nodes"].append(field)
    payload = json.dumps(raw).encode()
    capture = engine.open_read_frame("json", payload, len(payload)).capture(
        "window", ["nativeTextInput", "nativeActuators"]
    )
    snap = NativeSnapshot.number(capture, {token: str(i) for i, token in enumerate(capture.source_tokens)})
    return snap, DisplayDocument.tree(prepare_snapshot(snap)).scoped(("window",))


def test_nested_editors_keep_their_own_commands_and_share_repeated_descriptions(native_read):
    snap, doc = editor_catalogues(native_read)
    text = render_document(doc, public_api=True)
    assert text.count("查看对应的项目") == 1 and "Action descriptions" in text
    for i in range(7):
        ref = snap.aliases[f"edit{i}"]
        line = next(line for line in text.splitlines() if f"{ref} text field Value: Package-{i}" in line)
        for key in ("AXOpen", "AXShowMenu", "AXConfirm"):
            assert key in line and key in snap.numbered.element_details(ref, [])
    repeated = delta((snap, doc), editor_catalogues(native_read))
    assert repeated.startswith("Tree: unchanged") and "Child coverage remains incomplete" in repeated


def test_shared_editor_descriptions_do_not_pool_states(native_read):
    original = editor_catalogues(native_read)
    changed = editor_catalogues(native_read, state=ax_field("settable.AXFocused", True))
    text = render_document(changed[1], public_api=True)
    ref = changed[0].aliases["edit4"]
    assert text.count("查看对应的项目") == 1
    assert f"{ref} text field (text-input) Value: Package-4, Actions: AXConfirm, AXShowMenu, AXOpen" in text
    assert text.count("text-input") == 1
    for change in (delta(original, changed), delta(changed, original)):
        assert "Package-4" in change and "AXOpen" in change
        assert "Package-3" not in change and "no longer shared" not in change


def test_only_the_value_changed_does_not_repeat_all_command_descriptions(native_read):
    before = editor_catalogues(native_read)
    after = editor_catalogues(native_read, name="Delivery 4")
    for change, name in ((delta(before, after), "Delivery 4"), (delta(after, before), "Package-4")):
        assert f"Value: {name}, Actions: AXConfirm, AXShowMenu, AXOpen" in change
        assert "Action descriptions" not in change and "Package-3" not in change


def test_disabled_editor_does_not_inherit_the_shared_commands(native_read):
    changed = editor_catalogues(native_read, state=ax_field("AXEnabled", False))
    text = render_document(changed[1], public_api=True)
    ref = changed[0].aliases["edit4"]
    line = next(line for line in text.splitlines() if "Package-4" in line)
    assert line.strip() == f"{ref} text field (disabled) Value: Package-4"
    shared = next(line for line in text.splitlines() if "Action descriptions" in line)
    assert ref not in shared
    assert "AXOpen" in next(line for line in text.splitlines() if "Package-3" in line)


def test_changed_nested_editor_description_or_coverage_is_local(native_read):
    original = editor_catalogues(native_read)
    note = "查看所有文件的完整目录"
    changed = editor_catalogues(native_read, description=note)
    ref = original[0].aliases["edit4"]
    change = delta(original, changed)
    assert note in change and "Package-4" in change and "AXOpen" in change
    assert "Package-3" not in change and note not in delta(changed, original)
    missing = editor_catalogues(native_read, complete=False)
    text = render_document(missing[1], public_api=True)
    shared = next(line for line in text.splitlines() if "Action descriptions" in line)
    assert ref not in shared
    assert "<unavailable>" in delta(original, missing)


def test_one_editor_leaves_or_rejoins_the_unchanged_explanation(native_read):
    before = editor_catalogues(native_read)
    local = editor_catalogues(native_read, description="只有此项可以查看原文件")
    ref = before[0].aliases["edit4"]
    change = delta(before, local)
    assert f"Action descriptions [elements {ref}]: no longer shared in this read." in change
    assert "只有此项可以查看原文件" in change and "查看对应的项目" not in change
    restored = delta(local, before)
    assert f"Action descriptions [elements {ref}]: 查看对应的项目" in restored
    assert "只有此项可以查看原文件" not in restored and "Package-4" in restored
    assert "Package-3" not in restored


def test_membership_change_cannot_hide_a_new_group_description(native_read):
    before = editor_catalogues(native_read)
    local = editor_catalogues(native_read, description="只有此项可以查看原文件", shared="现在也可查看原文件")
    change = delta(before, local)
    assert "Action descriptions [elements 23–26, 28, 29]: 现在也可查看原文件" in change
    assert "只有此项可以查看原文件" in change and "查看对应的项目" not in change
    restored = delta(local, before)
    assert "Action descriptions [elements 23–29]: 查看对应的项目" in restored
    assert "现在也可查看原文件" not in restored


@pytest.mark.parametrize("description", ["查看对应的项目", "查看所有文件的完整目录"])
def test_recovered_editor_catalogue_uses_the_visible_command_line_only_once(native_read, description):
    before = editor_catalogues(native_read, complete=False)
    after = editor_catalogues(native_read, description=description)
    ref = after[0].aliases["edit4"]
    change = delta(before, after)
    assert f"Element {ref}: Action list complete." in change
    assert change.count("Package-4") == 1 and "more action" not in change
    assert description in change and "AXOpen" in change


def catalogue(engine, platform, keys, *, complete=True):
    raw = observation(platform)
    commands = [{"name": key} for key in keys]
    raw["nodes"][0]["properties"].append(
        property_row("toolkit", "actions", provider_value(commands), read={"complete": complete})
    )
    return document(engine, raw)


@pytest.mark.parametrize(
    "platform, keys, inline_when_partial",
    [
        (
            "windows",
            ["SelectionItem.AddToSelection", "SelectionItem.RemoveFromSelection", "SelectionItem.Select"],
            True,
        ),
        ("macos", ["AXPress", "AXShowMenu", "AXZoom"], True),
        ("macos", ["AXCancel", "AXShowMenu", "AXZoom"], False),
        ("linux", ["activate", "cut", "edit", "paste"], False),
    ],
)
def test_complete_command_names_shorter_than_the_details_hint_stay_inline(
    native_read, platform, keys, inline_when_partial
):
    snap, doc = catalogue(native_read, platform, keys)
    text = render_document(doc, public_api=True)
    assert ", ".join(keys) in text
    assert "more actions" not in text
    assert all(key in snap.numbered.element_details("0", []) for key in keys)
    incomplete = catalogue(native_read, platform, keys, complete=False)
    for message in (render_document(incomplete[1], public_api=True), delta((snap, doc), incomplete)):
        assert "Action list: incomplete" in message
        if inline_when_partial:
            assert ", ".join(keys) in message
            assert "more action" not in message
        else:
            assert "more action details (details: element 0)" in message


def test_same_count_different_short_command_is_visible_in_the_delta(native_read):
    old = catalogue(native_read, "linux", ["activate", "cut", "edit", "paste"])
    new = catalogue(native_read, "linux", ["activate", "cut", "edit", "redo"])
    assert "activate, cut, edit, redo" in delta(old, new)
    assert delta(new, new) == "Tree: unchanged"


def test_a_long_tail_keeps_the_local_details_entry(native_read):
    keys = ["activate", "cut", "edit", "paste into the first available destination"]
    snap, doc = catalogue(native_read, "linux", keys)
    text = render_document(doc, public_api=True)
    assert "activate, cut, 2 more actions (details: element 0)" in text
    assert keys[-1] not in text and keys[-1] in snap.numbered.element_details("0", [])


@pytest.mark.parametrize("custom_count", [0, 20])
@pytest.mark.parametrize(
    "platform, common, old, new",
    [
        ("macos", ["AXPress", "AXShowMenu", "AXRaise", "AXConfirm", "AXCancel"], "AXIncrement", "AXDecrement"),
        (
            "windows",
            ["SelectionItem.Select", "SelectionItem.AddToSelection", "ExpandCollapse.Collapse", "Window.Close"],
            "SelectionItem.RemoveFromSelection",
            "Toggle.Toggle",
        ),
        ("linux", ["activate", "click", "press", "select", "toggle"], "show-menu", "showmenu"),
    ],
)
def test_native_keys_stay_distinct_beside_a_long_custom_tail(native_read, platform, common, old, new, custom_count):
    tail = [f"Custom command for document {i}" for i in range(custom_count)]
    before = catalogue(native_read, platform, [*common, old, *tail])
    after = catalogue(native_read, platform, [*common, new, *tail])
    for sample, other, present, absent in [(before, after, old, new), (after, before, new, old)]:
        for text in [render_document(sample[1], public_api=True), delta(other, sample)]:
            assert present in text and absent not in text
            assert all(key in text for key in common)
            if tail:
                assert f"{len(tail)} more actions (details: element 0)" in text
                assert tail[-1] not in text and tail[-1] in sample[0].numbered.element_details("0", [])
        assert delta(sample, sample) == "Tree: unchanged"


@pytest.mark.parametrize(
    "platform, first, described, direct",
    [
        ("macos", ["AXCancel", "AXConfirm"], "AXScrollDown", "AXShowMenu"),
        ("windows", ["ExpandCollapse.Collapse", "ExpandCollapse.Expand"], "Toggle.Toggle", "Window.Close"),
        ("linux", ["collapse", "expand"], "show-menu", "toggle"),
    ],
)
def test_a_described_command_does_not_hide_the_next_native_key(native_read, platform, first, described, direct):
    def page(*, include=True, complete=True, reverse=False):
        raw = observation(platform)
        items = [{"name": key} for key in first]
        items.append({"name": described, "description": "Description for this control"})
        if include:
            items.append({"name": direct})
        items.append({"name": "ZZ extra command with a long provider-specific name"})
        if reverse:
            items.reverse()
        raw["nodes"][0]["properties"].append(
            property_row("toolkit", "actions", provider_value(items), read={"complete": complete})
        )
        return document(native_read, raw)

    old = page(include=False)
    current = page()
    for text in (render_document(current[1], public_api=True), delta(old, current)):
        assert ", ".join([*first, direct]) in text
        assert "2 more actions (details: element 0)" in text
    details = current[0].numbered.element_details("0", [])
    assert described in details and "Description for this control" in details
    assert direct not in delta(current, old)
    assert delta(current, page(reverse=True)) == "Tree: unchanged"
    partial = render_document(page(complete=False)[1], public_api=True)
    assert "more action details (details: element 0)" in partial
    assert "2 more actions" not in partial
