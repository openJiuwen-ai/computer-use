# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One macOS smoke trial per fixture and arm. Run from the checkout with an empty results directory.

.venv/bin/python tests/manual/live/short_commands_ab.py /private/tmp/cua-abc --config <model.yaml>

A uses Python MCP, B buffers the command stream, C executes complete commands as they arrive.
Use --deep for the paired C (OrdinaryAgent) and D (DeepAgent) streaming comparison.
Add --warm to load both agent modules before timing, as in an already running panel.
Times include Agent setup through the answer, excluding fixture setup and independent verification.
"""

import argparse
import ast
import asyncio
import hashlib
import json
import logging
import multiprocessing
import os
import re
import sys
import time
import traceback
from contextlib import aclosing, asynccontextmanager, contextmanager, redirect_stderr, redirect_stdout
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import run_pairs
from compare import TASKS, verify
from computer_use import Computer
from computer_use.errors import ComputerUseError
from computer_use.session.results import display_read_results
from computer_use.session.window_catalogue import native_window_identity
from computer_use.short_commands import Parser
from lab import APP_NAME, browser
from short_commands_lab import LabComputer, native_receipts

SCHEDULE = (("cars", "A"), ("cars", "B"), ("cars", "C"), ("studio", "B"), ("studio", "C"), ("studio", "A"))
DEEP_SCHEDULE = (("cars", "C"), ("cars", "D"), ("studio", "D"), ("studio", "C"))
METRICS = (
    "seconds",
    "first_native_receipt_seconds",
    "input_tokens",
    "output_tokens",
    "calls",
    "native_dispatches",
    "sdk_starts_before_last_delta",
    "dispatches_before_last_delta",
    "recoveries",
    "tool_errors",
)
_PUBLIC_UI = APP_NAME + "".join(
    Path(__file__).with_name(file).read_text(encoding="utf-8") for file in ("studio.html", "cars.html")
)


def selection(only, *, schedule=SCHEDULE):
    if only is None:
        return schedule
    chosen = tuple((case, arm) for case, arm in schedule if f"{case}-{arm}" in only)
    if not chosen or len(chosen) != len(only):
        raise ValueError("Unknown or repeated trial in --only")
    return chosen


def _failure(stage, exc):
    # Never render the exception, source line, absolute paths or locals.
    stack = [
        {"file": Path(frame.f_code.co_filename).name, "function": frame.f_code.co_name, "line": line}
        for frame, line in traceback.walk_tb(exc.__traceback__)
    ]
    return {"stage": stage, "error": type(exc).__name__, "stack": stack}


def _commands(text):
    """Keep fixture selectors and punctuation, never freeform answers, URLs or text payloads."""
    parser = Parser()
    try:
        actions = [*parser.feed(text), *parser.finish()]
    except ValueError:
        return "<invalid>"
    if "<" in text or any(
        c.op not in {"click", "open", "read", "observe", "finish", "windows", "apps"} for c in actions
    ):
        return "|".join(c.op for c in actions)
    return re.sub(r'"(?:[^"\\]|\\.)*"', lambda m: m[0] if json.loads(m[0]) in _PUBLIC_UI else '"…"', text)


def _methods(code):
    """The Python baseline can include comments and arbitrary strings. Keep SDK method names only."""
    try:
        nodes = ast.walk(ast.parse(code))
    except (SyntaxError, ValueError, RecursionError):
        return []
    names = {"list_apps", "list_windows", "app", "read", "click", "element", "point", "scroll", "press_key"}
    return [
        n.func.attr
        for n in nodes
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in names
    ]


def compare(rows, *, schedule=SCHEDULE):
    """Never pool different tasks or compare incomplete or failed trials."""
    trials = {}
    arms = {arm: {"attempts": 0, "passed": 0, "failed": []} for _, arm in schedule}
    common, mismatched, incomplete = {}, [], []
    for row in rows:
        case, arm = row["case"], row["arm"]
        if (case, arm) not in schedule or arm in trials.setdefault(case, {}):
            raise ValueError("Unexpected or duplicate trial")
        trials[case][arm] = row
        arms[arm]["attempts"] += 1
        if row["ok"]:
            arms[arm]["passed"] += 1
        else:
            arms[arm]["failed"].append(case)
    for case in ("cars", "studio"):
        group = trials.get(case, {})
        if len(group) != len(arms):
            incomplete.append(case)
        elif any(len({r.get(key) for r in group.values()}) > 1 for key in ("model", "query_hash")):
            mismatched.append(case)
        elif all(r["ok"] and r.get("model") and r.get("query_hash") for r in group.values()):
            common[case] = {arm: {k: group[arm].get(k) for k in METRICS} for arm in arms}
    return {"arms": arms, "common": common, "incomplete": incomplete, "mismatched": mismatched}


class Trace(run_pairs.Trace):
    def __init__(self):
        super().__init__()
        self.start_ns = time.monotonic_ns()
        self.events = []
        self.commands = []
        self.deltas = []

    def event(self, kind, data):
        if kind != "short_command":
            super().event(kind, data)
            if kind == "tool_call" and data.get("name") == "computer_use":
                self.tools[-1]["methods"] = _methods(data.get("arguments", {}).get("code", ""))
            if kind in ("tool_error", "tool_cancelled") and self.tools:
                self.tools[-1].update(error=True, error_event=kind)
            if kind == "tool_result" and self.tools and self.tools[-1].get("error"):
                self.tools[-1]["error_event"] = kind
                meta = ((data.get("result") or {}).get("_meta") or {}).get("computer-use") or {}
                self.tools[-1]["codes"] = [r["code"] for r in meta.get("receipts", []) if r.get("code")]
            return
        phase = data["phase"]
        if phase == "generation_start":
            self.deltas.clear()
        if phase == "delta" and "text" in data:
            self.deltas.append(data["text"])
        if phase == "generation_end" and self.deltas:
            self.commands.append("".join(self.deltas))
            self.deltas.clear()
        if phase in ("generation_start", "delta", "generation_end", "ready", "sdk_start", "sdk_end"):
            event = {"phase": phase, "seconds": (data["at_ns"] - self.start_ns) / 1e9}
            if phase in ("ready", "sdk_start", "sdk_end"):
                event["op"] = data.get("op")
            self.events.append(event)

    def metrics(self, path):
        times = [(int(t) - self.start_ns) / 1e9 for t in path.read_text().splitlines()] if path.exists() else []
        # A generation can finish well after its last text delta. Only count receipts followed
        # by more generated text within this same turn, never by text from the next turn.
        generations = []
        start = first = last = None
        for event in self.events:
            if event["phase"] == "generation_start":
                start = event["seconds"]
                first = last = None
            if event["phase"] == "delta":
                last = event["seconds"]
                if first is None:
                    first = last
            elif event["phase"] == "generation_end":
                generations.append({"start": start, "first_delta": first, "last_delta": last, "end": event["seconds"]})
                first = last = None
        intervals = [(g["first_delta"], g["last_delta"]) for g in generations if g["first_delta"] is not None]
        overlap = sum(any(start <= stamp < end for start, end in intervals) for stamp in times)
        starts = [e["seconds"] for e in self.events if e["phase"] == "sdk_start" and e["op"] != "observe"]
        return dict(
            run_pairs.usage(self.calls),
            requests=self.calls,
            generations=generations,
            commands=[_commands(text) for text in self.commands],
            events=self.events,
            tools=self.tools,
            tool_errors=sum(bool(t.get("error")) for t in self.tools),
            recoveries=self.recovery,
            native_dispatches=len(times),
            sdk_starts_before_last_delta=sum(any(a <= stamp < b for a, b in intervals) for stamp in starts),
            native_receipt_seconds=times,
            first_native_receipt_seconds=times[0] if times else None,
            dispatches_before_last_delta=overlap if intervals else None,
        )


def timed_stream(model, trace):
    """Observe the baseline's actual model stream, without reading or changing its payload."""
    original = model.stream

    def mark(phase):
        trace.event("short_command", {"phase": phase, "at_ns": time.monotonic_ns()})

    async def stream(*args, **kwargs):
        mark("generation_start")
        async with aclosing(original(*args, **kwargs)) as chunks:
            async for chunk in chunks:
                tools = getattr(chunk, "tool_calls", None) or ()
                if getattr(chunk, "content", None) or any(call.name or call.arguments for call in tools):
                    mark("delta")
                yield chunk
        mark("generation_end")

    return patch.object(model, "stream", stream)


