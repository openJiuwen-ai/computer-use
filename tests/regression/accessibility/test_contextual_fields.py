# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A redundant field must be redundant in its own context."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_contextual_members import commands
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def described_value(*, name="Direction", role="AXButton", value="North", description="North", limit=0, partial=None):
    raw = observation("macos")
    window = macos_node("root", "AXWindow", "Reading", box=(0, 0, 600, 420), children=["owner"])
    owner = macos_node("owner", role, name, box=(50, 26, 120, 28), children=[])
    values = {"AXEnabled": True, "AXValue": value, "AXValueDescription": description}
    if limit is not None:
        values.update(AXMinValue=0, AXMaxValue=limit)
    owner["properties"].append(ax_relation("AXParent", ["root"]))
    for key, item in values.items():
        field = ax_field(key, item)
        if key == partial:
            field["read"] = {"complete": False}
        owner["properties"].append(field)
    raw["nodes"] = [catalogued(window, []), catalogued(owner, [{"name": "AXShowMenu"}])]
    return raw


@pytest.mark.parametrize(
    "role,limit,attribute",
    [
        ("AXButton", 0, "rangeDescription"),
        ("AXTextField", 0, "rangeDescription"),
        ("AXButton", None, "valueDescription"),
    ],
)
def test_a_complete_value_already_says_what_the_provider_echoes(native_read, role, limit, attribute):
    snap, doc, root = trace_root(native_read, described_value(role=role, limit=limit))
    assert doc.text.count("North") == 1 and "Value: North" in doc.text and "Actions: AXShowMenu" in doc.text
    assert any(
        f["source"] == "1" and f["attribute"] == attribute and f["slot"] == "value" and f["kind"] == "equivalent"
        for f in root["fields"]
    )
    details = snap.numbered.element_details("1", [])
    source = "numeric_value" if limit is not None else "control_value"
    assert f'"{source}.description": "North"' in details and '"control_value.value": "North"' in details
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "fields,expected",
    [
        ({"description": "North east"}, "Range description: North east"),
        ({"value": "South"}, "Value: South"),
        ({"partial": "AXValue"}, "partial capture"),
        ({"partial": "AXValueDescription"}, "Range description: North"),
        ({"limit": 100}, "Range description: North"),
        ({"role": "AXSlider"}, "Range description: North"),
        ({"value": "North\nGate", "description": "North\nGate"}, "Range description:"),
    ],
)
def test_repeated_descriptions_remain_local_when_they_may_carry_an_independent_meaning(native_read, fields, expected):
    before = trace_root(native_read, described_value())[:2]
    other = trace_root(native_read, described_value(**fields))[:2]
    assert expected in other[1].text and "Range description:" in other[1].text
    assert expected in delta(before, other)
    assert "Value: North" in delta(other, before)


def strip(*, role="AXButton", value="", overlap=False, standalone=False, focus=False, missing=False, partial=False):
    raw = observation("macos")
    order = ["a"] if standalone else ["a", "b"]
    raw["nodes"] = [macos_node("root", "AXWindow", "Window", children=order)]
    for i, name in enumerate(order):
        box = None if missing and not i else (10 if overlap else 10 + 85 * i, 30, 80, 34)
        item = macos_node(name, role, ["Forward", "Back"][i], box=box, children=[])
        prop = ax_field("AXValue", "" if i else value)
        if partial and not i:
            prop["read"] = {"complete": False}
        item["properties"].extend(
            [
                ax_relation("AXParent", ["root"]),
                ax_field("AXFocused", focus and not i),
                prop,
            ]
        )
        raw["nodes"].append(catalogued(item, [{"name": "AXPress"}, {"name": "AXShowMenu"}]))
    return raw


