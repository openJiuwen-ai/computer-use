# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared secondary commands keep individual references, availability and selection evidence."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_command_context import SELECTION, commands
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation

TREE_KEYS = (*SELECTION, "ExpandCollapse.Expand", "ExpandCollapse.Collapse")


def choices(*, radio=False, changed=None, target="third"):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["group"]))
    members = ["first", "second", "third"]
    container = uia_node("group", "Group" if radio else "Tree", "Choose", (0, 0, 160, 90), "root",
                         members if radio else members[:1])
    raw["nodes"].append(container)
    for i, key in enumerate(members):
        parent = "group" if radio or i == 0 else members[0]
        children = members[1:] if not radio and i == 0 else []
        case = changed if key == target else None
        state = {"SelectionItem.IsSelected": i == 1, "SupportedPatterns": ["SelectionItemPatternIdentifiers.Pattern"]}
        if not radio:
            state["ExpandCollapse.ExpandCollapseState"] = "Expanded" if i == 0 else "LeafNode"
        item = uia_node(key, "RadioButton" if radio else "TreeItem", key, (0, i * 30, 120, 24), parent, children,
                        IsEnabled=case != "disabled", **state)
        if case != "missing":
            owners = [] if case == "empty" else ["root"] if case == "foreign" else ["group"]
            status = "partial" if case == "partial" else "complete"
            certainty = "inferred" if case == "inferred" else "confirmed"
            item["properties"].append(uia_relation("SelectionItem.SelectionContainer", owners, status, certainty))
        raw["nodes"].append(item)
        names = SELECTION if radio else TREE_KEYS
        commands(raw, key, names[:2] if case == "short" else names, complete=case != "unfinished")
    return raw


@pytest.mark.parametrize("radio", [False, True])
def test_selection_container_shares_only_the_command_keys(native_read, radio):
    before = document(native_read, choices(radio=radio))
    after = document(native_read, choices(radio=radio, changed="short"))
    shared = "Secondary Actions [elements 2–4]: " + ", ".join(SELECTION if radio else TREE_KEYS)
    text = before[1].text
    assert shared in text and text.count("SelectionItem.Select") == 1
    assert "selected" in next(line for line in text.splitlines() if "second" in line)
    assert "selectable" in next(line for line in text.splitlines() if "third" in line)
    if not radio:
        assert "expanded" in next(line for line in text.splitlines() if "first" in line)
        assert "leaf" in next(line for line in text.splitlines() if "third" in line)
    for ref in ("2", "3", "4"):
        assert SELECTION[2] in before[0].numbered.element_details(ref, [])
    assert SELECTION[2] not in after[0].numbered.element_details("4", [])
    change = delta(before, after)
    assert "[elements 4]: no longer shared" in change
    assert "SelectionItem.AddToSelection" in next(line for line in change.splitlines() if "third" in line)
    assert shared in delta(after, before)


@pytest.mark.parametrize("radio", [False, True])
@pytest.mark.parametrize("case", ["foreign", "missing", "empty", "partial", "inferred", "disabled", "unfinished"])
def test_uncertain_selection_member_is_not_promoted_to_shared_owner(native_read, radio, case):
    snap, display = document(native_read, choices(radio=radio, changed=case))
    assert "[elements 2–4]" not in display.text
    assert SELECTION[2] in snap.numbered.element_details("2", [])
    assert SELECTION[2] in snap.numbered.element_details("3", [])
    line = next(line for line in display.text.splitlines() if "third" in line)
    if case == "disabled":
        assert "reported disabled" in line and "Click: deferred" in line and SELECTION[0] in line
        assert SELECTION[0] in snap.numbered.element_details("4", [])
    elif case == "unfinished":
        assert "Action list: incomplete" in line and SELECTION[0] in snap.numbered.element_details("4", [])
    else:
        assert SELECTION[0] in line or "Secondary Actions [elements 3, 4]" in display.text
