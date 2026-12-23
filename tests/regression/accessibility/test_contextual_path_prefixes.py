# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A common directory string must be recoverable with the original receiver in full and incremental reads."""

from copy import deepcopy

import pytest

from regression.accessibility.test_local_action_context import layered_row
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import macos_node

PREFIX = "~/workspace/example-team/src/components/reader/formatting/"


def path_rows(
    *,
    prefix=PREFIX,
    count=4,
    other=None,
    label="Chart",
    gap=0,
    offset=0,
    omit=False,
    partial=False,
    extra=False,
    stride=32,
):
    raw = layered_row()
    template = raw["nodes"][1:]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "App", box=(0, 0, 940, 780), children=[f"row{i}" for i in range(count)])
    ]
    for i in range(count):
        name = label if i == 1 else f"Source {i}"
        for seed in template:
            node = deepcopy(seed)
            key = node["id"]
            node["id"] += str(i)
            for prop in node["properties"]:
                attr = prop["key"][-1]
                data = prop["value"]["data"]
                if attr in ("AXChildren", "AXParent"):
                    for item in data["items"]:
                        if item["data"]["ref"] != "root":
                            item["data"]["ref"] += str(i)
                if attr == "AXPosition":
                    pos = dict(data["fields"])
                    pos["y"]["data"] += i * stride + (gap if i >= 1 else 0)
                    if i == 1:
                        pos["x"]["data"] += offset
                if attr == "AXDescription" and key == "description":
                    prop["value"]["data"] = other if i == 1 and other is not None else prefix + name
                    if partial and i == 1:
                        prop["read"] = {"complete": False}
                if (attr == "AXValue" and key == "title") or (attr == "AXDescription" and key == "row"):
                    prop["value"]["data"] = name
                if attr == "actions" and key == "description" and i == 1 and extra:
                    prop["read"] = {"complete": False}
            if omit and i == 1:
                node["properties"] = [p for p in node["properties"] if p["key"][-1] != "AXPosition"]
            raw["nodes"].append(node)
    return raw


def render(engine, **options):
    return trace_root(engine, path_rows(**options))[:2]


@pytest.mark.parametrize(
    "prefix",
    [
        PREFIX,
        "C:\\projects\\team\\workspaces\\desktop\\accessibility\\views\\",
        "/文档/归档文件/公开的工作目录/原始数据文件/",
    ],
)
def test_repeated_path_prefix_is_literal_and_names_exact_receivers(native_read, prefix):
    snap, doc = render(native_read, prefix=prefix)
    shown = prefix.replace("\\", "\\\\")
    assert doc.text.count(shown) == 1
    assert f'Path prefix [elements 4, 12, 20, 28]: "{shown}"' in doc.text
    for row, caption in enumerate(["Source 0", "Chart", "Source 2", "Source 3"]):
        target = str(8 * row + 4)
        assert f'{target} container Path suffix: "{caption}"' in doc.text
        assert f"{8 * row + 1} row {caption}" in doc.text
        assert prefix + caption in snap.numbered.element_details(target, []).replace("\\\\", "\\")
    # The path belongs to four holders. The adjacent command belongs to
    # all thirty-two receivers, including the holders and their children.
    assert "Elements 1–32 each have Actions: AXShowMenu" in doc.text
    assert doc.text.count("Actions: AXShowMenu") == 1
    for ref in range(1, 33):
        assert "AXShowMenu" in snap.numbered.element_details(str(ref), [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "opts",
    [
        {"count": 2},
        {"prefix": "/tmp/"},
        {"prefix": "https://example.org/long/paths/to/display/before/use/"},
        {"label": "Chart/Value"},
        {"label": ".."},
        {"other": PREFIX + "Chart (draft)"},
        {"other": PREFIX + "extra/Chart"},
        {"prefix": PREFIX + "../"},
        {"partial": True},
        {"gap": 80, "count": 3},
        {"offset": 100},
        {"omit": True},
        {"extra": True},
        {"stride": 24},
        {"stride": 0},
    ],
)
def test_independent_or_incomplete_context_retains_literal_paths(native_read, opts):
    _, doc = render(native_read, **opts)
    assert "Path prefix" not in doc.text and "Path suffix" not in doc.text
    assert opts.get("prefix", PREFIX) + "Source 0" in doc.text
    if "other" in opts:
        assert opts["other"] in doc.text


def test_rename_and_directory_move_always_deliver_the_correct_path(native_read):
    first = render(native_read)
    update = delta(first, render(native_read, label="Diagram"))
    assert PREFIX in update and '12 container Path suffix: "Diagram"' in update
    assert "9 row Diagram" in update and 'Path suffix: "Source 0"' not in update
    new = PREFIX.replace("example-team", "second-team")
    change = delta(first, render(native_read, prefix=new))
    assert new in change and PREFIX not in change and "12 container" in change
    moved = render(native_read, other=new + "Chart")
    assert new + "Chart" in delta(first, moved) and 'Path suffix: "Chart"' not in delta(first, moved)
    restored = delta(moved, first)
    assert PREFIX in restored and 'Path suffix: "Chart"' in restored


def test_reappearing_prefix_is_bounded_by_the_intervening_record(native_read):
    snap, doc = render(native_read, count=6, other="/elsewhere/Chart")
    assert PREFIX + "Source 0" in doc.text and "/elsewhere/Chart" in doc.text
    assert "Path prefix [elements 20, 28, 36, 44]" in doc.text
    assert PREFIX + "Source 5" in snap.numbered.element_details("44", [])


def test_shared_edges_with_rounding_are_not_gaps_or_overlays(native_read):
    _, doc = render(native_read, gap=80)
    assert PREFIX + "Source 0" in doc.text and "Path prefix [elements 12, 20, 28]" in doc.text
    _, doc = render(native_read, stride=31)
    assert "Path prefix [elements 4, 12, 20, 28]" in doc.text
