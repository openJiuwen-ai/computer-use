# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check and summarize paired reports from observation_work.py series.

Compare the same order, inputs and capabilities. A difference in text or
references is reported separately for review, never dropped from the sample.
One bootstrap unit is one input, including every repeat in both run orders.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from statistics import fmean


def quantile(samples, fraction):
    return sorted(samples)[int(len(samples) * fraction)]


def summary(groups):
    pairs = [pair for group in groups for pair in group]
    cpu = [fmean((after["total"][1] - before["total"][1]) / 1e6 for before, after in group) for group in groups]
    wall = [(after["total"][0] - before["total"][0]) / 1e6 for before, after in pairs]
    rng = random.Random(6817)
    draws = [fmean(rng.choices(cpu, k=len(cpu))) for _ in range(10000)] if len(cpu) > 1 else cpu

    def measures(rows):
        totals = [row["total"][0] / 1e6 for row in rows]
        return {
            "cpu_ms": {k: fmean(row[k][1] / 1e6 for row in rows) for k in rows[0]},
            "wall_ms": [quantile(totals, p) for p in (0.5, 0.95, 0.99)],
        }

    return {
        "groups": len(groups),
        "n": len(pairs),
        "baseline": measures([before for before, _ in pairs]),
        "candidate": measures([after for _, after in pairs]),
        "faster_cpu_groups": sum(delta < 0 for delta in cpu),
        "cpu_delta_ci_ms": [quantile(draws, p) for p in (0.025, 0.975)],
        "wall_delta_ms": [quantile(wall, p) for p in (0.5, 0.95, 0.99)],
    }


def compare(baseline, candidate):
    if not baseline or len(baseline) != len(candidate):
        raise ValueError("Need one candidate report per baseline report")
    first = baseline[0]
    names = list(first["samples"])
    if not names:
        raise ValueError("No cases in series")
    repeats = len(first["samples"][names[0]]["wall_cpu_ns"])
    for builds in (baseline, candidate):
        for run in builds:
            if run["engine"] != builds[0]["engine"]:
                raise ValueError("Different engines within the same build")
            if list(run["samples"]) != names or run["seed"] != first["seed"]:
                raise ValueError("Different sample order or seed")
            for name in names:
                row = run["samples"][name]
                if any(row[k] != first["samples"][name][k] for k in ("platform", "input_sha256", "capabilities_sha256")):
                    raise ValueError(f"Different input for {name}")
                if not repeats or len(row["wall_cpu_ns"]) != repeats:
                    raise ValueError(f"Different or empty repeat count for {name}")
                if any(row[k] != builds[0]["samples"][name][k] for k in ("output_sha256", "refs_sha256")):
                    raise ValueError(f"Unstable output within one build for {name}")

    def changed(key):
        return [name for name in names if first["samples"][name][key] != candidate[0]["samples"][name][key]]

    def pairs(name, warm):
        def rows(build):
            case = build["samples"][name]
            return case["wall_cpu_ns"] if warm else [case["cold_wall_cpu_ns"]]
        return [pair for left, right in zip(baseline, candidate, strict=True)
                for pair in zip(rows(left), rows(right), strict=True)]

    fixture = [name for name in names if name.startswith(("E1-", "E2-", "E3-", "E4-", "E5-"))]
    external = [name for name in names if name not in fixture]
    report = {
        "engines": [versions[0]["engine"] for versions in (baseline, candidate)],
        "peak_host_bytes": [[run["peak_host_bytes"] for run in versions] for versions in (baseline, candidate)],
        "changed_output": changed("output_sha256"),
        "changed_refs": changed("refs_sha256"),
        "controls": {name: summary([pairs(name, True)]) for name in fixture},
    }
    if external:
        platforms = {"all": external}
        for name in external:
            platforms.setdefault(first["samples"][name]["platform"], []).append(name)
        report["external"] = {
            mode: {key: summary([pairs(name, warm) for name in cases]) for key, cases in platforms.items()}
            for mode, warm in (("cold", False), ("warm", True))
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, nargs="+", type=Path)
    parser.add_argument("--candidate", required=True, nargs="+", type=Path)
    args = parser.parse_args()
    baseline = [json.loads(path.read_bytes()) for path in args.baseline]
    candidate = [json.loads(path.read_bytes()) for path in args.candidate]
    json.dump(compare(baseline, candidate), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
