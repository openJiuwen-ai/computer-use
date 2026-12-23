# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local read-only measurement of capture, numbering, preparation and rendering.

Run from an installed checkout with tests on PYTHONPATH. No desktop transport.
Use observation_replay.py separately to check actual MCP delivery and history.
CPU and wall samples exclude trace collection and fixture loading. A separate
process per scenario gives a useful high-water RSS, including the Python host.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import sys
from itertools import pairwise
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from types import SimpleNamespace

from computer_use.interaction.read.accessibility._native import require_read_engine
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.app import NativeAppReader
from computer_use.interaction.read.presentation.document import DisplayDocument


def command_list(count):
    """Stress label resolution on a single owner independently of layout size."""
    from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

    raw = observation("macos")
    actions = [{"name": "AXPress"}]
    actions.extend({"name": f"Feature_{i}", "description": f"do {i}"} for i in range(count))
    raw["nodes"][0]["properties"].append(
        property_row("toolkit", "actions", provider_value(actions), read={"complete": True})
    )
    return raw


def controls(count, depth, *, menu=False, coincident=False):
    """E1, E2 and E5. Only one nested group can have an independent command."""
    from regression.test_migrated_read_projection import macos_node
    from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

    raw = observation("macos")
    children = [f"g-{i}-0" if depth else f"b-{i}" for i in range(count)]
    nodes = [macos_node("root", "AXWindow", "Controls", box=(0, 0, 420, 44 * count + 24), children=children)]
    for i in range(count):
        box = (16, 16 if coincident else 16 + i * 44, 120, 32)
        for layer in range(depth):
            child = f"g-{i}-{layer + 1}" if layer + 1 < depth else f"b-{i}"
            node = macos_node(f"g-{i}-{layer}", "AXGroup", "", box=box, children=[child])
            actions = [{"name": "AXShowMenu"}] if menu and layer == 0 and i == count // 2 else []
            node["properties"].append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
            nodes.append(node)
        nodes.append(macos_node(f"b-{i}", "AXButton", f"Item {i}", box=box, children=[], action="AXPress"))
    raw["nodes"] = nodes
    return raw


def rows(count):
    """E4. Each row has three fields with two neighbors at most on its own band."""
    from regression.test_migrated_read_projection import macos_node
    from regression.test_migrated_read_provider_facts import observation

    raw = observation("macos")
    nodes = [macos_node("root", "AXWindow", "List", children=[f"row-{i}" for i in range(count)])]
    for i in range(count):
        y = 40 * i
        fields = [f"{i}-{name}" for name in ("title", "status", "open")]
        nodes.extend([
            macos_node(f"row-{i}", "AXGroup", "", box=(0, y, 400, 36), children=fields),
            macos_node(fields[0], "AXStaticText", f"Order {i}", box=(4, y, 130, 30), children=[]),
            macos_node(fields[1], "AXStaticText", f"Value {i}", box=(158, y, 110, 30), children=[]),
            macos_node(fields[2], "AXButton", "Open", box=(290, y, 90, 30), children=[], action="AXPress"),
        ])
    raw["nodes"] = nodes
    return raw


def cards(count):
    """E4 with explicit native envelopes, text, and an action on each card."""
    from regression.test_migrated_read_projection import macos_node
    from regression.test_migrated_read_provider_facts import observation

    raw = observation("macos")
    nodes = [macos_node(
        "root", "AXWindow", "Orders", box=(0, 0, 400, count * 48 + 20), children=[f"r-{i}" for i in range(count)]
    )]
    for i in range(count):
        y = 10 + 48 * i
        nodes.extend([
            macos_node(f"r-{i}", "AXGroup", f"Order {i}", box=(5, y, 390, 40), children=[f"l-{i}", f"b-{i}"]),
            macos_node(f"l-{i}", "AXStaticText", f"Summary {i} " + "A" * 163, box=(15, y + 2, 290, 30), children=[]),
            macos_node(f"b-{i}", "AXButton", "Open", box=(322, y + 3, 70, 30), children=[], action="AXPress"),
        ])
    raw["nodes"] = nodes
    return raw


