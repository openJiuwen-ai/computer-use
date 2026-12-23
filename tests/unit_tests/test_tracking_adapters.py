# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One observation at a time, without invoking a driver or an OCR service."""

from dataclasses import replace
from io import BytesIO

import pytest
from computer_use.protocol.observation import ControlValue, Geometry, NativeNode, NativeObservation, Relation, States
from computer_use.protocol.png import PNG
from computer_use.visual import VisualIndex
from computer_use.visual.index import build_visual_index
from computer_use.visual.tracking import (
    AmbiguousRows,
    Box,
    Candidate,
    Target,
    TrackView,
    Watch,
    When,
    ax_candidates,
    ocr_candidates,
)
from PIL import Image

ACTION = ("button", "下载")
LABEL = ("text", "下载")
OPTIONS = {"key_pattern": r"D[0-9]+", "statuses": ("导出中", "已完成")}


def _node(role, *children, **kwargs):
    return NativeNode(role=role, relations={"children": Relation("children", children)}, **kwargs)


def _tree():
    return NativeObservation(
        "macos",
        "local",
        "ax2",
        (10, 20),
        ("table",),
        nodes={
            "table": _node("table", "north", "east"),
            "north": _node("row", "north-status", "button1", name="华北", identifier="D42"),
            "north-status": _node("static_text", name="已完成"),
            "button1": _node("button", name="下载", states=States(enabled=True, offscreen=True)),
            "east": _node("row", "cell", "status", "controls", name="华东"),
            "cell": _node("cell", "id", name="11 月月报"),
            "id": _node("static_text", name="D17"),
            "status": _node("static_text", control_value=ControlValue("导出中")),
            "controls": _node("group", "button2"),
            "button2": _node(
                "button",
                name="下载",
                states=States(enabled=False, visible=True),
                geometry={"bounds": Geometry("window", 50.5, 80, 12, 15.5)},
            ),
        },
    )


def test_native_graph_preserves_record_and_child_identity():
    north, east = ax_candidates(_tree(), child=ACTION, frame_id="ax2", **OPTIONS)
    assert north == Candidate("D42", ("华北",), ACTION, None, "已完成", True, False, "button1")
    assert east == Candidate(
        "D17", ("华东", "11 月月报"), ACTION, Box(50, 80, 13, 16), "导出中", False, True, "button2"
    )
    with pytest.raises(ValueError, match="frame_id"):
        ax_candidates(_tree(), frame_id="ax1")


def test_nested_rows_do_not_share_buttons_or_reuse_position_as_key():
    child = {"role": "button", "name": "下载", "ref": 20, "box": (50, 40, 30, 20), "enabled": True}
    inner = {"role": "list_item", "key": "D17", "labels": ["华东"], "status": "已完成", "children": [child]}
    outer = {"role": "row", "name": "华北", "ref": 17, "children": [inner]}
    north, east = ax_candidates(outer, child=ACTION)
    assert north == Candidate(labels=("华北",))
    assert east == Candidate("D17", ("华东",), ACTION, Box(50, 40, 30, 20), "已完成", True, None, 20)
    inner["children"].append(dict(child, ref=21))
    with pytest.raises(AmbiguousRows):
        ax_candidates(outer, child=ACTION)


def test_conflicting_record_evidence_and_mixed_timestamps():
    child = {"role": "button", "name": "下载", "at_ms": 15}
    row = {"role": "row", "at_ms": 12, "key": "D17", "name": "D42", "children": [child]}
    with pytest.raises(ValueError, match="at_ms"):
        ax_candidates(row, child=ACTION)
    child["at_ms"] = 12
    with pytest.raises(AmbiguousRows):
        ax_candidates(row, child=ACTION, **OPTIONS)


def _word(text, left, top, height=12, **kwargs):
    return {"text": text, "rect": {"x": left, "y": top, "width": 40, "height": height}, **kwargs}


