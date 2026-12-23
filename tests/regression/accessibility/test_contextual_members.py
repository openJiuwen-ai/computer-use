# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A visual label and a neighbouring source have independent display decisions."""

import pytest
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node, unsupported_label
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import traced_capture
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def commands(node, *actions, complete=True):
    node["properties"].append(
        property_row("toolkit", "actions", provider_value([{"name": a} for a in actions]), read={"complete": complete})
    )
    return node


def caption(key, name, rect, *, parent="control", actions=(), content=False, **extra):
    props = {
        "IsControlElement": content,
        "IsContentElement": content,
        "IsKeyboardFocusable": False,
        "HasKeyboardFocus": False,
        "IsEnabled": True,
        "Text.DocumentRange": name,
        "Text.IsReadOnly": True,
        "Text.SupportedTextSelection": 0,
        **extra,
    }
    node = uia_node(key, "Text", name, rect, parent, [], **props)
    return commands(node, "ScrollItem.ScrollIntoView", *actions)


def button(title, children, *, action="Invoke.Invoke", x=20):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["control"]))
    control = uia_node(
        "control",
        "Button",
        title,
        (x, 20, 140, 40),
        "root",
        [child["id"] for child in children],
        IsEnabled=True,
        IsKeyboardFocusable=True,
    )
    raw["nodes"].extend([commands(control, action), *children])
    return raw


def bracket(*, blank="", hidden=True, **extra):
    label = caption("face", "(", (80, 25, 20, 24))
    empty = caption("extra", blank, (0, 0, 0, 0), IsOffscreen=hidden, **extra)
    return button("Open bracket", [label, empty])


def owned_title(*, probe=None, rect=(30, 22, 60, 25), **metadata):
    raw = button("Mail", [caption("face", "Mail", rect, content=True, **metadata)])
    for item in raw["nodes"][1:]:
        item["properties"].append(probe or unsupported_label())
    return raw


def test_a_complete_button_title_also_covers_its_only_passive_face(native_read):
    before = trace_root(native_read, owned_title())
    snap, doc, evidence = before
    assert doc.text.count("Mail") == 1 and "1 button Mail" in doc.text
    assert snap.refs["2"] == "face" and "Mail" in snap.numbered.element_details("2", [])
    assert {"source": "2", "owner": "1", "kind": "repeated-caption"} in evidence["labels"]
    after = trace_root(native_read, owned_title(ItemStatus="Unread"))
    assert "Unread" in delta(before[:2], after[:2])
    assert delta(after[:2], before[:2]) != "Tree: unchanged"


@pytest.mark.parametrize("label", ["2", "Mail", "("])
def test_explicit_button_read_exposes_the_text_reference_folded_in_the_window(native_read, label):
    if label == "2":
        raw = button("Two", [caption("face", label, (80, 25, 20, 24))])
    else:
        raw = owned_title() if label == "Mail" else bracket()
    window, overview, _ = trace_root(native_read, raw)
    assert "2 static text" not in overview.text and label in overview.text

    # The caller has chosen the button. Keep the original numbers, but
    # display its children with the same settings used by Element.read().
    raw["roots"] = ["control"]
    raw["nodes"][0].update(properties=None, read={"issues": [{"reason": "outside_window_scope"}]})
    subtree = NativeSnapshot.number(traced_capture(native_read, raw), dict(window.aliases))
    prepared = PrepareSnapshotPipeline().run(
        SnapshotRenderRequest(subtree, compact=True, public_api=True, share_descriptions=False)
    )
    text = DisplayDocument.tree(prepared).text
    assert "Presentation fallback" not in text and subtree.refs == window.refs
    assert f"2 static text (read-only) Name and value: {label}" in text
    if label == "(":
        assert '3 static text (read-only) Offscreen: true, Value: ""' in text


@pytest.mark.parametrize(
    "metadata",
    [
        {"ItemStatus": "Waiting"},
        {"actions": ("Invoke.Invoke",)},
        {"IsKeyboardFocusable": True},
        {"rect": (220, 22, 45, 25)},
        {"probe": uia_relation("LabeledBy", ["root"])},
        {"probe": uia_relation("LabeledBy", [], "partial", "unknown")},
        {"probe": unsupported_label(total=1)},
    ],
)
def test_single_title_does_not_swallow_displaced_or_independent_face(native_read, metadata):
    _, doc, evidence = trace_root(native_read, owned_title(**metadata))
    assert "1 button Mail" in doc.text and "2 static text" in doc.text
    assert not evidence["labels"]