@contextmanager
def scoped_scripts(connection, identity, path):
    """Apply the same SDK binding in the stock MCP worker. Not a sandbox for adversarial Python."""
    from mcp.types import CallToolResult, TextContent

    from computer_use_agent.script_policy import SDKScriptPolicy

    call = connection.call
    policy = SDKScriptPolicy()
    preamble = (
        "import sys as _sys\n"
        f"_sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
        "try:\n"
        "    from short_commands_lab import bind_worker as _bind_worker\n"
        "finally:\n"
        "    _sys.path.pop(0)\n"
        "    del _sys\n"
        f"computer = _bind_worker(computer, {identity!r}, {str(path)!r})\n"
        "del _bind_worker\n"
    )

    async def guarded(name, arguments, **options):
        if name == "computer_use_reset":
            return await call(name, {}, **options)
        code = arguments.get("code")
        if name != "computer_use" or not isinstance(code, str) or policy.check(code):
            text = "Not dispatched. Use only the pre-bound computer and the Use Case window."
            return CallToolResult(isError=True, content=[TextContent(type="text", text=text)])
        return await call(name, dict(arguments, code=preamble + code), **options)

    with patch.object(connection, "call", guarded):
        yield


def _window(verifier, initial=None):
    """Only initial discovery needs a complete catalogue. Later reads require the pinned native ID."""
    identity = native_window_identity(initial) if initial is not None else None
    if initial is not None and identity is None:
        raise PermissionError("Missing verification target identity")
    deadline = time.monotonic() + 4
    while True:
        try:
            catalogue = verifier.list_windows(app_name=APP_NAME)
        except ComputerUseError:
            if time.monotonic() >= deadline:
                raise
        else:
            if identity is None:
                if not catalogue.stop_reasons and len(catalogue.windows) == 1:
                    window = catalogue.windows[0]
                    if window.title == APP_NAME and native_window_identity(window) is not None:
                        return window
            else:
                for window in catalogue.windows:
                    if native_window_identity(window) == identity:
                        return window
                if not catalogue.stop_reasons:
                    if catalogue.windows:
                        raise PermissionError("Verification target changed")
                    # An occluded window can leave the visible catalogue. Read
                    # the same SDK binding afresh; a stale binding must fail.
                    return initial
        if time.monotonic() >= deadline:
            raise PermissionError("Use Case window unavailable")
        time.sleep(0.1)


