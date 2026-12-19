# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replay one window's chronological provider frames through Rust, MCP and agent history.

Run with the SDK, MCP and reference client installed. Each input is an unmodified
JSON observation (optionally gzip compressed). Use sanitized fixtures only. The
report intentionally retains the complete text, references and history for audit.
No application is launched and no model is contacted.
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import inspect
import json
import runpy
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from types import SimpleNamespace


def _metadata_data(raw, value):
    if value is None:
        return None
    if "metadataValue" in value:
        value = raw["metadataValues"][value["metadataValue"]]
    return value.get("data")


def field_inventory(raw):
    """Count recorded field states, including explicit empty strings and pooled properties."""
    states = defaultdict(Counter)
    for node in raw["nodes"]:
        for entry in node.get("properties") or ():
            field = raw["propertyPool"][entry["property"]] if "property" in entry else entry
            state = field.get("state", "value" if "value" in field else "unknown")
            if state == "value" and _metadata_data(raw, field.get("value")) == "":
                state = "empty"
            namespace, key = field["key"]
            # Numeric provider IDs and named fields can coexist on the same wire.
            # JSON object keys are strings, so keep 30005 distinct from "30005".
            name = key if isinstance(key, str) else f"{namespace}[{key}]"
            states[name][state] += 1
    return {name: dict(counts) for name, counts in sorted(states.items())}


def window_scope(raw):
    """Separate unlabelled windows without treating the root object as a surface ID."""
    surface = dict(raw["read"].get("details", ())).get("surface")
    identity = _metadata_data(raw, surface)
    if identity is None:
        identity = ("roots", *raw["roots"])
    return raw["platform"], raw["session"], identity


class WindowReplay:
    """Run inside the actual worker. Publication uses the ordinary observation callback."""

    def __init__(self, *, facts=False, capabilities=(), timings=False, detail_digests=False):
        from computer_use.identity import Record
        from computer_use.interaction.read.accessibility._native import require_read_engine
        from computer_use.interaction.read.pages import ContentPages

        self.capabilities = sorted(set(capabilities))
        self.timings = timings
        self.detail_digests = detail_digests
        self.engine = require_read_engine()
        self.digest = hashlib.sha256(Path(self.engine.__file__).read_bytes()).hexdigest()
        self.scope = None
        self.source = Record()
        self.pages = ContentPages()
        self.reader = None
        self.trace = None
        if facts:
            path = Path(__file__).with_name("observation_facts.py")
            self.trace = runpy.run_path(str(path))["observation_facts"]

    def read_document(self, data, raw, checkpoint):
        """Keep one reader's public number allocation across changes to this window."""
        from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
        from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
        from computer_use.interaction.read.app import NativeAppReader
        from computer_use.interaction.read.views.publication import tree_document
        from computer_use.native.contracts import Binding

        scope = window_scope(raw)
        if self.scope is not None and scope != self.scope:
            raise ValueError("Each replay needs frames from one platform, session and window.")
        self.scope = scope
        if self.reader is None:
            # A single isolated window, with no application directory or desktop transport.
            self.transport = SimpleNamespace(platform=raw["platform"], capabilities=self.capabilities)
            self.reader = NativeAppReader(self.transport)
        # Earlier extensions support the same wire replay without ordinal evidence.
        opener = self.engine.open_read_frame
        tracing = {"trace": True} if self.trace and "trace" in inspect.signature(opener).parameters else {}
        checkpoint()
        frame = opener("json", data, len(data), **tracing)
        checkpoint("open")
        capture = frame.capture("window", self.capabilities)
        del frame
        checkpoint("capture")
        # Use each version's actual acquisition order. Earlier baselines always
        # numbered a provisional projection before the visible-first preview.
        reader = self.reader.reader
        if hasattr(reader, "capture_aliases"):
            aliases = reader.capture_aliases(capture.session, capture)
        else:
            tokens = capture.source_tokens
            references = reader.display_references(capture.session)
            aliases = dict(zip(tokens, references.reference_batch(tokens), strict=True))
        provisional = NativeSnapshot.number(capture, aliases)
        (snapshot,) = self.reader.number_snapshots((provisional,))
        checkpoint("number")
        prepared = prepare_snapshot(snapshot, public_api=True, trace=self.trace is not None)
        checkpoint("prepare")
        root = snapshot.roots[0] if snapshot.roots else None
        target = Binding(snapshot.session, None, None, snapshot.surface, root)
        pages = bool({"nativeRelationPages", "nativeNodePages"}.intersection(self.capabilities))
        bindings = snapshot.retained(target, include_public_pages=pages)
        if pages:
            self.pages.remember(target, snapshot)
        document = tree_document(self, target, snapshot, prepared=prepared)
        return snapshot, prepared, bindings, document

    def publish(self, path, record):
        from computer_use.interaction.read.delivery.coverage import document_coverage
        from computer_use.session.events import explicit_observation_completed
        from computer_use.session.observation import lazy_observation
        from computer_use.session.observation_data import retain_observation_data

        wire = Path(path).read_bytes()
        data = gzip.decompress(wire) if wire.startswith(b"\x1f\x8b") else wire
        raw = json.loads(data)
        # Keep provider file I/O, inventory and diagnostic traces outside the worker stages.
        stages = {}
        start = None

        def checkpoint(name=None):
            nonlocal start
            if self.timings:
                now = perf_counter_ns(), process_time_ns()
                if start is not None:
                    stages[name] = {"wall": now[0] - start[0], "cpu": now[1] - start[1]}
                start = now

        snapshot, prepared, bindings, document = self.read_document(data, raw, checkpoint)
        capture = snapshot.capture
        state = lazy_observation(document, None)
        refs = dict(snapshot.refs)
        gaps = list(capture.collection_issues())
        retain_observation_data(state, snapshot.roots, refs, partial=bool(gaps), gaps=gaps)
        explicit_observation_completed(
            {
                "source": self.source,
                "scope": self.scope,
                "view": "window",
                "state": state,
                "document": document,
                "refs": refs,
                "full": False,
                "publicApi": True,
                "coverage": document_coverage(document),
            }
        )
        checkpoint("publish")
        full_text = state.text
        checkpoint("full_text")
        facts = {
            "sha256": hashlib.sha256(wire).hexdigest(),
            "platform": raw["platform"],
            "nodes": len(raw["nodes"]),
            "fields": field_inventory(raw),
            "collection_issues": gaps,
        }
        if self.capabilities:
            facts["capabilities"] = self.capabilities
        # These sets describe the whole preparation. A diff or client trim
        # does not publish every target, and an address alone promises no action.
        targets = {
            "prepared": list(prepared.refs),
            "unobserved": [ref for ref, token in refs.items() if not capture.contains_observed(token)],
            "outside_window": [item["reference"] for item in bindings if item.get("native_window_outside")],
        }
        row = {"input": facts, "engine": self.digest, "refs": refs, "targets": targets, "full": full_text}
        if self.timings:
            row["timings_ns"] = {"worker": stages}
        if self.trace:
            row["facts"] = self.trace(raw, snapshot, prepared, document=document)
        if self.detail_digests:
            from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

            details = CapturedElementDetails.from_document(document)
            row["detail_sha256"] = {ref: hashlib.sha256(details(int(ref)).text.encode()).hexdigest() for ref in refs}
        Path(record).write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")


