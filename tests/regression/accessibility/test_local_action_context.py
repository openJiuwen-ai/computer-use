# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Share repeated commands only among identified receivers inside one visual record."""

import pytest

from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation


def rows(*, altered=None, complete=True, disjoint=False, gap=6, split=False, count=2, title="Daily"):
    raw = observation("macos")
    roots = [f"entry{i}" for i in range(count)]
    raw["nodes"] = [macos_node("root", "AXWindow", "Ledger", children=roots, box=(-130, 0, 700, 700))]
    for i, entry in enumerate(roots):
        top = 10 + i * (48 + gap)
        x = -100
        caption, value, suffix, kind = (f"{code}{i}" for code in "cvsk")
        layout = [
            (entry, "AXGroup", "root", (x, top, 380, 48), [caption, suffix], ""),
            (caption, "AXGroup", entry, (x, top + 4, 284 if split else 380, 38), [value], ""),
            (value, "AXStaticText", caption, (x + 11, top + 12, 192, 22), [], title if not i else f"Entry {i}"),
            (suffix, "AXGroup", entry, (x + 290, top + 4, 90, 38), [kind], ""),
            (kind, "AXStaticText", suffix, (x + 300, top + (77 if disjoint else 14), 70, 22), [], "PDF"),
        ]
        for name, role, parent, rect, children, text in layout:
            item = macos_node(name, role, "", box=rect, children=children)
            item["properties"].append(ax_relation("AXParent", [parent]))
            if text:
                item["properties"].append(ax_field("AXValue", text))
            special = name == "k0"
            action = altered if special and altered else "AXShowMenu"
            raw["nodes"].append(catalogued(item, [{"name": action}], not special or complete))
    return raw


def test_each_row_names_all_its_receivers_next_to_their_content(native_read):
    snap, doc, _ = trace_root(native_read, rows())
    text = doc.text
    assert text.count("Actions: AXShowMenu") == 2 and "+menu" not in text
    assert "Elements 1–5" in text and "Elements 6–10" in text
    assert text.index("Elements 1–5") < text.index("Daily") < text.index("Elements 6–10") < text.index("Entry 1")
    assert text.count("PDF") == 2 and "Presentation fallback" not in text
    assert "2 container > 3 static text Value: Daily" in text
    assert "4 container > 5 static text Value: PDF" in text
    for index in range(1, 11):
        assert "AXShowMenu" in snap.numbered.element_details(str(index), [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["unused_atoms"] == counts["unused_slots"] == 0


@pytest.mark.parametrize("params", [{"altered": "Custom"}, {"complete": False}])
def test_one_exception_changes_only_the_relevant_record(native_read, params):
    first, second = [trace_root(native_read, rows(**o))[:2] for o in [{}, params]]
    assert "Elements 1–5" not in second[1].text
    assert "Elements 6–10" in second[1].text
    before = delta(first, second)
    assert ("Custom" if "altered" in params else "Action list: incomplete") in before
    assert "Entry 1" not in before
    restored = delta(second, first)
    assert "Elements 1–5" in restored and "AXShowMenu" in restored
    assert "Entry 1" not in restored


@pytest.mark.parametrize("params", [{"gap": -48}, {"gap": -5}, {"disjoint": True}, {"count": 1}, {"split": True}])
def test_unrelated_peers_cannot_cover_the_command_on_another_record(native_read, params):
    _, doc, _ = trace_root(native_read, rows(**params))
    assert "Elements 1–5" not in doc.text
    assert "Actions: AXShowMenu" in doc.text
    assert "Daily" in doc.text and "PDF" in doc.text


def test_rounded_shared_edge_is_not_a_second_record_covering_the_first(native_read):
    _, doc, evidence = trace_root(native_read, rows(gap=-1))
    assert "Elements 1–5" in doc.text
    assert [record["members"] for record in evidence["records"]] == [
        list(map(str, range(1, 6))),
        list(map(str, range(6, 11))),
    ]
    assert evidence["records"][0]["menus"] == [["1", "2", "3", "4", "5"]]


def marked_rows(*, title="Entry", displaced=False, altered=False):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "File list", children=["a", "b"], box=(0, 0, 900, 600))]
    for index, key in enumerate(["a", "b"]):
        y = 80 + index * 27
        entries = [
            ("", "AXGroup", "root", (110, y, 261, 25), ["mark", "title", "extension"], ""),
            ("mark", "AXGroup", key, (146, y + 350, 0, 15), ["space"], ""),
            ("space", "AXStaticText", key + "mark", (146, y + 350, 0, 15), [], "\u200b"),
            ("title", "AXGroup", key, (134, y + 4, 200, 17), ["label"], ""),
            (
                "label",
                "AXStaticText",
                key + "title",
                (134, y + (25 if displaced else 5), 199, 15),
                [],
                title + str(index),
            ),
            ("extension", "AXGroup", key, (334, y + 6, 29, 14), ["suffix"], ""),
            ("suffix", "AXStaticText", key + "extension", (338, y + 7, 21, 11), [], "PNG"),
        ]
        for suffix, kind, owner, box, children, text in entries:
            node = macos_node(key + suffix, kind, "", box=box, children=[key + x for x in children])
            node["properties"].extend(
                [
                    ax_relation("AXParent", [owner]),
                    ax_field("AXEnabled", True),
                    ax_field("AXExpanded", False),
                ]
            )
            if text:
                node["properties"].append(ax_field("AXValue", text))
            action = "Custom" if suffix == "title" and altered and index == 0 else "AXShowMenu"
            raw["nodes"].append(catalogued(node, [{"name": action}]))
    return raw


