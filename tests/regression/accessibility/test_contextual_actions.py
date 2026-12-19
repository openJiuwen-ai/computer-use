# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Advertise the command, accepted spelling and receiver together."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def catalogued(node, actions, complete=True):
    node["properties"].append(property_row("toolkit", "actions", provider_value(actions), read={"complete": complete}))
    return node


def command(title, *, target="0x0", selector="(null)"):
    return {"name": f"Name:{title}\nTarget:{target}\nSelector:{selector}", "description": title}


def nested_command(platform, *, invoke=True, passive=False, offset=0, partial=False, menu=True):
    raw = observation(platform)
    mac = platform == "macos"
    if mac:
        raw["nodes"] = [macos_node("root", "AXWindow", "Canvas", children=["outer"])]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["outer"]))
    for key, parent, children in (
        ("outer", "root", ["inner"]),
        ("inner", "outer", ["button"]),
        ("button", "inner", []),
    ):
        control = key == "button"
        box = (32 + (offset if control else 0), 10, 36, 36)
        title = "Compass" if control else ""
        actions = ["AXCancel", "AXShowMenu"] if mac else ["Toggle.Toggle"]
        if control and mac and not menu:
            actions.remove("AXShowMenu")
        if control and invoke:
            actions.insert(0, "AXPress" if mac else "Invoke.Invoke")
        if not control and passive:
            actions.clear()
        if mac:
            node = macos_node(key, "AXButton" if control else "AXGroup", title, box=box, children=children)
            node["properties"].extend([ax_relation("AXParent", [parent]), ax_field("AXEnabled", True)])
            if control:
                node["properties"].append(ax_field("AXValue", "North"))
        else:
            node = uia_node(key, "Button" if control else "Group", title, box, parent, children, IsEnabled=True)
        raw["nodes"].append(catalogued(node, [{"name": a} for a in actions], not (control and partial)))
    return raw


def nested_view(engine, platform, **kwargs):
    raw = nested_command(platform, **kwargs)
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    snap = numbered(frame.capture("window", ["nativeActionIntents"]))
    return snap, DisplayDocument.tree(prepare_snapshot(snap, public_api=True)).scoped(("window",))


@pytest.mark.parametrize(
    ("platform", "key", "common"), [("macos", "AXPress", "AXShowMenu"), ("windows", "Invoke.Invoke", "Toggle.Toggle")]
)
def test_compound_exposes_the_distinct_receiver_even_when_click_would_normally_imply_it(
    native_read, platform, key, common
):
    before = nested_view(native_read, platform, invoke=False)
    snap, doc = after = nested_view(native_read, platform)
    line = next(line for line in doc.text.splitlines() if "3 button Compass" in line)
    assert key in line.partition(" [1")[0] and line.count(key) == 1
    assert "[1 " in line and "Parent [2 container" in line
    assert common in line and common in snap.numbered.element_details("3", [])
    for ref in ("1", "2"):
        details = snap.numbered.element_details(ref, [])
        assert common in details and key not in details
    assert key not in before[1].text
    assert key in delta(before, after)
    assert "3 button Compass" in delta(after, before)
    assert delta(after, after) == "Tree: unchanged"


def test_compound_partial_commands_keep_the_distinction_and_uncertainty(native_read):
    _, doc = nested_view(native_read, "macos", partial=True)
    line = next(line for line in doc.text.splitlines() if "3 button Compass" in line)
    assert "AXCancel, AXPress, AXShowMenu" in line.partition(" [1")[0] and "incomplete" in line


@pytest.mark.parametrize("kwargs", [{"passive": True}, {"offset": 96}])
def test_a_passive_or_remote_wrapper_does_not_turn_every_button_into_an_explicit_invoke(native_read, kwargs):
    _, doc = nested_view(native_read, "macos", menu=False, **kwargs)
    assert "3 button Compass" in doc.text and "AXPress" not in doc.text
    _, dual = nested_view(native_read, "macos", **kwargs)
    assert "3 button Compass, Value: North, Actions: AXCancel, AXPress, AXShowMenu" in dual.text


def action_frame(*, extra=(), complete=True, **params):
    raw = observation("macos")
    actions = [command("Move", **params), command("Remove"), *extra]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Example", children=["handle"]),
        catalogued(macos_node("handle", "AXGroup", "Tool", children=[]), actions, complete),
    ]
    return raw


