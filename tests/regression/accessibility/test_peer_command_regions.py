# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A missing location must not collapse separate regions or duplicate actions within each one."""

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_command_context import commands
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation

EXPANSION = ("ExpandCollapse.Expand", "ExpandCollapse.Collapse")


def strip_actions(*, exception=None):
    raw = observation("windows")
    keys = [f"Page-{i}" for i in range(5)]
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", keys))
    for i, key in enumerate(keys):
        item = uia_node(key, "SplitButton", key, (i * 100, 0, 100, 40), "root", [], IsEnabled=True)
        if i == 2:
            props = item["properties"]
            props[:] = [prop for prop in props if prop["key"][1] != "BoundingRectangle"]
        raw["nodes"].append(item)
        commands(raw, key, EXPANSION[:1] if i == exception else EXPANSION)
    return raw


def test_unmeasured_button_keeps_each_neighbouring_command_group_local(native_read):
    before = document(native_read, strip_actions())
    after = document(native_read, strip_actions(exception=1))
    left = "Secondary Actions [elements 1, 2]: " + ", ".join(EXPANSION)
    right = "Secondary Actions [elements 4, 5]: " + ", ".join(EXPANSION)
    text = before[1].text
    assert left in text and right in text and text.count(EXPANSION[1]) == 3
    assert "3 menu button Page-2, Secondary Actions: " in text
    assert left not in after[1].text and right in after[1].text
    assert EXPANSION[1] not in after[0].numbered.element_details("2", [])
    assert EXPANSION[1] in after[0].numbered.element_details("1", [])
    change = delta(before, after)
    assert "2 menu button Page-1, Secondary Actions: ExpandCollapse.Expand" in change
    assert left in delta(after, before)