def test_repeated_empty_command_attributes_are_local_details(native_read):
    snap, doc, plan = trace_root(native_read, strip())
    assert 'Value: ""' not in doc.text and doc.text.count("AXShowMenu") == 2 and doc.text.count("AXPress") == 2
    for ref in ("1", "2"):
        details = snap.numbered.element_details(ref, [])
        assert '"control_value.value": ""' in details and "AXPress" in details
        assert any(r["source"] == ref and r["attribute"] == "value" and r["kind"] == "details" for r in plan["fields"])
    filled = trace_root(native_read, strip(value="Ready"))[:2]
    assert 'Value: ""' not in filled[1].text
    assert "Back" not in delta((snap, doc), filled)
    assert "Ready" in delta((snap, doc), filled)
    cleared = delta(filled, (snap, doc))
    assert "Forward" in cleared and 'Value [element 1]: ""' in cleared
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options",
    [
        {"focus": True},
        {"standalone": True},
        {"missing": True},
        {"overlap": True},
        {"role": "AXTextField"},
        {"role": "AXCheckBox"},
        {"role": "AXPopUpButton"},
        {"partial": True},
    ],
)
def test_useful_and_unproven_empty_values_keep_their_own_source(native_read, options):
    _, doc, _ = trace_root(native_read, strip(**options))
    assert 'Value: ""' in doc.text or 'Value [elements 1, 2]: ""' in doc.text
    assert "Forward" in doc.text and ("Back" in doc.text or options.get("standalone"))


def test_an_empty_selection_report_does_not_make_a_repeated_button_a_text_input(native_read):
    def read(selection, *, partial=False, role="AXButton", value=""):
        raw = strip(role=role, value=value)
        for item in raw["nodes"][1:]:
            prop = ax_field("AXSelectedText", selection)
            if partial:
                prop["read"] = {"complete": False}
            item["properties"].append(prop)
        return trace_root(native_read, raw)[:2]

    empty = read("")
    assert 'Value: ""' not in empty[1].text
    assert "AXPress, AXShowMenu" in empty[1].text
    assert '"text.selected_text": ""' in empty[0].numbered.element_details("1", [])
    for report in [read("fragment"), read("", partial=True), read("", role="AXTextField")]:
        assert 'Value: ""' in report[1].text or 'Value [elements 1, 2]: ""' in report[1].text
    assert "fragment" in delta(empty, read("fragment"))
    assert 'Value [element 1]: ""' in delta(read("", value="Ready"), empty)


def row(*, move=False, action=False, title="Tools", focus=False, complete=True):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["item"]))
    holder = uia_node(
        "item",
        "ListItem",
        title,
        (0, 30, 145, 40),
        "root",
        ["button"],
        IsEnabled=True,
        IsKeyboardFocusable=focus,
        HasKeyboardFocus=focus,
    )
    button = uia_node(
        "button",
        "Button",
        "Tools",
        (300 if move else 2, 31, 143, 39),
        "item",
        [],
        IsEnabled=True,
        IsKeyboardFocusable=True,
    )
    command = "SelectionItem.Select" if action else "ScrollItem.ScrollIntoView"
    raw["nodes"].extend([commands(holder, command, complete=complete), commands(button, "Toggle.Toggle")])
    return raw


def test_a_passive_list_item_can_refer_to_its_only_tightly_fitting_control(native_read):
    snap, doc, trace = trace_root(native_read, row())
    assert doc.text.count("Tools") == 1
    assert "1 " in doc.text and "2 button Tools" in doc.text and "Toggle.Toggle" in doc.text
    assert "Tools" in snap.numbered.element_details("1", [])
    assert any(
        item["source"] == "1" and item["attribute"] == "name" and item["target"] == "2" for item in trace["fields"]
    )
    for change in ({"move": True}, {"action": True}, {"focus": True}, {"complete": False}, {"title": "Color"}):
        other = trace_root(native_read, row(**change))[:2]
        label = change.get("title", "Tools")
        assert other[1].text.count("Tools") == (1 if label == "Color" else 2)
        assert label in delta((snap, doc), other)
        assert "Tree: unchanged" not in delta(other, (snap, doc))


def toolbar(*, hint="Styles", displaced=False, interactive=False):
    raw = observation("macos")
    bar = macos_node("bar", "AXToolbar", "", box=(10, 5, 52, 50), children=["option"])
    bar["properties"].extend([ax_relation("AXParent", ["root"]), ax_field("AXHelp", hint)])
    toggle = macos_node("option", "AXCheckBox", "Styles", box=(170 if displaced else 11, 6, 50, 48), children=[])
    toggle["properties"].extend([ax_relation("AXParent", ["bar"]), ax_field("AXValue", 1)])
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Review", children=["bar"]),
        catalogued(bar, [{"name": "AXPress"}] if interactive else []),
        catalogued(toggle, [{"name": "AXPress"}]),
    ]
    return raw


