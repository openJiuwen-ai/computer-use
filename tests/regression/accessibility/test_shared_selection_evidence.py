# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Repeated selection reports can share the reason but not the local uncertainty."""

import pytest
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def entries(engine, *, count=8, selected=(), status="absent", exception=None):
    raw = observation("macos")
    keys = [f"entry{i}" for i in range(1, count + 1)]
    root = macos_node("root", "AXOutline", "Units", children=keys)
    root["properties"].extend(
        [
            ax_field("settable.AXSelectedRows", True),
            ax_relation("AXRows", keys),
            ax_relation("AXSelectedRows", [keys[i - 1] for i in selected]),
        ]
    )
    raw["nodes"] = [root]
    for i, key in enumerate(keys, 1):
        node = macos_node(key, "AXRow", f"Alpha{i}", children=[])
        local = exception if i == 4 and exception is not None else status
        report = ax_field("AXSelected", local if isinstance(local, bool) else False)
        if not isinstance(local, bool):
            report.update(state=local, value=None)
        node["properties"].extend(
            [
                report,
                ax_relation("AXParent", ["root"]),
                ax_field("AXIndex", i),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ]
        )
        raw["nodes"].append(node)
    return document(engine, raw)


def test_same_report_changes_once_and_does_not_turn_into_confirmed_membership(native_read):
    before = entries(native_read)
    after = entries(native_read, status="unsupported")
    for (snapshot, doc), reason in ((before, "absent"), (after, "unsupported")):
        full = render_document(doc, public_api=True)
        assert f"Selection evidence [elements 1–8]: direct {reason}, collection reports false" in full
        assert full.count("collection reports false") == 1
        for i in range(1, 9):
            assert f"{i} row (selectable, selection unknown) Alpha{i}" in full
            assert snapshot.capture.control_states(f"entry{i}").get("selected") is None
            assert snapshot.capture.node_view(f"entry{i}")["states"]["selected"] is False
    change = delta(before, after)
    assert "direct unsupported, collection reports false" in change and "direct absent" not in change
    assert "Alpha7" not in change and len(change) < len(after[1].text) // 2
    assert delta(after, after) == "Tree: unchanged"


@pytest.mark.parametrize(
    "exception,selected,expected",
    [
        (None, [4], "selectable, selection unknown [direct absent, collection reports true]"),
        ("timeout", [], "selectable, selection unknown [direct timeout, collection reports false]"),
        (True, [4], "selected"),
        (False, [], "selectable"),
    ],
)
def test_one_selection_exception_leaves_and_rejoins_a_declaration(native_read, exception, selected, expected):
    original = entries(native_read)
    changed = entries(native_read, exception=exception, selected=selected)
    assert original[0].refs == changed[0].refs
    assert "Selection evidence [elements 1–3, 5–8]" in changed[1].text
    target = f"4 row ({expected}) Alpha4"
    assert target in changed[1].text and target in delta(original, changed)
    update = delta(changed, original)
    assert "Selection evidence [elements 1–8]" in update
    assert "direct absent, collection reports false" in update
    assert "direct timeout" not in update and "reports true" not in update


def test_two_selection_reports_keep_their_own_qualifiers(native_read):
    _, doc = entries(native_read, count=2)
    assert doc.text.count("selection unknown [direct absent, collection reports false]") == 2
    assert "Selection evidence" not in doc.text


def test_two_distinct_reports_update_their_own_memberships(native_read):
    before = entries(native_read, selected=(1, 2, 3, 4))
    after = entries(native_read, selected=(1, 2, 3, 5))
    for previous, current, present, absent in (
        (before, after, "1–3, 5", "4, 6–8"),
        (after, before, "1–4", "5–8"),
    ):
        change = delta(previous, current)
        assert f"Selection evidence [elements {present}]: direct absent, collection reports true" in change
        assert f"Selection evidence [elements {absent}]: direct absent, collection reports false" in change
        for index in (4, 5):
            assert current[0].capture.control_states(f"entry{index}").get("selected") is None
            assert f"{index} row (selectable, selection unknown) Alpha{index}" in current[1].text
