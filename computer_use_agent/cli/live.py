# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Text and native dictation clients for the standard ComputerUseAgent."""

import argparse
import asyncio
import json
import logging
import os
import sys
from contextlib import (
    AsyncExitStack,
    ExitStack,
    aclosing,
    asynccontextmanager,
    nullcontext,
    redirect_stderr,
    redirect_stdout,
    suppress,
)
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from computer_use_agent.cli.config import build, load
from computer_use_agent.cli.panel_build import panel_executable
from computer_use_agent.live.lab import browser, child_environment
from computer_use_agent.live.scope import WindowScope

EXAMPLES = {
    "cars": "找出日本产的四缸车，按马力从高到低排序，打开第一辆的详情。",
    "studio": "改成露天影展，配色用午夜蓝，标题居中加粗，天空选星芒，再预览作品。",
}
_RECOVERY = {
    "desktop_point": "缺少有效的桌面截图，本次定位未生效。请核对目标窗口。",
    "repeated_cycle": "检测到重复操作，尚未确认页面变化。请核对目标窗口，避免重复提交。",
    "still_frame": "目标窗口画面没有变化，操作结果尚未确认。",
}
_STOPPED = "已停止。已派发的操作可能生效，请核对窗口。"
_UNCONFIRMED = "未能确认结果，请核对窗口状态和模型服务。"


