# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Literal text reuse keeps the two native targets and the adjacent control independent."""

import pytest
from computer_use.identity import Record
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_local_menu import HINT
from regression.accessibility.test_read_incremental_context import captured
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


@pytest.fixture
def presenter():
    out = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        yield out
    finally:
        out.close()


def text_pair(
    engine,
    source,
    *,
    change=None,
    label="Destination",
    name="Destination",
    placeholder="Destination",
    value="",
    incomplete=None,
    owner_role="AXStaticText",
):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Panel", children=["row"])
    checkbox = change in ("checked", "unchecked")
    members = ["input", "outer", "other"] if checkbox else ["outer", "input", "other"]
    row = macos_node("row", "AXGroup", "", children=members, action="AXShowMenu")
    row["properties"].append(ax_relation("AXParent", ["root"]))
    title = {"AXGroup": label, "AXTextArea": "Memo"}.get(owner_role, "")
    command = "AXPress" if change == "outer-command" else "AXShowMenu"
    outer = macos_node("outer", owner_role, title, children=["inner"], action=command)
    outer["properties"].append(ax_relation("AXParent", ["row"]))
    if owner_role == "AXGroup":
        outer["properties"].append(ax_field("AXSubrole", "AXApplicationStatus"))
    if owner_role != "AXGroup":
        outer["properties"].append(ax_field("AXValue", label))
    action = {"command": "AXPress", "missing": None}.get(change, "AXShowMenu")
    inner = macos_node("inner", "AXStaticText", label if change == "title" else "", children=[], action=action)
    inner["properties"].extend(
        [
            ax_relation("AXParent", ["row" if change == "conflict" else "outer"]),
            ax_field("AXValue", "Departure" if change == "value" else label),
        ]
    )
    if change == "partial":
        read = outer["properties"][2]["read"]
        read["complete"] = False
        for field, item in read["details"]:
            if field in ("state", "total"):
                item["data"] = "partial" if field == "state" else 2
    if change == "help":
        outer["properties"].append(ax_field("AXHelp", "Only this target"))
    if change == "disabled":
        inner["properties"].append(ax_field("AXEnabled", False))
    role = "AXCheckBox" if checkbox else "AXTextField"
    control = macos_node("input", role, name, children=[], action="AXShowMenu")
    if checkbox:
        value = int(change == "checked")
    control["properties"].extend([ax_relation("AXParent", ["row"]), ax_field("AXValue", value)])
    if change in ("link", "outer-link"):
        target = outer if change == "outer-link" else inner
        target["properties"].append(ax_relation("AXServesAsTitleForUIElements", ["input"]))
        control["properties"].append(ax_relation("AXTitleUIElement", [target["id"]]))
    if placeholder is not None and not checkbox:
        control["properties"].append(ax_field("AXPlaceholderValue", placeholder))
    other = macos_node("other", "AXStaticText", "", children=[], action="AXShowMenu")
    other["properties"].extend([ax_relation("AXParent", ["row"]), ax_field("AXValue", label)])
    raw["nodes"] = [root, row, outer, inner, control, other]
    if incomplete:
        index, field = incomplete
        props = raw["nodes"][index]["properties"]
        if field == "AXNumberOfCharacters":
            props.append(ax_field(field, 91))
        else:
            next(p for p in props if p["key"][-1] == field)["read"] = {"complete": False}
    return captured(engine, source, raw, {node["id"]: str(i) for i, node in enumerate(raw["nodes"])})


PAIR = "2 static text Value: Destination, Actions: AXShowMenu > 3 static text (same Value), Actions: AXShowMenu"


def test_same_static_value_keeps_both_targets_and_their_native_commands(native_read):
    source = Record()
    frame = text_pair(native_read, source)
    text = frame["state"].text
    assert PAIR in text
    assert "4 text field" in text and "5 static text Value: Destination, Actions: AXShowMenu" in text
    assert HINT not in text
    snapshot = frame["document"].parts[0].prepared.snapshot.numbered
    for ref, target in [("2", "outer"), ("3", "inner")]:
        assert frame["refs"][ref] == target
        details = snapshot.element_details(ref, [])
        assert "AXShowMenu" in details and "Destination" in details