def handle_commands(snap):
    rows, _ = snap.numbered.retained_bindings(("session", None, None, "surface", None), False)
    return next(row["action_aliases"] for row in rows if row["node"] == "handle")


def test_unique_action_description_preserves_the_original_command_binding(native_read):
    snap, doc = document(native_read, action_frame())
    assert "Secondary Actions: Move, Remove" in doc.text
    assert "Target:0x0" not in doc.text and "Selector:" not in doc.text
    assert handle_commands(snap) == {"Move": command("Move")["name"], "Remove": command("Remove")["name"]}
    assert '"Move"' in snap.numbered.element_details("1", [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_standard_keys_and_aliases_keep_their_own_spelling_in_a_mixed_catalogue(native_read):
    _, doc = document(native_read, action_frame(extra=[{"name": "AXShowMenu", "description": "Show menu"}]))
    assert "Actions: AXShowMenu, Move" in doc.text and "Name:Move" not in doc.text


@pytest.mark.parametrize(
    "aliases",
    [
        [command("Café"), command("Cafe\u0301")],
        [command("K"), {"name": "\u212a", "description": "Other"}],
        [command("가"), {"name": "Other", "description": "\u1100\u1161"}],
        [command("A\u200bB"), command("AB")],
        [command("K"), {**command("\u212a"), "description": "Other"}],
    ],
)
def test_native_unicode_comparison_and_invisible_text_cannot_hide_a_command_key(native_read, aliases):
    frame = action_frame()
    frame["nodes"][1] = catalogued(macos_node("handle", "AXGroup", "Tool", children=[]), aliases)
    snap, doc = document(native_read, frame)
    commands = handle_commands(snap)
    assert sorted(commands.values()) == sorted(a["name"] for a in aliases)
    assert all(key.isascii() and key in doc.text for key in commands)
    details = snap.numbered.element_details("1", [])
    assert all(json.dumps(key) in details for key in commands)


@pytest.mark.parametrize(
    "params",
    [
        {"extra": [{"name": "Other", "description": "Move"}]},
        {"extra": [{"name": "Move", "description": "Other"}]},
        {"extra": [{"name": "AXPress"}]},
        {"target": "0x1"},
        {"selector": "apply:"},
        {"complete": False},
    ],
)
def test_ambiguous_or_uncertain_alias_retains_the_exact_command(native_read, params):
    before = document(native_read, action_frame())
    updated = document(native_read, action_frame(**params))
    raw = command("Move", **{k: v for k, v in params.items() if k in ("target", "selector")})["name"]
    key, = (alias for alias, name in handle_commands(updated[0]).items() if name == raw)
    assert key in updated[1].text
    if any(extra.get("name") == "Move" or extra.get("description") == "Move" for extra in params.get("extra", ())):
        assert key.startswith("Move_")
    for change in (delta(before, updated), delta(updated, before)):
        assert "Tree: diff" in change
        if updated[1].text == before[1].text:
            assert "Action mapping changed for element 1" in change
        else:
            assert "Move" in change


def layered_control(
    *, marker="\ue704", left=10, title="Library", action="AXShowMenu", complete=True, state=None, lifted=None
):
    raw = observation("macos")
    rect = (left, 17, 46, 46)
    center = (left + 6, 22, 33, 32) if lifted is None else (left + 8, 23, 29, 29)
    mark = (left + 8, 23, 28, 28) if lifted is None else (left + 8 + lifted, 22, 29, 30)
    specs = [
        ("root", "AXWindow", "Editor", None, (0, 0, 800, 560), ["tab"], []),
        ("tab", "AXRadioButton", "Library", "root", rect, ["holder", "edge"], ["AXPress", "AXShowMenu"]),
        ("holder", "AXGroup", title, "tab", rect, ["center"], ["AXShowMenu"]),
        ("center", "AXGroup", "", "holder", center, ["mark"], [action]),
        ("mark", "AXStaticText", "", "center", mark, [], ["AXShowMenu"]),
        ("edge", "AXGroup", "", "tab", (left + 3, 19, 39, 40), [], ["AXShowMenu"]),
    ]
    raw["nodes"] = []
    for key, role, name, parent, box, children, actions in specs:
        node = macos_node(key, role, name, box=box, children=children)
        if parent:
            node["properties"].append(ax_relation("AXParent", [parent]))
        if key == "mark":
            node["properties"].append(ax_field("AXValue", marker))
        if key == "center" and state:
            node["properties"].append(ax_field(*state))
        raw["nodes"].append(catalogued(node, [{"name": a} for a in actions], complete or key != "center"))
    return raw


def inner_image(*, owner="AXButton", value="", label="Back", image_name="", extra=None, offset=0, complete=True):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Editor", box=(0, 0, 640, 480), children=["back"])
    control = macos_node("back", owner, "", box=(10, 12, 28, 24), children=["picture"])
    image = macos_node("picture", "AXImage", image_name, box=(16 + offset, 16, 16, 16), children=[])
    for parent, part in (("root", control), ("back", image)):
        part["properties"].extend([ax_relation("AXParent", [parent]), ax_field("AXEnabled", True)])
    control["properties"].extend([ax_field("AXDescription", label), ax_field("AXValue", "")])
    image["properties"].append(ax_field("AXValue", value))
    acts = [{"name": "AXShowMenu"}]
    if extra:
        acts.append({"name": extra})
    raw["nodes"] = [
        root,
        catalogued(control, [{"name": "AXPress"}, {"name": "AXShowMenu"}]),
        catalogued(image, acts, complete),
    ]
    return raw


@pytest.mark.parametrize("owner", ["AXButton", "AXGroup"])
def test_an_empty_icon_and_the_enclosing_command_still_have_different_actions(native_read, owner):
    snap, doc, root = trace_root(native_read, inner_image(owner=owner))
    control = next(line for line in doc.text.splitlines() if "Back" in line)
    assert 'Value: ""' not in doc.text
    assert "Actions: AXPress, AXShowMenu" in control and "[2 image Actions: AXShowMenu]" in control
    assert {f["source"] for f in root["fields"] if f["attribute"] == "value" and f["kind"] == "details"} == {"1", "2"}
    assert "AXPress" in snap.numbered.element_details("1", [])
    assert "AXShowMenu" in snap.numbered.element_details("2", []) and "AXPress" not in snap.numbered.element_details(
        "2", []
    )
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "opts,expected",
    [
        ({"value": "Unread"}, "Unread"),
        ({"image_name": "Back image"}, "Back image"),
        ({"extra": "AXPress"}, "AXPress"),
        ({"offset": 40}, 'Value: ""'),
        ({"complete": False}, "incomplete"),
        ({"label": ""}, 'Value: ""'),
    ],
)
def test_an_icon_keeps_its_own_content_commands_and_uncertainty(native_read, opts, expected):
    before = trace_root(native_read, inner_image())[:2]
    after = trace_root(native_read, inner_image(**opts))[:2]
    assert "[2 image Actions: AXShowMenu]" not in after[1].text
    line = next(line for line in after[1].text.splitlines() if "2 image" in line)
    assert expected in line and expected in delta(before, after)
    assert "2 image" in delta(after, before)


@pytest.mark.parametrize("left", [10, -250])
def test_overlay_keeps_each_menu_receiver_and_shows_who_can_press(native_read, left):
    snap, doc, _ = trace_root(native_read, layered_control(left=left))
    assert doc.text.count("Library") == 1 and doc.text.count("AXShowMenu") == 2
    main = next(line for line in doc.text.splitlines() if "1 radio button Library" in line)
    assert "Actions: AXPress, AXShowMenu" in main
    assert "Containers 2, 3, 5" in doc.text and "glyph 4" in doc.text and "\ue704" not in doc.text
    assert all(ref in doc.parts[0].prepared.refs for ref in snap.refs)
    for ref in ("1", "2", "3", "4", "5"):
        assert "AXShowMenu" in snap.numbered.element_details(ref, [])
        assert ("AXPress" in snap.numbered.element_details(ref, [])) == (ref == "1")
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options, marker",
    [
        ({"marker": "99+"}, "99+"),
        ({"title": "Other"}, "Other"),
        ({"action": "AXPress"}, "AXPress"),
        ({"complete": False}, "Action list: incomplete"),
        ({"state": ("AXHelp", "Hints")}, "Hints"),
        ({"state": ("AXEnabled", False)}, "disabled"),
    ],
)
def test_an_exception_belongs_to_the_changed_receiver(native_read, options, marker):
    original = trace_root(native_read, layered_control())[:2]
    updated = trace_root(native_read, layered_control(**options))[:2]
    assert marker in updated[1].text and marker in delta(original, updated)
    assert "Containers 2, 3, 5" in delta(updated, original)
    if "action" in options:
        assert "AXPress" in next(s for s in updated[1].text.splitlines() if "3 container" in s).split("3 container")[1]


