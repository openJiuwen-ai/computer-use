# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A static caption can be a searchable name or just the object's current value."""

import pytest
from computer_use.native.contracts import Binding

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def form(engine, title, value, role_description):
    raw = observation("macos")
    status = macos_node("status", "AXStaticText", title, children=[])
    if role_description:
        status["properties"].append(ax_field("AXRoleDescription", role_description))
    if value is not None:
        status["properties"].append(ax_field("AXValue", value))
    field = macos_node("field", "AXTextField", "Destination", children=[])
    field["properties"].append(ax_field("AXValue", "Draft"))
    raw["nodes"] = [macos_node("root", "AXWindow", "Panel", children=["field", "status"]), field, status]
    for item in raw["nodes"]:
        item["properties"].extend(
            (
                ax_field("AXDescription", ""),
                ax_relation("AXTitleUIElement", []),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            )
        )
    return document(engine, raw)


def lookup(snapshot, name):
    return snapshot.capture.resolve_observed(
        ("session", "app", "window", "surface", "root"), [{"name": name}], (), lambda: 1000
    )[:2]


@pytest.mark.parametrize("role_description", ["文本", "text", None])
def test_static_value_does_not_look_like_a_searchable_title_or_hide_a_source_change(native_read, role_description):
    named = form(native_read, "Draft", None, role_description)
    valued = form(native_read, "", "Draft", role_description)
    same = form(native_read, "Draft", "Draft", role_description)
    assert named[0].refs == valued[0].refs == same[0].refs
    role = "text" if role_description else "static text"
    assert f"2 {role} Draft" in named[1].text
    assert f"2 {role} Value: Draft" in valued[1].text
    assert f"2 {role} Value: Draft" in delta(named, valued)
    assert f"2 {role} Draft" in delta(valued, named)
    assert "Tree: unchanged" in delta(valued, valued)
    assert same[1].text.splitlines()[-1].count("Draft") == 1
    assert f"2 {role} Name and value: Draft" in same[1].text
    assert f"2 {role} Name and value: Draft" in delta(named, same)
    assert f"2 {role} Draft" in delta(same, named)
    assert "Tree: unchanged" in delta(same, same)
    literal = form(native_read, "Value: Draft", None, role_description)
    assert f'2 {role} "Value: Draft"' in literal[1].text
    assert f"2 {role} Value: Draft" in delta(literal, valued)
    binding = Binding("session", "app", "window", "surface", "root")
    for snapshot, expected_name, expected_value in (
        (named[0], "matched", None),
        (valued[0], "failed", "Draft"),
        (same[0], "matched", "Draft"),
    ):
        assert lookup(snapshot, "Destination") == ("matched", "field")
        assert lookup(snapshot, "Draft") == (
            expected_name,
            "status" if expected_name == "matched" else "element_not_found",
        )
        record = next(row for row in snapshot.retained(binding) if row["node"] == "status")
        assert (record["text"] or {}).get("value") == expected_value


@pytest.mark.parametrize("label, name", [("Value", ""), ("Name and value", "Draft")])
def test_native_role_description_cannot_claim_a_static_text_field(native_read, label, name):
    actual = form(native_read, name, "Draft", "text")
    for role, title in [(f"text {label}:", "Draft"), (f"text {label}: Draft", "")]:
        literal = form(native_read, title, None, role)
        assert f'2 "{role}"' in literal[1].text
        assert f'2 "{role}"' in delta(actual, literal)
        assert f"2 text {label}: Draft" in delta(literal, actual)
    assert "2 time 12:30 Draft" in form(native_read, "Draft", None, "time 12:30")[1].text
