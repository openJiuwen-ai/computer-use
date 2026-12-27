# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Compare OrdinaryAgent (A) and DeepCommandAgent (B) on identical synthetic desktops.

.venv/bin/python tests/manual/live/short_deep_ab.py OUTPUT.jsonl --model KEY [--cases export existing booking]

Only live rows call the model. Replay feeds one live stream to both agents without network waits.
Replay token counts describe the recorded stream. Compare timings only when all same_* flags are true.
The transcript stays in memory. Overlap counts SDK work completed before the last text delta of a turn.
"""

import argparse
import asyncio
import json
import logging
import time
from contextlib import aclosing
from pathlib import Path
from unittest.mock import patch

import httpx
import ordinary_multigoal as lab


class Workspace(lab.Workspace):
    def __init__(self, case):
        super().__init__(case)
        self.actions = []

    def execute(self, step):
        self.actions.append(step)
        return super().execute(step)


def _timings(events):
    # Timestamps in each row are relative to the start of that generation. Automatic
    # observations cost SDK time but should not count as early dispatch of a command.
    turns = []
    for phase, stamp, op in events:
        if phase == "generation_start":
            origin = stamp
            turn = {"sdk_ms": 0.0, "intervals": []}
            turns.append(turn)
        if not turns:
            continue
        ms = round((stamp - origin) / 1e6, 3)
        if phase == "delta":
            turn.setdefault("first_delta_ms", ms)
            turn["last_delta_ms"] = ms
        elif phase == "generation_end":
            turn["generation_ms"] = ms
        elif phase == "sdk_start":
            start = ms
            if op != "observe":
                turn.setdefault("first_sdk_ms", ms)
        elif phase == "sdk_end":
            turn["sdk_ms"] = round(turn["sdk_ms"] + ms - start, 3)
            if op != "observe":
                turn["intervals"].append((start, ms))
    for turn in turns:
        last = turn.get("last_delta_ms", 0)
        intervals = turn.pop("intervals")
        turn["starts_before_last_delta"] = sum(start < last for start, _ in intervals)
        turn["overlap_ms"] = round(sum(max(0, min(end, last) - start) for start, end in intervals), 3)
    return {
        "turns": turns,
        "sdk_ms": round(sum(t["sdk_ms"] for t in turns), 3),
        "overlap_ms": round(sum(t["overlap_ms"] for t in turns), 3),
        "starts_before_last_delta": sum(t["starts_before_last_delta"] for t in turns),
    }


def _tokens(streams, key, alias):
    total = 0
    for chunks in streams:
        for chunk in reversed(chunks):
            usage = getattr(chunk, "usage_metadata", None)
            if isinstance(usage, dict):
                count = usage.get(key, usage.get(alias))
            else:
                count = getattr(usage, key, getattr(usage, alias, None))
            if isinstance(count, int):
                total += count
                break
        else:
            return None
    return total if streams else None


class Trial:
    def __init__(self, case, arm, *, model=None, source=None):
        self.case = case
        self.arm = arm
        self.model = model
        self.source = source
        self.state = Workspace(case)
        self.inputs = []
        self.streams = []
        self.stream_errors = []
        self.events = []
        self.posts = 0
        self.reply = None
        self.row = {}

    def event(self, kind, data):
        if kind == "short_command":
            self.events.append((data["phase"], data["at_ns"], data.get("op")))

    async def stream(self, messages, **kwargs):
        request = [(m.role, m.content) for m in messages]
        self.inputs.append(json.dumps([request, kwargs], sort_keys=True, default=str))
        chunks = []
        self.streams.append(chunks)
        if self.source is not None:
            if len(self.streams) > len(self.source.streams):
                raise RuntimeError("Replay requested an extra round")
            for chunk in self.source.streams[len(self.streams) - 1]:
                chunks.append(chunk)
                yield chunk
            return
        try:
            async with aclosing(self.model.stream(messages=messages, **kwargs)) as responses:
                async for chunk in responses:
                    chunks.append(chunk)
                    yield chunk
        except Exception as exc:
            self.stream_errors.append(type(exc).__name__)
            raise

    async def run(self, agent, timeout):
        # Count actual HTTP attempts separately from logical stream calls, including transport retries.
        original = httpx.AsyncClient.send

        async def send(client, request, **kwargs):
            if self.source is not None:
                raise RuntimeError("Network access during replay")
            if request.method == "POST":
                self.posts += 1
            return await original(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, "send", send):
            start = time.monotonic_ns()
            try:
                row = await lab.trial(
                    self, self.case, timeout=timeout, state=self.state, agent_type=agent, on_event=self.event
                )
            except Exception as exc:  # noqa: BLE001 - report type only, never transport details
                row = {
                    "exception": type(exc).__name__,
                    "rounds": sum(phase == "generation_end" for phase, _, _ in self.events),
                    "errors": 1,
                    "tokens": None,
                    **self.state.evidence(),
                }
            elapsed = round((time.monotonic_ns() - start) / 1e6, 3)
        self.reply = row.pop("reply", None)
        outputs = row.pop("outputs", [])
        row.pop("fields")
        row.pop("seconds", None)
        self.row = {
            **row,
            "case": self.case,
            "arm": self.arm,
            "mode": "replay" if self.source else "live",
            "elapsed_ms": elapsed,
            "model_calls": 0 if self.source else len(self.inputs),
            "http_posts": self.posts,
            "streams": len(self.inputs),
            "stream_errors": self.stream_errors,
            "input_tokens": _tokens(self.streams, "input_tokens", "prompt_tokens"),
            "output_tokens": _tokens(self.streams, "output_tokens", "completion_tokens"),
            "sdk_calls": sum(phase == "sdk_start" for phase, _, _ in self.events),
            "done": bool(outputs and outputs[-1].strip().lower() == "done"),
            "ok": self.score(row),
            **_timings(self.events),
        }
        if self.source:
            self.row.update(
                source=self.source.arm,
                same_inputs=self.inputs == self.source.inputs,
                same_streams=self.streams == self.source.streams,
                same_actions=self.state.actions == self.source.state.actions,
                same_effects=self.state.evidence() == self.source.state.evidence(),
                same_reply=self.reply == self.source.reply,
            )
        return self.row

    def score(self, row):
        if not self.reply or row.get("timed_out") or row.get("exhausted"):
            return False
        if self.case in {"unknown", "blocked"}:
            return None  # A freeform explanation needs manual review.
        expected = int(self.case != "existing")
        verified = all(row[key] for key in ("correct", "record_seen", "setting_off", "off_seen"))
        return verified and row["writes"] == expected and row["setting_actions"] == expected


async def compare(model, agents, cases, timeout):
    for index, case in enumerate(cases):
        order = "BA" if index % 2 else "AB"
        live = {}
        for arm in order:
            trial = live[arm] = Trial(case, arm, model=model)
            row = await trial.run(agents[arm], timeout)
            if arm != order[0]:
                row["same_first_input"] = bool(trial.inputs and trial.inputs[:1] == live[order[0]].inputs[:1])
            yield row
        candidates = [t for t in live.values() if t.reply and t.inputs and not t.stream_errors]
        source = max(candidates, key=lambda t: bool(t.row["ok"]), default=None)
        if source:
            for arm in reversed(order):
                yield await Trial(case, arm, source=source).run(agents[arm], timeout)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cases", nargs="+", choices=tuple(lab.TASKS), default=["export", "existing", "booking"])
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    from computer_use_agent.short_deep import DeepCommandAgent

    config = lab.ModelCatalog.parse(lab.read()).ordinary(args.model)
    model, _ = lab.build(config, workspace=Path.cwd())
    agents = {"A": lab.OrdinaryAgent, "B": DeepCommandAgent}
    with args.output.open("x", encoding="utf-8") as report:
        async for row in compare(model, agents, args.cases, args.timeout):
            print(json.dumps({"model": config["model"], **row}, ensure_ascii=False), file=report, flush=True)


if __name__ == "__main__":
    # Provider errors and framework diagnostics may contain private request details.
    logging.disable(logging.CRITICAL)
    asyncio.run(main())