def test_an_icon_change_is_not_hidden_behind_shared_commands(native_read):
    a, b = [trace_root(native_read, layered_control(marker=c))[:2] for c in ["\ue704", "\ue705"]]
    assert "element 1 (label 4): \ue705" in delta(a, b)
    assert "element 1 (label 4): \ue704" in delta(b, a)
    assert "Tree: unchanged" == delta(a, a)


def test_a_lifted_glyph_can_locate_its_overlay_but_cannot_substitute_for_it(native_read):
    snap, doc, root = trace_root(native_read, layered_control(lifted=0))
    assert any(b["primary"] == "3" and b["layout"] == "source-only" for b in root["layout"])
    assert "Containers 2, 3, 5" in doc.text and "glyph 4" in doc.text
    assert "AXPress" in snap.numbered.element_details("1", [])
    for ref in ("3", "4"):
        details = snap.numbered.element_details(ref, [])
        assert "AXShowMenu" in details and "AXPress" not in details
    for opts, change in (({"lifted": 30}, "3 container"), ({"lifted": 0, "state": ("AXHelp", "Alert")}, "Alert")):
        other = trace_root(native_read, layered_control(**opts))[:2]
        assert "Containers 2, 3, 5" not in other[1].text
        assert change in delta((snap, doc), other)
        assert "Containers 2, 3, 5" in delta(other, (snap, doc))