@pytest.mark.parametrize(
    "change, evidence",
    [
        ("command", "AXPress"),
        ("link", "3 static text Value: Destination, Labels for: 4"),
        ("outer-link", "2 static text Value: Destination, Labels for: 4"),
        ("outer-command", "AXPress"),
        ("missing", "Action list: incomplete"),
        ("partial", "Children: 1/2"),
        ("conflict", "Destination"),
        ("value", "Departure"),
        ("disabled", "disabled"),
        ("help", "Only this target"),
        ("title", "Destination"),
    ],
)
def test_an_independent_change_breaks_and_restores_the_pair(native_read, presenter, change, evidence):
    source = Record()
    original = text_pair(native_read, source)
    presenter.delivered(original)
    changed = text_pair(native_read, source, change=change)
    for text in [changed["state"].text, presenter.text(changed)]:
        assert PAIR not in text
        assert evidence in text and "Presentation fallback" not in text
    presenter.delivered(changed)
    assert PAIR in presenter.text(original)
    presenter.delivered(original)
    assert "Tree: unchanged" in presenter.text(original)


def test_literal_punctuation_previews_and_empty_values_are_not_new_command_or_value_facts(native_read):
    source = Record()
    escaped = text_pair(native_read, source, label="East | West, +menu")["state"].text
    assert PAIR.replace("Destination", '"East | West, +menu"') in escaped
    for value in ["", "\u200b", "📦" * 80]:
        text = text_pair(native_read, source, label=value)["state"].text
        assert "same Value" not in text
        assert "2 static text" in text and "3 static text" in text


@pytest.mark.parametrize(
    "options, expected",
    [
        ({"placeholder": None}, "Destination, Value:"),
        ({"placeholder": "destination"}, "Destination, Placeholder: destination"),
        ({"placeholder": "Destination "}, 'Destination, Placeholder: "Destination "'),
        ({"name": ""}, "Placeholder: Destination"),
        ({"name": "Name and placeholder: City", "placeholder": None}, '"Name and placeholder: City"'),
    ],
)
def test_only_the_same_controls_literal_name_can_also_be_its_placeholder(native_read, presenter, options, expected):
    source = Record()
    start = text_pair(native_read, source)
    shown = '4 text field Name and placeholder: Destination, Value: "", Actions: AXShowMenu'
    assert shown in presenter.text(start)
    presenter.delivered(start)
    changed = text_pair(native_read, source, **options)
    for text in [changed["state"].text, presenter.text(changed)]:
        assert "field Name and placeholder:" not in text
        assert expected in text and "4 text field" in text
    presenter.delivered(changed)
    assert shown in presenter.text(start)


def test_an_actual_value_equal_to_a_placeholder_is_still_a_value(native_read):
    name = "Order: 批次 | Destination"
    frame = text_pair(native_read, Record(), name=name, placeholder=name, value=name)
    assert f'4 text field Name and placeholder: "{name}", Value: "{name}", Actions: AXShowMenu' in frame["state"].text
    details = frame["document"].parts[0].prepared.snapshot.numbered.element_details("4", [])
    assert name in details and "AXShowMenu" in details


@pytest.mark.parametrize(
    "index, field",
    [
        (2, "AXValue"),
        (3, "AXValue"),
        (2, "AXNumberOfCharacters"),
        (3, "AXNumberOfCharacters"),
        (4, "AXTitle"),
        (4, "AXPlaceholderValue"),
    ],
)
def test_a_partial_prefix_does_not_establish_equality_of_the_full_fields(native_read, presenter, index, field):
    source = Record()
    original = text_pair(native_read, source)
    presenter.delivered(original)
    frame = text_pair(native_read, source, incomplete=(index, field))
    text = frame["state"].text
    if index == 4:
        assert "4 text field Destination, Placeholder: Destination" in text
        assert PAIR in text
    else:
        assert "4 text field Name and placeholder: Destination" in text
        for ref in (2, 3):
            qualifier = "[partial capture; no continuation] " if (index, field) == (ref, "AXValue") else ""
            line = f"{ref} static text Value: {qualifier}Destination, Actions: AXShowMenu"
            assert line in text
            if ref == 3 or qualifier:
                assert line in presenter.text(frame)
    assert "Presentation fallback" not in text
    if index == 4:
        assert "4 text field Destination, Placeholder: Destination" in presenter.text(frame)
    presenter.delivered(frame)
    assert ("Name and placeholder: Destination" if index == 4 else PAIR) in presenter.text(original)


