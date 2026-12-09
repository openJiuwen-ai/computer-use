# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bound wheel hits to the original macOS layout ancestry and scrolling region."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.write.resolution.scroll import ScrollPointerQuery
from computer_use.native.contracts import Binding
from computer_use.native.query.graph import UNKNOWN


@pytest.mark.anyio
@pytest.mark.parametrize(("case", "expected"), [
    ("focusable_ancestor", True), ("nonfocusable_ancestor", True),
    ("unknown_focus_ancestor", True), ("editable_ancestor", False),
    ("value_input_ancestor", False), ("text_input_ancestor", False),
    ("unknown_editability", False), ("focusable_sibling", False),
    ("nested_viewport", False), ("outside_viewport", False), ("linux_focusable_ancestor", False),
])
async def test_wheel_hit_on_original_layout_path(monkeypatch, case, expected):
    platform = "linux" if case == "linux_focusable_ancestor" else "macos"
    group, scroll_area = ("panel", "scroll pane") if platform == "linux" else ("AXGroup", "AXScrollArea")
    roles = {"region": scroll_area, "outer": group, "target": group, "sibling": group,
             "nested": scroll_area, "nested_body": group, "external": group}
    parents = {"target": "outer", "outer": "region", "sibling": "region", "nested": "region",
               "nested_body": "nested", "external": None}
    changed = {"focusWritable": True}
    if case == "nonfocusable_ancestor":
        changed["focusWritable"] = False
    elif case == "unknown_focus_ancestor":
        changed["focusWritable"] = UNKNOWN
    elif case in {"editable_ancestor", "unknown_editability", "value_input_ancestor", "text_input_ancestor"}:
        field = {"editable_ancestor": "editable", "unknown_editability": "editable",
                 "value_input_ancestor": "valueWritable", "text_input_ancestor": "textWritable"}[case]
        changed[field] = UNKNOWN if case == "unknown_editability" else True
    hit = {"nested_viewport": "nested_body", "outside_viewport": "external",
           "focusable_sibling": "sibling"}.get(case, "outer")
    port = SimpleNamespace(platform=platform, capabilities=())
    target = Binding("session", "instance", "window", "surface", "target")
    query = ScrollPointerQuery(port, "read-current-hit", target, lambda: 500)

    async def field(node, name):
        if name == "role":
            return roles[node]
        if name == "enabled":
            return True
        if node == hit:
            return changed.get(name)
        return None

    async def relation(node, name):
        assert name == "parent"
        return parents[node]

    monkeypatch.setattr(query, "_field", field)
    monkeypatch.setattr(query, "_one", relation)
    result = await query.resolve(hit, expected_region="region")
    assert bool(result) is expected
    if expected:
        assert result.node == hit and result.region == "region" and result.anchor is None
