# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Use the live panel or one text command in an isolated Jiuwen Lab window."""

import argparse
import json
import subprocess
import sys
from collections import deque
from contextlib import ExitStack, suppress
from queue import Empty
from threading import Condition, Event, Thread

from computer_use import ComputerUseError

from computer_use_agent.cli.panel_build import panel_executable
from computer_use_agent.live.agent import LiveAgent
from computer_use_agent.live.lab import browser, child_environment

try:
    import httpx

    from computer_use_agent.live.cloud import Cloud
except ModuleNotFoundError as exc:
    if exc.name not in {"httpx", "anyio"}:
        raise
    Cloud = None

EXAMPLES = {
    "cars": "找出日本产的四缸车，按马力从高到低排序，打开第一辆的详情。",
    "studio": "改成露天影展，配色用午夜蓝，标题居中加粗，天空选星芒，再预览作品。",
}
_FAILURES = (
    OSError,
    EOFError,
    ValueError,
    RuntimeError,
    Empty,
    ComputerUseError,
    subprocess.SubprocessError,
)
_STOPPED = "已停止，可以接管。已派发的操作可能生效，请核对窗口。"
_UNCONFIRMED = "未能确认结果，请核对窗口状态后再发指令。"


class Inbox:
    """One replaceable request. Only the desktop owner publishes status or acts."""

    def __init__(self, publish):
        self.publish = publish
        self.lock = Condition()
        self.pending = self.current = None
        self.closed = False

    def submit(self, text):
        with self.lock:
            if self.closed:
                return
            if self.current is not None:
                self.current.set()
            self.current = Event()
            self.pending = (text, self.current)
            self.lock.notify()

    def take(self):
        with self.lock:
            self.lock.wait_for(lambda: self.closed or self.pending is not None)
            request, self.pending = self.pending, None
            return request

    def status(self, cancel, text, busy):
        with self.lock:
            if self.current is cancel:
                if not busy:
                    self.current = None
                self.publish(text, busy)

    def close(self):
        with self.lock:
            if self.current is not None:
                self.current.set()
            self.pending = self.current = None
            self.closed = True
            self.lock.notify()

    def read(self, stream):
        try:
            while line := stream.readline(65537):
                if len(line) > 65536 or not line.endswith(b"\n"):
                    break
                with suppress(ValueError):
                    message = json.loads(line)
                    if not isinstance(message, dict):
                        continue
                    text = message.get("text")
                    if message.get("type") == "stop":
                        self.submit(None)
                    elif message.get("type") == "text" and isinstance(text, str) and text.strip():
                        self.submit(text.strip())
        finally:
            self.close()


def execute(cloud, window, task, cancel, notify):
    trace = {"calls": [], "actions": [], "reads": [], "replans": []}
    notify("正在读取当前窗口…")
    if cancel.is_set():
        raise InterruptedError
    if window.frames.current(cancel=cancel).digest != window.origin.digest:
        window.refresh()
    if cancel.is_set():
        raise InterruptedError
    notify("正在分析画面…")
    agent = LiveAgent(cloud, window, cancel, trace, notify)
    return agent.run(task)


def process(cloud, window, inbox):
    history = deque(maxlen=4)
    while request := inbox.take():
        text, cancel = request
        if text is None:
            # A stop is acknowledged only after the preceding writer has returned.
            inbox.status(cancel, _STOPPED, False)
            continue
        task = text
        if history:
            task = (
                "此前的指令可能已中断，仅用于理解补充和纠正。以当前画面和最新指令为准，新任务不续做旧操作。\n"
                + "\n".join(history)
                + "\n最新指令\n"
                + text
            )
        history.append(text)

        def notify(message, token=cancel):
            inbox.status(token, message, True)

        try:
            result = execute(cloud, window, task, cancel, notify)
        except httpx.HTTPError:
            result = "推理连接中断，请先核对窗口和模型服务。"
        except _FAILURES:
            result = _UNCONFIRMED
        inbox.status(cancel, result, False)


def panel(executable, case, cloud, window):
    env = child_environment()
    with subprocess.Popen([str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as child:

        def publish(text, busy):
            data = json.dumps({"type": "status", "text": text, "busy": busy}, ensure_ascii=False)
            child.stdin.write(data.encode("utf-8") + b"\n")
            child.stdin.flush()

        inbox = Inbox(publish)
        reader = Thread(target=inbox.read, args=(child.stdout,), daemon=True)
        try:
            publish("试着说「" + EXAMPLES[case] + "」", False)
            reader.start()
            process(cloud, window, inbox)
        finally:
            inbox.close()
            with suppress(BrokenPipeError):
                child.stdin.close()
            try:
                code = child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.terminate()
                code = child.wait(timeout=3)
            if reader.is_alive():
                reader.join(timeout=1)
        if code:
            raise RuntimeError("悬浮窗已退出")


def main(argv=None):
    examples = "\n".join(f"--case {name}    {task}" for name, task in EXAMPLES.items())
    parser = argparse.ArgumentParser(
        description="用文字或语音操作车谱、排版海报。指令、演示窗口画面、控件名称和点击记录会提交给模型。",
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--case", choices=EXAMPLES, default="cars", help="默认打开车谱")
    parser.add_argument("--text", help="执行一条指令后退出，不打开悬浮窗")
    args = parser.parse_args(argv)
    if args.text is not None and not args.text.strip():
        parser.error("请提供非空指令")
    if Cloud is None:
        sys.stderr.write("缺少 Jiuwen CUA 依赖，请在源码目录运行 uv sync --extra live。\n")
        return 1
    error = "模型连接失败，请检查 QWEN_BASE_URL、QWEN_API_KEY 与 Qwen4 推理服务。"
    try:
        with ExitStack() as stack:
            cloud = stack.enter_context(Cloud())
            if args.text is None:
                error = "悬浮窗准备失败，请检查 macOS 版本及 Xcode 命令行工具。"
                executable = panel_executable()
            error = "演示窗口启动失败，请检查演示数据、辅助功能及屏幕录制权限。"
            window = stack.enter_context(browser(args.case))
            if args.text is not None:
                error = _UNCONFIRMED
                result = execute(cloud, window, args.text.strip(), Event(), lambda _: None)
                sys.stdout.write(result + "\n")
            else:
                error = "悬浮窗连接中断，请重新启动演示。"
                sys.stderr.write(
                    "指令、演示窗口画面、控件名称和点击记录会提交给模型。\n可试用以下指令\n" + examples + "\n"
                )
                panel(executable, args.case, cloud, window)
    except KeyboardInterrupt:
        return 130
    except (*_FAILURES, httpx.HTTPError, httpx.InvalidURL):
        sys.stderr.write(error + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