@pytest.mark.parametrize("title", ["Entry", "long name " * 16])
def test_retained_wrapper_of_a_measured_caption_is_not_a_separate_pane(native_read, title):
    snap, doc, plan = trace_root(native_read, marked_rows(title=title))
    assert any(b["primary"] == "4" and b["layout"] == "source-only" for b in plan["layout"])
    assert plan["records"][0]["menus"] == [["1", "4", "5", "6", "7"]]
    assert "Elements 1, 4–7 each have Actions: AXShowMenu" in doc.text
    assert "2 container (collapsed) Actions: AXShowMenu [3 static text (collapsed) Value: U+200B" in doc.text
    assert doc.text.index("4 container") < doc.text.index(title + "0") < doc.text.index("6 container")
    for ref in ("1", "2", "3", "4", "5", "6", "7"):
        assert "AXShowMenu" in snap.numbered.element_details(ref, [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_detached_caption_and_wrapper_keep_separate_capabilities_and_positions(native_read):
    before, after, moved = [
        trace_root(native_read, marked_rows(**kwargs))[:2] for kwargs in ({}, {"altered": True}, {"displaced": True})
    ]
    assert "4 container Secondary Actions: Custom\n\t\t\t5 static text (collapsed) Value: Entry0" in after[1].text
    assert "Custom" in delta(before, after) and "Entry1" not in delta(before, after)
    assert "Elements 1, 4–7" in delta(after, before)
    assert "Elements 1, 4–7" not in moved[1].text and "Entry0" in moved[1].text


def marker_actions(*, altered=None, visible=False, value="\u200b", missing=False, extra=False):
    raw = marked_rows()
    for part in raw["nodes"]:
        if part["id"] == "aspace":
            box = None if missing else (146, 430, 15 if visible else 0, 15)
            leaf = macos_node("aspace", "AXStaticText", "", box=box, children=[])
            leaf["properties"].extend(
                [ax_relation("AXParent", ["amark"]), ax_field("AXEnabled", True), ax_field("AXValue", value)]
            )
            if extra:
                leaf["properties"].append(ax_field("AXHelp", "Status"))
            part.update(catalogued(leaf, [{"name": altered or "AXShowMenu"}]))
        part["properties"] = [p for p in part["properties"] if p["key"][-1] != "AXExpanded"]
    return raw


def test_a_zero_width_prefix_with_its_own_confirmed_menu_is_named_in_the_record(native_read):
    snap, doc, _ = trace_root(native_read, marker_actions())
    assert "Elements 1–7 each have Actions: AXShowMenu" in doc.text
    assert "Elements 8–14 each have Actions: AXShowMenu" in doc.text
    assert doc.text.count("AXShowMenu") == 2 and "2 container [3 static text Value: U+200B]" in doc.text
    assert "AXShowMenu" in snap.numbered.element_details("3", [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"altered": "AXPress"}, "AXPress"),
        ({"extra": True}, "Status"),
        ({"value": "U+200B"}, "U+200B"),
        ({"value": "0"}, "Value: 0"),
        ({"visible": True}, "AXShowMenu"),
        ({"missing": True}, "AXShowMenu"),
    ],
)
def test_a_similar_adjacent_symbol_is_not_silently_added_to_a_menu_declaration(native_read, params, expected):
    before, after = [trace_root(native_read, marker_actions(**opts))[:2] for opts in ({}, params)]
    assert "Elements 1–7" not in after[1].text and "Elements 8–14" in after[1].text
    assert expected in after[1].text and expected in delta(before, after)
    assert "Entry1" not in delta(before, after) and "Elements 1–7" in delta(after, before)


