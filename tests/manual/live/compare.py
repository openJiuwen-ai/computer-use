# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Score interleaved pairs, preserving failed attempts and unmatched trials."""

import json
import sys
from collections import defaultdict
from math import isfinite
from pathlib import Path
from statistics import median

TASKS = {
    "cars": "在车谱里找日本产的四缸车，限 1980 年及以后，每加仑至少 30 英里。按马力从高到低排序，打开第一辆的详情，告诉我车型和马力。",
    "studio": "把海报改成露天影展，配色选午夜蓝，标题居中并用粗体，天空装饰选星芒，然后预览作品。告诉我画面中的海报标题。",
}


def verify(case, tree, answer, actions):
    """Use the independent final window observation and dispatched controls, never the planner's assertion alone."""
    if case == "cars":
        required = ["日本", "4 缸", "1980 年起", "30+ MPG", "马力最高", "查看首位详情"]
        evidence = ("匹配 29 辆", " · ".join(required[:-1]), "车辆详情 · datsun 200sx", "100 马力 · 2615 磅")
        facts = ("datsun", "200sx", "100")
    elif case == "studio":
        required = ["露天影展", "午夜蓝", "居中", "粗体", "星芒", "预览作品"]
        evidence = (" · ".join(required[:-1]), "退出预览")
        facts = ("湖畔光影",)
    else:
        raise ValueError(case)
    return {
        "actions": sorted(actions) == sorted(required) and actions[-1] == required[-1],
        "state": all(item.lower() in tree.lower() for item in evidence),
        "answer": all(item in answer.lower() for item in facts),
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


def compare(rows):
    pairs = defaultdict(dict)
    for row in rows:
        arm = row["arm"]
        pair = pairs[row["pair"]]
        if arm not in {"stock", "unified"} or arm in pair:
            raise ValueError("Invalid or duplicate trial")
        if not isfinite(row["seconds"]) or row["seconds"] <= 0 or type(row["ok"]) is not bool:
            raise ValueError("Invalid timing or outcome")
        pair[arm] = row

    def successes(arm):
        return sum(group.get(arm, {}).get("ok", False) for group in pairs.values())

    common = [group for group in pairs.values() if len(group) == 2 and all(r["ok"] for r in group.values())]
    complete = len(pairs) >= 5 and all(len(group) == 2 for group in pairs.values())
    ratio = None
    timings = {}
    if common:
        for arm in ("stock", "unified"):
            timings[arm] = median(group[arm]["seconds"] for group in common)
        ratio = timings["stock"] / timings["unified"]
    return {
        "pairs": len(pairs),
        "complete": complete,
        "common": len(common),
        "stock_pass": successes("stock"),
        "unified_pass": successes("unified"),
        "medians": timings,
        "speedup": ratio,
        "meets_target": complete and len(common) >= 3 and successes("unified") >= successes("stock") and ratio >= 2,
    }


if __name__ == "__main__":
    records = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if line]
    for task in TASKS:
        sys.stdout.write(json.dumps({task: compare([r for r in records if r["case"] == task])}) + "\n")