def settings_for(args):
    explicit = args.config or os.getenv("MODEL_NAME") or os.getenv("OPENAI_MODEL")
    if explicit or not os.getenv("QWEN_BASE_URL"):
        settings = load(args.config)
    else:
        # Keep the existing loopback launch contract. Never mix credentials from different providers.
        url = os.environ["QWEN_BASE_URL"].rstrip("/")
        endpoint = urlsplit(url)
        if endpoint.scheme not in {"http", "https"} or endpoint.hostname not in {"127.0.0.1", "::1"}:
            raise ValueError("Expected loopback")
        if any((endpoint.username is not None, endpoint.query, endpoint.fragment, endpoint.path != "/v1")):
            raise ValueError("Expected /v1")
        key = os.environ.get("QWEN_API_KEY", "")
        if not all((key, key.isascii(), key.isprintable(), " " not in key)):
            raise ValueError("Missing QWEN_API_KEY")
        settings = {
            "model": "qwen4-35b-a3b",
            "api_base": url,
            "api_key": key,
            "model_request_config": {"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
        }
    settings.setdefault("continuous_observation", True)
    if not args.desktop:
        settings.update(allow_global_input=False, check_desktop=False, mcp=None, routing={"enabled": False})
    return settings


class Session:
    """Keep one conversation and at most one running tool producer across corrections."""

    def __init__(self, agent, publish):
        self.agent = agent
        self.publish = publish
        self.conversation = uuid4().hex
        self.worker = self.current = self.pending = None
        self.signal = asyncio.Event()
        self.closed = False
        self.revision = 0
        self.recovery = None

    @property
    def busy(self):
        return bool(self.current or self.pending)

    def submit(self, text):
        if self.closed:
            return
        self.revision += 1
        self.pending = self.revision, text
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        if not self.worker or self.worker.done():
            self.worker = asyncio.create_task(self._consume())

    async def _consume(self):
        while self.pending and not self.closed:
            revision, text = self.pending
            self.pending = None
            result = _STOPPED
            if text is not None:
                self.recovery = None
                self.publish("正在处理…", True)
                self.signal = asyncio.Event()
                self.current = asyncio.create_task(self.run(text, revision))
                try:
                    result = await self.current
                except asyncio.CancelledError:
                    pass
                except Exception:  # noqa: BLE001 - model and transport errors are private to the host
                    result = self.recovery or _UNCONFIRMED
                finally:
                    self.current = None
            if revision == self.revision and not self.closed:
                self.publish(result, False)

    async def run(self, text, revision=None):
        from computer_use_agent.connection import interruption

        token = interruption.set(self.signal)
        try:
            return await self._stream(text, revision)
        finally:
            interruption.reset(token)

    async def _stream(self, text, revision):
        fragments = []
        answer = ""
        async with aclosing(self.agent.stream({"query": text, "conversation_id": self.conversation})) as chunks:
            async for chunk in chunks:
                if self.closed or (revision is not None and self.revision != revision):
                    break
                payload = getattr(chunk, "payload", None)
                if not isinstance(payload, dict):
                    continue
                content = payload.get("content") or payload.get("output")
                if chunk.type == "answer" and payload.get("result_type") == "error":
                    raise RuntimeError(_UNCONFIRMED)
                if not isinstance(content, str):
                    continue
                if chunk.type == "llm_output":
                    fragments.append(content)
                    self.publish("".join(fragments), True)
                elif chunk.type == "answer":
                    answer = content
        return answer or "".join(fragments) or self.recovery or _UNCONFIRMED

    def event(self, kind, data):
        if self.closed or self.pending or not self.current:
            return
        if kind == "tool_call":
            self.publish(data.get("arguments", {}).get("title") or "正在操作…", True)
        elif kind == "preview_changed" and data["same_target"]:
            self.publish("画面已更新，正在核对…", True)
        elif kind == "desktop_recovery" and data.get("reason") in _RECOVERY:
            self.recovery = _RECOVERY[data["reason"]]
            self.publish(self.recovery, True)
        elif kind == "tool_result":
            result = data.get("result") or {}
            meta = (result.get("_meta") or {}).get("computer-use") or {}
            if any(item.get("status") == "verified" for item in meta.get("receipts", ())):
                self.recovery = None
            self.publish("正在核对操作结果…", True)

    async def close(self):
        self.closed = True
        self.pending = None
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        if self.worker:
            await self.worker


async def _commands(reader):
    async for line in reader:
        if len(line) > 65536 or not line.endswith(b"\n"):
            return
        with suppress(ValueError):
            message = json.loads(line)
            if isinstance(message, dict):
                yield message


async def _normal_command(session, event):
    text = event.get("text")
    if event.get("type") == "stop":
        session.submit(None)
    elif event.get("type") == "text" and isinstance(text, str) and text.strip():
        session.submit(text.strip())


@asynccontextmanager
async def _panel_channel(*, realtime=False):
    # Launch the bundle via Launch Services so macOS checks the panel's own
    # speech and microphone descriptions, even when our CLI runs inside an IDE.
    bundle = panel_executable().parents[2]
    loop = asyncio.get_running_loop()
    with TemporaryDirectory(prefix="jiuwen-cua-") as folder, ExitStack() as stack:
        status, events = Path(folder) / "status", Path(folder) / "events"
        for pipe in (status, events):
            os.mkfifo(pipe, 0o600)

        # Keep both ends open while Launch Services connects the app by path.
        ready = stack.enter_context(status.open("r+b", buffering=0))
        stack.enter_context(events.open("r+b", buffering=0))
        reader = asyncio.StreamReader()
        incoming, _ = await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), events.open("rb"))
        stack.callback(incoming.close)
        # Status messages may exceed the FIFO buffer. Keep blocking writes off the event loop.
        output = stack.enter_context(status.open("wb", buffering=0))
        updates = asyncio.Queue()

        async def send_updates():
            while True:
                data = await updates.get()
                if not data:
                    return
                await asyncio.to_thread(output.write, data)

        child = await asyncio.create_subprocess_exec(
            "/usr/bin/open",
            "-n",
            "-W",
            "-g",
            "--stdin",
            str(status),
            "--stdout",
            str(events),
            str(bundle),
            *(["--args", "--realtime"] if realtime else []),
            env=child_environment(),
        )

        async def watch():
            try:
                return await child.wait()
            finally:
                incoming.close()
                reader.feed_eof()

        exited = asyncio.create_task(watch())
        sender = asyncio.create_task(send_updates())
        try:
            yield reader, updates.put_nowait
        finally:
            sender.cancel()
            with suppress(asyncio.CancelledError, BrokenPipeError):
                await sender
            output.close()
            ready.close()
            try:
                await asyncio.wait_for(asyncio.shield(exited), 4)
            except TimeoutError:
                child.kill()
                await exited
        if child.returncode:
            raise RuntimeError("悬浮窗已退出")


