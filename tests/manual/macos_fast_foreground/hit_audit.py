# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Read-only check of point sampling against individually confirmed controls in the foreground window."""

import argparse
import json
import sys
from pathlib import Path

from bench import clock, describe, launch, ms, request

ROLES = {"AXButton", "AXPopUpButton", "AXLink", "AXRadioButton", "AXCheckBox", "AXTextField"}


def candidates(frame):
    result = set()
    for node in frame["items"]:
        left, top, width, height = node["rect"]
        if min(width, height) >= 8 and node["role"] in ROLES:
            result.add((node["role"], node["label"], int(left + width / 2), int(top + height / 2)))
    return result


def matched(target, result):
    role, label, x, y = target
    for row in result["items"]:
        node = row["item"]
        left, top, width, height = node["rect"]
        if (
            row.get("witness")
            and node["role"] == role
            and node["label"] == label
            and left <= x < left + width
            and top <= y < top + height
        ):
            return True
    return False


def audit(binary):
    with launch(binary) as reader:

        def query(command):
            frame = request(reader, command)
            if not frame:
                raise RuntimeError("No stable foreground window")
            return frame

        first = query("read")
        pid = first["pid"]
        initial = candidates(first)
        hits = set()
        durations = []
        for target in sorted(initial):
            start = clock()
            hit = query(f"point {pid} {target[2]} {target[3]}")
            durations.append(ms(start))
            if matched(target, hit):
                hits.add(target)
        sample = query(f"adaptive {pid} 0 0")
        stable = initial & candidates(query(f"read {pid}"))
        confirmed = hits & stable
        return {
            "stable_candidates": len(stable),
            "confirmed": len(confirmed),
            "found_by_sampling": sum(matched(t, sample) for t in confirmed),
            "point_ms": describe(durations) if durations else None,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True)
    sys.stdout.write(json.dumps(audit(parser.parse_args().bin / "read")) + "\n")