def test_sdk_visual_index_retains_frame_local_refs_and_unknown_button_state():
    image = BytesIO()
    Image.new("RGB", (300, 100), "white").save(image, format="PNG")
    lines = [
        _word("D17", 5, 50),
        _word("华东", 60, 49),
        _word("导出中", 120, 52),
        _word("下载", 200, 50),
        _word("D42", 5, 21),
        _word("华北", 60, 20),
        _word("已完成", 120, 20),
        _word("下载", 200, 20),
    ]
    index = build_visual_index(PNG(image.getvalue()), frame_id="ocr3", metadata={"visualText": {"lines": lines}})
    north, east = ocr_candidates(index, frame_id="ocr3", child=LABEL, **OPTIONS)
    assert north == Candidate("D42", ("华北",), LABEL, Box(200, 20, 40, 12), "已完成", None, None, 8)
    assert east == Candidate("D17", ("华东",), LABEL, Box(200, 50, 40, 12), "导出中", None, None, 4)
    assert all(c.child is None and c.ref is None for c in ocr_candidates(index, child=ACTION, **OPTIONS))
    with pytest.raises(ValueError, match="frame_id"):
        ocr_candidates(index, frame_id="ocr2")


@pytest.mark.parametrize("options", [OPTIONS, {"anchors": ("D17", "D42")}, {}])
def test_word_straddling_two_rows_is_never_assigned_by_proximity(options):
    lines = [_word("D17", 5, 5), _word("D42", 5, 25), _word("下载", 100, 7, 27)]
    with pytest.raises(AmbiguousRows):
        ocr_candidates(lines, child=LABEL, **options)


def test_anchor_without_key_uses_only_explicit_control_facts():
    words = [_word("华东", 5, 20), _word("下载", 120, 20, role="button", enabled=False)]
    (candidate,) = ocr_candidates(words, anchors=("华东",), child=ACTION)
    assert candidate == Candidate("", ("华东",), ACTION, Box(120, 20, 40, 12), enabled=False)
    assert ocr_candidates(words, child=ACTION, **OPTIONS) == ()


@pytest.mark.parametrize("field", ["frame_id", "at_ms", "mapping", "window", "generation"])
def test_mixed_ocr_evidence_is_rejected_before_grouping(field):
    lines = [_word("D17", 1, 50, **{field: 1}), _word("下载", 2, 50, **{field: 2})]
    with pytest.raises(ValueError, match=field):
        ocr_candidates(lines, child=LABEL, **OPTIONS)


@pytest.mark.parametrize("replacement", [("button", "删除"), ("link", "下载")])
def test_changed_action_has_no_dispatchable_ref_or_location(replacement):
    other = {"role": replacement[0], "name": replacement[1], "ref": 17, "box": (1, 2, 3, 4)}
    row = {"role": "row", "key": "D17", "children": [other]}
    assert ax_candidates(row, child=ACTION) == (Candidate("D17", child=replacement),)


def test_disabled_parent_dominates_enabled_button():
    control = {"role": "button", "name": "下载", "enabled": True, "visible": True}
    group = {"role": "group", "enabled": False, "visible": False, "children": [control]}
    row = {"role": "row", "key": "D17", "children": [group]}
    assert ax_candidates(row, child=ACTION) == (Candidate("D17", child=ACTION, enabled=False, visible=False),)


def test_missing_key_on_neighbor_does_not_steal_tall_word():
    words = [_word("D17", 5, 5), _word("华北", 60, 25), _word("下载", 120, 7, 27)]
    with pytest.raises(AmbiguousRows):
        ocr_candidates(words, child=LABEL, **OPTIONS)


def test_native_reorder_changes_ref_and_box_without_retargeting_other_record():
    tree = _tree()

    def view(capture, at_ms):
        candidates = ax_candidates(capture, child=ACTION, frame_id=capture.id, **OPTIONS)
        return TrackView("board", 1, capture.id, at_ms, candidates)

    watch = Watch.bind(
        view(tree, 0), Target("D17", ("华东", "11 月月报"), child=ACTION), when=When(status="已完成", enabled=True)
    )
    assert watch.latest.reason == "condition_false"
    nodes = dict(tree.nodes)
    nodes["table"] = _node("table", "east", "north")
    nodes["controls"] = _node("group", "new")
    nodes["new"] = _node(
        "button",
        name="下载",
        states=States(enabled=True, visible=True),
        geometry={"bounds": Geometry("window", 30, 40, 40, 20)},
    )
    nodes["status"] = _node("static_text", name="已完成")
    updated = replace(tree, nodes=nodes, id="ax3", interval_ns=(30, 40))
    assert watch.update(view(updated, 100)).reason == "stabilizing"
    ready = watch.update(view(replace(updated, id="ax4", interval_ns=(50, 60)), 200))
    assert ready.state == "ready" and ready.candidate.ref == "new"
    assert ready.box == Box(30, 40, 40, 20)


