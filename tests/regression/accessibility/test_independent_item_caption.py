# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An action owner can lose its own caption while its enclosing title remains unchanged."""

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.presentation.rendering.document import render_document
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_incremental_context import captured
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import node as atspi_node
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value, value


def item(platform, title, *, label=False, commands=True, state=None):
    raw = observation(platform)
    box = (4, 5, 100, 28)
    if platform == "macos":
        owner = macos_node("owner", "AXButton" if label else "AXRow", "Save", box=box, children=["target"])
        target = macos_node("target", "AXStaticText" if label else "AXButton", title, box=box, children=[])
        raw["nodes"] = [macos_node("root", "AXWindow", "Main", children=["owner"]), owner, target]
        command = "AXPress"
    elif platform == "windows":
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["owner"]))
        owner = uia_node("owner", "Button" if label else "ListItem", "Save", box, "root", ["target"])
        target = uia_node("target", "Text" if label else "Button", title, box, "owner", [])
        raw["nodes"].extend([owner, target])
        command = "Invoke.Invoke"
    else:
        owner = atspi_node("owner", "push button" if label else "list item", ["target"])
        target = atspi_node("target", "label" if label else "push button", [])
        owner["properties"][1] = property_row("linux.atspi", "name", value("Save"))
        target["properties"][1] = property_row("linux.atspi", "name", value(title))
        raw["nodes"] = [atspi_node("root", "frame", ["owner"]), owner, target]
        command = "click"
    if state is not None:
        key, reported = state
        target["properties"].append(property_row(target["source"], key, provider_value(reported)))
    for control, available in [(owner, True), (target, commands)]:
        if available is not None:
            actions = provider_value([{"name": command}] if available else [])
            control["properties"].append(property_row("toolkit", "actions", actions, read={"complete": True}))
    return raw


@pytest.mark.parametrize("platform,command", [("windows", "Invoke.Invoke"), ("linux", "click")])
@pytest.mark.parametrize("label,role", [(False, "button"), (True, "static text")])
def test_independent_title_can_clear_and_return_without_a_change_to_its_parent(
    native_read, platform, command, label, role
):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        for title in ("Save", "", "Save", "Save copy", "Save"):
            frame = captured(
                native_read, source, item(platform, title, label=label), {"root": "0", "owner": "1", "target": "2"}
            )
            text = presenter.text(frame)
            row = next(line for line in text.splitlines() if f"2 {role}" in line)
            assert (f"2 {role} Save" in row) == bool(title)
            assert command in row and frame["refs"]["2"] == "target"
            assert (f"2 {role} Save copy" in row) == (title == "Save copy")
            presenter.delivered(frame)
            assert presenter.text(frame) == "Tree: unchanged"
    finally:
        presenter.close()


@pytest.mark.parametrize(
    "state", [("IsEnabled", False), ("IsKeyboardFocusable", True), ("HasKeyboardFocus", True), None]
)
def test_unavailable_catalogue_or_independent_state_keeps_the_caption(native_read, state):
    raw = item("windows", "Save", label=True, commands=False if state else None, state=state)
    frame = captured(native_read, Record(), raw, {"root": "0", "owner": "1", "target": "2"})
    line = next(line for line in frame["state"].text.splitlines() if "2 static text" in line)
    assert "Save" in line
    if state is None:
        assert "Action list: incomplete" in line


def test_read_only_caption_does_not_repeat_for_a_scroll_only_command(native_read):
    raw = item("windows", "Save", label=True, commands=False, state=("Value.IsReadOnly", True))
    props = raw["nodes"][-1]["properties"]
    props[-1] = property_row(
        "toolkit", "actions", provider_value([{"name": "ScrollItem.ScrollIntoView"}]), read={"complete": True}
    )
    frame = captured(native_read, Record(), raw, {"root": "0", "owner": "1", "target": "2"})
    text = frame["state"].text
    assert text.count("Save") == 1 and "2 static text (read-only)" in text
    assert "ScrollItem.ScrollIntoView" in frame["document"].parts[0].prepared.snapshot.numbered.element_details("2", [])


@pytest.mark.parametrize(
    "platform,name,description,command",
    [
        ("macos", "AXTitle", "AXDescription", "AXPress"),
        ("windows", "Name", "FullDescription", "Invoke.Invoke"),
        ("linux", "name", "description", "click"),
    ],
)
@pytest.mark.parametrize("member", [1, 2])
@pytest.mark.parametrize("use_description", [False, True])
def test_inheriting_a_caption_requires_both_reported_texts_to_be_complete(
    native_read, platform, name, description, command, member, use_description
):
    def capture(state):
        status = ("ItemStatus", "Pending") if platform == "windows" else None
        raw = item(platform, "Save", label=True, commands=False, state=status)
        node = raw["nodes"][member]
        props = node["properties"]
        title = next(prop for prop in props if prop["key"][-1] == name)
        if use_description:
            title["value"] = provider_value("Separate")
            title = property_row(node["source"], description, provider_value("Save"))
            props.append(title)
        if state == "partial":
            title["read"] = {"complete": False}
        elif state == "missing":
            props.remove(title)
        return document(native_read, raw)

    complete, partial, missing = (capture(state) for state in ("complete", "partial", "missing"))
    assert render_document(complete[1], public_api=True).count("Save") == 1
    text = render_document(partial[1], public_api=True)
    assert text.count("Save") == 2 and "2 static text" in text
    assert text.count(command) == 1 and partial[0].refs == complete[0].refs
    if platform == "windows":
        assert "Item status: Pending" in text
    assert '"state":"partial"' in partial[0].numbered.element_details(str(member), [])
    change = delta(complete, partial)
    assert "Save" in change and "2 static text" in change
    assert delta(partial, missing) != "Tree: unchanged"
    assert delta(partial, partial) == "Tree: unchanged"


