# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Fold a proven run of the same click, without suppressing dispatched events or changing the live view."""

import json
from types import SimpleNamespace

import pytest

from computer_use_agent.ordinary_display import CONTROL_HEADER

from .test_ordinary_batch_feedback import _dispatched, _run

_TREE = CONTROL_HEADER + "Window 2: (current, reports input); window=2\n8 button 导航"
_POINT = "click(60,125)"


def _commands(messages):
    return [m.content for m in messages if m.role == "assistant"]


def _receipt(messages):
    return json.loads(messages[-1].content[0]["text"])["receipts"][0]


def test_only_context_is_folded_and_the_latest_image_and_exact_count_survive():
    frames = iter(range(1, 8))

    def view():
        n = next(frames)
        source = f'Interface source {n}: "" (not expanded); window={n} (unclassified)'
        return SimpleNamespace(text=_TREE + "\n" + source, screenshot=f"image-{n}".encode())

    commands = ["click 9", _POINT, _POINT, _POINT, "click(60, 125)", "click 4", "read", "done"]
    calls, results = _run(commands, _dispatched, view)
    assert [row["op"] for row in results].count("click") == 6
    assert _commands(calls[5]) == ["click 9", "click(60, 125)"]
    assert [_receipt(calls[n]).get("count", 1) for n in range(2, 6)] == [1, 2, 3, 4]
    assert _receipt(calls[5]) == {"op": "click", "status": "dispatched", "label": "内部目标", "count": 4}
    current = calls[5][-1].content
    assert "source 5:" in current[1]["text"] and current[2]["type"] == "image_url"
    assert all(word in current[-1]["text"] for word in ("已派发", "像素", "悬浮", "换"))
    assert json.loads(calls[6][5].content)["receipts"][0] == _receipt(calls[5])
    assert "悬浮" not in str(calls[6][-1].content)


def test_first_transient_notice_and_changed_notice_survive_in_their_original_order():
    def notice(text):
        return _TREE + "\nApp notice (OCR, observed after input) " + text

    views = iter([_TREE, notice("帮助"), _TREE, notice("帮助"), _TREE, notice("偏好"), _TREE])
    calls, _ = _run([_POINT] * 6 + ["read", "done"], _dispatched, lambda: next(views))
    history = [json.loads(m.content) for m in calls[-1][3:-1:2]]
    assert [row["observed_notices"] for row in history if "observed_notices" in row] == [["帮助"], ["偏好"]]
    assert sum(row["receipts"][0].get("count", 1) for row in history) == 6
    assert len(history) < 6


@pytest.mark.parametrize("change", ["target", "label", "value", "image_only", "batch", "error"])
def test_distinct_results_and_failures_remain_separate(change):
    commands = [_POINT] * 2
    if change == "batch":
        commands[1] += "|" + _POINT
    first = "仅截图" if change == "image_only" else _TREE
    second = first + " (selected)" if change == "value" else first
    views = iter([first, second])
    rows = [_dispatched(None) for _ in range(3)]
    if change in {"target", "label"}:
        rows[1][change] = "其他"

    def execute(step):
        if change == "error" and len(rows) == 2:
            raise RuntimeError("派发失败")
        return rows.pop(0)

    calls, _ = _run(commands + ["done"], execute, lambda: next(views))
    assert _commands(calls[-1]) == commands
    assert "count" not in json.loads(calls[-1][3].content)["receipts"][0]
