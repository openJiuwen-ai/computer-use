# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run one real macOS trial from the selected checkout. See README.md for the paired protocol."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import time
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import httpx


def usage(calls):
    totals = {"calls": len(calls)}
    for name, key in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens")):
        values = [call.get(key) for call in calls]
        totals[name] = sum(values) if values and all(type(v) is int and v >= 0 for v in values) else None
    return totals


def _read_usage(line, call):
    if b'"usage"' not in line:
        return
    try:
        obj = json.loads(line.removeprefix(b"data:").strip())
    except (ValueError, UnicodeError):
        return
    data = obj.get("usage") if isinstance(obj, dict) else None
    if isinstance(data, dict):
        for key in ("prompt_tokens", "completion_tokens"):
            call[key] = data.get(key)


@contextmanager
def measure_requests(calls):
    """Observe usage on the OpenAI-compatible HTTP stream, including retries. Never log payloads."""
    original = httpx.AsyncClient.send

    async def send(client, request, **kwargs):
        if not request.url.path.rstrip("/").endswith("/chat/completions"):
            return await original(client, request, **kwargs)
        call = {}
        calls.append(call)
        response = await original(client, request, **kwargs)
        call["status"] = response.status_code
        if response.is_stream_consumed:
            _read_usage(response.content, call)
            return response
        chunks = response.aiter_bytes

        async def count(*args, **options):
            buffer = b""
            async for chunk in chunks(*args, **options):
                *lines, buffer = (buffer + chunk).split(b"\n")
                for line in lines:
                    _read_usage(line, call)
                yield chunk
            _read_usage(buffer, call)

        response.aiter_bytes = count
        return response

    with patch.object(httpx.AsyncClient, "send", send):
        yield


class Trace:
    def __init__(self):
        self.start = time.monotonic()
        self.first_action = None
        self.tools = []
        self.recovery = 0
        self.calls = []
        self.preview_changes = 0

    def event(self, kind, data):
        if kind == "preview_changed":
            self.preview_changes += 1
        if kind == "desktop_recovery":
            self.recovery += 1
        if kind == "tool_call":
            self.tools.append(
                {
                    "name": data["name"],
                    "start": time.monotonic() - self.start,
                    "preview_changes_before": self.preview_changes,
                }
            )
            self.preview_changes = 0
        if kind == "tool_result" and self.tools:
            result = data.get("result") or {}
            meta = (result.get("_meta") or {}).get("computer-use") or {}
            statuses = [r.get("status") for r in meta.get("receipts", [])]
            trees = []
            for block in result.get("content", ()):
                if isinstance(block, dict) and block.get("type") == "text":
                    trees.extend(re.findall(r"^Tree: (full|diff|unchanged|unavailable)\b", block["text"], re.MULTILINE))
            self.tools[-1].update(
                statuses=statuses,
                error=bool(result.get("isError")),
                trees=trees,
                preview_changes_during=self.preview_changes,
            )
            self.preview_changes = 0
            if self.first_action is None and set(statuses).intersection({"dispatched", "verified"}):
                self.first_action = self.tools[-1]["start"]


@contextmanager
def fixture(case, workdir):
    from compare import TASKS, verify

    if case not in TASKS:
        from desktop_cases import prepare_case

        with prepare_case(case, workdir) as (query, check):
            yield query, lambda answer: check()
        return

    from computer_use import Computer
    from computer_use.session.results import display_read_results
    from desktop_cases import lab_target, lab_tree
    from lab import APP_NAME, browser

    def check_lab(answer):
        tree = lab_tree(computer, window)
        if "Tree: unavailable" in tree:
            raise RuntimeError("Independent UI tree unavailable")
        checks = verify(case=case, tree=tree, answer=answer)
        (workdir / "checks.json").write_text(json.dumps(checks))
        return all(checks.values())

    with Computer(allow_global_input=False) as computer, display_read_results(lambda *_: None), browser(case):
        window = lab_target(computer)
        yield f"在 {APP_NAME} 应用的 {APP_NAME} 窗口中完成以下任务。" + TASKS[case], check_lab


async def trial(args, query, directory):
    from computer_use_agent import create_agent
    from computer_use_agent.cli.live import Session, build, settings_for

    settings = settings_for(args)
    model, config = build(settings, workspace=directory)
    trace = Trace()
    row = {
        "case": args.case,
        "pair": args.pair,
        "arm": args.arm,
        "ok": False,
        "model": settings["model"],
        "query_hash": hashlib.sha256(query.encode()).hexdigest(),
    }
    answer = ""
    try:
        with measure_requests(trace.calls):
            async with (
                asyncio.timeout(args.timeout),
                create_agent(
                    model, config=config, on_event=trace.event, completion_timeout=settings.get("model_timeout", 600)
                ) as agent,
            ):
                answer = await Session(agent, lambda *_: None).run(query)
                row["seconds"] = time.monotonic() - trace.start
    except Exception as exc:  # noqa: BLE001 - count failed model or tool attempts without logging payloads
        row["error"] = type(exc).__name__
    row.setdefault("seconds", time.monotonic() - trace.start)
    row.update(
        usage(trace.calls),
        requests=trace.calls,
        tools=trace.tools,
        first_action_seconds=trace.first_action,
        recoveries=trace.recovery,
    )
    return row, answer


def _require_checkout():
    import computer_use
    import computer_use_mcp
    from computer_use.interaction.read.accessibility._native import require_read_engine

    import computer_use_agent

    if any(
        not Path(m.__file__).resolve().is_relative_to(Path.cwd())
        for m in (computer_use, computer_use_agent, computer_use_mcp)
    ):
        raise RuntimeError("Use the selected checkout's editable installation.")
    require_read_engine()


def run(args):
    _require_checkout()
    directory = args.results.resolve() / f"{args.case}-{args.pair}-{args.arm}"
    directory.mkdir(parents=True, exist_ok=False)
    with fixture(args.case, directory) as (query, check):
        row, answer = asyncio.run(trial(args, query, directory))
        (directory / "attempt.json").write_text(json.dumps(row))
        started = time.monotonic()
        try:
            row["verified"] = bool(check(answer))
            row["ok"] = row["verified"] and "error" not in row
        except Exception as exc:  # noqa: BLE001 - keep attempted trials even if the independent verifier failed
            row["verification_error"] = type(exc).__name__
        row["verification_seconds"] = time.monotonic() - started
        (directory / "result.json").write_text(json.dumps(row))
        with (directory.parent / "results.jsonl").open("a") as out:
            out.write(json.dumps(row) + "\n")
    return row


def main():
    from compare import CASES

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("pair", type=int)
    parser.add_argument("arm", choices=["stock", "unified"])
    parser.add_argument("results", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--timeout", type=float, default=150)
    args = parser.parse_args()
    # Check before opening a fixture or starting an Agent. A serial caller
    # can shorten a running batch without interrupting any active trial.
    boundary = args.results / ".stop-after-pair"
    if boundary.exists():
        limit = int(boundary.read_text(encoding="utf-8").strip())
        if args.pair > limit:
            parser.exit(75, f"Stopped after pair {limit}. No task dispatched.\n")
    args.desktop = True  # Pre-migration settings_for requires the explicit general desktop flag.
    os.umask(0o077)
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        row = run(args)
    sys.stdout.write(json.dumps({k: v for k, v in row.items() if k not in {"requests", "tools"}}) + "\n")


if __name__ == "__main__":
    main()
