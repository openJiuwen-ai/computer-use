# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retained sources must remain easy to find next to their actual containment edges."""

import pytest

from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation


def sections(*, count=5, alter=None, attr=None, command=None, complete=True, final=2, cancel=False):
    keys = [f"group{i}" for i in range(count)]
    area = (0, 0, 800, 600)
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Headlines", box=area, children=[keys[0], "end"])
    raw["nodes"] = [catalogued(root, [])]
    for i, key in enumerate(keys):
        end = [keys[i + 1]] if i + 1 < count else [f"item{j}" for j in range(final)]
        group = macos_node(key, "AXGroup", "", box=area, children=end)
        group["properties"].append(ax_relation("AXParent", [keys[i - 1] if i else "root"]))
        actions = ([{"name": "AXCancel"}] if cancel else []) + [{"name": "AXShowMenu"}]
        if i == alter:
            if command:
                actions.append({"name": command})
            if attr:
                group["properties"].append(ax_field(*attr))
        raw["nodes"].append(catalogued(group, actions, i != alter or complete))
    for j, key in enumerate([f"item{k}" for k in range(final)] + ["end"]):
        leaf = macos_node(key, "AXButton", key, box=(40, 55 + j * 72, 80, 21), children=[])
        leaf["properties"].append(ax_relation("AXParent", ["root" if key == "end" else keys[-1]]))
        raw["nodes"].append(catalogued(leaf, [{"name": "AXPress"}]))
    return raw


def command_bar(role):
    raw = sections()
    ids = ["group0", "end"]
    root = macos_node("root", "AXWindow", "Reports", box=(0, 0, 800, 600), children=["bar"])
    bar = macos_node("bar", role, "Local", box=(0, 0, 800, 600), children=ids)
    bar["properties"].append(ax_relation("AXParent", ["root"]))
    for child in raw["nodes"][1], raw["nodes"][-1]:
        child["properties"] = [p for p in child["properties"] if p["key"][-1] != "AXParent"]
        child["properties"].append(ax_relation("AXParent", ["bar"]))
    raw["nodes"][:1] = [catalogued(root, []), catalogued(bar, [])]
    return raw


@pytest.mark.parametrize("role", ["AXToolbar", "AXScrollArea", "AXWebArea", "AXTabGroup"])
def test_retained_links_are_local_to_their_region(native_read, role):
    snap, doc, trace = trace_root(native_read, command_bar(role))
    assert trace["layout"][1]["kind"] == "region"
    assert "Containers 2–6 each have Actions: AXShowMenu" in doc.text and "6 contains 7, 8" in doc.text
    assert doc.text.count("AXShowMenu") == 1 and "Local" in doc.text
    assert "AXShowMenu" not in snap.numbered.element_details("1", [])


@pytest.mark.parametrize("cancel", [False, True])
def test_aligned_sources_describe_each_relationship_with_one_precise_command_list(native_read, cancel):
    snap, doc, root = trace_root(native_read, sections(cancel=cancel))
    actions = ("AXCancel, " if cancel else "") + "AXShowMenu"
    assert f"Containers 1–5 each have Actions: {actions}" in doc.text
    assert doc.text.count("AXShowMenu") == 1
    assert [b["primary"] for b in root["layout"] if b["layout"] == "source-only"] == ["1", "2", "3", "4", "5"]
    for i in range(1, 6):
        assert f"{i} contains {i + 1}" in doc.text
        assert "AXShowMenu" in snap.numbered.element_details(str(i), [])
    assert "5 contains 6, 7" in doc.text
    assert "AXShowMenu" not in snap.numbered.element_details("6", [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options,marker",
    [
        ({"attr": ("AXHelp", "Select columns")}, "Select columns"),
        ({"attr": ("AXEnabled", False)}, "disabled"),
        ({"command": "AXPress"}, "AXPress"),
        ({"complete": False}, "incomplete"),
    ],
)
def test_a_changed_receiver_breaks_the_command_declaration(native_read, options, marker):
    before = trace_root(native_read, sections())[:2]
    snap, doc, trace = trace_root(native_read, sections(alter=2, **options))
    after = snap, doc
    assert "Containers 1–5" not in after[1].text
    assert marker in after[1].text
    if options.get("complete") is False:
        # Partial catalogues keep an ordinary indented branch.
        assert any(b["primary"] == "3" and b["layout"] == "tree" for b in trace["layout"])
        assert "4 container Actions: AXShowMenu, Contains [5]" in doc.text
    else:
        assert "Contains [4]" in doc.text
    assert marker in delta(before, after)
    assert "Containers 1–5" in delta(after, before)


def test_updating_a_retained_relationship_never_reassigns_the_command(native_read):
    a, b = [trace_root(native_read, sections(final=k))[:2] for k in (2, 3)]
    assert "5 contains 6–8" in delta(a, b)
    assert "5 contains 6, 7" in delta(b, a)
    assert "Containers 1–5" in b[1].text
    assert "Containers 1–5" not in trace_root(native_read, sections(count=2))[1].text


def test_long_paths_remain_bounded_and_have_each_parent_once(native_read):
    _, doc, _ = trace_root(native_read, sections(count=41))
    assert len(doc.text.splitlines()) < 32
    assert all(len(l.strip()) <= 120 for l in doc.text.splitlines())
    for i in range(1, 42):
        assert doc.text.count(f" {i} contains ") + doc.text.count(f"\t{i} contains ") == 1
