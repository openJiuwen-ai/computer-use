# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Manual text or audio turns with optional window sharing and explicit desktop execution."""

import argparse
import asyncio
import json
import os
import sys
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, contextmanager, suppress
from pathlib import Path
from time import monotonic

from computer_use_agent.realtime import DashScopeRealtime, run_response
from computer_use_agent.realtime.dashscope_realtime import DEFAULT_MODEL, SILENT_CHUNK
from computer_use_agent.realtime.executor import UserStopped
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.vision import ActionVision, FrameSampler, WindowSource, encode_jpeg


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Give DashScope Realtime a text or audio task. Network usage is billed."
    )
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument("--task", help="Text task via session instructions and silent PCM. No microphone required")
    task.add_argument("--audio", help="16 kHz mono signed 16-bit WAV, or - for raw s16le PCM on stdin")
    parser.add_argument("--instructions", default="", help="Additional instructions for this session")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--region", choices=("cn-beijing", "ap-southeast-1"), default="cn-beijing")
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
    parser.add_argument("--max-calls", type=int, default=40)
    parser.add_argument("--metrics", action="store_true", help="Emit timing and token counts as JSON on stderr")
    args = parser.parse_args(argv)
    if args.task is not None and not args.task.strip():
        parser.error("--task must contain a task")
    if (args.app is None) != (args.window is None):
        parser.error("Specify --app and --window together")
    if args.allow_global_input and args.mode != "execute":
        parser.error("--allow-global-input requires --mode execute")
    if args.max_calls <= 0:
        parser.error("--max-calls must be positive")
    return args


@contextmanager
def _audio(path):
    if path is None:
        # DashScope requires audio before an image and a manual commit, even for typed tasks.
        chunks = iter((SILENT_CHUNK,))
        yield lambda: next(chunks, b"")
        return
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
    first = True
    async for chunk in chunks:
        await session.push_audio(chunk)
        if image and first:
            await session.push_frame(image)
            metrics.frame_sent()
        if vision:
            frame = await vision.sampler.sample(force=first)
            if frame:
                await session.push_frame(frame.jpeg)
                vision.submitted(frame)
        first = False
    if first:
        raise ValueError("No audio received")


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
        await run_turn(args, metrics)
        completed = True
        return metrics.outcome
    finally:
        if args.metrics:
            sys.stderr.write(json.dumps(metrics.summary(completed=completed)) + "\n")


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
        if on_text is None:
            _write(delta)
        else:
            on_text(delta)

    async with AsyncExitStack() as stack:
        if audio_chunks is None:
            read = stack.enter_context(_audio(args.audio))
            paced = bool(args.app and args.audio and args.audio != "-")
            audio_chunks = _read_chunks(read, paced=paced)
        close = getattr(audio_chunks, "aclose", None)
        if close is not None:
            stack.push_async_callback(close)
        image = encode_jpeg(args.image.read_bytes()) if args.image else None
        vision = executor = turn = task = None
        check_target = None
        instructions = args.instructions
        if args.task:
            instructions = f"{instructions}\nUser task (typed, no speech): {args.task}".strip()
        if args.app is not None:
            from computer_use import Computer

            computer = stack.enter_context(Computer(allow_global_input=False))
            source = WindowSource(computer, args.app, args.window)
            vision = ActionVision(FrameSampler(source, args.fps), on_sent=metrics.frame_sent)

            async def check_target():
                await source.check_target(vision.reference)

        if args.mode == "execute":
            from computer_use_agent.realtime.executor import DesktopExecutor
            from computer_use_agent.realtime.task import FINISH, INSTRUCTIONS, DesktopTask

            toolkit = await stack.enter_async_context(_desktop(args.allow_global_input))
            turn = await stack.enter_async_context(toolkit.connection.activity_turn())
            executor = DesktopExecutor(toolkit, task=args.task, on_dispatch=tool_started, check_target=check_target)
            task = DesktopTask(executor, checking)
            feedback = (
                "Window changes captured during tools follow the tool results in order. "
                "A single action can produce multiple images. Check the latest one against the tool result. "
                if vision
                else ""
            )
            instructions = (
                f"{toolkit.system_prompt}\n"
                "Input images are scaled references. Resolve targets in the tool session before acting. "
                "Tool results include text only. Use accessibility observations and verify the effect.\n"
                f"{feedback}{instructions}\n{INSTRUCTIONS}"
            )
        session = await stack.enter_async_context(
            DashScopeRealtime(
                workspace_id=os.environ.get("DASHSCOPE_WORKSPACE_ID", ""),
                api_key=os.environ.get("DASHSCOPE_API_KEY", ""),
                model=args.model,
                region=args.region,
                instructions=instructions,
                tools=(*executor.tools, FINISH) if executor else (),
            )
        )
        try:
            status("ready")
            await _stream(session, audio_chunks, metrics=metrics, image=image, vision=vision)
            status("thinking")
            metrics.commit_started()
            await session.commit()
            response = run_response(
                session,
                on_text=text,
                on_response=metrics.record,
                task=task,
                execute=executor.execute if executor else None,
                max_calls=args.max_calls,
                vision=vision,
            )
            if turn:
                await turn.run(response)
            else:
                await response
            if task is not None:
                metrics.outcome = task.outcome
                if on_text is None:
                    _write("\n" + (task.message or "结果未核实，请检查桌面后再决定是否重试。") + "\n")
                return task.message
            if on_text is None:
                _write("\n")
        except Exception:
            if metrics.actions:
                sys.stderr.write("Previously dispatched actions may have taken effect. Check before retrying.\n")
            raise
        except asyncio.CancelledError:
            with suppress(Exception):
                await session.interrupt()
            raise


def cli(argv=None):
    args = parse_args(argv)
    try:
        outcome = asyncio.run(_run(args))
        if outcome in ("blocked", "unverified", "needs_input"):
            return 3
    except (KeyboardInterrupt, UserStopped):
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
