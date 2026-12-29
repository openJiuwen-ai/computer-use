"""Run the Serial Hybrid desktop agent using the computer_use SDK."""

import argparse
import asyncio
import io
import logging
import os
import sys
import threading
from pathlib import Path

from .agent import AsyncAgent
from .common import PROVIDERS, error
from .history import DEFAULT_COMPACT_WAIT_TOKENS

logger = logging.getLogger(__name__)


def write(text):
    sys.stdout.write(str(text) + "\n")
    sys.stdout.flush()


def notify(kind, **data):
    if kind == "diagnostic_error":
        logger.warning("本轮诊断日志未能完整保存（%s）。", data["error"])
    elif kind == "accepted":
        write("已收到")
    elif kind == "observation_error" and data.get("code") == "missing_ax":
        logger.warning("%s", data["reason"])


def input_lines(loop, queue):
    try:
        for line in sys.stdin:
            loop.call_soon_threadsafe(queue.put_nowait, line.strip())
            if line.strip() == "/quit":
                return
    finally:
        if not loop.is_closed():
            loop.call_soon_threadsafe(queue.put_nowait, None)


async def conversation(agent):
    write("输入任务，执行中可追加指令。/ask 问题 当前会话追问，/stop 停止，/new 新会话，/quit 退出。")
    queue = asyncio.Queue()
    threading.Thread(target=input_lines, args=(asyncio.get_running_loop(), queue), daemon=True).start()
    turn = None
    read = asyncio.create_task(queue.get())
    try:
        while True:
            if turn is not None:
                done, _ = await asyncio.wait((read, turn), return_when=asyncio.FIRST_COMPLETED)
                if turn in done:
                    try:
                        result = turn.result()
                        write(result.get("answer") or result)
                    except Exception as exc:  # noqa: BLE001 - report a failed turn at the CLI boundary
                        write(error(exc))
                    turn = None
                    if read not in done:
                        continue
            text = await read
            if text is None or text == "/quit":
                if turn:
                    if text is not None:
                        agent.stop()
                    result = await turn
                    write(result.get("answer") or result)
                return
            read = asyncio.create_task(queue.get())
            if not text:
                continue
            if text == "/stop":
                agent.stop()
            elif text == "/new":
                if turn:
                    write("请先结束当前任务。")
                else:
                    agent.reset()
                    write("已开启新会话。")
            elif text == "/ask" or text.startswith("/ask "):
                if agent.accepting and text[4:].strip():
                    agent.send(text[4:].strip(), question=True)
                else:
                    write("请在执行中输入 /ask 和问题。")
            elif agent.accepting:
                agent.send(text)
            elif turn is not None:
                write("当前任务正在结束，未接收指令。")
            else:
                turn = asyncio.create_task(agent.run(text))
                await asyncio.sleep(0)
                if agent.log_path:
                    write(f"会话日志目录 {agent.log_path}")
    finally:
        read.cancel()
        if turn is not None and not turn.done():
            agent.stop()
            await asyncio.gather(turn, return_exceptions=True)


async def run(agent, task):
    try:
        if task is None:
            await conversation(agent)
        else:
            result = await agent.run(task)
            write(result.get("answer") or result)
            if agent.log_path:
                write(f"会话日志目录 {agent.log_path}")
    finally:
        await agent.aclose()


def main():
    # Windows pipes can inherit a legacy code page even with a Unicode console.
    windows_pipe = sys.platform == "win32" and isinstance(sys.stdout, io.TextIOWrapper) and not sys.stdout.isatty()
    if windows_pipe and not os.environ.get("PYTHONIOENCODING"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--desktop", action="store_true", help="允许全桌面前台操作及跨应用切换")
    scope.add_argument("--app", help="指定应用，仅操作与 --title 匹配的窗口")
    parser.add_argument("--title", default="", help="精确窗口标题")
    parser.add_argument("--provider", choices=(*PROVIDERS, "custom"), help="模型预设，提供自定义地址时自动选择 custom")
    parser.add_argument("--base-url", help="兼容 Chat Completions 的服务地址，例如 http://localhost:8000/v1")
    parser.add_argument("--model", help="自定义视觉模型 ID，配合 --base-url 使用，密钥可通过 CUA_CUSTOM_API_KEY 提供")
    parser.add_argument("--observation", choices=("hybrid",), default="hybrid")
    parser.add_argument("--task", help="执行单个任务后退出")
    parser.add_argument(
        "--compact-wait-tokens", type=int, default=DEFAULT_COMPACT_WAIT_TOKENS,
        help="等待历史压缩的 token 阈值，默认 %(default)s，后台在 256K 启动。阈值不超过 256K 时在其 90%% 启动",
    )
    parser.add_argument("--log-dir", type=Path, help="可选，保存包含观察、截图和模型请求的本地日志")
    args = parser.parse_args()
    try:
        agent = AsyncAgent(
            scope="desktop" if args.desktop else "window",
            app=args.app,
            title=args.title,
            observation=args.observation,
            provider=args.provider,
            base_url=args.base_url,
            model=args.model,
            compact_wait_tokens=args.compact_wait_tokens,
            api_key=os.getenv("CUA_CUSTOM_API_KEY") if args.base_url else None,
            log_dir=args.log_dir,
            on_event=notify,
        )
        asyncio.run(run(agent, args.task))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception as exc:  # noqa: BLE001 - report a failed turn at the CLI boundary
        parser.exit(1, f"{error(exc)}\n")


if __name__ == "__main__":
    main()
