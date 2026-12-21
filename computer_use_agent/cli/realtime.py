# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Manual audio turns with optional window sharing and explicit desktop execution."""

import argparse
import asyncio
import json
import os
import sys
import wave
from contextlib import AsyncExitStack, contextmanager, suppress
from pathlib import Path
from time import monotonic

from computer_use_agent.realtime import DashScopeRealtime, run_response
from computer_use_agent.realtime.dashscope_realtime import DEFAULT_MODEL
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.vision import FrameSampler, WindowSource, encode_jpeg


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Stream one audio turn to DashScope Realtime. Network usage is billed."
    )
    parser.add_argument("--audio", required=True, help="16 kHz mono signed 16-bit WAV, or - for raw s16le PCM on stdin")
    parser.add_argument("--instructions", default="", help="Additional instructions for this session")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--region", choices=("cn-beijing", "ap-southeast-1"), default="cn-beijing")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--image", type=Path, help="Share a single local image")
    source.add_argument("--app", help="Share a macOS application window while sending audio")
    parser.add_argument("--window", help="Exact window title for --app")
    parser.add_argument("--fps", type=float, default=1.0, help="Maximum window samples per second")
    parser.add_argument(
        "--mode",
        choices=("observe", "execute"),
        default="observe",
        help="execute permits the model to run local computer_use code, including outside the window",
    )
    parser.add_argument("--allow-global-input", action="store_true")
    parser.add_argument("--max-calls", type=int, default=40)
    parser.add_argument("--metrics", action="store_true", help="Emit timing and token counts as JSON on stderr")
    args = parser.parse_args(argv)
    if (args.app is None) != (args.window is None):
        parser.error("Specify --app and --window together")
    if args.allow_global_input and args.mode != "execute":
        parser.error("--allow-global-input requires --mode execute")
    if args.max_calls <= 0:
        parser.error("--max-calls must be positive")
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


async def _stream(session, read, *, image, sampler, paced, metrics):
    """The SDK captures on demand. Never enqueue a backlog of old window images."""
    started = monotonic()
    total = 0
    while True:
        chunk = await asyncio.to_thread(read)
        if not chunk:
            break
        if paced:
            await asyncio.sleep(max(0, started + total / 32000 - monotonic()))
        await session.push_audio(chunk)
        if image and not total:
            await session.push_frame(image)
            metrics.frame_sent()
        if sampler:
            frame = await sampler.sample(force=not total)
            if frame:
                await session.push_frame(frame.jpeg)
                metrics.frame_sent(frame.captured_at)
        total += len(chunk)
    metrics.commit_started()
    await session.commit()


def _write(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def _desktop(allow_global):
    from computer_use_agent import AgentConfig, ComputerUseToolkit, RoutingConfig

    config = AgentConfig(allow_global_input=allow_global, routing=RoutingConfig(enabled=False))
    return ComputerUseToolkit(config)


async def _run(args):
    metrics = RealtimeMetrics()
    completed = False
    try:
        await _turn(args, metrics)
        completed = True
    finally:
        if args.metrics:
            sys.stderr.write(json.dumps(metrics.summary(completed=completed)) + "\n")


async def _turn(args, metrics):
    async with AsyncExitStack() as stack:
        read = stack.enter_context(_audio(args.audio))
        image = encode_jpeg(args.image.read_bytes()) if args.image else None
        source = sampler = executor = turn = None
        instructions = args.instructions
        if args.app is not None:
            from computer_use import Computer

            computer = stack.enter_context(Computer(allow_global_input=False))
            source = WindowSource(computer, args.app, args.window)
            sampler = FrameSampler(source, args.fps)
        if args.mode == "execute":
            from computer_use_agent.realtime.executor import DesktopExecutor

            toolkit = await stack.enter_async_context(_desktop(args.allow_global_input))
            turn = await stack.enter_async_context(toolkit.connection.activity_turn())
            executor = DesktopExecutor(
                toolkit, on_dispatch=metrics.tool_started, check_target=source.check_target if source else None
            )
            instructions = (
                f"{toolkit.system_prompt}\n"
                "Input images are scaled references. Resolve targets in the tool session before acting. "
                "Tool results include text only. Use accessibility observations and verify the effect.\n"
                f"{instructions}"
            )
        session = await stack.enter_async_context(
            DashScopeRealtime(
                workspace_id=os.environ.get("DASHSCOPE_WORKSPACE_ID", ""),
                api_key=os.environ.get("DASHSCOPE_API_KEY", ""),
                model=args.model,
                region=args.region,
                instructions=instructions,
                tools=executor.tools if executor else (),
            )
        )
        try:
            await _stream(
                session, read, metrics=metrics, image=image, sampler=sampler, paced=bool(source and args.audio != "-")
            )
            response = run_response(
                session,
                on_text=_write,
                on_response=metrics.record,
                execute=executor.execute if executor else None,
                max_calls=args.max_calls,
            )
            if turn:
                await turn.run(response)
            else:
                await response
            _write("\n")
        except asyncio.CancelledError:
            with suppress(Exception):
                await session.interrupt()
            raise


def cli(argv=None):
    args = parse_args(argv)
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        sys.stderr.write("Interrupted. Previously dispatched actions may have taken effect.\n")
        return 130
    except Exception as error:  # noqa: BLE001 - CLI boundary must redact provider and tool errors
        message = str(error)
        for key in ("DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"):
            value = os.environ.get(key)
            if value:
                message = message.replace(value, "***")
        sys.stderr.write(f"Realtime failed ({type(error).__name__}): {message}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
