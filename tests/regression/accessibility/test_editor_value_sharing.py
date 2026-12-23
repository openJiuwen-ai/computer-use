# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A full editor value can explain a second native display without taking its target."""

import json

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_incremental_context import captured
from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def editor(value, mirror=None, *, child_role="AXStaticText", parent="editor", children=("mirror",)):
    raw = observation("macos")
    window = macos_node("root", "AXWindow", "Window", children=["editor"])
    field = macos_node("editor", "AXTextArea", "Editor", children=list(children), action="AXPress")
    field["properties"].extend([
        ax_field("AXValue", value), ax_field("AXFocused", True), ax_relation("AXParent", ["root"]),
    ])
    content = macos_node("mirror", child_role, "", children=[], action="AXShowMenu")
    content["properties"].extend([ax_field("AXValue", value if mirror is None else mirror),
                                  ax_relation("AXParent", [parent])])
    raw["nodes"] = [window, field, content]
    return raw


@pytest.mark.parametrize("separator", ["", "\r\n", "\r", "\n", "\u2028", "\u2029"])
def test_whole_display_shares_only_the_literal_editor_value(native_read, separator):
    text = 'Prefix🙂e\u0301\t"\\' + separator + "中" * 60 + " tail "
    snapshot, tree = document(native_read, editor(text))
    owner = snapshot.aliases["editor"]
    child = snapshot.aliases["mirror"]
    assert tree.text.count("Prefix") == 1
    assert f"{owner} text area" in tree.text and "Actions: AXPress" in tree.text
    assert f"{child} static text Value: same text as element {owner}.Value, Actions: AXShowMenu" in tree.text
    for ref, token in [(owner, "editor"), (child, "mirror")]:
        assert ref in tree.parts[0].prepared.refs and snapshot.refs[ref] == token
        details = snapshot.numbered.element_details(ref, [])
        literal = next(line for line in details.splitlines() if '"control_value.value": ' in line)
        assert json.loads(literal.partition(": ")[2]) == text


@pytest.mark.parametrize("options", [
    {"child_role": "AXTextArea"}, {"parent": "root"}, {"mirror": "A" * 160}, {"mirror": "A" * 160 + "\r\nB"},
])
def test_partial_disagreeing_or_independent_values_stay_local(native_read, options):
    _, tree = document(native_read, editor("A" * 160 + "\nB", **options))
    assert tree.text.count("A" * 160) == 2
    assert "same text as" not in tree.text and "excerpt " not in tree.text


def test_changed_editor_does_not_rebind_an_unchanged_display(native_read):
    original = "original\n" + "A" * 160
    update = "changed\n" + "B" * 160
    before = document(native_read, editor(original))
    owner_change = document(native_read, editor(update, original))
    display_change = document(native_read, editor(original, update))
    diff = delta(before, owner_change)
    assert "original" in diff and "changed" in diff and "same text as" not in diff
    assert "changed" in delta(before, display_change)
    assert "original" in delta(owner_change, before)


def test_literal_looking_like_a_reference_is_a_change_in_both_directions(native_read):
    text = "body" * 35
    shared = document(native_read, editor(text))
    reference = f"same text as element {shared[0].aliases['editor']}.Value"
    literal = document(native_read, editor(text, reference))
    assert f'Value: "{reference}"' in literal[1].text
    assert f'Value: "{reference}"' in delta(shared, literal)
    assert f"Value: {reference}" in delta(literal, shared)


@pytest.mark.parametrize("field", [1, 2])
@pytest.mark.parametrize(("count", "complete"), [(162, True), (161, False), (163, False)])
def test_full_value_must_cover_a_reported_native_length(native_read, field, count, complete):
    raw = editor("a" * 160 + "🙂")
    raw["nodes"][field]["properties"].append(ax_field("AXNumberOfCharacters", count))
    _, tree = document(native_read, raw)
    assert ("same text as" in tree.text) is complete


def test_line_ending_change_remains_visible_after_a_mirror_diverges(native_read):
    head = "first"
    tail = "last" * 35
    lf = head + "\n" + tail
    crlf = head + "\r\n" + tail
    before = document(native_read, editor(lf, "other"))
    after = document(native_read, editor(crlf, "other"))
    assert r"first\r\nlast" in after[1].text
    assert r"first\r\nlast" in delta(before, after)


def test_a_short_or_excerpted_owner_cannot_supply_a_complete_value(native_read):
    _, short = document(native_read, editor("short"))
    assert short.text.count("short") == 2 and "same text as" not in short.text
    text = "start\n" + "x" * 2400 + " hidden middle " + "y" * 2400 + "end"
    snapshot, tree = document(native_read, editor(text))
    assert "[excerpt:" in tree.text and "same text as" not in tree.text
    assert tree.text.count("hidden middle") == 1
    for token in ("editor", "mirror"):
        assert "hidden middle" in snapshot.numbered.element_details(snapshot.aliases[token], [])


@pytest.mark.parametrize("index", [1, 2])
def test_partial_value_is_not_a_reference_or_an_anchor(native_read, index):
    text = "body" * 54
    raw = editor(text)
    field = next(field for field in raw["nodes"][index]["properties"] if field["key"][-1] == "AXValue")
    field["read"] = {"complete": False}
    assert document(native_read, raw)[1].text.count(text) == 2