def test_toolbar_help_that_is_exactly_the_single_contained_control_title(native_read):
    before = trace_root(native_read, toolbar())[:2]
    assert before[1].text.count("Styles") == 1
    assert "AXPress" in before[1].text and "Styles" in before[0].numbered.element_details("1", [])
    for options in ({"hint": "Styles (Ctrl+Y)"}, {"displaced": True}, {"interactive": True}):
        after = trace_root(native_read, toolbar(**options))[:2]
        assert "Help: Styles" in after[1].text and "Help: Styles" in delta(before, after)
        assert "Tree: unchanged" not in delta(after, before)


def test_focus_on_a_toolbar_is_independent_of_which_title_supplies_its_help(native_read):
    frame = toolbar()
    frame["nodes"][1]["properties"].extend(
        [
            ax_field("AXFocused", False),
            ax_field("settable.AXFocused", True),
            ax_field("AXEnabled", True),
        ]
    )
    snap, doc, _ = trace_root(native_read, frame)
    assert "1 toolbar" in doc.text and '"kind":"focus","available":true' in snap.numbered.element_details("1", [])
    assert doc.text.count("Styles") == 1 and "Styles" in snap.numbered.element_details("1", [])


def radio_group(active=1, *, commands=True):
    raw = observation("macos")
    names = ["Home", "Alerts", "Timer", "Other"]
    raw["nodes"] = [macos_node("root", "AXWindow", "Example", children=names)]
    for i, title in enumerate(names):
        button = macos_node(title, "AXRadioButton", title, box=(i * 70, 12, 69, 34), children=[])
        button["properties"].extend(
            [
                ax_relation("AXParent", ["root"]),
                ax_field("AXEnabled", True),
                ax_field("AXValue", int(i == active)),
            ]
        )
        raw["nodes"].append(catalogued(button, [{"name": "AXPress"}] if commands else []))
    return raw


def test_equal_neighbouring_choices_have_their_own_explicit_state(native_read):
    before, after = [trace_root(native_read, radio_group(i))[:2] for i in (1, 2)]
    for label, ref, state in [("Home", 1, "off"), ("Alerts", 2, "on"), ("Timer", 3, "off")]:
        line = next(line for line in before[1].text.splitlines() if label in line)
        assert line.strip().startswith(f"{ref} radio button ({state}) {label}")
        assert " | " not in line and "AXPress" in line
    assert "2 radio button (off) Alerts" in delta(before, after)
    assert "3 radio button (on) Timer" in delta(before, after)
    assert "AXPress" in after[0].numbered.element_details("3", [])
    assert delta(before, before) == "Tree: unchanged"


def test_short_choice_group_keeps_its_measured_row_and_names_each_state(native_read):
    first, second = [trace_root(native_read, radio_group(i, commands=False))[:2] for i in (1, 2)]
    assert "1 radio button (off) Home | 2 radio button (on) Alerts | 3 radio button (off) Timer" in first[1].text
    update = delta(first, second)
    assert "2 radio button (off) Alerts | 3 radio button (on) Timer" in update
    assert "( )" not in first[1].text and "(*)" not in first[1].text
    assert delta(first, first) == "Tree: unchanged"


def test_choice_and_enablement_share_the_same_state_list(native_read):
    raw = radio_group(commands=False)
    key = raw["nodes"][2]
    key["properties"] = [ax_field("AXEnabled", False) if p["key"][1] == "AXEnabled" else p for p in key["properties"]]
    text = trace_root(native_read, raw)[1].text
    assert "2 radio button (on, disabled) Alerts" in text
    assert text.count("Alerts") == 1


def popup_control(*, expanded=False, popup=True, partial=None, role="AXPopUpButton"):
    raw = strip(role=role, standalone=True)
    for key, value in [("AXHasPopup", popup), ("AXExpanded", expanded)]:
        if value is None:
            continue
        field = ax_field(key, value)
        if partial == key:
            field["read"] = {"complete": False}
        raw["nodes"][1]["properties"].append(field)
    return raw