async def replay(frames, *, facts=False, capabilities=(), timings=False, history_budget=None, detail_digests=False):
    """Run the normal worker and apply the reference client's text history policy in order."""
    from computer_use_mcp.session import ExecutionSession
    from openjiuwen.core.foundation.llm import ToolMessage

    from computer_use_agent.history import compact_observations, remember_observations, trim_tool_text

    if isinstance(capabilities, str):
        raise TypeError("Expected a sequence of driver capability names")
    if history_budget is not None and (type(history_budget) is not int or history_budget < 0):
        raise ValueError("Expected a nonnegative history character budget")
    history_options = {"budget": history_budget} if history_budget is not None else {}
    positions = {}
    features = list(capabilities)
    if any(type(name) is not str or not name for name in features):
        raise ValueError("Expected nonempty driver capability names")
    session = ExecutionSession(allow_global_input=False)
    messages, rows = [], []
    try:
        with tempfile.TemporaryDirectory() as scratch:
            setup = (
                f"import runpy\nreader = runpy.run_path({str(Path(__file__).resolve())!r})"
                f"['WindowReplay'](facts={bool(facts)}, capabilities={features!r}, timings={bool(timings)}, "
                f"detail_digests={bool(detail_digests)})\n"
            )
            for index, path in enumerate(frames):
                record = Path(scratch) / f"{index}.json"
                code = f"reader.publish({str(Path(path).resolve())!r}, {str(record)!r})"
                if timings:
                    started = perf_counter_ns()
                reply = await session.execute(setup + code if index == 0 else code)
                if timings:
                    elapsed = perf_counter_ns() - started
                blocks = [part["text"] for part in reply["content"] if part["type"] == "text"]
                if reply.get("isError"):
                    raise RuntimeError(f"Replay failed at frame {index}: " + "\n".join(blocks))
                row = json.loads(record.read_text(encoding="utf-8"))
                metadata = reply.get("_meta", {}).get("computer-use", {})
                if timings:
                    started = perf_counter_ns()
                message = ToolMessage(content="\n\n".join(blocks), tool_call_id=str(index))
                remember_observations(message, reply)
                messages.append(message)
                compact_observations(messages)
                trim_tool_text(messages, **history_options)
                if timings:
                    row["timings_ns"].update(execute=elapsed, history=perf_counter_ns() - started)
                # Opaque IDs are execution-local. Report their stable frame and
                # block positions so independent replay runs remain comparable.
                row["context"] = []
                for item in metadata.get("observationContext", ()):
                    row["context"].append(
                        {
                            "index": item["index"],
                            "mode": item["mode"],
                            "requires": [positions.get(key) for key in item["requires"]],
                        }
                    )
                    positions[item["id"]] = [index, item["index"]]
                row.update(
                    blocks=blocks,
                    observed=metadata.get("observationBlocks", []),
                    client=messages[-1].content,
                    retained=[item.content for item in messages],
                )
                rows.append(row)
    finally:
        await session.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--facts", action="store_true", help="Include per-object provider and delivery evidence")
    parser.add_argument("--detail-digests", action="store_true", help="Hash every published element's captured details")
    parser.add_argument(
        "--timings", action="store_true", help="Measure nested worker stages, execution and history in ns"
    )
    parser.add_argument("--history-budget", type=int, help="Test a specific reference-client character budget")
    parser.add_argument(
        "--capability",
        action="append",
        default=[],
        metavar="NAME",
        help="Repeat for the features advertised by the sampled driver. Default assumes no capabilities.",
    )
    args = parser.parse_args()
    rows = asyncio.run(
        replay(
            args.frames,
            facts=args.facts,
            capabilities=args.capability,
            timings=args.timings,
            history_budget=args.history_budget,
            detail_digests=args.detail_digests,
        )
    )
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(rows, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