def test_partial_membership_and_truncated_index_are_not_unique():
    tree = _tree()
    nodes = dict(tree.nodes)
    nodes["table"] = NativeNode(role="table", relations={"children": Relation("children", ("east",), total=2)})
    with pytest.raises(ValueError, match="Incomplete"):
        ax_candidates(replace(tree, nodes=nodes), child=ACTION)
    with pytest.raises(ValueError, match="Truncated"):
        ocr_candidates(VisualIndex(frame_id="e1", elements=(), truncated=True))


def test_standalone_sdk_node_requires_the_graph_for_referenced_children():
    row = NativeNode(role="row", identifier="D17", name="华东")
    assert ax_candidates(row, **OPTIONS) == (Candidate("D17", ("华东",)),)
    with pytest.raises(ValueError, match="missing"):
        ax_candidates(_tree().nodes["east"], **OPTIONS)


def test_hidden_completion_label_does_not_supply_positive_evidence():
    status = {"role": "static_text", "name": "已完成", "visible": False}
    button = {"role": "button", "name": "下载", "enabled": True}
    row = {"role": "row", "key": "D17", "children": [status, button]}
    assert ax_candidates(row, child=ACTION, **OPTIONS) == (Candidate("D17", child=ACTION, enabled=True),)


@pytest.mark.parametrize("role", ["text", "static_text", "cell"])
def test_matching_text_without_a_button_keeps_waiting(role):
    label = {"role": role, "name": "下载"}
    row = {"role": "row", "key": "D17", "children": [label]}
    rows = ax_candidates(row, child=ACTION)
    watch = Watch.bind(TrackView("jobs", 1, "a", 0, rows), Target(key="D17", child=ACTION))
    assert (watch.latest.state, watch.latest.reason) == ("wait", "missing_child")
    row["children"].append({"role": "button", "name": "下载", "enabled": True})
    updated = ax_candidates(row, child=ACTION)
    assert watch.update(TrackView("jobs", 1, "b", 200, updated)).reason == "stabilizing"
    assert watch.update(TrackView("jobs", 1, "c", 300, updated)).state == "ready"


@pytest.mark.parametrize("role, name", [("link", "下载"), ("button", "取消")])
def test_replaced_action_still_requires_handoff(role, name):
    row = {"role": "row", "key": "D17", "children": [{"role": role, "name": name}]}
    rows = ax_candidates(row, child=ACTION)
    watch = Watch.bind(TrackView("jobs", 1, "a", 0, rows), Target(key="D17", child=ACTION))
    assert (watch.latest.state, watch.latest.reason) == ("handoff", "action_changed")


def test_wrappers_inside_semantic_rows_do_not_detach_nested_controls():
    north, east = ax_candidates(_tree(), child=ACTION, row_roles=("row", "group", "container"), **OPTIONS)
    assert north.key == "D42" and north.ref == "button1"
    assert east.key == "D17" and east.ref == "button2" and east.enabled is False


def test_reported_table_rows_have_priority_over_duplicate_column_views():
    tree = _tree()
    nodes = dict(tree.nodes)
    children = Relation("children", ("north", "east", "column"))
    nodes["table"] = NativeNode(
        role="table",
        relations={"children": children, "rows": Relation("rows", ("north", "east"), total=2, evidence="reported")},
    )
    nodes["column"] = _node("column", "cell")
    rows = ax_candidates(replace(tree, nodes=nodes), child=ACTION, **OPTIONS)
    assert [c.ref for c in rows] == ["button1", "button2"]
    nodes["north"] = _node("row", "cell")
    with pytest.raises(AmbiguousRows, match="shared"):
        ax_candidates(replace(tree, nodes=nodes), child=ACTION, **OPTIONS)
