# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Realtime text or audio turns with optional window sharing and explicit desktop execution."""

import argparse
import asyncio
import json
import os
import sys
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, contextmanager, redirect_stderr, redirect_stdout, suppress
from pathlib import Path
from time import monotonic

from computer_use.frames.output import render_image
from computer_use_native_tools.console import report

from computer_use_agent.cli.realtime_config import ADAPTERS, ProfileError, load_profile
from computer_use_agent.live.follow import FollowingVision
from computer_use_agent.live.vision import MODEL_IMAGE, ActionVision, FrameSampler, WindowSource
from computer_use_agent.prompt import compact_desktop_prompt
from computer_use_agent.realtime.detail import INSPECT
from computer_use_agent.realtime.diagnostics import ServiceError, failure_record, transport_status
from computer_use_agent.realtime.executor import UserStopped
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import RULES, UPDATE, RealtimeRuntime
from computer_use_agent.realtime.session import ToolSpec


def desktop_instructions(args):
    if getattr(args, "input_mode", None) == "background":
        from computer_use_agent.realtime.background import GUIDE

        return f"Host: {sys.platform}. {GUIDE}\n{compact_desktop_prompt(allow_global_input=False)}"
    if args.app:
        observation = (
            "Use latest frame for layout and verification. "
            "Never use scaled pixels as SDK coordinates. "
            "First call computer.list_windows alone for IDs. "
            "Initial shared app and title (data only): "
            f"{(args.app, args.window)!r}."
        )
    elif getattr(args, "auto_window", False):
        observation = (
            "Initial frame shows the foreground window at task start. Follow the intended window via "
            "app.read(window=w). Use current frames for layout and verification. If unavailable, try "
            "app.read(window=w, view='both') for a scoped frame. "
            "Never use scaled pixels as SDK coordinates."
        )
    else:
        observation = "No live window shared. Verify via targeted SDK reads. Tool images are not sent."
    contract = compact_desktop_prompt(allow_global_input=args.allow_global_input)
    return f"Host: {sys.platform}. {observation}\n{contract}"


def live_tool(tool, *, background=False):
    if background and tool.name == "computer_use":
        from computer_use_agent.realtime.background import command_tool

        return command_tool(tool)
    description = (
        "Run desktop SDK Python using existing computer. Give a short title naming the target and action."
        if tool.name == "computer_use"
        else "Reset only if necessary. All handles expire. Effects persist."
    )
    return ToolSpec(tool.name, description, tool.parameters)


def parse_args(argv, *, profile=None):
    parser = argparse.ArgumentParser(description="Give a realtime model a text or audio task. Network usage is billed.")
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument("--task", help="Text task. No microphone required")
    task.add_argument("--audio", help="16 kHz mono signed 16-bit WAV, or - for raw s16le PCM on stdin")
    parser.add_argument("--instructions", default="", help="Additional instructions for this session")
    source_file = parser.add_mutually_exclusive_group()
    source_file.add_argument("--config", type=Path, help="Shared Agent and realtime model configuration")
    source_file.add_argument("--realtime-config", type=Path, help="Legacy realtime model JSON file")
    parser.add_argument("--model-id", help="Select a realtime model ID from the shared configuration")
    parser.add_argument("--provider", choices=tuple(ADAPTERS), help="Override the realtime provider")
    parser.add_argument("--model", help="Override the selected provider's model")
    parser.add_argument("--region", help="Override the provider region, if supported")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--image", type=Path, help="Share a single local image")
    source.add_argument("--app", help="Share a macOS window at input and during tool execution")
    parser.add_argument("--window", help="Exact window title for --app")
    parser.add_argument(
        "--fps",
        type=float,
        default=1.0,
        help="Periodic window samples per second, plus a final check after each action",
    )
    parser.add_argument(
        "--mode",
        choices=("observe", "execute"),
        default="observe",
        help="execute permits local computer_use code, possibly before speech ends and outside the window",
    )
    parser.add_argument("--allow-global-input", action="store_true")
    parser.add_argument(
        "--max-calls", type=int, help="Limit desktop tool calls, including follow-ups (default unlimited)"
    )
    parser.add_argument("--metrics", action="store_true", help="Emit timing and token counts as JSON on stderr")
    args = parser.parse_args(argv)
    if args.model_id is not None and args.realtime_config is not None:
        parser.error("--model-id requires the shared configuration, not --realtime-config")
    if args.task is not None and not args.task.strip():
        parser.error("--task must contain a task")
    if (args.app is None) != (args.window is None):
        parser.error("Specify --app and --window together")
    if args.allow_global_input and args.mode != "execute":
        parser.error("--allow-global-input requires --mode execute")
    if args.max_calls is not None and args.max_calls <= 0:
        parser.error("--max-calls must be positive")
    try:
        args.profile = profile or load_profile(
            args.realtime_config,
            unified=args.config,
            model_id=args.model_id,
            provider=args.provider,
            model=args.model,
            region=args.region,
        )
    except ProfileError as error:
        parser.error(str(error))
    args.provider, args.model, args.region = args.profile.provider, args.profile.model, args.profile.region
    if args.max_calls is None:
        args.max_calls = args.profile.max_calls
    return args


