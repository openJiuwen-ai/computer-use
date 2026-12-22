# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import runpy
from pathlib import Path

import pytest

compare = runpy.run_path(str(Path(__file__).parents[1] / "manual/live/compare.py"))["compare"]


def test_compare_only_joint_passes_and_require_both_correctness_and_speed():
    rows = [
        {"pair": i, "arm": arm, "ok": True, "seconds": seconds}
        for i in range(5)
        for arm, seconds in (("stock", 8), ("unified", 4))
    ]
    assert compare(rows)["meets_target"]
    assert not compare(rows[:-1])["meets_target"]
    rows[1].update(ok=False, seconds=0.1)
    assert not compare(rows)["meets_target"]
    assert compare(rows)["common"] == 4
    rows[2].update(ok=False, seconds=120)
    assert compare(rows)["meets_target"]
    rows[4].update(ok=False)
    assert not compare(rows)["meets_target"]
    with pytest.raises(ValueError, match="duplicate"):
        compare(rows + [rows[0]])


def test_vehicle_facts_ignore_case_on_both_sides():
    verify = runpy.run_path(str(Path(__file__).parents[1] / "manual/live/compare.py"))["verify"]
    tree = "匹配 29 辆\n日本 · 4 缸 · 1980 年起 · 30+ MPG · 马力最高\n车辆详情 · Datsun 200SX\n100 马力 · 2615 磅"
    assert verify("cars", tree, "Datsun 200SX 100 马力", []) == {"state": True, "answer": True, "actions": False}


def test_native_title_requires_matching_node_and_dispatch():
    resolve = runpy.run_path(str(Path(__file__).parents[1] / "manual/live/compare.py"))["native_titles"]
    node = {"id": "a", "properties": [{"key": ["macos.ax", "AXTitle"], "value": {"data": "确认"}}]}
    observed = {"kind": "command_end", "method": "inspect", "executionId": 4, "result": {"nodes": [node]}}
    sent = {
        "kind": "command_end",
        "method": "execute",
        "executionId": 4,
        "result": {"target": {"node": "a"}, "dispatch": "dispatched"},
    }
    assert resolve([observed, sent], 4) == ["确认"]
    assert resolve([sent, observed], 4) == [None]
    assert resolve([observed, sent], 5) == []
    sent["result"]["dispatch"] = "unknown"
    assert resolve([observed, sent], 4) == [None]
