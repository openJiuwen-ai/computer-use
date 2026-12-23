# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Score interleaved pairs, preserving failed attempts and unmatched trials."""

import json
import re
import sys
from collections import defaultdict
from math import isfinite
from pathlib import Path
from statistics import median

TASKS = {
    "cars": "在车谱里找日本产的四缸车，限 1980 年及以后，每加仑至少 30 英里。按马力从高到低排序，打开第一辆的详情，告诉我车型和马力。",
    "studio": "把海报改成露天影展，配色选午夜蓝，标题居中并用粗体，天空装饰选星芒，然后预览作品。告诉我画面中的海报标题。",
}
CASES = (*TASKS, "meeting", "textedit", "excel")
ARMS = ("stock", "unified")
COUNTERS = ("input_tokens", "output_tokens", "calls", "recoveries", "tool_errors")


def verify(case, tree, answer):
    """Check the demo's independent final observation and answer for any valid UI path."""
    if case == "cars":
        evidence = (
            "匹配 29 辆",
            "日本 · 4 缸 · 1980 年起 · 30+ MPG · 马力最高",
            "车辆详情 · datsun 200sx",
            "100 马力 · 2615 磅",
        )
        correct = (
            "datsun" in answer.lower()
            and "200sx" in answer.lower()
            and bool(re.search(r"(?<![\d.])100(?!\d|\.\d)", answer))
        )
    elif case == "studio":
        evidence = ("露天影展 · 午夜蓝 · 居中 · 粗体 · 星芒", "退出预览")
        correct = "湖畔光影" in answer
    else:
        raise ValueError(case)
    return {
        "state": all(item.lower() in tree.lower() for item in evidence),
        "answer": correct,
    }


def native_titles(events, execution):
    """Resolve click-only trials from prior AX observations and native dispatch, never from model arguments."""
    labels = {}
    dispatched = []
    for event in events:
        if event.get("kind") != "command_end" or event.get("executionId") != execution:
            continue
        result = event.get("result") or {}
        for node in result.get("nodes") or []:
            values = {
                (item.get("value") or {}).get("data")
                for item in (node.get("properties") or [])
                if item.get("key") == ["macos.ax", "AXTitle"] and isinstance((item.get("value") or {}).get("data"), str)
            }
            labels[node["id"]] = values.pop() if len(values) == 1 else None
        if event.get("method") == "execute":
            target = result.get("target") or {}
            dispatched.append(labels.get(target.get("node")) if result.get("dispatch") == "dispatched" else None)
    return dispatched


def _validate(row):
    if type(row["pair"]) is not int or row["pair"] < 0 or row["arm"] not in ARMS:
        raise ValueError("Invalid pair or arm")
    seconds = row["seconds"]
    if type(seconds) not in (int, float) or not isfinite(seconds) or seconds <= 0 or type(row["ok"]) is not bool:
        raise ValueError("Invalid timing or outcome")
    first = row.get("first_action_seconds")
    if first is not None and (type(first) not in (int, float) or not 0 <= first <= seconds):
        raise ValueError("Invalid first-action time")
    for key in COUNTERS:
        value = row.get(key)
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError(f"Invalid {key}")


def _tool_errors(row):
    tools = row.get("tools")
    if tools is None:
        return row.get("tool_errors")
    if not isinstance(tools, list) or not all(
        isinstance(tool, dict) and isinstance(tool.get("error"), bool) for tool in tools
    ):
        return None
    return sum(tool["error"] for tool in tools)


def _cost(rows):
    """Report a total only when every attempt in this group has that measurement."""

    def aggregate(key, operation):
        values = [row.get(key) for row in rows]
        return operation(values) if values and None not in values else None

    return {
        "count": len(rows),
        "seconds": aggregate("seconds", sum),
        "first_action_median": aggregate("first_action_seconds", median),
        **{key: aggregate(key, sum) for key in COUNTERS},
    }


def _arm_summary(rows, common):
    failures = [row for row in rows if not row["ok"]]
    passed = len(rows) - len(failures)
    return {
        "attempts": len(rows),
        "passed": passed,
        "success_rate": passed / len(rows) if rows else None,
        "failed_pairs": sorted(row["pair"] for row in failures),
        "all": _cost(rows),
        "failed": _cost(failures),
        "common": _cost(common),
    }


def compare(rows):
    """Score one case. Only paired successes count toward latency, all attempts toward pass rate."""
    pairs = defaultdict(dict)
    cases = set()
    for row in rows:
        _validate(row)
        cases.add(row.get("case"))
        if len(cases) > 1:
            raise ValueError("Mixed cases in a single comparison")
        arm = row["arm"]
        pair = pairs[row["pair"]]
        if arm in pair:
            raise ValueError("Invalid duplicate trial")
        pair[arm] = {**row, "tool_errors": _tool_errors(row)}

    unmatched = sorted(key for key, group in pairs.items() if len(group) != 2)
    mismatched = []
    for key, group in sorted(pairs.items()):
        if len(group) != 2:
            continue
        if any(group["stock"].get(name) != group["unified"].get(name) for name in ("model", "query_hash")):
            mismatched.append(key)
    common = [
        group
        for key, group in pairs.items()
        if key not in mismatched and len(group) == 2 and all(r["ok"] for r in group.values())
    ]
    complete = len(pairs) >= 5 and not unmatched and not mismatched
    arms, timings, ranges = {}, {}, {}
    for arm in ARMS:
        joint = [group[arm] for group in common]
        arms[arm] = _arm_summary([group[arm] for group in pairs.values() if arm in group], joint)
        if joint:
            durations = [row["seconds"] for row in joint]
            timings[arm] = median(durations)
            ranges[arm] = [min(durations), max(durations)]
    status = "insufficient"
    if complete and len(common) >= 3:
        passed = arms["unified"]["passed"] >= arms["stock"]["passed"]
        status = "pass" if passed and timings["unified"] <= timings["stock"] else "regression"
    return {
        "pairs": len(pairs),
        "unmatched": unmatched,
        "mismatched": mismatched,
        "complete": complete,
        "common": len(common),
        "stock_pass": arms["stock"]["passed"],
        "unified_pass": arms["unified"]["passed"],
        "arms": arms,
        "medians": timings,
        "ranges": ranges,
        "speedup": timings["stock"] / timings["unified"] if common else None,
        "status": status,
        "meets_target": status == "pass",
    }


def compare_all(rows):
    by_case = {case: [] for case in CASES}
    for row in rows:
        if row["case"] not in by_case:
            raise ValueError(f"Unknown case: {row['case']}")
        by_case[row["case"]].append(row)
    return {case: compare(trials) for case, trials in by_case.items()}


if __name__ == "__main__":
    records = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if line.strip()]
    for task, result in compare_all(records).items():
        sys.stdout.write(json.dumps({task: result}, allow_nan=False) + "\n")