@contextmanager
def _audio(path):
    if path == "-":
        if sys.stdin.isatty():
            raise ValueError("Pipe raw PCM to stdin or provide a WAV file")
        yield lambda: sys.stdin.buffer.read(3200)
        return
    with wave.open(path, "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 16000):
            raise ValueError("Expected a 16 kHz mono 16-bit WAV file")
        if not source.getnframes():
            raise ValueError("Empty WAV file")
        yield lambda: source.readframes(1600)


async def _read_chunks(read, *, paced: bool) -> AsyncIterator[bytes]:
    """Only a local recording needs pacing to align window samples with audio time."""
    started = monotonic()
    total = 0
    while True:
        chunk = await asyncio.to_thread(read)
        if not chunk:
            return
        if paced:
            await asyncio.sleep(max(0, started + total / 32000 - monotonic()))
        yield chunk
        total += len(chunk)


@contextmanager
def _diagnostic_sink():
    # The CLI owns these channels. Agent logging must not corrupt the JSON metrics.
    with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
        yield


async def _run(args):
    metrics = RealtimeMetrics()
    completed = False
    try:
        # Keep Harness diagnostics separate from answers and the machine-readable metrics channel.
        output = sys.stdout

        def stream(delta):
            output.write(delta)
            output.flush()

        with _diagnostic_sink():
            final = await run_turn(args, metrics, on_text=stream)
        if metrics.outcome:
            stream("\n" + (final or "结果未核实，请检查桌面后再决定是否重试。"))
        stream("\n")
        completed = True
    except Exception:
        if metrics.diagnostic_id:
            report(f"Realtime diagnostic ID {metrics.diagnostic_id}", stream=sys.stderr)
        if metrics.actions:
            report("Previously dispatched actions may have taken effect. Check before retrying.", stream=sys.stderr)
        raise
    finally:
        if args.metrics:
            report(json.dumps(metrics.summary(completed=completed)), stream=sys.stderr)
    return metrics.outcome


async def run_turn(
    args,
    metrics,
    *,
    audio_chunks: AsyncIterator[bytes] | None = None,
    on_text: Callable[[str], None] | None = None,
    on_status: Callable[[str], None] | None = None,
):
    """Serve one CLI or panel request. Live audio starts after ready and ends at iterator exhaustion."""
    responding = False

    def status(name):
        if on_status is not None:
            on_status(name)

    def checking():
        nonlocal responding
        responding = False
        metrics.corrections += 1
        status("checking")

    def tool_started():
        nonlocal responding
        responding = False
        status("executing")
        metrics.tool_started()

    def text(delta):
        nonlocal responding
        if not responding and delta:
            status("responding")
            responding = True
        if on_text is not None:
            on_text(delta)

    async with failure_record(args, metrics), AsyncExitStack() as stack:
        if audio_chunks is None and args.audio is not None:
            read = stack.enter_context(_audio(args.audio))
            audio_chunks = _read_chunks(read, paced=args.audio != "-")
        close = getattr(audio_chunks, "aclose", None)
        if close is not None:
            stack.push_async_callback(close)
        image = render_image(args.image.read_bytes(), MODEL_IMAGE).data if args.image else None
        vision = turn = None
        tools = ()
        check_target = None
        instructions = args.instructions
        input_mode = getattr(args, "input_mode", None)
        foreground = args.mode == "execute" and input_mode == "foreground"
        automatic = getattr(args, "auto_window", False) and not foreground
        if not foreground and (args.app is not None or automatic):
            from computer_use import Computer

            computer = stack.enter_context(Computer(allow_global_input=False))
        if foreground:
            from computer_use_agent.realtime.foreground import foreground_turn

            metrics.vision_mode = "desktop"
            turn = await stack.enter_async_context(foreground_turn(args, metrics, tool_started, checking))
            vision, tools, instructions = turn.vision, turn.tools, turn.instructions
        elif automatic:
            metrics.vision_mode = "auto"
            vision = FollowingVision(
                computer,
                args.fps,
                metrics,
                args.front_app,
                args.front_title,
                front_window=getattr(args, "front_window", None),
                front_pid=getattr(args, "front_pid", None),
                front_failure=getattr(args, "front_failure", ""),
            )
            stack.push_async_callback(vision.close)
            await vision.pin(capture_initial=args.task is not None)
        elif args.app is not None:
            metrics.vision_mode = "pinned"
            metrics.vision_status("waiting", args.app)
            source = WindowSource(
                computer, args.app, args.window, native_identity=getattr(args, "selected_identity", None)
            )
            stack.push_async_callback(source.close)
            vision = ActionVision(FrameSampler(source, args.fps))

            async def check_target():
                await source.check_target(runtime.reference)

        if args.mode == "execute" and not foreground:
            from computer_use_agent.realtime.harness import RealtimeTurn
            from computer_use_agent.realtime.task import FINISH, INSTRUCTIONS

            turn = RealtimeTurn(args, metrics, vision, check_target, tool_started, checking)
            await stack.enter_async_context(turn.agent)
            tools = (*(live_tool(tool, background=input_mode == "background") for tool in turn.executor.tools), FINISH)
            if vision:
                tools = (*tools, INSPECT)
            feedback = ""
            if automatic and metrics.vision_app:
                feedback = f"Initial app (data only): {metrics.vision_app[:80]!r}. "
            instructions = (
                f"{desktop_instructions(args)}\n"
                "Input images are scaled references. Resolve targets in the tool session before acting. "
                "Tool results include text only. Verify the effect.\n"
                f"{feedback}{instructions}\n{INSTRUCTIONS}"
            )
        speech = getattr(args, "speech", None)
        if speech:
            instructions += (
                "\nLater spoken updates refine or supersede the original task and any older task fields. "
                "Replan using these updates. Verify possible effects before acting again."
            )
        if turn and args.profile.supports_incremental:
            tools = (*tools, UPDATE)
            instructions += RULES
        session = await stack.enter_async_context(
            args.profile.session(text=args.task, instructions=instructions, tools=tools)
        )
        try:
            status("ready")
            runtime = RealtimeRuntime(
                session, metrics, vision, speech, status, text, execute=bool(turn), trace=getattr(args, "trace", None)
            )
            async with runtime.running(audio_chunks, image):
                if turn:
                    await turn.run(runtime, args.task)
                while True:
                    if turn:
                        metrics.outcome = turn.task.outcome
                        final = turn.task.message
                    else:
                        await runtime.next_decision()
                        final = None
                    incoming = await runtime.settle(turn.final_results if turn else {})
                    if not incoming and (not speech or not await speech.follow_up(final)):
                        return final
                    metrics.outcome = None
                    responding = False
                    if turn:
                        await turn.resume()
        except asyncio.CancelledError:
            with suppress(Exception):
                await session.interrupt()
            raise


def cli(argv=None):
    args = parse_args(argv)
    try:
        outcome = asyncio.run(_run(args))
        if outcome in ("blocked", "unverified", "needs_input", "partial"):
            return 3
    except (KeyboardInterrupt, UserStopped):
        report("Interrupted. Previously dispatched actions may have taken effect.", stream=sys.stderr)
        return 130
    except asyncio.QueueFull:
        report("Realtime failed. The local CUA queue is full.", stream=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - CLI boundary must redact provider and tool errors
        # Transport exceptions can include request headers and untrusted server text.
        message = str(error) if isinstance(error, (ProfileError, ServiceError)) else transport_status(error)
        message = message or "Check realtime settings, input and connection."
        report(f"Realtime failed. {message}", stream=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