def test_unmeasured_or_disjoint_layer_stays_separate(native_read):
    raw = layered_control()
    child = raw["nodes"][-1]
    child["properties"] = [p for p in child["properties"] if p["key"][-1] not in ("AXPosition", "AXSize")]
    for box in (None, (500, 30, 43, 26)):
        if box:
            child["properties"] += [
                p
                for p in macos_node("x", "AXGroup", "", box=box)["properties"]
                if p["key"][-1] in ("AXPosition", "AXSize")
            ]
        _, doc, _ = trace_root(native_read, raw)
        assert "5 container Actions: AXShowMenu" in doc.text


def test_overlay_is_independent_of_alias_width(native_read):
    capture = traced_capture(native_read, layered_control())
    for base in [9, 99, 0]:
        snap = numbered(capture, base)
        doc = DisplayDocument.tree(prepare_snapshot(snap, public_api=True))
        assert f"Containers {base + 2}, {base + 3}, {base + 5}" in doc.text
        assert f"glyph {base + 4}" in doc.text
        assert doc.text.count("AXPress") == 1


def test_a_single_short_caption_does_not_need_a_layer_summary(native_read):
    raw = layered_control()
    raw["nodes"] = raw["nodes"][:2] + [raw["nodes"][4]]
    tab, child = raw["nodes"][1:]
    for node in (tab, child):
        node["properties"] = [
            p for p in node["properties"] if p["key"][-1] not in ("AXChildren", "AXParent", "AXValue")
        ]
    tab["properties"].extend([ax_relation("AXChildren", ["mark"]), ax_relation("AXParent", ["root"])])
    child["properties"].extend([ax_relation("AXParent", ["tab"]), ax_field("AXValue", "Library")])
    _, doc, _ = trace_root(native_read, raw)
    assert "2 static text Value: Library, Actions: AXShowMenu" in doc.text
    assert "same title" not in doc.text


def linked_title(*, value="Daily", action="AXShowMenu", disabled=False, partial=False):
    raw = observation("macos")
    outer = macos_node("link", "AXLink", "Daily", box=(12, 50, 120, 44), children=["label"])
    outer["properties"].extend([ax_relation("AXParent", ["root"]), ax_field("AXEnabled", True)])
    inner = macos_node("label", "AXStaticText", "", box=(21, 55, 57, 21), children=[])
    inner["properties"].extend(
        [ax_relation("AXParent", ["link"]), ax_field("AXValue", value), ax_field("AXEnabled", not disabled)]
    )
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Hub", children=["link"]),
        catalogued(outer, [{"name": "AXShowMenu"}]),
        catalogued(inner, [{"name": action}], not partial),
    ]
    return raw