def test_unrelated_partial_help_allows_a_complete_caption(native_read):
    raw = item("windows", "Save", label=True, commands=False, state=("ItemStatus", "Pending"))
    props = raw["nodes"][-1]["properties"]
    props.append(property_row("windows.uia", "HelpText", provider_value("Check"), read={"complete": False}))
    snap, doc = document(native_read, raw)
    text = render_document(doc, public_api=True)
    assert text.count("Save") == 1 and "2 static text Item status: Pending" in text
    assert "Check" in text and '"state":"partial"' in snap.numbered.element_details("2", [])


@pytest.mark.parametrize("reported", [None, "Save", "Draft"])
def test_passive_uia_name_can_clear_and_return_while_parent_and_text_stay_fixed(native_read, reported):
    def capture(name):
        raw = item("windows", name, label=True, commands=False, state=("Value.IsReadOnly", True))
        if reported is not None:
            raw["nodes"][-1]["properties"].append(
                property_row("windows.uia", "Text.DocumentRange", provider_value(reported))
            )
        return document(native_read, raw)

    named, empty = capture("Save"), capture("")
    assert named[0].refs == empty[0].refs
    for before, after in ((named, empty), (empty, named)):
        change = delta(before, after)
        assert "2 static text" in change, (named[1].text, empty[1].text, change)
        if reported is not None:
            assert reported in change
        assert delta(after, after) == "Tree: unchanged"
    if reported is None:
        assert "2 static text (read-only), same name as 1" in named[1].text
        assert "same name" not in empty[1].text
    if reported == "Save":
        assert "2 static text (read-only) Name and value: Save" in named[1].text
        assert "2 static text (read-only) Value: Save" in empty[1].text


@pytest.mark.parametrize(
    "platform,key", [("macos", "AXDescription"), ("windows", "FullDescription"), ("linux", "description")]
)
def test_inherited_description_disappears_independently_of_name(native_read, platform, key):
    raw = item(platform, "Separate", label=True, commands=False)
    before = document(native_read, raw)
    target = raw["nodes"][-1]
    target["properties"].append(property_row(target["source"], key, provider_value("Save")))
    after = document(native_read, raw)
    assert before[0].refs == after[0].refs
    assert "2 static text Separate, Description: same text as element 1.Name" in delta(before, after)
    assert "2 static text Separate" in delta(after, before)
    assert "Description" not in delta(after, before)
    assert delta(after, after) == "Tree: unchanged"


def ax_caption(engine, owner, label, *, owner_description="", label_description=""):
    raw = item("macos", label, label=True, commands=False)
    props = raw["nodes"][1]["properties"]
    next(p for p in props if p["key"][-1] == "AXTitle")["value"] = provider_value(owner)
    for node, description in zip(raw["nodes"], ("", owner_description, label_description), strict=True):
        node["properties"].extend([ax_field("AXDescription", description), ax_relation("AXTitleUIElement", [])])
    return document(engine, raw)


def native_save_target(snap):
    return snap.capture.resolve_observed(
        ("session", "app", "window", "surface", "root"), [{"name": "Save"}], (), lambda: 1000
    )[:2]


@pytest.mark.parametrize("owner_named", [True, False])
@pytest.mark.parametrize("label_named", [True, False])
def test_folded_label_discloses_a_second_native_match_and_its_withdrawal(native_read, owner_named, label_named):
    def capture(label):
        return ax_caption(
            native_read,
            "Save" if owner_named else "",
            label if label_named else "",
            owner_description="" if owner_named else "Save",
            label_description="" if label_named else label,
        )

    named, empty, separate = map(capture, ("Save", "", "Other"))
    assert named[0].refs == empty[0].refs == separate[0].refs == {"0": "root", "1": "owner", "2": "target"}
    for (snap, doc), expected in (
        (named, ("failed", "ambiguous_target")),
        (empty, ("matched", "owner")),
        (separate, ("matched", "owner")),
    ):
        assert native_save_target(snap) == expected
        assert doc.text.count("Save") == doc.text.count("AXPress") == 1
        assert "1 button Save" in doc.text
    assert "2 static text" in separate[1].text and "Other" in separate[1].text
    if owner_named and label_named:
        hint = "same name on label 2"
    else:
        hint = "same text as label 2." + ("Name" if label_named else "Description")
    assert hint in named[1].text and hint in delta(empty, named)
    assert "1 button Save" in delta(named, empty) and "label 2" not in delta(named, empty)
    assert delta(named, named) == "Tree: unchanged"


def test_borrowed_caption_does_not_claim_both_objects_have_a_native_name(native_read):
    borrowed = ax_caption(native_read, "", "Save")
    local = ax_caption(native_read, "Save", "")
    assert native_save_target(borrowed[0]) == ("matched", "target")
    assert native_save_target(local[0]) == ("matched", "owner")
    for _, doc in (borrowed, local):
        assert "1 button Save" in doc.text and "same name" not in doc.text
    assert "caption from label 2.Name" in delta(local, borrowed)
    assert "1 button Save" in delta(borrowed, local) and "label 2" not in delta(borrowed, local)