def test_empty_offscreen_sibling_no_longer_breaks_the_visible_caption(native_read):
    snap, doc, root = trace_root(native_read, bracket())
    assert '1 button Open bracket [text 2: "("]' in doc.text
    assert "Visual label" not in doc.text and "static text" not in doc.text
    assert snap.refs == {"0": "root", "1": "control", "2": "face", "3": "extra"}
    assert "offscreen" in snap.numbered.element_details("3", []).lower()
    assert {item["source"] for item in root["labels"]} >= {"2", "3"}
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["inline_sources"] == 2 and counts["atom_builds"] == 2
    assert counts["unused_slots"] == counts["unused_atoms"] == 0


@pytest.mark.parametrize("state", ["unsupported", "error"])
def test_unavailable_name_on_empty_range_is_distinct_from_name_failure(native_read, state):
    raw = bracket()
    props = raw["nodes"][-1]["properties"]
    props[1] = property_row("windows.uia", "Name", None, state=state)
    _, doc, _ = trace_root(native_read, raw)
    assert 'Open bracket [text 2: "("]' in doc.text
    assert ("3 static text" in doc.text) == (state == "error")


def test_count_placeholder_retains_automation_id_and_reappears_even_at_zero(native_read):
    empty, present = [trace_root(native_read, bracket(blank=label, AutomationId="Counter"))[:2] for label in ("", "0")]
    assert "3 static text" not in empty[1].text and "Counter" in empty[0].numbered.element_details("3", [])
    assert 'Open bracket [text 2: "("]' in present[1].text
    assert "3 static text" in delta(empty, present) and "0" in delta(empty, present)
    assert delta(present, empty) != "Tree: unchanged"


def test_reported_focusability_is_visible_even_when_no_input_backend_is_attached(native_read):
    before = trace_root(native_read, bracket(blank="0"))[:2]
    after = trace_root(native_read, bracket(blank="0", IsKeyboardFocusable=True))[:2]
    assert "reported focusable" in after[1].text and "reported focusable" in delta(before, after)
    assert "reported focusable" not in before[1].text
    assert delta(after, before) != "Tree: unchanged"


@pytest.mark.parametrize(
    "change, marker",
    [
        ({"blank": "0"}, "0"),
        ({"actions": ("Invoke.Invoke",)}, "Invoke.Invoke"),
        ({"ItemStatus": "Pending"}, "Pending"),
        ({"IsKeyboardFocusable": True}, "focusable"),
        ({"hidden": False}, "static text"),
        ({"content": True}, "static text"),
    ],
)
def test_only_a_demonstrably_empty_sibling_can_be_silent(native_read, change, marker):
    before = trace_root(native_read, bracket())[:2]
    after = trace_root(native_read, bracket(**change))[:2]
    assert "3 static text" in after[1].text and marker in after[1].text
    assert "3 static text" in delta(before, after)
    assert delta(after, before) != "Tree: unchanged"


def multipart(*, title="Tools", text="Tools", left="\uf892", right="\ue70d", **extra):
    return button(
        title,
        [
            caption("glyph", left, (27, 27, 22, 22)),
            caption("face", text, (58, 27, 52, 22), content=True, **extra),
            caption("arrow", right, (133, 29, 16, 15)),
        ],
        action="Toggle.Toggle",
    )


def test_a_control_is_one_visual_unit_with_several_distinct_contributors(native_read):
    snap, doc, root = trace_root(native_read, multipart())
    assert "1 button Tools" in doc.text and doc.text.count("Tools") == 1
    assert "Toggle.Toggle" in doc.text and "static text" not in doc.text
    assert "\uf892" not in doc.text and "\ue70d" not in doc.text
    assert "Tools" in snap.numbered.element_details("3", [])
    assert {f["target"] for f in root["fields"] if f["source"] == "3" and f["attribute"] == "name"} == {"1"}
    assert snap.capture.read_work()["roots"]["root"]["inline_sources"] == 3
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_each_changed_contributor_is_visible_on_its_own_receiver(native_read):
    old = trace_root(native_read, multipart())[:2]
    new = trace_root(native_read, multipart(left="\uf893", right="\ue70e"))[:2]
    change = delta(old, new)
    assert "element 1 (label 2): \uf893" in change and "element 1 (label 4): \ue70e" in change
    for field, marker in [({"ItemStatus": "Alert"}, "Alert"), ({"actions": ("Custom",)}, "Custom")]:
        extra = trace_root(native_read, multipart(**field))[:2]
        assert marker in extra[1].text and marker in delta(old, extra)
        assert extra[0].aliases["face"] == "3"
        assert delta(extra, old) != "Tree: unchanged"


def test_badge_and_lateral_text_do_not_become_the_button_name(native_read):
    for rect in [(90, 29, 24, 18), (200, 29, 24, 18)]:
        raw = button(
            "Mail",
            [
                caption("face", "Mail", (24, 25, 54, 22), content=True),
                caption("badge", "23", rect, content=True),
            ],
        )
        _, doc, _ = trace_root(native_read, raw)
        assert "1 button Mail" in doc.text and "3 static text" in doc.text and "23" in doc.text
        assert "Mail (23)" not in doc.text
