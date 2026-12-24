# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Paid macOS trials comparing the fixed baseline (A) with the current realtime runtime (C)."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path
from statistics import median
from time import monotonic
from unittest.mock import patch

BASE = "5dd8b83048e589c5be825bbacf70e726144c664a"
ARMS = ("A", "C")
CASES = ("cars", "revision", "studio", "form")
HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
# Only fixture controls can appear in logs, never arbitrary window text.
CONTROLS = {
    "日本",
    "欧洲",
    "美国",
    "德国",
    "4 缸",
    "6 缸",
    "8 缸",
    "1980 年起",
    "30+ MPG",
    "马力最高",
    "查看首位详情",
    "露天影展",
    "午夜蓝",
    "居中",
    "粗体",
    "星芒",
    "预览作品",
    "提交报告 17",
}


def receipt_label(receipt):
    control = receipt.get("observed_control") or {}
    label = control.get("name")
    return label if label in CONTROLS else None


def score(case, tree, answer):
    if "Tree: unavailable" in tree:
        raise RuntimeError("Independent UI tree unavailable")
    if case == "form":
        return {"state": bool(re.search(r"提交次数 1(?!\d)", tree))}
    if case == "revision":
        expected = ("德国 · 4 缸 · 马力最高", "匹配 2 辆", "首位 · fixture 105")
        return {"state": all(t in tree.lower() for t in expected)}
    if __package__:
        from .compare import verify
    else:
        from compare import verify
    return verify(case, tree, answer)


def measurements(row, marks):
    end = marks["end_ms"]
    actions = [tool for tool in row["tools"] if tool.get("tool", "computer_use") == "computer_use"]
    writes = [tool for tool in actions if {"verified", "dispatched"}.intersection(tool.get("statuses", ()))]
    times = row["metrics"].get("timeline", [])
    overlap = 0
    start = None
    for item in times:
        if item["event"] == "output_started":
            start = item["ms"]
        if item["event"] == "response_done" and start is not None:
            for tool in row["tools"]:
                if "end" in tool:
                    overlap += max(0, min(item["ms"], tool["end"]) - max(start, tool["start"]))
            start = None
    values = {
        "remaining_ms": row["total_ms"] - end,
        "output_overlap_ms": round(overlap, 2) if times else None,
        "lead_ms": None,
        "first_step_latency_ms": None,
        "retire_latency_ms": None,
        "early": False,
    }
    if writes:
        first = writes[0]["start"]
        values.update(lead_ms=end - first, early=first < end, first_step_latency_ms=first - marks["first_clear_ms"])
    for item in times:
        if item["event"] == "revision" and item["retired"] and "correction_ms" in marks:
            values["retire_latency_ms"] = item["ms"] - marks["correction_ms"]
            break
    return values


def verify_trial(row, case, read_tree, answer):
    try:
        row["checks"] = score(case, read_tree(), answer)
    except Exception as error:  # noqa: BLE001 - retain costs even if the independent read fails
        row["verification_error"] = type(error).__name__
        row.setdefault("failure", "verification_unavailable")
        row["ok"] = False
        return
    row["ok"] = row["metrics"].get("outcome") == "completed" and all(row["checks"].values()) and "failure" not in row


