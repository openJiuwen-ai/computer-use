# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check matched start states, compound-task evidence and cost accounting."""

import pytest
from computer_use_native_tools.evaluation.compile_benchmark import _case, _savings, _tool_counts

from computer_use_agent.compile import calc


def test_paired_cases_vary_all_inputs_and_preserve_neighbors(tmp_path):
    pytest.importorskip("openpyxl")
    cases = [_case(tmp_path, index) for index in range(4)]
    assert all(len({params[key] for _, params, _ in cases}) == 4 for key in ("document", "sheet", "range", "decimals"))
    assert [reference is not None for _, _, reference in cases] == [False, True, True, False]
    for path, parameters, reference in cases:
        book = calc.snapshot(path)
        _, addresses = calc.workbook_target(parameters)
        calc.preflight(book, parameters["sheet"], addresses)
        tab = book[parameters["sheet"]]
        assert tab["A2"] == ("n", 970.125, "0.0000")
        if reference:
            assert reference == tab["A1"][1]


def test_savings_include_failed_and_missed_pairs_without_claiming_break_even():
    def row(cost, correct):
        return dict.fromkeys(("elapsed_s", "total", "uncached_input", "output"), cost) | {"correct": correct}

    success = {"baseline": row(10, True), "compiled": row(2, True)}
    miss = {"baseline": row(20, True), "compiled": row(25, False)}
    summary = _savings([success, miss], row(6, True))
    assert summary["total"]["samples"] == 2
    assert summary["total"]["mean"] == 1.5
    assert summary["total"]["break_even_repeats"] is None
    assert _savings([success], row(6, True))["total"]["break_even_repeats"] == 1
    assert _savings([], row(6, True))["elapsed_s"]["break_even_repeats"] is None


def test_count_followup_after_compiled_subtask_and_unknown_native_commands():
    events = [
        ("tool_call", {"name": "computer_use", "arguments": {}}),
        ("tool_call", {"name": "run_compiled", "arguments": {"program_id": calc.ID}}),
        ("compile_execution", {"status": "succeeded", "fallback_allowed": False}),
        ("tool_call", {"name": "computer_use", "arguments": {}}),
    ]
    metrics = _tool_counts(events)
    assert metrics["follow_up_calls"] == 1 and metrics["native_commands"] is None
    assert metrics["attempted_methods"] == [calc.ID] and not metrics["fallback"]