def test_menu_on_a_literal_duplicate_can_be_named_beside_its_control(native_read):
    snap, doc, _ = trace_root(native_read, linked_title())
    assert "1 link Daily, Actions: AXShowMenu (also on text 2)" in doc.text
    assert doc.text.count("Daily") == doc.text.count("AXShowMenu") == 1
    for ref in ("1", "2"):
        details = snap.numbered.element_details(ref, [])
        assert "Daily" in details and "AXShowMenu" in details


def link_with_value(payload, *, focused=False, **changes):
    raw = linked_title(**changes)
    raw["nodes"][1]["properties"].extend([ax_field("AXValue", payload), ax_field("AXFocused", focused)])
    return raw


def test_a_link_caption_contributes_no_second_title_even_when_the_link_has_an_empty_value(native_read):
    empty, filled, focused = [
        trace_root(native_read, link_with_value(value, focused=focus))[:2]
        for value, focus in [("", False), ("Read later", False), ("", True)]
    ]
    for snap, doc in [empty, filled, focused]:
        assert doc.text.count("Daily") == 1 and "Actions: AXShowMenu (also on text 2)" in doc.text
        assert "AXShowMenu" in snap.numbered.element_details("2", [])
    assert 'Value: ""' not in empty[1].text
    assert '"control_value.value": ""' in empty[0].numbered.element_details("1", [])
    assert "Value: Read later" in delta(empty, filled)
    assert 'Value [element 1]: ""' in delta(filled, empty)
    assert 'Value: ""' in delta(empty, focused)


def test_an_unrelated_caption_cannot_authorize_suppressing_a_links_value(native_read):
    for options in [{"value": "Remaining"}, {"partial": True}]:
        snap, doc, _ = trace_root(native_read, link_with_value("", **options))
        assert 'Value: ""' in doc.text and "also on text" not in doc.text
        assert "AXShowMenu" in snap.numbered.element_details("1", [])


@pytest.mark.parametrize(
    "options, expected",
    [
        ({"value": "Daily 2"}, "Daily 2"),
        ({"disabled": True}, "disabled"),
        ({"partial": True}, "Action list: incomplete"),
        ({"action": "AXPress"}, "AXPress"),
    ],
)
def test_the_linked_caption_opens_immediately_when_it_adds_information(native_read, options, expected):
    before, after = [trace_root(native_read, linked_title(**v))[:2] for v in ({}, options)]
    assert "also on text" not in after[1].text
    assert expected in after[1].text and expected in delta(before, after)
    assert "Actions: AXShowMenu (also on text 2)" in delta(after, before)


def split_link(
    *,
    title="Reports 42",
    label="Reports",
    count="42",
    place=(125, 42, 20, 17),
    action="AXShowMenu",
    partial=False,
    focused=False,
    empty=False,
    left=(27, 40, 81, 21),
):
    raw = observation("macos")
    link = macos_node("link", "AXLink", title, box=(12, 30, 150, 44), children=["label", "badge"])
    link["properties"].extend([ax_relation("AXParent", ["root"]), ax_field("AXEnabled", True)])
    if empty:
        link["properties"].append(ax_field("AXValue", ""))
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Workspace", children=["link"]),
        catalogued(link, [{"name": "AXShowMenu"}]),
    ]
    for key, text, box in (("label", label, left), ("badge", count, place)):
        child = macos_node(key, "AXStaticText", "", box=box, children=[])
        child["properties"].extend(
            [ax_relation("AXParent", ["link"]), ax_field("AXValue", text), ax_field("AXEnabled", True)]
        )
        if focused and key == "badge":
            child["properties"].append(ax_field("AXFocused", True))
        raw["nodes"].append(
            catalogued(child, [{"name": "AXShowMenu" if key == "label" else action}], not partial or key == "label")
        )
    return raw