async def trial(case, arm, path, marks, *, tree_only, max_calls):
    from computer_use import Computer
    from computer_use.session.results import display_read_results
    from desktop_cases import lab_target, lab_tree
    from lab import APP_NAME, browser

    from computer_use_agent.cli import realtime
    from computer_use_agent.connection import McpConnection
    from computer_use_agent.realtime.dashscope_realtime import DashScopeRealtime

    if not Path(realtime.__file__).resolve().is_relative_to(Path.cwd()):
        raise RuntimeError("Select checkout's editable installation")
    options = [
        "--audio",
        str(path),
        "--mode",
        "execute",
        "--provider",
        "dashscope",
        "--model",
        "qwen3.8-omni-flash-realtime",
        "--region",
        "cn-beijing",
        "--max-calls",
        str(max_calls),
        "--instructions",
        "只操作 Use Case 应用的 Use Case 窗口。禁止访问其他应用和文件。",
    ]
    if tree_only:
        options[-1] = (
            "只操作名为 Use Case 的应用的唯一窗口。窗口标题可能为空，按应用名查找。"
            "仅用该应用的无障碍树读取窗口状态，禁止截图、全局键鼠、访问其他应用和文件。"
        )
    else:
        options += ["--app", APP_NAME, "--window", APP_NAME]
    args = realtime.parse_args(options)
    metrics = realtime.RealtimeMetrics()
    row = {
        "tree_only": tree_only,
        "max_calls": max_calls,
        "tools": [],
        "case": case,
        "arm": arm,
        "uploaded_audio_ms": 0,
    }
    started = None
    invoke, read, push = McpConnection._invoke, realtime._read_chunks, DashScopeRealtime.push_audio

    async def clocked(*args, **kwargs):
        nonlocal started
        kwargs["paced"] = True
        async for chunk in read(*args, **kwargs):
            if started is None:
                started = monotonic()
            yield chunk

    async def counted(session, pcm):
        await push(session, pcm)
        row["uploaded_audio_ms"] += len(pcm) / 32

    def elapsed():
        return round((monotonic() - started) * 1000, 2)

    async def observed(connection, name, arguments, *, before_dispatch=None, **options):
        # The Harness also sends a private end-of-activity call without code.
        if not arguments and (options.get("meta") or name == "computer_use_reset"):
            return await invoke(connection, name, arguments, before_dispatch=before_dispatch, **options)
        event = {}

        def stamp():
            if before_dispatch and not before_dispatch():
                return False
            event.update(
                start=elapsed(), tool=name, script_sha256=hashlib.sha256(arguments.get("code", "").encode()).hexdigest()
            )
            row["tools"].append(event)
            return True

        result = await invoke(connection, name, arguments, before_dispatch=stamp, **options)
        if event:
            meta = (result.meta or {}).get("computer-use", {})
            progress = meta.get("progress") or {}
            receipts = progress.get("receipts") or meta.get("receipts", [])
            text = "".join(b.text for b in result.content if b.type == "text")
            event.update(
                end=elapsed(),
                reply_chars=len(text),
                reply_sha256=hashlib.sha256(text.encode()).hexdigest(),
                statuses=[r.get("status") for r in receipts],
                labels=[receipt_label(r) for r in receipts],
                execution=progress.get("executionId"),
                completion=progress.get("completion"),
                error=result.isError,
            )
        return result

    with (
        Computer(allow_global_input=False) as computer,
        display_read_results(lambda *_: None),
        browser(case),
        patch.object(realtime, "_read_chunks", clocked),
        patch.object(DashScopeRealtime, "push_audio", counted),
        patch.object(McpConnection, "_invoke", observed),
    ):
        if tree_only:
            # macOS can expose the target AX tree while omitting the window
            # title without screen capture. Never pick among multiple matches.
            catalogue = computer.list_windows(app_name=APP_NAME)
            if catalogue.stop_reasons or len(catalogue.windows) != 1:
                raise RuntimeError("Expected one Use Case window")
            window = catalogue.windows[0]
            initial = lab_tree(computer, window)
            marker = {"cars": "筛选条件", "revision": "德国", "studio": "预览作品", "form": "提交次数 0"}[case]
            if marker not in initial:
                raise RuntimeError("Unexpected test fixture")
        else:
            window = lab_target(computer)
        answer = ""
        try:
            async with asyncio.timeout(180):
                answer = await realtime.run_turn(args, metrics)
        except Exception as error:  # noqa: BLE001 - retain failed attempts without external diagnostics
            row["failure"] = type(error).__name__
        row["metrics"] = metrics.summary(completed="failure" not in row)
        row["total_ms"] = elapsed() if started else None
        verify_trial(row, case, lambda: lab_tree(computer, window), answer or "")
        if started:
            row.update(measurements(row, marks))
    return row


def summarize(rows):
    # Historical logs can also contain arms that are no longer scheduled.
    rows = [row for row in rows if row["arm"] in ARMS]
    result = {}
    passed = {}
    for row in rows:
        if row["ok"]:
            passed.setdefault(row["pair"], set()).add(row["arm"])
    paired = {pair for pair, arms in passed.items() if len(arms) == len(ARMS)}
    for arm in ARMS:
        scheduled = [r for r in rows if r["arm"] == arm]
        group = [r for r in scheduled if r.get("failure") != "fixture_unavailable"]
        common = [r for r in group if r["pair"] in paired]
        data = {
            "attempts": len(group),
            "fixture_failures": len(scheduled) - len(group),
            "passed": sum(r["ok"] for r in group),
            "paired_passes": len(common),
            "early_successes": sum(r["ok"] and r.get("early", False) for r in group),
        }
        if group:
            data["success_rate"] = data["passed"] / len(group)
            data["early_success_rate"] = data["early_successes"] / len(group)
        for key in (
            "remaining_ms",
            "total_ms",
            "lead_ms",
            "first_step_latency_ms",
            "output_overlap_ms",
            "retire_latency_ms",
        ):
            samples = [r[key] for r in common if r.get(key) is not None]
            data[key] = median(samples) if samples else None
        for key in ("responses", "frames_sent", "input_tokens", "output_tokens", "uploaded_audio_ms"):
            costs = [r.get(key, r.get("metrics", {}).get(key)) for r in group]
            data[key] = sum(costs) if costs and None not in costs else None
        result[arm] = data
    return result


