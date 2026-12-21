# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pair observation_replay reports from two directories, by filename and frame.

Default output contains counts and extension hashes only. --diff prints actual
client text from one frame and should only be used for private local review.
Each file must contain one chronological, single-window replay.
"""

from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

PAIRS = ("first", "later", "full", "last_history", "trimmed", "history_rewritten", "fallbacks")


def _require(ok, field):
    if not ok:
        raise ValueError(f"Invalid or unmatched replay {field}")


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def _validate(rows):
    prior = set()
    history = []
    for i, row in enumerate(rows):
        source = row["input"]
        _require(_digest(source["sha256"]) and source["platform"] == rows[0]["input"]["platform"], "source")
        _require(_digest(row["engine"]) and row["engine"] == rows[0]["engine"], "engine")
        refs = row["refs"]
        # Some provider nodes are outside the published window. Validate the
        # reference map itself, independently of the collector's raw size.
        _require(len(refs) == len(set(refs.values())) and all(re.fullmatch("0|[1-9][0-9]*", r) for r in refs), "refs")
        for name in ("prepared", "outside_window", "unobserved"):
            _require(set(row["targets"][name]) <= refs.keys(), "target")
        _require(("detail_sha256" in row) == ("detail_sha256" in rows[0]), "detail availability")
        if "detail_sha256" in row:
            hashes = row["detail_sha256"]
            _require(hashes.keys() == refs.keys() and all(map(_digest, hashes.values())), "detail coverage")
        blocks = row["blocks"]
        current = set()
        for item in row["observed"]:
            index = item["index"]
            _require(type(index) is int and 0 <= index < len(blocks) and index not in current, "block index")
            _require(hashlib.sha256(blocks[index].encode()).hexdigest() == item["sha256"], "block digest")
            current.add(index)
        _require(current and sorted(current) == sorted(c["index"] for c in row["context"]), "observation positions")
        for entry in row["context"]:
            for parent in entry["requires"]:
                _require(isinstance(parent, list) and tuple(parent) in prior, "dependency")
        prior.update((i, index) for index in current)
        history.append(row["client"])
        _require(len(row["retained"]) == len(history) and row["retained"][-1] == row["client"], "history")
        yield row["retained"] != history


def compare_frames(before, after, measure=len):
    """Validate the published evidence before comparing bodies or retained messages."""
    _require(before and len(before) == len(after), "frame count")
    group = {"platform": before[0]["input"]["platform"], "frames": len(before), "changed": [], "context_changes": []}
    for index, (old, new) in enumerate(zip(before, after, strict=True)):
        for field in ("input", "refs", "targets", "detail_sha256"):
            _require(old.get(field) == new.get(field), field)
        if old["client"] != new["client"]:
            group["changed"].append(index)
        if old["context"] != new["context"]:
            group["context_changes"].append(index)
    group["raw_nodes"] = sum(row["input"]["nodes"] for row in before)
    group["refs"] = sum(len(row["refs"]) for row in before)
    group["details"] = sum(len(row.get("detail_sha256", {})) for row in before)
    group["engines"] = [frames[0]["engine"] for frames in (before, after)]
    for rows in (before, after):
        metrics = {
            "history_rewritten": sum(_validate(rows)),
            "first": measure(rows[0]["client"]),
            "later": sum(measure(row["client"]) for row in rows[1:]),
            "full": sum(measure(row["full"]) for row in rows),
            "last_history": sum(map(measure, rows[-1]["retained"])),
            "trimmed": sum(row["client"] != "\n\n".join(row["blocks"]) for row in rows),
            "fallbacks": sum("Presentation fallback" in row["full"] for row in rows),
        }
        for key in PAIRS:
            group.setdefault(key, []).append(metrics[key])
    return group


def _files(folder):
    result = {}
    for path in folder.iterdir():
        name = path.name.removesuffix(".gz")
        if name.endswith(".json") and path.is_file():
            _require(name not in result, "duplicate filename")
            result[name] = path
    return result


def _read(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def compare(baseline: Path, candidate: Path, measure=len, *, diff=None):
    left, right = _files(baseline), _files(candidate)
    _require(left and left.keys() == right.keys(), "groups")
    groups, platforms = [], {}
    verify_details = None
    for number, name in enumerate(sorted(left)):
        before, after = _read(left[name]), _read(right[name])
        group = compare_frames(before, after, measure)
        _require(not groups or group["engines"] == groups[0]["engines"], "mixed engines")
        if verify_details is None:
            verify_details = "detail_sha256" in before[0]
        _require(verify_details == ("detail_sha256" in before[0]), "mixed detail availability")
        if diff is not None and diff[0] == number:
            frame = diff[1]
            _require(0 <= frame < len(before), "diff frame")
            a, b = (rows[frame]["client"].splitlines() for rows in (before, after))
            sys.stdout.write("\n".join(difflib.unified_diff(a, b, "baseline", "candidate", lineterm="")) + "\n")
        groups.append(group)
        platform = platforms.setdefault(group["platform"], {"frames": 0, "groups": 0})
        platform["groups"] += 1
        platform["frames"] += group["frames"]
        for key in PAIRS:
            totals = platform.setdefault(key, [0, 0])
            for side in range(2):
                totals[side] += group[key][side]
    _require(diff is None or 0 <= diff[0] < len(groups), "diff group")
    totals = {key: sum(g[key] for g in groups) for key in ("frames", "raw_nodes", "refs", "details")}
    return {**totals, "engines": groups[0]["engines"], "platforms": platforms, "groups": groups}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--diff", nargs=2, metavar=("GROUP", "FRAME"), type=int, help="Zero-based group and frame")
    parser.add_argument("--tokens", action="store_true", help="Use o200k_base from optional tiktoken")
    args = parser.parse_args()
    measure = len
    if args.tokens:
        import tiktoken

        codec = tiktoken.get_encoding("o200k_base")

        def tokens(text):
            return len(codec.encode_ordinary(text))

        measure = tokens
    report = compare(args.baseline, args.candidate, measure, diff=args.diff)
    if args.diff is None:
        report["unit"] = "o200k_base" if args.tokens else "characters"
        sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