@pytest.mark.parametrize("empty", [False, True])
def test_separate_text_runs_keep_exact_values_and_their_own_menu_targets(native_read, empty):
    snap, doc, _ = trace_root(native_read, split_link(empty=empty))
    assert '1 link Reports 42, Actions: AXShowMenu (also on text 2 "Reports" and 3 "42")' in doc.text
    assert doc.text.count("AXShowMenu") == 1 and "Presentation fallback" not in doc.text
    for ref, title in [("1", "Reports 42"), ("2", "Reports"), ("3", "42")]:
        details = snap.numbered.element_details(ref, [])
        assert title in details and "AXShowMenu" in details
    if empty:
        assert '"control_value.value": ""' in snap.numbered.element_details("1", [])
    updated = trace_root(native_read, split_link(title="Reports 43", count="43", empty=empty))[:2]
    change = delta((snap, doc), updated)
    assert "Reports 43" in change and '3 "43"' in change
    assert delta(updated, updated) == "Tree: unchanged"


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({"title": "42 Reports"}, "42 Reports"),
        ({"count": "43"}, "Value: 43"),
        ({"place": (127, 64, 19, 9)}, "Value: 42"),
        ({"place": (90, 44, 25, 14)}, "Value: 42"),
        ({"left": (100, 40, 40, 21), "place": (15, 44, 23, 14)}, "Value: 42"),
        ({"partial": True}, "Action list: incomplete"),
        ({"action": "AXPress"}, "AXPress"),
        ({"focused": True}, "reports focus"),
    ],
)
def test_only_two_independent_complete_runs_in_reading_order_can_share_a_title_menu(native_read, changes, expected):
    first, other = [trace_root(native_read, split_link(**args))[:2] for args in ({}, changes)]
    assert "also on text" not in other[1].text
    assert expected in other[1].text and expected in delta(first, other)
    assert 'also on text 2 "Reports" and 3 "42"' in delta(other, first)


def wrapped_button(
    *, face="Open", value="", kind="AXButton", wrapper_help=None, complete=True, focus=False, moved=False
):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Library", box=(0, 0, 350, 150), children=["cmd"])
    cmd = macos_node("cmd", kind, "Open", box=(12, 11, 120, 41), children=["wrapper"])
    wrapper = macos_node("wrapper", "AXGroup", "", box=(14, 12, 115, 39), children=["face"])
    leaf = macos_node("face", "AXStaticText", "", box=(160 if moved else 18, 16, 44, 23), children=[])
    for part, parent in ((cmd, "root"), (wrapper, "cmd"), (leaf, "wrapper")):
        part["properties"].extend([ax_field("AXEnabled", True), ax_relation("AXParent", [parent])])
    cmd["properties"].extend([ax_field("AXValue", value), ax_field("AXFocused", focus)])
    if wrapper_help:
        wrapper["properties"].append(ax_field("AXHelp", wrapper_help))
    leaf["properties"].append(ax_field("AXValue", face))
    menu = [{"name": "AXShowMenu"}]
    raw["nodes"] = [
        root,
        catalogued(cmd, [{"name": "AXPress"}, *menu]),
        catalogued(wrapper, menu, complete),
        catalogued(leaf, menu),
    ]
    return raw


@pytest.mark.parametrize("face,part", [("Open", "text 3 (same title)"), ("\ue274", "glyph 3")])
def test_a_fully_measured_command_does_not_need_an_empty_scalar_or_two_menu_lists(native_read, face, part):
    snap, doc, trace = trace_root(native_read, wrapped_button(face=face))
    command = next(line for line in doc.text.splitlines() if "1 button Open" in line)
    assert 'Value: ""' not in command
    assert "Actions: AXPress, AXShowMenu" in command and "menu also on container 2" in command and part in command
    assert doc.text.count("AXShowMenu") == 1 and doc.text.count("AXPress") == 1
    assert any(f["source"] == "1" and f["attribute"] == "value" and f["kind"] == "details" for f in trace["fields"])
    for i in ("1", "2", "3"):
        details = snap.numbered.element_details(i, [])
        assert "AXShowMenu" in details and ("AXPress" in details) == (i == "1")
    filled = trace_root(native_read, wrapped_button(face=face, value="Preview"))[:2]
    assert "Value: Preview" in delta((snap, doc), filled)
    assert 'Value [element 1]: ""' in delta(filled, (snap, doc))


def test_a_changed_wrapped_symbol_is_still_reported(native_read):
    first = trace_root(native_read, wrapped_button(face="\ue274"))[:2]
    second = trace_root(native_read, wrapped_button(face="\ue281"))[:2]
    assert "element 1 (label 3): \ue281" in delta(first, second)
    assert "element 1 (label 3): \ue274" in delta(second, first)