@pytest.mark.parametrize(
    "owner, expected",
    [
        (
            "AXGroup",
            (
                "2 status Shipping destination, Actions: AXShowMenu > "
                "3 static text (Value matches parent name), Actions: AXShowMenu"
            ),
        ),
        (
            "AXTextArea",
            (
                "2 text area Memo, Value: Shipping destination, Actions: AXShowMenu, Enabled: ?"
                "\n\t\t\t3 static text Value: Shipping destination, Actions: AXShowMenu"
            ),
        ),
    ],
)
def test_only_the_unary_display_child_can_match_a_literal_parent_name_or_input_value(
    native_read, presenter, owner, expected
):
    source = Record()
    initial = text_pair(native_read, source, label="Shipping destination", owner_role=owner)
    assert expected in presenter.text(initial)
    presenter.delivered(initial)
    changed = text_pair(native_read, source, label="Shipping destination", owner_role=owner, change="value")
    for text in [changed["state"].text, presenter.text(changed)]:
        assert "3 static text Value: Departure, Actions: AXShowMenu" in text and expected not in text
    presenter.delivered(changed)
    assert expected.replace("\n", "\n~") in presenter.text(initial)


def test_a_longer_description_of_a_short_name_does_not_replace_the_two_literals(native_read):
    frame = text_pair(native_read, Record(), label="A", owner_role="AXGroup")
    text = frame["state"].text
    assert "2 status A, Actions: AXShowMenu" in text
    assert "3 static text Value: A, Actions: AXShowMenu" in text


@pytest.mark.parametrize("complete", [True, False])
def test_atspi_placeholder_comparison_leaves_unavailable_input_and_action_evidence_intact(native_read, complete):
    raw = observation("linux")
    target = raw["nodes"][0]
    target["properties"] = [
        property_row(target["source"], name, provider_value(value))
        for name, value in [("role", "entry"), ("name", "City"), ("attributes", {"placeholder-text": "City"})]
    ]
    target["properties"][-1]["read"] = {"complete": complete}
    text = captured(native_read, Record(), raw, {"root": "0"})["state"].text
    title = "Name and placeholder: City" if complete else "City, Placeholder: City"
    assert f"0 text field {title}, Value: <unavailable>, Action list: incomplete" in text


def test_equal_sibling_text_never_receives_a_checkbox_state_or_an_unreported_label_relation(native_read, presenter):
    source = Record()
    for state, glyph in [("unchecked", "[ ]"), ("checked", "[x]"), ("unchecked", "[ ]")]:
        frame = text_pair(native_read, source, change=state)
        full = frame["state"].text
        control = f"4 {glyph} check box Destination, Actions: AXShowMenu"
        assert full.index(control) < full.index(PAIR)
        assert "Labels for:" not in full
        assert control in presenter.text(frame)
        presenter.delivered(frame)


def test_group_label_tracks_the_reported_owner_without_adopting_its_text(native_read, presenter):
    source = Record()

    def read(owner, *, mirrored=False):
        raw = observation("macos")
        root = macos_node("root", "AXWindow", "Panel", children=["first", "second"])
        first = macos_node("first", "AXGroup", "", children=["caption", "input"], action="AXShowMenu")
        caption = macos_node("caption", "AXStaticText", "", children=[], action="AXShowMenu")
        caption["properties"].append(ax_field("AXValue", "Code "))
        target = macos_node("input", "AXTextField", "Code", children=[], action="AXShowMenu")
        target["properties"].extend([ax_relation("AXParent", ["first"]), ax_field("AXValue", "")])
        if owner:
            target["properties"].append(ax_relation("AXTitleUIElement", [owner]))
        if mirrored:
            first["properties"].append(ax_relation("AXServesAsTitleForUIElements", ["input"]))
        first["properties"].append(ax_relation("AXTitleUIElement", ["first"]))
        second = macos_node("second", "AXGroup", "Alternate", children=[], action="AXShowMenu")
        raw["nodes"] = [root, first, caption, target, second]
        return captured(native_read, source, raw, {node["id"]: str(i) for i, node in enumerate(raw["nodes"])})

    for owner, label in [("first", "1 container"), ("second", "4 container Alternate,"), (None, None)]:
        frame = read(owner)
        body, delta = frame["state"].text, presenter.text(frame)
        assert '3 text field Code, Value: "", Actions: AXShowMenu' in body
        assert '2 static text Value: "Code ", Actions: AXShowMenu' in body
        if label:
            assert body.count("Labels for:") == 1
            assert f"{label} Labels for: 3, Actions: AXShowMenu" in body
            assert f"{label} Labels for: 3, Actions: AXShowMenu" in delta
        else:
            assert "Labels for:" not in body
            assert "4 container Alternate, Actions: AXShowMenu" in delta
        presenter.delivered(frame)
        assert "Tree: unchanged" in presenter.text(frame)

    mirrored = read("first", mirrored=True)["state"].text
    assert "1 container Labels for: 3, Actions: AXShowMenu" in mirrored
    assert mirrored.count("Labels for:") == 1
