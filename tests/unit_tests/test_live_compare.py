# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import runpy
from pathlib import Path

import pytest

scorer = runpy.run_path(str(Path(__file__).parents[1] / "manual/live/compare.py"))
compare = scorer["compare"]


def trials():
    return [
        {
            "case": "meeting",
            "pair": pair,
            "arm": arm,
            "ok": True,
            "seconds": 4,
            "input_tokens": 120,
            "output_tokens": 12,
            "calls": 2,
            "first_action_seconds": 0.5,
        }
        for pair in range(5)
        for arm in ("stock", "unified")
    ]


@pytest.mark.parametrize(("seconds", "passes"), [(4, True), (3.9, True), (4.1, False)])
def test_accept_equal_or_faster_median_without_minimum_speedup(seconds, passes):
    rows = trials()
    for row in rows[1::2]:
        row["seconds"] = seconds
    rows[-1]["seconds"] = 60
    result = compare(rows)
    assert result["meets_target"] is passes
    assert result["medians"]["unified"] == seconds
    assert result["ranges"]["unified"] == [seconds, 60]


def test_usage_covers_failures_and_joint_successes_without_imputing_missing_metrics():
    rows = trials()
    rows[1].update(ok=False, input_tokens=None, first_action_seconds=None, seconds=20)
    result = compare(rows)
    assert result["common"] == 4 and result["status"] == "regression"
    assert result["ranges"]["unified"] == [4, 4]
    arm = result["arms"]["unified"]
    assert arm["attempts"] == 5 and arm["success_rate"] == 0.8
    assert arm["all"]["input_tokens"] is None and arm["all"]["output_tokens"] == 60
    assert arm["all"]["calls"] == 10 and arm["all"]["first_action_median"] is None
    assert arm["failed"]["seconds"] == 20 and arm["failed"]["calls"] == 2
    assert arm["common"]["input_tokens"] == 480 and arm["common"]["first_action_median"] == 0.5
    assert result["arms"]["stock"]["common"]["output_tokens"] == 48


def test_incomplete_trials_and_insufficient_successes_are_not_reported_as_non_regression():
    rows = trials()
    incomplete = compare(rows[:-1])
    assert incomplete["status"] == "insufficient" and not incomplete["meets_target"]
    assert incomplete["unmatched"] == [4]
    assert incomplete["arms"]["unified"]["attempts"] == 4
    for row in rows[:6]:
        row["ok"] = False
    result = compare(rows)
    assert result["common"] == 2 and result["status"] == "insufficient" and not result["meets_target"]
    assert compare([])["speedup"] is None


def test_five_cases_are_scored_separately():
    results = scorer["compare_all"](trials())
    assert set(results) == {"cars", "studio", "meeting", "textedit", "excel"}
    assert results["meeting"]["meets_target"]
    assert results["cars"]["status"] == "insufficient"
    with pytest.raises(ValueError):
        scorer["compare_all"]([dict(trials()[0], case="typo")])


@pytest.mark.parametrize("condition", ["model", "query_hash"])
def test_mismatched_pair_preserves_attempts_without_including_its_latency(condition):
    rows = [dict(row, model="same", query_hash="task-A") for row in trials()]
    rows[1][condition] = "different"
    rows[1]["seconds"] = 30
    result = compare(rows)
    assert result["status"] == "insufficient" and result["mismatched"] == [0]
    assert result["common"] == 4 and result["ranges"]["unified"] == [4, 4]
    assert result["arms"]["unified"]["attempts"] == 5
    del rows[1][condition]
    assert compare(rows)["mismatched"] == [0]


def test_tool_errors_and_recoveries_count_separately_and_allow_missing_measurements():
    rows = [dict(row, tools=[{"error": True}, {"error": False}], recoveries=2) for row in trials()]
    rows[0]["tools"].append({"name": "computer_use"})
    results = compare(rows)["arms"]
    assert results["unified"]["all"]["recoveries"] == 10
    assert results["unified"]["all"]["tool_errors"] == 5
    assert results["stock"]["all"]["tool_errors"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"seconds": float("nan")},
        {"seconds": True},
        {"ok": 1},
        {"arm": "typo"},
        {"pair": False},
        {"input_tokens": -1},
        {"calls": 3.2},
        {"first_action_seconds": -1},
        {"case": "studio"},
    ],
)
def test_unusable_trials_rejected(bad):
    rows = trials()
    rows[0].update(bad)
    with pytest.raises(ValueError):
        compare(rows)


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
    verify = scorer["verify"]
    tree = "匹配 29 辆\n日本 · 4 缸 · 1980 年起 · 30+ MPG · 马力最高\n车辆详情 · Datsun 200SX\n100 马力 · 2615 磅"
    assert verify("cars", tree, "Datsun 200SX 100 马力") == {"state": True, "answer": True}
    assert not verify("cars", tree, "Datsun 200SX 1000 马力")["answer"]
    assert not verify("cars", "", "Datsun 200SX 100 马力")["state"]


def test_studio_accepts_equivalent_actions_only_with_independent_preview_evidence():
    verify = scorer["verify"]
    selection = "露天影展 · 午夜蓝 · 居中 · 粗体 · 星芒"
    assert not verify("studio", selection, "湖畔光影")["state"]
    assert verify("studio", selection + "\n退出预览", "湖畔光影") == {"state": True, "answer": True}


def test_native_title_requires_matching_node_and_dispatch():
    resolve = scorer["native_titles"]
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