@asynccontextmanager
async def _ordinary(settings, target, send):
    from computer_use_agent import create_agent

    if settings is None:
        # A realtime launch did not authorize global keyboard/mouse input or a custom MCP server.
        settings = settings_for(argparse.Namespace(config=None, desktop=True))
        settings.update(allow_global_input=False, mcp=None)
    model, config = build(settings, workspace=Path.home() / ".computer-use" / "agent" / "workspace")
    async with create_agent(
        model, config=config, window_scope=target, completion_timeout=settings.get("model_timeout", 600)
    ) as agent:

        def publish(text, busy):
            send({"type": "status", "id": str(session.revision), "busy": busy, "text": text})

        session = Session(agent, publish)
        previous = agent.toolkit.on_event
        agent.toolkit.on_event = session.event
        try:
            yield session
        finally:
            agent.toolkit.on_event = previous
            await session.close()


def _send(write, generation, event):
    if generation:
        event = dict(event, generation=generation)
    write(json.dumps(event, ensure_ascii=False).encode() + b"\n")


def _realtime_error():
    # Validate without opening a socket or requesting microphone or screen access.
    try:
        from websockets.asyncio.client import connect  # noqa: F401

        from computer_use_agent.realtime import DashScopeRealtime

        DashScopeRealtime(
            workspace_id=os.getenv("DASHSCOPE_WORKSPACE_ID", ""),
            api_key=os.getenv("DASHSCOPE_API_KEY", ""),
        )
    except ImportError:
        return "缺少实时组件，请安装 realtime 后重试。"
    except ValueError:
        return "请检查百炼 API Key 和业务空间 ID。"
    return ""


async def _open_mode(stack, mode, normal, send):
    if mode == "normal":
        return await stack.enter_async_context(normal(send))
    from .realtime_ui import Panel

    bridge = Panel(send)
    stack.push_async_callback(bridge.close)
    return bridge


async def _switch(event, active, normal, write):
    mode = event.get("mode")
    if active.busy:
        return None, "请等待当前任务和语音处理结束。"
    if mode == "realtime":
        error = _realtime_error()
        if error:
            return None, error
    generation = uuid4().hex
    async with AsyncExitStack() as stack:
        try:
            ready = await _open_mode(stack, mode, normal, partial(_send, write, generation))
        except ImportError:
            return None, "缺少模型或桌面依赖，请检查 agent 和 realtime 组件。"
        except Exception:  # noqa: BLE001 - configuration errors can contain provider secrets
            return None, "无法加载普通模式，请检查 Agent 模型配置。"
        return (ready, generation, stack.pop_all()), ""


async def _media_command(active, event, restricted):
    if restricted and event.get("action") == "start" and event.get("execute"):
        active.send({"type": "error", "id": event.get("id"), "text": "当前启动范围仅允许实时观察。"})
    elif isinstance(event.get("action"), str):
        await active.receive(event)


async def serve(reader, write, *, normal=None, restricted=False, case=None):
    """Own a single command reader. Each mode keeps its existing task and cancellation logic."""
    mode = "normal" if normal else "realtime"
    normal = normal or partial(_ordinary, None, None)
    generation = None
    stack = AsyncExitStack()
    try:
        send = partial(_send, write, generation)
        active = await _open_mode(stack, mode, normal, send)
        configured = mode == "normal" or not _realtime_error()
        if mode == "normal":
            hint = "试着说「" + EXAMPLES[case] + "」" if case else "请输入或听写指令"
            send({"type": "status", "busy": False, "text": hint})
        else:
            send({"type": "config", "configured": configured})
        async for event in _commands(reader):
            if event.get("generation") != generation:
                continue
            if event.get("action") == "switch_mode":
                if event.get("mode") not in ("normal", "realtime") or event["mode"] == mode:
                    continue
                ready, reason = await _switch(event, active, normal, write)
                if ready:
                    previous = stack
                    active, generation, stack = ready
                    await previous.aclose()
                    mode, configured = event["mode"], True
                    send = partial(_send, write, generation)
                send(
                    {
                        "type": "mode",
                        "request": event.get("request"),
                        "mode": mode,
                        "configured": configured,
                        "restricted": restricted,
                        "text": reason or _scope_hint(active, mode, restricted),
                    }
                )
            elif mode == "normal":
                await _normal_command(active, event)
            elif configured:
                await _media_command(active, event, restricted)
    finally:
        await stack.aclose()