def test_flattening_never_manufactures_a_direct_relation(native_read):
    text = "document" * 30
    raw = editor(text, parent="wrapper", children=("wrapper",))
    wrapper = macos_node("wrapper", "AXGroup", "", children=["mirror"])
    wrapper["properties"].extend([
        ax_relation("AXParent", ["editor"]),
        property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
    ])
    raw["nodes"].append(wrapper)
    snapshot, tree = document(native_read, raw)
    assert snapshot.aliases["wrapper"] not in tree.parts[0].prepared.refs
    assert tree.text.count(text) == 2


def test_expanded_projection_owns_its_original_values(native_read):
    text = "document" * 30
    snapshot, tree = document(native_read, editor(text))
    expanded = DisplayDocument.tree(prepare_snapshot(snapshot, compact=False)).scoped(("window",))
    assert tree.text.count(text) == 1 and expanded.text.count(text) == 2
    assert "same text as" not in expanded.text


def test_shared_and_literal_fields_in_one_mcp_diff_survive_spilled_baselines(native_read):
    source = Record()
    aliases = {"root": "1", "editor": "32", "mirror": "7", "extra": "41"}
    text = "body" * 45
    literal = "same text as element 32.Value"

    def with_sibling(mirror, value):
        raw = editor(text, mirror, children=("mirror", "extra"))
        extra = macos_node("extra", "AXStaticText", "", children=[], action="AXPress")
        extra["properties"].extend([ax_relation("AXParent", ["editor"]), ax_field("AXValue", value)])
        raw["nodes"].append(extra)
        return captured(native_read, source, raw, aliases)

    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        presenter.delivered(with_sibling("old", "old"))
        shared = with_sibling(text, literal)
        first = presenter.text(shared)
        assert "Tree: diff" in first and first.count(text) == 1
        assert f"7 static text Value: {literal}, Actions: AXShowMenu" in first
        assert f'41 static text Value: "{literal}", Actions: AXPress' in first
        presenter.delivered(shared)
        quoted = json.dumps(literal)
        second = presenter.text(with_sibling(quoted, text))
        assert f"7 static text Value: {json.dumps(quoted)}, Actions: AXShowMenu" in second
        assert f"41 static text Value: {literal}, Actions: AXPress" in second
    finally:
        presenter.close()


@pytest.mark.parametrize(("role", "expected"), [("Text", 1), ("Edit", 2)])
def test_uia_display_and_independent_editor_at_identical_bounds(native_read, role, expected):
    text = "Keep🙂\r\n" + "中" * 64
    name = "same text as element 1.Name"
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["editor"]))
    for token, kind, label, parent, children, action in [
        ("editor", "Edit", "Document", "root", ["mirror"], "Value.SetValue"),
        ("mirror", role, name, "editor", [], "Invoke.Invoke"),
    ]:
        values = {"Value.Value": text, "Value.IsReadOnly": kind == "Text"}
        node = uia_node(token, kind, label, (4, 4, 500, 40), parent, children, IsEnabled=True, **values)
        node["properties"].append(
            property_row("toolkit", "actions", provider_value([{"name": action}]), read={"complete": True})
        )
        raw["nodes"].append(node)
    snapshot, tree = document(native_read, raw)
    assert tree.text.count("Keep") == expected
    assert f'"{name}"' in tree.text and "Invoke.Invoke" in tree.text
    assert snapshot.aliases["mirror"] in tree.parts[0].prepared.refs


def record_in_title(title, value):
    raw = observation("macos")
    window = macos_node("root", "AXWindow", "Window", children=["owner"])
    owner = macos_node("owner", "AXGroup", title, children=["display"], action="AXPress")
    owner["properties"].append(ax_relation("AXParent", ["root"]))
    display = macos_node("display", "AXStaticText", "", children=[], action="AXShowMenu")
    display["properties"].extend([ax_field("AXValue", value), ax_relation("AXParent", ["owner"])])
    raw["nodes"] = [window, owner, display]
    return raw


@pytest.mark.parametrize("shape", ["separate", "overlap", "contained", "nested_with_neighbor"])
def test_an_excerpt_identifies_the_displayed_record_even_without_a_second_child(native_read, shape):
    head = "読み取り𠮷🙂 开始 " * 9
    tail = " 結果结束🪷 " * 9
    approved, rejected = head + "已通过" + tail, head + "已撤回" + tail
    title = approved + " | " + rejected
    if shape == "overlap":
        overlap = head + "共用部分" + tail
        title = head + "已通过" + overlap + "已撤回" + tail
        approved, rejected = head + "已通过" + overlap, overlap + "已撤回" + tail
    elif shape != "separate":
        title = rejected = approved + "已撤回" + tail
        if shape == "nested_with_neighbor":
            title += head + "待审核" + tail
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    aliases = {"root": "0", "owner": "7", "display": "31"}
    try:
        for value in (approved, rejected, approved):
            raw = record_in_title("前言🙂 " + title + " 終", value)
            frame = captured(native_read, source, raw, aliases)
            text = presenter.text(frame)
            presenter.delivered(frame)
            assert "31 static text" in text
            line, = [line for line in text.splitlines() if "31 static text" in line]
            assert "AXShowMenu" in line
            if shape in ("separate", "nested_with_neighbor"):
                assert ("已通过" if value == approved else "已撤回") in line
                assert "part of element 7.Name" in line and "captured details: element 31" in line
                if shape == "nested_with_neighbor":
                    start = len("前言🙂 ".encode("utf-16-le")) // 2
                    end = start + len(value.encode("utf-16-le")) // 2
                    assert f"UTF-16 [{start}, {end})" in line
            assert presenter.text(captured(native_read, source, raw, aliases)) == "Tree: unchanged"
    finally:
        presenter.close()
