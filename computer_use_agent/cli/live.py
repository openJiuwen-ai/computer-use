# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Text and native dictation clients for the standard ComputerUseAgent."""

import argparse
import asyncio
import json
import os
import sys
from contextlib import aclosing, nullcontext, redirect_stderr, redirect_stdout, suppress
from pathlib import Path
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
                self.publish("正在处理…", True)
                self.signal = asyncio.Event()
                self.current = asyncio.create_task(self.run(text, revision))
                try:
                    result = await self.current
                except asyncio.CancelledError:
                    pass
                except Exception:  # noqa: BLE001 - model and transport errors are private to the host
                    result = _UNCONFIRMED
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
        return answer or "".join(fragments) or _UNCONFIRMED

    def event(self, kind, data):
        if self.closed or self.pending or not self.current:
            return
        if kind == "tool_call":
            self.publish(data.get("arguments", {}).get("title") or "正在操作…", True)
        elif kind == "preview_changed" and data["same_target"]:
            self.publish("画面已更新，正在核对…", True)
        elif kind == "tool_result":
            self.publish("正在核对操作结果…", True)

    async def close(self):
        self.closed = True
        self.pending = None
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        if self.worker:
            await self.worker


async def read_commands(reader, session):
    while line := await reader.readline():
        if len(line) > 65536 or not line.endswith(b"\n"):
            return
        with suppress(ValueError):
            message = json.loads(line)
            if not isinstance(message, dict):
                continue
            text = message.get("text")
            if message.get("type") == "stop":
                session.submit(None)
            elif message.get("type") == "text" and isinstance(text, str) and text.strip():
                session.submit(text.strip())


async def panel(agent, case):
    child = await asyncio.create_subprocess_exec(
        str(panel_executable()), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, env=child_environment()
    )

    def publish(text, busy):
        if not child.stdin.is_closing():
            data = json.dumps({"type": "status", "busy": busy, "text": text}, ensure_ascii=False)
            child.stdin.write(data.encode("utf-8") + b"\n")

    session = Session(agent, publish)
    previous = agent.toolkit.on_event
    agent.toolkit.on_event = session.event
    try:
        publish("试着说「" + EXAMPLES[case] + "」" if case else "桌面任务 · 请输入或听写指令", False)
        await read_commands(child.stdout, session)
    finally:
        agent.toolkit.on_event = previous
        await session.close()
        child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), 4)
        except TimeoutError:
            child.kill()
            await child.wait()
    if child.returncode:
        raise RuntimeError("悬浮窗已退出")


async def launch(args, settings):
    from computer_use_agent import create_agent

    model, config = build(settings, workspace=Path.home() / ".computer-use" / "agent" / "workspace")
    case = None if args.desktop or args.window else args.case
    scope = WindowScope(*args.window) if args.window else None
    if case and sys.platform != "darwin":
        raise RuntimeError("演示窗口需要 macOS")
    with browser(case) if case else nullcontext(scope) as target:
        async with create_agent(
            model, config=config, window_scope=target, completion_timeout=settings.get("model_timeout", 600)
        ) as agent:
            if args.text is None:
                await panel(agent, case)
            else:
                result = await Session(agent, lambda *_: None).run(args.text.strip())
                return result
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Jiuwen CUA · 文字和本机听写共用 ComputerUseAgent。指令和任务观察将发送给模型。"
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--case", choices=EXAMPLES, default="cars", help="仅操作演示窗口，默认车谱")
    target.add_argument("--desktop", action="store_true", help="使用普通 Agent 的桌面工具与配置权限")
    target.add_argument(
        "--window", nargs=2, metavar=("APP", "TITLE"), help="只允许点击指定应用窗口中已观察到的唯一按钮"
    )
    parser.add_argument("--config", type=Path, help="与 computer-use-agent 共用的模型配置")
    parser.add_argument("--text", help="执行一条指令后退出，不打开悬浮窗")
    args = parser.parse_args(argv)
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
            sys.stdout.write(result + "\n")
    except KeyboardInterrupt:
        return 130
    except ModuleNotFoundError:
        sys.stderr.write("请使用 Python 3.11～3.13，在源码目录运行 uv sync --extra agent。\n")
        return 1
    except Exception:  # noqa: BLE001 - never expose provider credentials through a CLI error
        sys.stderr.write(error + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