def layered_row(*, value="Invoice", icon="\ue835", note="", extra=None, moved=False, split=False):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "List", children=["row"], box=(0, 0, 720, 450))]
    bounds = (44, 40, 360, 32)
    item = (80, 40, 324, 32)
    icon_box = (80, 43, 21, 24)
    caption = (112, 46, 150, 19)
    for key, kind, parent, rect, children in [
        ("row", "AXRow", "root", bounds, ["holder"]),
        ("holder", "AXGroup", "row", bounds, ["lead", "description"]),
        ("lead", "AXGroup", "holder", (44, 40, 36, 32), []),
        ("description", "AXGroup", "holder", item, ["icon", "face"]),
        ("icon", "AXGroup", "description", icon_box if split else (80, 40, 28, 32), ["glyph"]),
        ("glyph", "AXStaticText", "icon", icon_box, []),
        ("face", "AXGroup", "description", (108, 40, 296, 32), ["title"]),
        ("title", "AXStaticText", "face", (112, 106, 150, 19) if moved else caption, []),
    ]:
        node = macos_node(key, kind, "", children=children, box=rect)
        props = node["properties"]
        props.extend([ax_relation("AXParent", [parent]), ax_field("AXEnabled", True)])
        if key in {"row", "description"}:
            props.append(ax_field("AXDescription", "Invoice" if key == "row" else "Archive/Invoice"))
        if key in {"glyph", "title"}:
            props.append(ax_field("AXValue", icon if key == "glyph" else value))
        if key == "holder" and note:
            props.append(ax_field("AXHelp", note))
        actions = [{"name": "AXShowMenu"}]
        if extra and key == "lead":
            actions.append({"name": extra})
        raw["nodes"].append(catalogued(node, actions))
    return raw


def test_one_caption_and_one_menu_for_an_entire_named_record(native_read):
    snap, doc, evidence = trace_root(native_read, layered_row())
    assert "1 row Invoice" in doc.text and "4 container Archive/Invoice" in doc.text
    assert doc.text.count("Invoice") == 2 and "\ue835" not in doc.text
    assert "Elements 1–8 each have Actions: AXShowMenu" in doc.text and doc.text.count("AXShowMenu") == 1
    assert "Containers 2, 3, 5, 7" in doc.text and "glyph 6" in doc.text and "text 8" in doc.text
    assert len(doc.text.splitlines()) <= 5
    assert evidence["records"][0]["members"] == list(map(str, range(1, 9)))
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
    for n in range(1, 9):
        assert "AXShowMenu" in snap.numbered.element_details(str(n), [])
    other = trace_root(native_read, layered_row(icon="\ue837"))[:2]
    assert "element 1 (label 6): \ue837" in delta((snap, doc), other)


def indexed_row(*, number=2, scalar="", selected=False, focused=False, depth=0, **kwargs):
    raw = layered_row(**kwargs)
    raw["nodes"][1]["properties"].extend(
        [
            ax_field("AXValue", scalar),
            ax_field("AXIndex", number),
            ax_field("AXSelected", selected),
            ax_field("AXFocused", focused),
            ax_field("AXDisclosureLevel", depth),
        ]
    )
    return raw


def test_an_index_does_not_turn_an_empty_record_scalar_into_a_second_label(native_read):
    before, renumbered, value = [
        trace_root(native_read, indexed_row(**kwargs))[:2] for kwargs in [{}, {"number": 3}, {"scalar": "0"}]
    ]
    assert "Index (0-based): 2" in before[1].text and 'Value: ""' not in before[1].text
    assert '"control_value.value": ""' in before[0].numbered.element_details("1", [])
    assert "Index (0-based): 3" in delta(before, renumbered)
    assert "Value: 0" in delta(before, value)
    assert 'Value [element 1]: ""' in delta(value, before)


@pytest.mark.parametrize(
    "opts", [{"value": "Other"}, {"moved": True}, {"selected": True}, {"focused": True}, {"depth": 2}]
)
def test_row_context_beyond_a_proved_caption_and_index_is_preserved(native_read, opts):
    before, after = [trace_root(native_read, indexed_row(**kw))[:2] for kw in [{}, opts]]
    assert 'Value: ""' in after[1].text and 'Value: ""' in delta(before, after)


