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

from computer_use_native_tools.console import report

from computer_use_agent.cli.realtime_config import ADAPTERS, ProfileError, load_profile
from computer_use_agent.realtime import run_response
from computer_use_agent.realtime.context import desktop_instructions, live_tool
from computer_use_agent.realtime.detail import INSPECT
from computer_use_agent.realtime.diagnostics import ServiceError, failure_record, transport_status
from computer_use_agent.realtime.executor import UserStopped
from computer_use_agent.realtime.follow import FollowingVision
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import RULES, UPDATE, RealtimeRuntime
from computer_use_agent.realtime.vision import ActionVision, FrameSampler, WindowSource, encode_jpeg


def parse_args(argv, *, profile=None):
    parser = argparse.ArgumentParser(description="Give a realtime model a text or audio task. Network usage is billed.")
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument("--task", help="Text task. No microphone required")
    task.add_argument("--audio", help="16 kHz mono signed 16-bit WAV, or - for raw s16le PCM on stdin")
    parser.add_argument("--interaction-mode", choices=("manual", "continuous", "incremental"))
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
        help="execute permits the model to run local computer_use code, including outside the window",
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
    args.interaction_mode = args.interaction_mode or args.profile.interaction_mode
    if args.interaction_mode != "manual" and args.provider != "dashscope":
        parser.error("continuous and incremental require DashScope")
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


async def _stream(session, chunks, *, image, vision, metrics):
    """The SDK captures on demand. Never enqueue a backlog of old window images."""

    async def submit_frame(first):
        if image and first:
            await session.push_frame(image)
            metrics.frame_sent(source="static")
        if vision:
            frame = await vision.sampler.sample(force=first)
            if frame:
                await session.push_frame(frame.jpeg)
                vision.submitted(frame)

    if chunks is None:
        await submit_frame(True)
        return
    first = True
    async for chunk in chunks:
        await session.push_audio(chunk)
        await submit_frame(first)
        first = False
    if first:
        raise ValueError("No audio received")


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
            paced = bool((args.app or args.interaction_mode != "manual") and args.audio != "-")
            audio_chunks = _read_chunks(read, paced=paced)
        close = getattr(audio_chunks, "aclose", None)
        if close is not None:
            stack.push_async_callback(close)
        image = encode_jpeg(args.image.read_bytes()) if args.image else None
        streaming = args.interaction_mode != "manual"
        runtime = None
        vision = turn = None
        tools = ()
        check_target = None
        instructions = args.instructions
        automatic = getattr(args, "auto_window", False)
        if args.app is not None or automatic:
            from computer_use import Computer

            computer = stack.enter_context(Computer(allow_global_input=False))
        if automatic:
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
            await vision.pin(capture_initial=args.task is not None)
        elif args.app is not None:
            metrics.vision_mode = "pinned"
            metrics.vision_status("waiting", args.app)
            source = WindowSource(computer, args.app, args.window)
            vision = ActionVision(FrameSampler(source, args.fps), on_sent=metrics.frame_sent)

            async def check_target():
                await source.check_target(runtime.reference if runtime else vision.reference)

        if args.mode == "execute":
            from computer_use_agent.realtime.harness import RealtimeTurn
            from computer_use_agent.realtime.task import FINISH, INSTRUCTIONS

            turn = RealtimeTurn(args, metrics, vision, check_target, tool_started, checking, text)
            await stack.enter_async_context(turn.agent)
            desktop_tools = turn.executor.tools
            tools = (*map(live_tool, desktop_tools), FINISH, UPDATE) if streaming else (*desktop_tools, FINISH)
            if streaming and vision:
                tools = (*tools, INSPECT)
            feedback = (
                "Window changes captured during tools follow the tool results in order. "
                "A single action can produce multiple images. Check the latest one against the tool result. "
                if vision and not streaming
                else ""
            )
            if automatic and metrics.vision_app:
                feedback += f"Initial app (data only): {metrics.vision_app[:80]!r}. "
            instructions = (
                f"{desktop_instructions(args) if streaming else turn.agent.toolkit.system_prompt}\n"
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
        if streaming and turn:
            instructions += RULES
        session = await stack.enter_async_context(
            args.profile.session(text=args.task, instructions=instructions, tools=tools)
        )
        try:
            status("ready")
            if streaming:
                runtime = RealtimeRuntime(
                    session, args.interaction_mode, metrics, vision, speech, status, text, execute=bool(turn)
                )
                async with runtime.running(audio_chunks, image):
                    if turn:
                        await turn.run(runtime, args.task)
                        while True:
                            metrics.outcome = turn.task.outcome
                            incoming = await runtime.settle(turn.final_results)
                            if not incoming and (not speech or not await speech.follow_up(turn.task.message)):
                                return turn.task.message
                            metrics.outcome = None
                            responding = False
                            await turn.resume()
                    while True:
                        await runtime.next_decision()
                        incoming = await runtime.settle({})
                        if not incoming and (not speech or not await speech.follow_up(None)):
                            return None
                        responding = False
            await _stream(session, audio_chunks, metrics=metrics, image=image, vision=vision)
            status("thinking")
            metrics.commit_started()
            await session.commit()
            if turn:
                await turn.run(session, args.task)
                metrics.outcome = turn.task.outcome
                while speech and await speech.follow_up(turn.task.message):
                    metrics.outcome = None
                    responding = False
                    await turn.resume()
                    metrics.outcome = turn.task.outcome
                return turn.task.message
            while True:
                await run_response(session, on_text=text, on_response=metrics.record)
                if not speech or not await speech.follow_up(None):
                    break
                responding = False
                await session.submit_results({}, speech=speech.take())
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
    except Exception as error:  # noqa: BLE001 - CLI boundary must redact provider and tool errors
        # Transport exceptions can include request headers and untrusted server text.
        message = str(error) if isinstance(error, (ProfileError, ServiceError)) else transport_status(error)
        message = message or "Check realtime settings, input and connection."
        report(f"Realtime failed. {message}", stream=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
