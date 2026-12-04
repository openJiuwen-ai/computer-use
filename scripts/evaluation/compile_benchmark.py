# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Paired desktop benchmark for the Agent's first published Compile profile."""

import argparse
import asyncio
import hashlib
import json
import math
import statistics
from dataclasses import replace
from pathlib import Path
from time import monotonic
from uuid import uuid4

from computer_use_native_tools.console import report

from computer_use_agent import create_agent
from computer_use_agent.cli.config import build, load
from computer_use_agent.compile import calc
from computer_use_agent.compile.worker import make_fixture

from .compile_usage import model_usage, observe_calls
from .provenance import runtime_snapshot


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def _measure(output, task_id, action):
    output.mkdir(mode=0o700)
    started = monotonic()
    with observe_calls(task_id) as calls:
        try:
            result = await action()
            error = None
        except Exception as failure:  # noqa: BLE001 - persist failed samples in the paired benchmark
            result, error = None, f"{type(failure).__name__}: {failure}"
    elapsed = monotonic() - started
    rows = list(calls.values())
    (output / "model_calls.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    return {"elapsed_s": elapsed, **model_usage(rows), "result": result, "error": error}


async def _setup(agent, function, path):
    module = (
        "computer_use_native_tools.evaluation.compile_fixtures"
        if function == "close_fixture"
        else "computer_use_agent.compile.worker"
    )
    reply = await agent.toolkit.connection.call(
        "computer_use",
        {
            "title": f"Benchmark fixture {function}",
            "code": (
                f"from {module} import {function}\nfrom pathlib import Path\n{function}(computer, Path({str(path)!r}))"
            ),
        },
    )
    if reply.isError:
        raise RuntimeError(next((block.text for block in reversed(reply.content) if block.type == "text"), ""))


def _tool_counts(events):
    calls = [data for kind, data in events if kind == "tool_call"]
    desktop = [call for call in calls if call["name"] == "computer_use"]
    metadata = [
        data["result"].get("_meta", {}).get("computer-use", {})
        for kind, data in events
        if kind == "tool_result" and data["name"] == "computer_use"
    ]
    native = [meta.get("nativeCommandCount") for meta in metadata]
    executed = [data for kind, data in events if kind == "compile_execution"]
    attempted = [call["arguments"].get("program_id") for call in calls if call["name"] == "run_compiled"]
    followups = 0
    fallback = False
    last_execution = None
    for kind, data in events:
        if kind == "compile_execution":
            last_execution = data
        elif kind == "tool_call" and last_execution is not None:
            followups += 1
            if data["name"] == "run_compiled":
                last_execution = None
            elif data["name"] in ("computer_use", "route_task") and last_execution.get("fallback_allowed"):
                fallback = True
    return {
        "computer_use_calls": len(desktop),
        "native_commands": sum(native) if len(native) == len(desktop) and all(n is not None for n in native) else None,
        "attempted_methods": attempted,
        "selected_scopes": [call["arguments"].get("scope") for call in calls if call["name"] == "run_compiled"],
        "compile_attempted": bool(attempted),
        "compiled_status": executed[-1]["status"] if executed else None,
        "fallback": fallback,
        "follow_up_calls": followups,
        "desktop_logs": [meta["logPath"] for meta in metadata if meta.get("logPath")],
    }


async def _trial(agent, events, output, parameters, prompt, arm, *, expected_reference=None, preselected=False):
    path, cells = calc.workbook_target(parameters)
    before = calc.snapshot(path)
    conversation_id = uuid4().hex
    row = {"arm": arm, "parameters": parameters, "conversation_id": conversation_id, "prompt": prompt}
    row["fixture_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        await _setup(agent, "open_fixture", path)
        if preselected:
            reply = await agent.toolkit.connection.call(
                "computer_use",
                {
                    "title": "Verify fixture's initial Calc selection",
                    "code": (
                        "from computer_use_native_tools.evaluation.compile_fixtures import prepare_selection\n"
                        f"report_result(prepare_selection(computer, {str(path)!r}, "
                        f"{sorted(cells)!r}, {parameters['range']!r}))"
                    ),
                },
            )
            if reply.isError:
                raise RuntimeError(reply.content[-1].text)
            row["initial_selection"] = reply.structuredContent
    except Exception as error:
        output.mkdir(mode=0o700)
        _write_json(output / "setup_error.json", {**row, "error": str(error)})
        try:
            await _setup(agent, "close_fixture", path)
        except Exception as cleanup:  # noqa: BLE001 - save both MCP errors before propagating the original failure
            _write_json(output / "cleanup_error.json", {"document": str(path), "error": str(cleanup)})
        raise
    try:
        events.clear()
        query = {"query": prompt, "conversation_id": conversation_id}
        row.update(await _measure(output, conversation_id, lambda: agent.invoke(query)))
        try:
            correct, detail = calc.verify(
                before, calc.snapshot(path), parameters["sheet"], cells, calc.number_format(parameters)
            )
        except Exception as error:  # noqa: BLE001 - retain unverified trial and counters
            correct, detail = False, str(error)
        result = row["result"] or {}
        answer = result.get("output") or ""
        additional = expected_reference is None or expected_reference in answer
        row.update(
            _tool_counts(events),
            agent_returned=result.get("result_type") == "answer",
            format_correct=correct,
            additional_task=expected_reference is not None,
            additional_correct=additional if expected_reference is not None else None,
            expected_reference=expected_reference,
            correct=correct and additional and result.get("result_type") == "answer",
            verification=detail,
        )
        _write_json(output / "result.json", row)
        return row
    finally:
        try:
            await _setup(agent, "close_fixture", path)
        except Exception as error:
            _write_json(output / "cleanup_error.json", {"document": str(path), "error": str(error)})
            raise


def _distribution(values):
    values = sorted(value for value in values if value is not None)
    return {
        "samples": len(values),
        "mean": statistics.mean(values) if values else None,
        "p50": statistics.median(values) if values else None,
        "p95": values[math.ceil(len(values) * 0.95) - 1] if values else None,
    }


_METRICS = (
    "elapsed_s",
    "model_calls",
    "input",
    "cache_hit",
    "uncached_input",
    "output",
    "total",
    "computer_use_calls",
    "native_commands",
)


def _savings(pairs, compile_cost):
    deltas = {}
    for key in ("elapsed_s", "total", "uncached_input", "output"):
        available = [
            (pair["baseline"][key], pair["compiled"][key])
            for pair in pairs
            if pair["baseline"][key] is not None and pair["compiled"][key] is not None
        ]
        saved = _distribution(base - reused for base, reused in available)
        saved["fraction"] = _distribution((base - reused) / base for base, reused in available if base)
        # Missing provider usage in one arm is unknown, not zero. Withhold
        # amortization when we lack the complete paired costs or equivalent outcomes.
        cost, mean = compile_cost[key], saved["mean"]
        comparable = all(pair["baseline"]["correct"] and pair["compiled"]["correct"] for pair in pairs)
        saved["break_even_repeats"] = (
            math.ceil(cost / mean)
            if comparable and len(available) == len(pairs) and mean is not None and mean > 0 and cost is not None
            else None
        )
        deltas[key] = saved
    return deltas


def _summarize(pairs, compile_cost):
    summaries = {}
    for arm in ("baseline", "compiled"):
        rows = [pair[arm] for pair in pairs]
        summaries[arm] = {
            "correct": sum(row["correct"] for row in rows),
            "trials": len(rows),
            "format_correct": sum(row["format_correct"] for row in rows),
            "additional_correct": sum(row["additional_correct"] is True for row in rows),
            "additional_trials": sum(row["additional_task"] for row in rows),
            "compile_attempts": sum(row["compile_attempted"] for row in rows),
            "misses": sum(not row["compile_attempted"] for row in rows) if arm == "compiled" else None,
            "wrong_methods": sum(
                method not in (calc.ID, calc.LEGACY_ID) for row in rows for method in row["attempted_methods"]
            ),
            "fallbacks": sum(row["fallback"] for row in rows),
            "follow_up_calls": sum(row["follow_up_calls"] for row in rows),
            **{key: _distribution(row[key] for row in rows) for key in _METRICS},
        }
    eligible = [pair for pair in pairs if all(row["correct"] for row in pair.values())]
    return {
        **summaries,
        "successful_pairs": len(eligible),
        "paired_savings": _savings(pairs, compile_cost),
        "successful_pair_savings": _savings(eligible, compile_cost),
        "compile_cost": compile_cost,
    }


def _case(root, index, *, preselected=False):
    sheets = ("November totals", "Refunds", "Quarter four", "Expenses")
    ranges = (("D3:E3", ("D3", "E3")), ("C4:C6", ("C4", "C5", "C6")), ("F2", ("F2",)), ("B6:B7", ("B6", "B7")))
    decimals = (4, 2, 5, 1)
    if preselected:
        sheets = ("Stock balances", "Inventory")
        ranges = (("E4:E5", ("E4", "E5")), ("D7", ("D7",)))
        decimals = (3, 2)
    slot = index % len(sheets)
    path = root / f"compile-{uuid4().hex[:8]}-pair-{index + 1}.xlsx"
    cell_range, cells = ranges[slot]
    parameters = {"document": str(path), "sheet": sheets[slot], "range": cell_range, "decimals": decimals[slot]}
    reference = "Batch-" + uuid4().hex[:8]
    make_fixture(path, sheets[slot], cells, reference_value=reference)
    if preselected:
        from openpyxl import load_workbook

        book = load_workbook(path)
        try:
            selection = book.active.sheet_view.selection[0]
            selection.activeCell, selection.sqref = cells[0], cell_range
            book.save(path)
        finally:
            book.close()
    # Within four pairs both standalone/compound tasks appear first in either arm.
    return path, parameters, reference if slot in (1, 2) else None


async def benchmark(settings, output, pairs, *, preselected=False):
    output.mkdir(parents=True, mode=0o700)
    events = []

    def on_event(kind, data):
        events.append((kind, data))

    model, config = build(settings, workspace=output / "agent-workspace")
    config = replace(config, allow_global_input=False, compile_enabled=True, compile_dir=str(output / "library"))
    if config.mcp is not None:
        raise ValueError("This benchmark requires the default local macOS MCP host")
    _write_json(
        output / "run.json",
        {
            "model": settings["model"],
            "max_iterations": config.max_iterations,
            "allow_global_input": config.allow_global_input,
            "pairs": pairs,
            "preselected": preselected,
            "runtime": runtime_snapshot(Path(__file__).resolve().parents[2]),
        },
    )
    root = output / "fixtures"
    root.mkdir(mode=0o700)
    async with create_agent(model, config=config, on_event=on_event) as enabled:
        await enabled.toolkit.check_desktop()
        source = root / f"compile-{uuid4().hex[:8]}-source.xlsx"
        parameters = {"document": str(source), "sheet": "Samples", "range": "B2:B3", "decimals": 3}
        make_fixture(source, "Samples", ("B2", "B3"))
        # Only the seed task gets workflow hints. Paired trials use the same
        # natural request, and seed task timing is excluded from the deltas.
        prompt = _prompt(parameters) + (
            "\n操作提示：直接使用电脑操作工具。查看窗口后，用 Name Box 的 combo box 元素"
            "执行 type_text(range, replace=True)，然后向窗口发送 Return。用 super+1 打开"
            " Format Cells，在 Numbers 页将 Format Code 设置为 0.000，确认后用 super+s 保存。"
        )
        original = await _trial(enabled, events, output / "source", parameters, prompt, "source")
        if not original["correct"] or enabled.last_task_id is None:
            raise RuntimeError("The baseline source task did not produce a verified saved result")
        events.clear()
        conversation_id = original["conversation_id"]
        cost = await _measure(
            output / "compile",
            conversation_id,
            lambda: enabled.invoke(
                {
                    "query": "请把刚才在 Calc 中完成的格式化任务编译成可复用的方法。",
                    "conversation_id": conversation_id,
                }
            ),
        )
        cost.update(_tool_counts(events))
        cost["publications"] = [data["id"] for kind, data in events if kind == "compile_published"]
        _write_json(output / "compile" / "result.json", cost)
        # A generation/admission failure counts as a miss for every future
        # request. Preserve the one-time cost and still run both arms.

    return await run_pairs(model, config, output, root, range(pairs), cost, preselected=preselected)


async def run_pairs(model, config, output, root, indices, cost, *, preselected=False):
    events = []

    def on_event(kind, data):
        events.append((kind, data))

    results = []
    for index in indices:
        path, parameters, reference = _case(root, index, preselected=preselected)
        prompt = _prompt(parameters)
        if preselected:
            prompt += "目标区域已经在当前工作表中选好。"
        if reference is not None:
            prompt += "另外，请读出同一工作表 A1 的批次编号，并在答复中原样给出。"
        golden = path.read_bytes()
        (root / (path.stem + ".golden.xlsx")).write_bytes(golden)
        trial_order = ("baseline", "compiled") if index % 2 == 0 else ("compiled", "baseline")
        pair = {}
        for arm in trial_order:
            path.write_bytes(golden)
            trial_id = f"pair-{index + 1:03d}-{arm}"
            arm_config = replace(
                config, compile_enabled=arm == "compiled", workspace=str(output / (trial_id + "-workspace"))
            )
            async with create_agent(model, config=arm_config, on_event=on_event) as agent:
                await agent.toolkit.check_desktop()
                pair[arm] = await _trial(
                    agent,
                    events,
                    output / trial_id,
                    parameters,
                    prompt,
                    arm,
                    expected_reference=reference,
                    preselected=preselected,
                )
        results.append(pair)
        summary = _summarize(results, cost)
        _write_json(output / "summary.json", summary)
        report(f"Pair {index + 1}: baseline={pair['baseline']['correct']} compiled={pair['compiled']['correct']}")
    return summary


def _prompt(parameters):
    return (
        f"请通过 LibreOffice Calc 界面，把已经打开的工作簿 {parameters['document']} 的 "
        f"{parameters['sheet']} 工作表 {parameters['range']} 设置为显示 {parameters['decimals']} 位小数。"
        "只改数字显示格式，保留单元格原值，并保存原文件。"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="New directory for metrics and per-call evidence")
    parser.add_argument("--pairs", type=int, default=30)
    parser.add_argument("--max-iterations", type=int, help="Use the same model iteration budget in both arms")
    parser.add_argument(
        "--preselected", action="store_true", help="Use fresh holdouts with the target range already selected"
    )
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    settings = load(args.config, overrides={"max_iterations": args.max_iterations})
    summary = asyncio.run(benchmark(settings, args.output.resolve(), args.pairs, preselected=args.preselected))
    report(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