@pytest.mark.parametrize(
    "change, expected",
    [
        ({"value": "Invoice (2)"}, "Invoice (2)"),
        ({"icon": "3"}, "Value: 3"),
        ({"extra": "AXPress"}, "AXPress"),
        ({"note": "Unseen"}, "Help: Unseen"),
        ({"moved": True}, "Value: Invoice"),
        ({"split": True}, "Value: Invoice"),
    ],
)
def test_record_contents_with_independent_information_keep_their_fields(native_read, change, expected):
    before, after = [trace_root(native_read, layered_row(**args))[:2] for args in ({}, change)]
    assert "Containers 2, 3, 5, 7" not in after[1].text
    assert expected in after[1].text and expected in delta(before, after)
    assert "Containers 2, 3, 5, 7" in delta(after, before)


@pytest.mark.parametrize("gap", [6, -48, 240])
def test_bounds_and_context_probes_do_not_compare_every_pair(native_read, gap):
    for count in (16, 64):
        snap, _, _ = trace_root(native_read, rows(count=count, gap=gap))
        counts = snap.capture.read_work()["roots"]["root"]
        size = len(snap.refs)
        assert counts["layout_builds"] == 1 and counts["context_sources"] == size
        assert count - 1 <= counts["context_adjacent_pairs"] < size
        assert counts["context_layer_visits"] <= 2 * size
        assert counts["context_record_visits"] <= 3 * size
        assert counts["unused_slots"] == counts["unused_atoms"] == 0


def lifted_row(*, title="Archive", icon="\ue773", extra=None, separated=False, badge=False):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Explorer", box=(0, 0, 600, 340), children=["row"])]
    row = (63, 118, 348, 27)
    badge_ids = ["count"] if badge else []
    specs = [
        ("row", "AXRow", "root", row, ["holder"], ""),
        ("holder", "AXGroup", "row", row, ["lead", "icon", "path"], ""),
        ("lead", "AXGroup", "holder", (83, 118, 29, 27), [], ""),
        ("icon", "AXGroup", "holder", (105, 122, 20, 19), ["glyph"], ""),
        ("glyph", "AXStaticText", "icon", (105, 122, 20, 19), [], icon),
        ("path", "AXGroup", "holder", (128, 118, 283, 27), ["face"], ""),
        ("face", "AXGroup", "path", (128, 118, 283, 27), ["label", *badge_ids], ""),
        ("label", "AXStaticText", "face", (128, 172 if separated else 122, 68, 19), [], title),
    ]
    if badge:
        specs.append(("count", "AXStaticText", "face", (209, 122, 22, 19), [], "3"))
    for key, role, parent, box, kids, text in specs:
        n = macos_node(key, role, "", box=box, children=kids)
        props = n["properties"]
        props.extend([ax_relation("AXParent", [parent]), ax_field("AXEnabled", True)])
        if key in ("row", "path"):
            props.append(ax_field("AXDescription", "Archive" if key == "row" else "Root/Archive"))
        if text:
            props.append(ax_field("AXValue", text))
        acts = [{"name": "AXShowMenu"}]
        if key == "path" and extra:
            acts.append({"name": extra})
        raw["nodes"].append(catalogued(n, acts))
    return raw


def test_a_row_of_lifted_labels_is_not_a_second_row_of_container_sources(native_read):
    snap, doc, plan = trace_root(native_read, lifted_row())
    # Both ancestry passes and placement back onto a measured row are work.
    visits = snap.capture.read_work()["roots"]["root"]["context_layer_visits"]
    assert 2 * len(snap.refs) < visits <= 4 * len(snap.refs)
    assert sum(b["layout"] == "visual-row" for b in plan["layout"]) == 2
    assert [s["primary"] for s in plan["layout"] if s["layout"] == "source-only"] == ["4", "6", "7"]
    assert "Elements 1–8 each have Actions: AXShowMenu" in doc.text and doc.text.count("AXShowMenu") == 1
    assert "6 container Root/Archive" in doc.text and "text 8 (same title)" in doc.text
    assert "glyph 5" in doc.text and "\ue773" not in doc.text
    assert doc.text.count("Archive") == 2 and len(doc.text.splitlines()) == 5
    for ref in map(str, range(1, 9)):
        assert "AXShowMenu" in snap.numbered.element_details(ref, [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "params, evidence",
    [
        ({"title": "Edited"}, "Edited"),
        ({"badge": True}, "Value: 3"),
        ({"extra": "AXPress"}, "AXPress"),
        ({"separated": True}, "Value: Archive"),
        ({"icon": "!"}, "Value: !"),
    ],
)
def test_an_independent_badge_command_or_layout_breaks_a_lifted_record(native_read, params, evidence):
    before, after = [trace_root(native_read, lifted_row(**opts))[:2] for opts in ({}, params)]
    assert "text 8 (same title)" not in after[1].text
    assert evidence in after[1].text and evidence in delta(before, after)
    assert "text 8 (same title)" in delta(after, before)