@pytest.mark.parametrize(
    "options",
    [
        {"kind": "AXPopUpButton"},
        {"kind": "AXTextField"},
        {"kind": "AXCheckBox"},
        {"kind": "AXRadioButton"},
        {"face": "3"},
        {"face": "Pending"},
        {"moved": True},
        {"complete": False},
        {"focus": True},
        {"wrapper_help": "Mail count"},
    ],
)
def test_a_different_role_label_or_boundary_keeps_the_empty_report(native_read, options):
    _, doc, _ = trace_root(native_read, wrapped_button(**options))
    assert 'Value: ""' in doc.text
    if options.get("wrapper_help"):
        assert "Mail count" in doc.text


LONG_COMMAND = "Editor language status, additional completion suggestions unavailable"


def compound_command(
    platform="macos", *, name=LONG_COMMAND, other=None, complete=True, role="Button", value="", offset=0, focus=False
):
    raw = observation(platform)
    mac = platform == "macos"
    if mac:
        raw["nodes"] = [macos_node("root", "AXWindow", "Workbench", box=(0, 0, 600, 200), children=["unit"])]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["unit"]))
    secondary = {"name": "AXShowMenu" if mac else "Toggle.Toggle"}
    for key, kind, parent, children in [("unit", "Group", "root", ["button"]), ("button", role, "unit", [])]:
        child = key == "button"
        title = name if child or other is None else other
        bounds = (18 + offset if child else 15, 20, 188 if child else 194, 30)
        if mac:
            node = macos_node(key, "AX" + kind, title, box=bounds, children=children)
            node["properties"].extend([ax_relation("AXParent", [parent]), ax_field("AXEnabled", True)])
            if child:
                node["properties"].extend([ax_field("AXValue", value), ax_field("AXFocused", focus)])
        else:
            node = uia_node(key, kind, title, bounds, parent, children, IsEnabled=True)
        actions = [{"name": "AXPress" if mac else "Invoke.Invoke"}, secondary] if child else [secondary]
        raw["nodes"].append(catalogued(node, actions, child or complete))
    return raw


@pytest.mark.parametrize(("platform", "extra"), [("macos", "AXShowMenu"), ("windows", "Toggle.Toggle")])
def test_long_compound_title_is_shared_without_sharing_its_receivers(native_read, platform, extra):
    snap, doc, trace = trace_root(native_read, compound_command(platform))
    assert doc.text.count(LONG_COMMAND) == 1
    assert "Parent [1 " in doc.text and "(same title as button 2)" in doc.text and doc.text.count(extra) == 2
    assert 'Value: ""' not in doc.text
    assert any(
        f["source"] == "1" and f["target"] == "2" and f["slot"] == "name" and f["kind"] == "equivalent"
        for f in trace["fields"]
    )
    for i in ("1", "2"):
        details = snap.numbered.element_details(i, [])
        assert LONG_COMMAND in details and extra in details
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
    other = trace_root(native_read, compound_command(platform, other=LONG_COMMAND + " today"))[:2]
    assert "(same title as button" not in other[1].text and "today" in delta((snap, doc), other)
    assert "(same title as button 2)" in delta(other, (snap, doc))


def test_short_command_titles_remain_local_while_empty_scalars_are_contextual(native_read):
    before = trace_root(native_read, compound_command(name="Python"))[:2]
    assert before[1].text.count("Python") == 2 and 'Value: ""' not in before[1].text
    for options in ({"value": "Auto"}, {"role": "PopUpButton"}, {"focus": True}, {"other": "Ruby"}, {"offset": 250}):
        after = trace_root(native_read, compound_command(name="Python", **options))[:2]
        expected = "Value: Auto" if options.get("value") else 'Value: ""'
        assert expected in after[1].text and expected in delta(before, after)


@pytest.mark.parametrize("options", [{"complete": False}, {"offset": 250}, {"focus": True}])
def test_partial_separated_or_focused_compound_keeps_its_two_original_captions(native_read, options):
    _, doc, _ = trace_root(native_read, compound_command(**options))
    assert "(same title as button" not in doc.text and doc.text.count(LONG_COMMAND) == 2
    assert 'Value: ""' in doc.text