def recording(directory, case):
    wav = directory / f"{case}.wav"
    marks = json.loads((directory / "timing.json").read_text())[case]
    with wave.open(str(wav), "rb") as source:
        if (source.getnchannels(), source.getframerate(), source.getsampwidth()) != (1, 16000, 2):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        if not 0 < marks["first_clear_ms"] <= marks["end_ms"] <= source.getnframes() / 16:
            raise ValueError("Invalid speech timing")
    return wav, marks


def run(args):
    def git(*options):
        return subprocess.check_output(["git", "-C", args.baseline, *options], text=True).strip()

    if git("rev-parse", "HEAD") != BASE or git("status", "--porcelain"):
        raise ValueError("Use an unmodified 5dd8b83 baseline checkout")
    if args.pairs < 1:
        raise ValueError("Positive number of pairs required")
    with args.output.open("x", encoding="utf-8") as log:
        for case in args.cases:
            wav, marks = recording(args.recordings, case)
            digest = hashlib.sha256(wav.read_bytes()).hexdigest()
            rows = []
            for pair in range(args.pairs):
                order = ARMS if pair % 2 == 0 else reversed(ARMS)
                for arm in order:
                    checkout = args.baseline if arm == "A" else ROOT
                    command = [
                        checkout / ".venv/bin/python",
                        HERE,
                        "--trial",
                        case,
                        arm,
                        "--recordings",
                        args.recordings,
                        "--max-calls",
                        str(args.max_calls),
                    ]
                    if args.tree_only:
                        command.append("--tree-only")
                    try:
                        proc = subprocess.run(
                            command, cwd=checkout, capture_output=True, check=True, text=True, timeout=220
                        )
                        row = json.loads(proc.stdout.strip().splitlines()[-1])
                    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
                        row = {"failure": type(error).__name__, "ok": False}
                    row.update(case=case, pair=pair, arm=arm, marks=marks, wav_sha256=digest)
                    log.write(json.dumps(row) + "\n")
                    log.flush()
                    rows.append(row)
                    if row.get("failure") == "fixture_unavailable" or "verification_error" in row:
                        sys.stdout.write(json.dumps({case: summarize(rows)}) + "\n")
                        raise SystemExit("Test window unavailable. Check the desktop before restarting.")
            sys.stdout.write(json.dumps({case: summarize(rows)}) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--recordings", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=3)
    parser.add_argument("--max-calls", type=int, default=40, help="Desktop call limit per trial, identical across arms")
    parser.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--tree-only", action="store_true", help="Separate accessibility-only trial without window sharing"
    )
    parser.add_argument("--trial", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.max_calls < 1:
        parser.error("--max-calls must be positive")
    if args.trial and (args.trial[0] not in CASES or args.trial[1] not in ARMS):
        parser.error("--trial requires a known case and one of " + ", ".join(ARMS))
    args.recordings = args.recordings.resolve()
    if not all(os.getenv(key) for key in ("DASHSCOPE_WORKSPACE_ID", "DASHSCOPE_API_KEY")):
        parser.error("Missing DashScope credentials")
    if args.trial:
        from computer_use_agent.cli.realtime import _diagnostic_sink

        with _diagnostic_sink():
            try:
                row = asyncio.run(
                    trial(
                        *args.trial,
                        *recording(args.recordings, args.trial[0]),
                        tree_only=args.tree_only,
                        max_calls=args.max_calls,
                    )
                )
            except RuntimeError as error:
                if str(error) not in {
                    "演示窗口未就绪",
                    "Expected one Use Case window",
                    "Unexpected test fixture",
                    "Cannot identify a unique Use Case window",
                    "Lost the original Use Case window",
                    "Incomplete window catalogue for Use Case",
                }:
                    raise
                row = {"failure": "fixture_unavailable", "ok": False}
        sys.stdout.write(json.dumps(row) + "\n")
    elif args.output and args.baseline:
        args.baseline = args.baseline.resolve()
        run(args)
    else:
        parser.error("Provide --baseline and --output")


if __name__ == "__main__":
    main()