def _read_tree(verifier, initial):
    current = _window(verifier, initial)
    return verifier.app(current.app_id).read(window=current.window_ref, view="tree", full=True).text


@contextmanager
def fixture(case):
    if case not in ("cars", "studio"):
        raise ValueError(case)
    with Computer(allow_global_input=False) as verifier, display_read_results(lambda *_: None), browser(case):
        target = _window(verifier)
        identity = native_window_identity(target)
        if identity is None:
            raise RuntimeError("Cannot confirm the native identity of Use Case")

        def check(answer):
            tree = _read_tree(verifier, target)
            if "Tree: unavailable" in tree:
                raise RuntimeError("Independent UI tree unavailable")
            return verify(case=case, tree=tree, answer=answer)

        yield identity, check


@asynccontextmanager
async def agent_for(arm, model, config, identity, trace, path, timeout):
    if arm == "A":
        from computer_use_agent import create_agent

        with timed_stream(model, trace):
            async with create_agent(model, config=config, on_event=trace.event, completion_timeout=timeout) as agent:
                with scoped_scripts(agent.toolkit.connection, identity, path):
                    yield agent
    else:
        if arm == "D":
            from computer_use_agent.short_deep import DeepCommandAgent as Agent
        else:
            from computer_use_agent.ordinary import OrdinaryAgent as Agent

        with Computer(allow_global_input=False) as computer, native_receipts(path):
            lab = LabComputer(computer, identity)
            async with Agent(
                model,
                config=config,
                on_event=trace.event,
                buffered=arm == "B",
                computer=lab,
                app=APP_NAME,
                window=lab.window,
                view="tree",
                completion_timeout=timeout,
            ) as agent:
                yield agent


