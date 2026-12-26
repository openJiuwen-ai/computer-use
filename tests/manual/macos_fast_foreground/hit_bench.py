# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Measure macOS AX hit testing without moving the mouse or issuing any input."""

import argparse
import json
import select
import sys
import time
from pathlib import Path

from bench import PAGE_SIZE, clock, describe, launch, ms, request


def receipt(fixture, page):
    if not select.select([fixture.stdout], [], [], 20)[0]:
        raise TimeoutError("Fixture not ready")
    _, actual, x, y, *_ = map(int, fixture.stdout.readline().split())
    if actual != page:
        raise RuntimeError(f"Unexpected page {actual}")
    return x, y


def buttons(frame, *, witnessed=True):
    result = set()
    for row in frame["items"]:
        if witnessed and not row.get("witness"):
            continue
        item = row["item"]
        if item["role"] == "AXButton" and item["label"].startswith("Probe-"):
            result.add(int(item["label"][6:]))
    return result


def measure(args):
    samples = []
    with (
        launch(args.bin / "fixture", args.ui, str(args.pages), "--step") as fixture,
        launch(args.bin / "read") as reader,
    ):
        x, y = receipt(fixture, 0)
        start = clock()
        cold = []
        while ms(start) < 5000:
            frame = request(reader, f"point {fixture.pid} {x + 52} {y + 20}")
            cold.append({"elapsed": ms(start), "matched": bool(frame and buttons(frame))})
            if cold[-1]["matched"]:
                break
            time.sleep(0.05)
        else:
            raise TimeoutError("First AX hit failed")
        for i in range(args.samples):
            page = (i + 1) % args.pages
            fixture.stdin.write(b"next\n")
            fixture.stdin.flush()
            x, y = receipt(fixture, page)
            first = PAGE_SIZE * page
            ids = list(range(first, first + PAGE_SIZE))
            if args.ui == "covered":
                ids[0] = args.pages * PAGE_SIZE
            index = (i * 17) % PAGE_SIZE
            offset = i % len(args.modes)
            for mode in args.modes[offset:] + args.modes[:offset]:
                # Only the single-point test knows a button location.
                coords = f"{x + 52 + 104 * (index % 6)} {y + 20 + 40 * (index // 6)}" if mode == "point" else "0 0"
                start = clock()
                frame = request(reader, f"{mode} {fixture.pid} {coords}")
                elapsed = ms(start)
                if frame is None:
                    raise RuntimeError(f"No stable foreground result for {mode} on page {page}")
                expected = {ids[index]} if mode == "point" else set(ids)
                seen = buttons(frame)
                samples.append(
                    {
                        "mode": mode,
                        "page": page,
                        "ms": elapsed,
                        "matched": len(seen & expected),
                        "missing": len(expected - seen),
                        "extra": len(seen - expected),
                        "unconfirmed": len(buttons(frame, witnessed=False) - seen),
                        "probes": frame["probes"],
                        "missed": frame["missed"],
                        "fetched": frame["fetched"],
                        "references": frame["references"],
                        "geometry": frame.get("geometryQueries", 0),
                    }
                )
    return {"startup": cold, "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ui", choices=["native", "web", "small", "tiny", "columns", "covered", "table"])
    parser.add_argument("--bin", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--pages", type=int, default=50)
    modes = ["point", "grid", "nearby", "refine", "adaptive"]
    parser.add_argument("--modes", nargs="+", choices=modes, default=modes)
    parser.add_argument("--require-complete", action="store_true", help="Fail on any missing or unexpected ID")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.pages < 2 or args.samples < 1:
        parser.error("Need at least 2 pages and 1 sample")
    report = measure(args)
    summary = {"layout": args.ui, "pages": args.pages}
    for mode in args.modes:
        rows = [r for r in report["samples"] if r["mode"] == mode]
        summary[mode] = {
            "ms": describe([r["ms"] for r in rows]),
            "matched": sum(r["matched"] for r in rows),
            "missing": sum(r["missing"] for r in rows),
            "extra": sum(r["extra"] for r in rows),
            "complete": sum(not (r["missing"] or r["extra"]) for r in rows),
        }
    if args.output:
        args.output.write_text(json.dumps({"summary": summary, **report}, indent=2) + "\n")
    sys.stdout.write(json.dumps(summary) + "\n")
    if args.require_complete and any(r["missing"] or r["extra"] for r in report["samples"]):
        raise SystemExit("The returned control IDs differ from the fixture")


if __name__ == "__main__":
    main()