def flat_rows(count, *, coincident=False):
    """E4/E5 without a parent per row. Two captions and a button share a local band."""
    from regression.test_migrated_read_projection import ax_field, macos_node
    from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

    raw = observation("macos")
    names = ("title", "status", "open")
    children = [f"{name}-{i}" for i in range(count) for name in names]
    nodes = [macos_node("root", "AXWindow", "Flat", children=children)]
    for i in range(count):
        y = 0 if coincident else 80 * i
        for name, x in (("title", 0), ("status", 210)):
            label = macos_node(f"{name}-{i}", "AXStaticText", "", box=(x, y + 5, 75, 20), children=[])
            label["properties"].extend([
                ax_field("AXValue", f"{name}-{i}"),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ])
            nodes.append(label)
        nodes.append(macos_node(f"open-{i}", "AXButton", f"Open {i}", box=(200, y, 95, 30), children=[], action="AXPress"))
    raw["nodes"] = nodes
    return raw


def table(columns, *, rows=4, header=None):
    """Full AX inventory. Vary column count while holding row count fixed."""
    from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
    from regression.test_migrated_read_provider_facts import observation

    raw = observation("macos")
    row_ids = [f"row-{i}" for i in range(rows)]
    sheet_id = "sheet" if header else "root"
    sheet = macos_node(sheet_id, "AXTable", "Ledger", children=row_ids)
    sheet["properties"].extend([
        ax_relation("AXRows", row_ids), ax_field("AXRowCount", rows), ax_field("AXColumnCount", columns),
    ])
    raw["nodes"] = [sheet]
    if header:
        root = macos_node("root", "AXWindow", "Data", children=[sheet_id, "heading"])
        button = macos_node("heading", "AXButton", header, children=[], action="AXPress")
        for item in (sheet, button):
            item["properties"].append(ax_relation("AXParent", ["root"]))
        raw["nodes"] = [root, sheet, button]
    for i, row in enumerate(row_ids):
        fields = [f"cell-{i}-{j}" for j in range(columns)]
        parent = macos_node(row, "AXRow", f"Record {i}", box=(0, 40 * i, 64 * columns, 36), children=fields)
        parent["properties"].extend([ax_relation("AXParent", [sheet_id]), ax_field("AXIndex", i)])
        raw["nodes"].append(parent)
        for j, key in enumerate(fields):
            cell = macos_node(key, "AXCell", f"Field {j}", box=(64 * j, 40 * i, 62, 36), children=[], action="AXPress")
            cell["properties"].extend([
                ax_relation("AXParent", [row]), ax_field("AXValue", f"R{i}C{j}"),
                ax_field("AXRowIndexRange", {"location": i, "length": 1}),
                ax_field("AXColumnIndexRange", {"location": j, "length": 1}),
            ])
            if header and j == 0:
                cell["properties"].append(ax_relation("AXColumnHeaderUIElements", ["heading"]))
            raw["nodes"].append(cell)
    return raw