async def trial(row, query, settings, directory, identity, timeout):
    from computer_use_agent.cli.live import Session, build

    scoped = dict(
        settings,
        allow_global_input=False,
        input_mode="default",
        mcp=None,
        browser=False,
        check_desktop=False,
        continuous_observation=False,
        routing={"enabled": False},
    )
    model, config = build(scoped, workspace=directory)
    path = directory / "native.jsonl"
    trace = Trace()
    try:
        with run_pairs.measure_requests(trace.calls):
            async with (
                asyncio.timeout(timeout),
                agent_for(
                    row["arm"], model, config, identity, trace, path, settings.get("model_timeout", 600)
                ) as agent,
            ):
                answer = await Session(agent, lambda *_: None).run(query)
                row["seconds"] = (time.monotonic_ns() - trace.start_ns) / 1e9
                return answer
    finally:
        row.setdefault("seconds", (time.monotonic_ns() - trace.start_ns) / 1e9)
        row.update(trace.metrics(path))


def run_one(case, arm, results, settings, timeout, *, warm=False):
    if (case, arm) not in SCHEDULE + DEEP_SCHEDULE:
        raise ValueError("Unsupported trial")
    directory = results / f"{case}-{arm}"
    directory.mkdir(exist_ok=False)
    query = f"仅在 {APP_NAME} 应用的 {APP_NAME} 窗口中完成以下任务。" + TASKS[case]
    row = {
        "case": case,
        "arm": arm,
        "pid": os.getpid(),
        "ok": False,
        "model": settings["model"],
        "query_hash": hashlib.sha256(query.encode()).hexdigest(),
    }
    stage = "fixture"
    try:
        if warm:
            started = time.monotonic()
            import_module("computer_use_agent.ordinary")
            import_module("computer_use_agent.short_deep")
            row["excluded_import_seconds"] = time.monotonic() - started
        with fixture(case) as (identity, check):
            stage = "agent"
            answer = ""
            try:
                answer = asyncio.run(trial(row, query, settings, directory, identity, timeout))
            except Exception as exc:  # noqa: BLE001 - keep the failed attempt and independently examine partial effects
                row.update(_failure(stage, exc))
            (directory / "attempt.json").write_text(json.dumps(row))
            stage = "verification"
            started = time.monotonic()
            row["checks"] = check(answer)
            row["verification_seconds"] = time.monotonic() - started
            stage = "cleanup"
        row["ok"] = all(row["checks"].values()) and "error" not in row
    except Exception as exc:  # noqa: BLE001 - never persist exception bodies containing provider or fixture data
        if "error" in row:
            row[f"{stage}_failure"] = _failure(stage, exc)
        else:
            row.update(_failure(stage, exc))
    return _record(results, directory, row)