@pytest.mark.parametrize("role", ["AXPopUpButton", "AXMenuButton"])
def test_one_popup_state_claims_both_sources_and_keeps_its_commands(native_read, role):
    def render(value):
        snap, doc, plan = trace_root(native_read, popup_control(expanded=value, role=role))
        state = "expanded" if value else "collapsed"
        assert f'Forward, Popup: {state}, Value: "", Actions: AXPress, AXShowMenu' in doc.text
        assert doc.text.count(state) == 1 and "Has popup:" not in doc.text
        fields = [f["attribute"] for f in plan["fields"] if f["source"] == "1" and f["slot"] == "hasPopup"]
        assert sorted(fields) == ["expanded", "hasPopup"]
        return snap, doc

    closed, opened = render(False), render(True)
    assert "Popup: expanded" in delta(closed, opened)
    assert "Popup: collapsed" in delta(opened, closed)
    assert delta(closed, closed) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options, evidence",
    [
        ({"expanded": None}, "Has popup: true"),
        ({"popup": False}, "Has popup: false"),
        ({"popup": None}, "(collapsed)"),
        ({"partial": "AXHasPopup"}, "(collapsed)"),
        ({"partial": "AXExpanded"}, "expansion unknown [partial report collapsed]"),
        ({"role": "AXComboBox"}, "Has popup: true"),
    ],
)
def test_an_unproven_popup_state_keeps_only_the_reports_it_has(native_read, options, evidence):
    closed = trace_root(native_read, popup_control())[:2]
    other = trace_root(native_read, popup_control(**options))[:2]
    for text in [other[1].text, delta(closed, other)]:
        assert evidence in text and "Popup: collapsed" not in text
        assert "AXShowMenu" in text


def test_wide_popup_commands_keep_names_and_menus_with_their_own_number(native_read):
    before, after = [trace_root(native_read, strip(role="AXPopUpButton", value=v))[:2] for v in ("", "East | West")]
    for doc in (before[1], after[1]):
        rows = [line.strip() for line in doc.text.splitlines() if "pop up button" in line]
        assert len(rows) == 2
        assert rows[0].startswith("1 pop up button Forward") and rows[1].startswith("2 pop up button Back")
        assert all(row.count("Actions: AXPress, AXShowMenu") == 1 for row in rows)
    update = delta(before, after)
    assert '1 pop up button Forward, Value: "East | West"' in update
    assert "Back" not in update
    assert 'Value: ""' in delta(after, before)


def commands_in_band(*, y=0, width=784, height=44, peers=3, displaced=False, note=False):
    raw = observation("macos")
    titles = ["Project", "History", "Language"][:peers]
    group = macos_node("bar", "AXGroup", "", box=(8, y, width, height), children=titles + (["note"] if note else []))
    group["properties"].append(ax_relation("AXParent", ["root"]))
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Example", box=(0, 0, 800, 600), children=["bar"]),
        catalogued(group, [{"name": "AXShowMenu"}]),
    ]
    for index, name in enumerate(titles):
        dy = 150 if displaced and index == 2 else 0
        bounds = (18 + index * (width - 100) / 2, y + height * 0.1 + dy, 80, height * 0.8)
        item = macos_node(name, "AXPopUpButton" if index == 2 else "AXButton", name, box=bounds, children=[])
        item["properties"].extend([ax_relation("AXParent", ["bar"]), ax_field("AXEnabled", True)])
        raw["nodes"].append(catalogued(item, [{"name": "AXPress"}, {"name": "AXShowMenu"}]))
    if note:
        wrapper = macos_node("note", "AXGroup", "", box=(747, y + 5, 30, 27), children=["letter"])
        wrapper["properties"].append(ax_relation("AXParent", ["bar"]))
        value = macos_node("letter", "AXStaticText", "", box=(752, y + 8, 23, 23), children=[])
        value["properties"].extend([ax_relation("AXParent", ["note"]), ax_field("AXValue", "Y")])
        raw["nodes"].extend(catalogued(n, [{"name": "AXShowMenu"}]) for n in (wrapper, value))
    return raw


