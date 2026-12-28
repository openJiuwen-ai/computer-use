# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Replay a single ordinary task segment against recorded feedback, without a model or desktop.

Example: .venv/bin/python -B tests/manual/live/ordinary_replay.py events.jsonl --start 56 --end 88

One local read seeds a truncated segment with the last earlier observation if available. Earlier
actions and loop history are omitted. Image hashes stand in for pixels. A trailing synthetic reply
samples the next input if reached. Counts distinguish skipped batches from an unreached suffix.
After a skip the current view remains in place. Later commands and views follow the original trace,
so subsequent counts test policy behavior only and cannot predict real completion rates or times.
"""

import argparse
import asyncio
import json
import logging
import re
import sys
from collections import defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


@dataclass
class Round:
    output: str | None = None
    receipts: list = field(default_factory=list)
    view: object = None

    @property
    def scrolls(self):
        return sum(row["op"] == "scroll" and row.get("status") == "dispatched" for row in self.receipts)


def _read(args):
    rounds = defaultdict(Round)
    query = None
    with args.path.open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line)
            kind, data = event["kind"], event["data"]
            n = data["round"]
            if data["task"] != args.task or n > args.end:
                continue
            if kind == "turn":
                if query is not None and n >= args.start:
                    raise ValueError("Select one revision")
                query = data["query"]
            if kind == "observation":
                blocks = data["blocks"]
                body = "\n".join(b["text"] for b in blocks if b["type"] == "text")
                image = next((b.get("sha256") for b in reversed(blocks) if b["type"] == "image"), None)
                rounds[max(n, args.start - 1)].view = SimpleNamespace(text=body, screenshot=image and image.encode())
            if n < args.start:
                continue
            if kind == "output":
                rounds[n].output = data["value"]
            if kind in {"result", "error"} and data["name"] != "observe":
                rounds[n].receipts.append(data["value"])
    if (
        not query
        or not 1 <= args.start <= args.end
        or any(rounds[n].output is None for n in range(args.start, args.end + 1))
    ):
        raise ValueError("Incomplete range")
    return query, rounds


def _measure(messages):
    commands = [m.content for m in messages if m.role == "assistant" and re.search(r"(?:^|\|)\s*scroll\b", m.content)]
    # Only inspect the newest feedback. Never parse the original query as JSON.
    content = messages[-1].content
    text = content[0]["text"] if isinstance(content, list) else content
    warning = len(messages) > 2 and bool(json.loads(text).get("no_progress"))
    return len(commands), len(commands) - len(set(commands)), warning, len(messages)


async def replay(args):
    from computer_use.session.results import displayed_read
    from computer_use.short_commands import DataRef

    from computer_use_agent import AgentConfig
    from computer_use_agent.cli.panel_session import Session
    from computer_use_agent.cli.panel_trace import Trace
    from computer_use_agent.ordinary import DeepCommandAgent

    query, rounds = _read(args)
    current = args.start - 1
    view = rounds[current].view
    seed = view is not None
    stats = {}
    skipped = []
    dispatched = 0
    executed = defaultdict(list)

    def record(kind, data):
        if kind == "scroll_skipped":
            skipped.append(current)

    @displayed_read
    def observe():
        nonlocal view
        view = rounds[current].view or view
        if view is None:
            raise ValueError("Missing observation")
        return view

    def execute(step):
        nonlocal dispatched
        offset = len(executed[current])
        executed[current].append(step.op)
        rows = rounds[current].receipts
        if offset >= len(rows) or rows[offset]["op"] != step.op:
            raise RuntimeError("Replay action mismatch")
        row = rows[offset]
        if not row["ok"]:
            error = ValueError(row["error"])
            for key in ("effect", "code", "target", "detail"):
                if key in row:
                    setattr(error, key, row[key])
            raise error
        if row.get("observed"):
            observe()
        if step.op == "scroll" and row.get("status") == "dispatched":
            dispatched += 1
        return dict(row)

    async def stream(messages, **kwargs):
        nonlocal current
        current = args.start - int(seed) + len(stats)
        stats[current] = _measure(messages)
        text = "read" if current < args.start else rounds[current].output
        yield SimpleNamespace(content=text if current <= args.end else '"End of replay"', finish_reason="stop")

    trace = Trace(lambda event: None)
    trace.log = SimpleNamespace(record=record)
    trace.round = args.start - int(seed) - 1
    device = Mock(execute=execute, observe=observe, bind_text=lambda text: DataRef(1))
    config = AgentConfig(
        max_iterations=args.end - args.start + 3,
        check_desktop=False,
        continuous_observation=False,
        pause_on_user_input=False,
    )
    async with DeepCommandAgent(SimpleNamespace(stream=stream), config=config, executor=device, trace=trace) as agent:
        await Session(agent, Mock()).run(query)

    last = min(current, args.end)
    # CommandSession converts exceptions to tool errors. Check alignment independently
    # so an incompatible trace cannot silently be counted as a legitimate SDK failure.
    for n in range(args.start, last + 1):
        expected = [] if n in skipped else [row["op"] for row in rounds[n].receipts]
        if executed[n] != expected:
            raise ValueError("Recorded actions and replayed actions diverged")
    return {
        "start": args.start,
        "end": args.end,
        "last_replayed": last,
        "seeded": seed,
        "unplayed_rounds": args.end - last,
        "recorded_scrolls": sum(r.scrolls for r in rounds.values()),
        "dispatched_scrolls": dispatched,
        "skipped_scrolls": sum(rounds[n].scrolls for n in skipped),
        "unplayed_scrolls": sum(rounds[n].scrolls for n in range(last + 1, args.end + 1)),
        "skipped_batches": len(skipped),
        "first_skipped_round": min(skipped, default=None),
        "inputs_including_probes": len(stats),
        "first_warning_input": next((n for n, v in stats.items() if v[2]), None),
        "warning_inputs": sum(v[2] for v in stats.values()),
        "max_scroll_history": max(v[0] for v in stats.values()),
        "max_duplicate_scroll_history": max(v[1] for v in stats.values()),
        "max_messages": max(v[3] for v in stats.values()),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--task", type=int, default=1)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    args = parser.parse_args(argv)
    output = logging.getLogger(f"{__name__}.report")
    output.setLevel(logging.INFO)
    output.propagate = False
    output.handlers.clear()
    try:
        # Never emit local paths, screen text, user input, model replies or SDK diagnostics.
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            report = asyncio.run(replay(args))
    except Exception as error:  # noqa: BLE001 - failures may include sensitive trace contents
        output.addHandler(logging.StreamHandler(sys.stderr))
        output.error("Replay failed (%s). Check the task and inclusive round range.", type(error).__name__)
        return 1
    output.addHandler(logging.StreamHandler(sys.stdout))
    output.info("%s", json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