def _record(results, directory, row):
    (directory / "result.json").write_text(json.dumps(row))
    with (results / "results.jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(row) + "\n")
    return row


def _worker(case, arm, results, config, timeout, warm):
    """Resolve the model only here. No credentials or model state cross the process boundary."""
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        try:
            from computer_use_agent.cli.live import settings_for

            settings = settings_for(SimpleNamespace(config=config))
        except Exception as exc:  # noqa: BLE001 - retain configuration failures without leaking values
            directory = results / f"{case}-{arm}"
            directory.mkdir(exist_ok=False)
            row = {"case": case, "arm": arm, "pid": os.getpid(), "ok": False, **_failure("configuration", exc)}
            _record(results, directory, row)
            return
        run_one(case, arm, results, settings, timeout, warm=warm)


def _spawn(target, *args):
    process = multiprocessing.get_context("spawn").Process(target=target, args=args)
    process.start()
    process.join()
    code = process.exitcode
    process.close()
    return code


def isolated(case, arm, results, config, timeout, *, warm=False):
    directory = results / f"{case}-{arm}"
    if directory.exists():
        raise FileExistsError(directory)
    code = _spawn(_worker, case, arm, results, config, timeout, warm)
    path = directory / "result.json"
    if path.is_file():
        return json.loads(path.read_text())
    # A killed worker can leave an attempt and no independent verification. Never replay it.
    directory.mkdir(exist_ok=True)
    row = {"case": case, "arm": arm, "ok": False, "stage": "worker", "error": "WorkerExit", "exitcode": code}
    return _record(results, directory, row)


async def _probe(arm, identity, trace, path):
    from computer_use_agent import AgentConfig, RoutingConfig
    from computer_use_agent.cli.live import Session
    from computer_use_agent.connection import McpConnection

    config = AgentConfig(allow_global_input=False, routing=RoutingConfig(enabled=False), max_iterations=3)
    if arm == "A":
        connection = McpConnection(config.mcp_config())
        try:
            with scoped_scripts(connection, identity, path):
                for code in ('app = computer.app("Use Case"); app.read()', 'app.element("预览作品").click()'):
                    result = await connection.call("computer_use", {"code": code, "title": "Use Case"})
                    if result.isError:
                        raise RuntimeError([block.text[-600:] for block in result.content if block.type == "text"])
        finally:
            await connection.close()
        return
    replies = iter(["read", 'click["预览作品"]', "done"])

    async def stream(**_):
        yield SimpleNamespace(content=next(replies))

    async with agent_for(arm, SimpleNamespace(stream=stream), config, identity, trace, path, 15) as agent:
        await Session(agent, lambda *_: None).run("仅操作 Use Case")


def _output_logger():
    output = logging.getLogger(f"{__name__}.report")
    output.setLevel(logging.INFO)
    output.propagate = False
    output.handlers.clear()
    output.addHandler(logging.StreamHandler(sys.stdout))
    return output


def preflight(root, arm):
    """Only local fixed input. No access to model settings, credentials or cars data."""
    path = root / f"{arm}.jsonl"
    with Computer(allow_global_input=False) as verifier, display_read_results(lambda *_: None), browser("studio"):
        target = _window(verifier)
        trace = Trace()
        asyncio.run(asyncio.wait_for(_probe(arm, native_window_identity(target), trace, path), 30))
        metrics = trace.metrics(path)
        state = "退出预览" in _read_tree(verifier, target)
        (root / f"{arm}.json").write_text(json.dumps(metrics))
        _output_logger().info("%s state=%s native_dispatches=%s", arm, state, metrics["native_dispatches"])
        if not state or metrics["native_dispatches"] != 1:
            raise RuntimeError(f"{arm} isolated preflight failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--deep", action="store_true", help="Compare direct and DeepAgent short commands (C/D)")
    parser.add_argument("--warm", action="store_true", help="Exclude and report imports for both streaming agents")
    parser.add_argument("--timeout", type=float, default=150)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument(
        "--only", nargs="+", metavar="CASE-ARM", help="Run a subset in schedule order, e.g. cars-B studio-C"
    )
    args = parser.parse_args()
    if args.warm and not args.deep:
        parser.error("--warm requires --deep")
    try:
        full_schedule = DEEP_SCHEDULE if args.deep else SCHEDULE
        schedule = selection(args.only, schedule=full_schedule)
    except ValueError as exc:
        parser.error(str(exc))
    run_pairs._require_checkout()
    root = args.results.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[3]):
        parser.error("Use an empty results directory outside the checkout")
    os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        parser.error("Refusing to overwrite or repeat a previous attempt")
    if args.preflight:
        for arm in dict.fromkeys(arm for _, arm in full_schedule):
            if _spawn(preflight, root, arm):
                parser.exit(1, f"{arm} isolated preflight failed\n")
        return
    rows = []
    output = _output_logger()
    for case, arm in schedule:
        row = isolated(case, arm, root, args.config, args.timeout, warm=args.warm)
        rows.append(row)
        summary = compare(rows, schedule=full_schedule)
        (root / "summary.json").write_text(json.dumps(summary, indent=2))
        output.info("%s", json.dumps({k: v for k, v in row.items() if k not in {"events", "tools", "requests"}}))


if __name__ == "__main__":
    main()