def long_text(count, *, complete=False, middle=""):
    """E3, both the proven passive case and a full-text control."""
    from regression.test_migrated_read_projection import macos_node
    from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

    raw = observation("macos")
    text = "Start " + "中a😀" * (count // 2) + middle + "中a😀" * (count - count // 2) + " end"
    node = macos_node("root", "AXStaticText", text, children=[])
    if complete:
        node["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    raw["nodes"] = [node]
    return raw


def read(engine, wire, platform, capabilities, *, trace, mode):
    app = NativeAppReader(SimpleNamespace(platform=platform, capabilities=capabilities))
    measures = {}
    wall, cpu = perf_counter_ns(), process_time_ns()

    def mark(key):
        nonlocal wall, cpu
        now = perf_counter_ns(), process_time_ns()
        measures[key] = (now[0] - wall, now[1] - cpu)
        wall, cpu = now

    frame = engine.open_read_frame("json", wire, len(wire), trace=trace)
    capture = frame.capture("window", capabilities)
    del frame
    mark("capture")
    aliases = app.reader.capture_aliases(capture.session, capture)
    provisional = NativeSnapshot.number(capture, aliases)
    (snapshot,) = app.number_snapshots((provisional,))
    mark("number")
    body = ""
    if mode == "full":
        prepared = prepare_snapshot(snapshot, public_api=True, trace=trace)
        mark("prepare")
        body = DisplayDocument.tree(prepared).text
        mark("render")
    elif mode == "detail":
        body = snapshot.numbered.element_details(next(iter(snapshot.refs)), [])
        mark("detail")
    if "Presentation fallback" in body:
        raise ValueError("Fallback rendering must be examined separately")
    measures["total"] = tuple(map(sum, zip(*measures.values(), strict=True)))
    report = capture.read_work() if trace and hasattr(capture, "read_work") else None
    return (body, dict(snapshot.refs)), measures, report


def cancellation_probe(engine, wire, capabilities):
    """Exercise one cancellation per native stage, separately from timing and RSS.

    Stop halfway through the checkpoint sequence on a new capture. Retry on
    that same capture and compare preview, references, text, coverage and
    baseline with an uninterrupted run. Only aggregate timing leaves the probe.
    """
    class ProbeStop(Exception):
        pass

    def attempt(stop, at):
        frame = engine.open_read_frame("json", wire, len(wire))
        capture = frame.capture("window", capabilities)
        aliases = {token: str(index) for index, token in enumerate(capture.source_tokens)}
        snap = NativeSnapshot.number(capture, aliases)
        measurements = {}

        def stage(name, invoke):
            timestamps = [perf_counter_ns()]

            def checkpoint():
                timestamps.append(perf_counter_ns())
                if name == stop and len(timestamps) - 1 == at:
                    raise ProbeStop()

            try:
                result = invoke(checkpoint)
            except ProbeStop:
                measurements[name] = {"stop_at": at, "unwind_ns": perf_counter_ns() - timestamps[-1]}
                return invoke(None)
            timestamps.append(perf_counter_ns())
            if name == stop or len(timestamps) < 3:
                raise AssertionError(f"Missing checkpoint in {name}")
            measurements[name] = {
                "polls": len(timestamps) - 2,
                "max_gap_ns": max(end - begin for begin, end in pairwise(timestamps)),
            }
            return result

        order = stage("preview", snap.preview_tokens)
        handle = stage("prepare", lambda check: snap.numbered.prepare(checkpoint=check))
        text = stage("render", lambda check: handle.render(False, checkpoint=check)).text()
        current = stage("comparison", lambda check: handle.comparison([], 0, False, checkpoint=check))
        return (order, snap.refs, text, snap.numbered.delivery_coverage(), current.baseline().to_data()), measurements

    reference, metrics = attempt(None, 0)
    for name, stats in metrics.items():
        after, interrupted = attempt(name, (stats["polls"] + 1) // 2)
        if after != reference:
            raise AssertionError(f"Retry after cancelling {name} diverged")
        stats.update(interrupted[name])
    return metrics


def peak_rss():
    if sys.platform not in ("darwin", "linux"):
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def read_wire(path):
    contents = path.read_bytes()
    return gzip.decompress(contents) if contents.startswith(b"\x1f\x8b") else contents


def fingerprints(output):
    body, references = output
    encoded = body.encode()
    return {
        "references": len(references),
        "refs_sha256": hashlib.sha256(json.dumps(references, sort_keys=True).encode()).hexdigest(),
        "output_bytes": len(encoded),
        "output_sha256": hashlib.sha256(encoded).hexdigest(),
    }


def series_inputs(manifest=None):
    """Load an optional list of archived inputs, then the ten fixed size controls."""
    samples = {}
    if manifest is not None:
        entries = json.loads(manifest.read_bytes())
        for entry in sorted(entries, key=lambda item: item["id"]):
            name = entry["id"]
            if name in samples or name.startswith(("E1-", "E2-", "E3-", "E4-", "E5-")):
                raise ValueError(f"Duplicate or reserved case ID: {name}")
            wire = read_wire(manifest.parent / entry["path"])
            if hashlib.sha256(wire).hexdigest() != entry["sha256"]:
                raise ValueError(f"Input digest mismatch for {name}")
            samples[name] = wire, json.loads(wire)["platform"], entry["capabilities"]
    fixtures = {
        "E1-base": controls(100, 0),
        "E1-wrapped": controls(100, 4),
        "E2-menu": controls(100, 4, menu=True),
        "E3-8k": long_text(1024),
        "E3-512k": long_text(65536),
        **{f"E4-{count}": rows(count) for count in (128, 256, 512, 1024)},
        "E5-1024": controls(1024, 0, coincident=True),
    }
    for name, raw in fixtures.items():
        samples[name] = json.dumps(raw, ensure_ascii=False).encode(), raw["platform"], []
    return samples


def measure_series(samples, repeats):
    """Run the same order on either build. No trace or stored interface text."""
    engine = require_read_engine()
    order = list(samples)
    seed = 6817
    random.Random(seed).shuffle(order)
    results = {}
    for step in range(repeats + 1):
        for name in order:
            wire, platform, capabilities = samples[name]
            actual, costs, _ = read(engine, wire, platform, capabilities, trace=False, mode="full")
            summary = fingerprints(actual)
            if step == 0:
                results[name] = {
                    **summary,
                    "platform": platform,
                    "input_sha256": hashlib.sha256(wire).hexdigest(),
                    "capabilities_sha256": hashlib.sha256(json.dumps(capabilities, sort_keys=True).encode()).hexdigest(),
                    "cold_wall_cpu_ns": costs,
                    "wall_cpu_ns": [],
                }
            else:
                if any(results[name][key] != value for key, value in summary.items()):
                    raise AssertionError(f"Repeated read diverged in {name}, round {step}")
                results[name]["wall_cpu_ns"].append(costs)
    return {
        "engine": hashlib.sha256(Path(engine.__file__).read_bytes()).hexdigest(),
        "seed": seed,
        "peak_host_bytes": peak_rss(),
        "samples": results,
    }


def measure(wire, capabilities, mode, repeats):
    engine = require_read_engine()
    backend = json.loads(wire)["platform"]
    cold, first, _ = read(engine, wire, backend, capabilities, trace=False, mode=mode)
    samples = []
    for _ in range(repeats):
        actual, metrics, _ = read(engine, wire, backend, capabilities, trace=False, mode=mode)
        assert actual == cold
        samples.append(metrics)
    peak = peak_rss()
    traced, _, work = read(engine, wire, backend, capabilities, trace=True, mode=mode)
    assert traced == cold
    return {
        "engine": hashlib.sha256(Path(engine.__file__).read_bytes()).hexdigest(),
        "platform": backend,
        "input_sha256": hashlib.sha256(wire).hexdigest(),
        "mode": mode,
        **fingerprints(cold),
        "peak_host_bytes": peak,
        "work": work,
        "cold_wall_cpu_ns": first,
        "wall_cpu_ns": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cases = ("controls", "menu", "text", "excerpt", "rows", "cards", "flat", "dense", "coincident", "table", "wire")
    parser.add_argument("case", choices=(*cases, "commands", "series"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--depth", type=int, default=0)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--mode", choices=("full", "preview", "detail"), default="full")
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("--check-cancellation", action="store_true", help="Probe all four stages after measurement")
    args = parser.parse_args()
    if args.count < 1 or args.depth < 0 or args.repeat < 1 or (args.case == "menu" and not args.depth):
        parser.error("Need positive count/repeat, nonnegative depth, and a wrapper for menu")
    if args.case == "series":
        if args.capability or args.check_cancellation or args.mode != "full":
            parser.error("series uses per-input capabilities and untraced full reads")
        json.dump(measure_series(series_inputs(args.input), args.repeat), sys.stdout)
        sys.stdout.write("\n")
        return
    if args.case == "wire":
        if args.input is None:
            parser.error("wire requires --input")
        wire = read_wire(args.input)
    else:
        if args.case in ("text", "excerpt"):
            raw = long_text(args.count, complete=args.case == "excerpt")
        elif args.case == "rows":
            raw = rows(args.count)
        elif args.case == "cards":
            raw = cards(args.count)
        elif args.case == "table":
            raw = table(args.count)
        elif args.case == "commands":
            raw = command_list(args.count)
        elif args.case in ("flat", "dense"):
            raw = flat_rows(args.count, coincident=args.case == "dense")
        else:
            raw = controls(args.count, args.depth, menu=args.case == "menu", coincident=args.case == "coincident")
        wire = json.dumps(raw, ensure_ascii=False).encode()
    result = measure(wire, args.capability, args.mode, args.repeat)
    if args.check_cancellation:
        result["cancellation"] = cancellation_probe(require_read_engine(), wire, args.capability)
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