def test_a_relative_position_must_not_reformat_the_groups_children(native_read):
    top, middle = [trace_root(native_read, commands_in_band(y=y, note=True))[1].text for y in (0, 250)]
    assert "5 container Actions: AXShowMenu > 6 static text Value: Y" in middle
    assert top == middle.replace("1 container", "Region [top]: 1 container")


def test_edge_band_describes_position_relative_to_the_region_without_inventing_a_landmark(native_read):
    top, middle, bottom = [trace_root(native_read, commands_in_band(y=y))[:2] for y in (0, 200, 556)]
    for pos, (snap, doc) in (("top", top), ("bottom", bottom)):
        assert f"Region [{pos}]: 1 container Actions: AXShowMenu" in doc.text
        assert "4 pop up button Language" in doc.text and "Toolbar" not in doc.text
        assert "AXPress" in snap.numbered.element_details("4", [])
        assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
        assert f"Region [{pos}]" in delta(middle, (snap, doc))
        assert "Tree: unchanged" not in delta((snap, doc), middle)
    assert "Region [top]" not in middle[1].text
    assert "Region [bottom]" in delta(top, bottom)


@pytest.mark.parametrize("options", [{"height": 1}, {"width": 320}, {"peers": 1}, {"displaced": True}])
def test_neither_an_edge_coordinate_nor_a_collapsed_strip_establishes_an_edge_band(native_read, options):
    _, doc, _ = trace_root(native_read, commands_in_band(**options))
    assert "Project" in doc.text and "AXPress" in doc.text
    assert "Region [top]" not in doc.text


def status_bar(*, value="", narrow=2, action=None, hint=None, partial=False, focus=False, title="Page 1 of 3"):
    raw = observation("macos")
    line = macos_node("status", "AXGroup", "Summary", box=(0, 331, 600, 28), children=["count", "edge"])
    line["properties"].append(ax_relation("AXParent", ["root"]))
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Report", box=(0, 0, 600, 360), children=["status"]),
        catalogued(line, [{"name": "AXShowMenu"}]),
    ]
    for i, (key, text) in enumerate([("count", title), ("edge", value)]):
        bounds = (590 - narrow, 335, narrow, 20) if i else (5, 335, 140, 20)
        leaf = macos_node(key, "AXStaticText", "", box=bounds, children=[])
        leaf["properties"].extend(
            [
                ax_field("AXValue", text),
                ax_relation("AXParent", ["status"]),
                ax_field("AXEnabled", True),
                ax_field("AXFocused", bool(i and focus)),
            ]
        )
        if hint and i:
            leaf["properties"].append(ax_field("AXHelp", hint))
        raw["nodes"].append(catalogued(leaf, [{"name": action}] if i and action else [], not (partial and i)))
    return raw


@pytest.mark.parametrize("narrow", [1, 2, 4])
def test_an_empty_measured_text_stub_survives_in_details_and_updates(native_read, narrow):
    blank, full = [trace_root(native_read, status_bar(value=v, narrow=narrow))[:2] for v in ("", "0")]
    snap, doc = blank
    assert "Page 1 of 3" in doc.text and 'Value: ""' not in doc.text and "3 static text" not in doc.text
    assert snap.refs["3"] == "edge" and '"control_value.value": ""' in snap.numbered.element_details("3", [])
    assert "3 static text Value: 0" in delta(blank, full)
    assert 'Value [element 3]: ""' in delta(full, blank)
    assert delta(blank, blank) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options, marker",
    [
        ({"narrow": 60}, 'Value: ""'),
        ({"action": "AXPress"}, "AXPress"),
        ({"hint": "Notice"}, "Notice"),
        ({"focus": True}, "reports focus"),
        ({"partial": True}, "Action list: incomplete"),
        ({"title": ""}, 'Value: ""'),
        ({"value": "!"}, "Value: !"),
    ],
)
def test_missing_context_or_an_independent_text_report_is_not_a_stub(native_read, options, marker):
    _, doc, _ = trace_root(native_read, status_bar(**options))
    assert "3 static text" in doc.text and marker in doc.text