def _scope_hint(active, mode, restricted):
    if mode == "realtime":
        return "仅观察 · 未共享窗口" if restricted else "默认只观察 · 未共享窗口"
    if restricted:
        return "普通模式 · 仅限原指定窗口"
    if active.agent.toolkit.config.allow_global_input:
        return "普通模式 · 桌面操作，原配置允许全局键鼠"
    return "普通模式 · 桌面操作，禁止全局键鼠"


async def launch(args, settings):
    case = None if args.desktop or args.window else args.case
    scope = WindowScope(*args.window) if args.window else None
    if case and sys.platform != "darwin":
        raise RuntimeError("演示窗口需要 macOS")
    with browser(case) if case else nullcontext(scope) as target:
        normal = partial(_ordinary, settings, target)
        if args.text is not None:
            async with normal(lambda _: None) as session:
                return await session.run(args.text.strip())
        async with _panel_channel() as (reader, write):
            await serve(reader, write, normal=normal, restricted=not args.desktop, case=case)
    return None


def terminal_message(message, *, error=False, output=None, end="\n"):
    """Write to the caller's stream without propagating task data to framework loggers."""
    handler = logging.StreamHandler(output if output is not None else sys.stderr if error else sys.stdout)
    handler.terminator = end
    level = logging.ERROR if error else logging.INFO
    handler.handle(logging.LogRecord("jiuwen-cua.cli", level, __file__, 0, message, (), None))


async def _serve_media():
    async with _panel_channel(realtime=True) as (reader, write):
        await serve(reader, write)


def _realtime_panel():
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
            asyncio.run(_serve_media())
    except KeyboardInterrupt:
        return 130
    except (ImportError, OSError, RuntimeError):
        terminal_message("实时悬浮窗启动失败，请检查 macOS 工具链以及 realtime 和 agent 组件。", error=True)
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Jiuwen CUA · 文字和本机听写共用 ComputerUseAgent。指令和任务观察将发送给模型。"
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--case", choices=EXAMPLES, default="cars", help="仅操作演示窗口，默认车谱")
    target.add_argument(
        "--realtime", action="store_true", help="实时音视频悬浮窗，录音时原始语音发送给模型，默认只观察"
    )
    target.add_argument("--desktop", action="store_true", help="使用普通 Agent 的桌面工具与配置权限")
    target.add_argument(
        "--window", nargs=2, metavar=("APP", "TITLE"), help="只允许点击指定应用窗口中已观察到的唯一按钮"
    )
    parser.add_argument("--config", type=Path, help="与 computer-use-agent 共用的模型配置")
    parser.add_argument("--text", help="执行一条指令后退出，不打开悬浮窗")
    args = parser.parse_args(argv)
    if args.realtime:
        if args.text is not None or args.config is not None:
            parser.error("实时悬浮窗不接受普通模式的 --config 或 --text。单次实时任务请用 computer-use-realtime。")
        return _realtime_panel()
    if args.text is not None and not args.text.strip():
        parser.error("请提供非空指令")
    error = "请检查 Agent 模型配置或 QWEN_BASE_URL、QWEN_API_KEY。"
    try:
        settings = settings_for(args)
        error = "启动或执行失败，请检查推理服务、驱动及桌面权限。" + _UNCONFIRMED
        # The framework may print unfiltered request details. Only the terminal answer goes to stdout.
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = asyncio.run(launch(args, settings))
        if result:
            terminal_message(result)
    except KeyboardInterrupt:
        return 130
    except ModuleNotFoundError:
        terminal_message("请使用 Python 3.11～3.13，在源码目录运行 uv sync --extra agent。", error=True)
        return 1
    except Exception:  # noqa: BLE001 - never expose provider credentials through a CLI error
        terminal_message(error, error=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
