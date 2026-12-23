# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Actual MCP block admission, scoped diff dependencies and retained tool text."""

import asyncio
import hashlib
import json

import pytest
from manual.observation_replay import replay

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_control_display_text import button_frame
from regression.accessibility.test_numbered_cell_ranges import CELLS, page
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import property_row, provider_value


def companion(state):
    raw = button_frame(state, name="Angle")
    props = raw["nodes"][0]["properties"]
    props[-1] = uia_relation("RawViewChildren", ["button", "cursor"])
    cursor = uia_node("cursor", "Button", "Caret", (230, 10, 0, 16), "root", [], IsEnabled=True)
    cursor["properties"].append(
        property_row("toolkit", "actions", provider_value([{"name": "Invoke.Invoke"}]), read={"complete": True})
    )
    raw["nodes"].append(cursor)
    raw["nodes"].append({
        "id": "external", "source": "windows.uia", "nativeType": "IUIAutomationElement", "kind": "element",
        "properties": None, "read": {"issues": [{"reason": "outside_window_scope"}]},
    })
    return raw


def test_inline_caption_zero_width_and_unread_object_survive_the_same_delivery_audit(native_read, tmp_path):
    paths = []
    for step, mode in enumerate(("DEG", "RAD", "RAD")):
        path = tmp_path / f"angle-{step}.json"
        path.write_text(json.dumps(companion(mode), ensure_ascii=False), encoding="utf-8")
        paths.append(path)
    first, update, same = asyncio.run(replay(paths, facts=True, history_budget=110))
    for path, frame in zip(paths, (first, update, same), strict=True):
        assert frame["input"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        nodes = {entry["id"]: entry for entry in frame["facts"]["nodes"]}
        assert len(nodes) == len(frame["refs"]) == 5
        for token, node in nodes.items():
            assert frame["refs"][node["ref"]] == token
            assert node["details_element"] == int(node["ref"])
        label, button = nodes["label"]["ref"], nodes["button"]["ref"]
        plan, = frame["facts"]["projection"]
        assert {field["attribute"] for field in plan["fields"] if (
            field["source"] == label and field["target"] == button and field["slot"] == f"field-display:{label}"
        )} >= {"name", "value"}
        cursor = nodes["cursor"]
        assert cursor["observed"] and cursor["source_report"]["shape"] == "ZeroWidth"
        assert cursor["prepared_target"] and f'{cursor["ref"]} button Caret' in frame["full"]
        assert cursor["source_report"]["direct_commands"] == 1
        external = nodes["external"]
        assert not external["observed"] and not external["prepared_target"]
        assert external["issues"] == ["outside_window_scope"]
        assert frame["targets"]["unobserved"] == [external["ref"]]
        assert external["properties"] is None
    assert first["client"] == first["full"] == first["blocks"][0] == first["retained"][0]
    assert 'Angle [text 2: "DEG"]' in first["client"] and "button Caret" in first["client"]
    assert 'Angle [text 2: "RAD"]' in update["blocks"][0] and "Caret" not in update["blocks"][0]
    assert "Tree: unchanged" in same["blocks"][0]
    for index, frame in enumerate((update, same)):
        assert frame["context"][0]["requires"] == [[index, 0]]
        assert "full=True" not in frame["blocks"][0] and "full=True" in frame["client"]
        assert "omitted from history" in frame["retained"][0]
        assert all("Caret" not in entry and "DEG" not in entry for entry in frame["retained"])


@pytest.mark.parametrize("budget", [360, 450, 150_000])
def test_repeated_unchanged_table_keeps_one_explanation_when_the_header_is_lost(native_read, tmp_path, budget):
    path = tmp_path / "table.json"
    path.write_text(json.dumps(page()), encoding="utf-8")
    rows = asyncio.run(replay([path] * 11, history_budget=budget))
    assert all(row["context"][0]["requires"] == [[0, 0]] for row in rows[1:])
    history = rows[-1]["retained"]
    assert "Tree: unchanged" in history[-1] and "Child coverage remains" in history[-1]
    assert "full=True" not in rows[-1]["blocks"][0]
    if budget == 150_000:
        assert history == [row["client"] for row in rows]
        assert "full=True" not in history[-1]
    else:
        assert sum(item.count("full=True") for item in history) == 1
        assert "full=True" in history[-1]
        assert sum(map(len, history)) <= budget


@pytest.mark.parametrize("budget", [450, 150_000])
def test_table_header_exception_and_restoration_have_a_delivered_parent_or_an_explicit_gap(
    native_read, tmp_path, budget,
):
    frames = []
    for step, changed in enumerate((False, True, True, False)):
        path = tmp_path / f"table-{step}.json"
        path.write_text(json.dumps(page(exception=changed)), encoding="utf-8")
        frames.append(path)
    rows = asyncio.run(replay(frames, history_budget=budget))
    original, edited, identical, restored = rows
    assert f"Actions [{CELLS}]: AXPress, AXShowMenu" in original["client"]
    assert "Backorder" in edited["client"] and "except cell 19" in edited["client"]
    assert "Tree: unchanged" in identical["client"]
    assert "Backorder" not in restored["client"] and "AXShowMenu" in restored["client"]
    assert [row["context"][0]["mode"] for row in rows] == ["full", "diff", "unchanged", "diff"]
    assert [row["context"][0]["requires"] for row in rows] == [[], [[0, 0]], [[1, 0]], [[1, 0]]]
    if budget == 450:
        assert original["client"] not in edited["retained"]
        assert "full=True" in edited["client"] and "full=True" in identical["client"]
        assert "except cell 19" not in restored["retained"][0]
        assert all("omitted from history" in row["retained"][0] for row in rows[1:])
    else:
        assert restored["retained"] == [row["client"] for row in rows]
        assert all("full=True" not in row["client"] for row in rows)
