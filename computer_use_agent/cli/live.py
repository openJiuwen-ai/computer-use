# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop panel for AsyncAgent, the traditional Agent and native realtime models."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
    contextmanager,
    redirect_stderr,
    redirect_stdout,
    suppress,
)
from copy import deepcopy
from functools import partial
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from computer_use_native_tools.console import report

from computer_use_agent.cli.config import build, load, read
from computer_use_agent.cli.desktop_build import DesktopBuildError, desktop_command
from computer_use_agent.cli.models import ModelCatalog, SelectionError
from computer_use_agent.cli.panel_session import _UNCONFIRMED, Session

_SPEECH = """Speech: each numbered utterance replaces earlier versions of that utterance only.
Even 终稿 can contain homophones, misspellings, omissions or misplaced sentence breaks.
Use context and the current UI to silently correct clear transcription errors in speech only. Preserve typed input.
If ambiguity could change the action, target, amount or exact wording, ask before acting on it.
Apply later instructions to earlier goals, including cancellations. Keep unaffected goals.
While 未定稿, immediately do clear, authorized, reversible steps. Judge reversibility by actual effects.
Separate them from hard-to-undo steps (send, publish, delete, etc.) which MUST wait for 终稿.
End with WAIT alone only while awaiting 终稿. Never infer consent from finalization.
After corrections inspect actual effects. Repair only verified reversible changes you made, preserving user edits.
For irreversible or uncertain effects ask before remediation. Never repeat an effect.
On 识别失败 preserve progress, never use the failed text as final, ask only for missing input."""

_COMMANDS = (
    _SPEECH
    + """
Compact panel output rules override prose reporting instructions. Use tool calls alone.
Never narrate, greet or summarize. Keep requested edits and verification.
Finish every step the user requested before ending. An incomplete observation is not completion:
read again when the next decision needs it, and continue the unfinished steps.
End with one control line: DONE only after the requested work is verified, BLOCKED for an obstacle,
UNVERIFIED for an effect that remains uncertain after that check. Only when user input is required,
return ASK followed by a space and one short question in the user's language. Example: ASK 要打开哪个文件？"""
)


def _command_result(text):
    line = text.strip()
    question = line[4:].strip()
    if line.startswith("ASK ") and len(line.splitlines()) == 1 and question:
        return {"outcome": "needs_input", "text": question}
    if line == "DONE":
        return {"text": ""}
    return {"outcome": "blocked" if line == "BLOCKED" else "unverified", "text": ""}


def child_environment():
    """Keep model credentials out of the panel launcher."""
    keys = (
        "HOME",
        "USER",
        "TMPDIR",
        "LANG",
        "PATH",
        "LC_ALL",
        "DISPLAY",
        "WAYLAND_DISPLAY",
        "XAUTHORITY",
        "XDG_RUNTIME_DIR",
        "XDG_SESSION_TYPE",
        "XDG_CURRENT_DESKTOP",
        "DBUS_SESSION_BUS_ADDRESS",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "APPDATA",
        "LOCALAPPDATA",
        "USERPROFILE",
        "PROGRAMDATA",
    )
    return {key: os.environ[key] for key in keys if key in os.environ}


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
    return settings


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
    if event.get("type") == "mic_open":
        if getattr(session, "warmup", None):
            session.warmup.open(event.get("capture"), session.busy)
    elif event.get("type") == "stop":
        session.submit(None)
    elif event.get("type") == "text" and isinstance(text, str) and text.strip():
        session.submit(text.strip())
    elif event.get("type") in ("speech", "speech_gate", "desktop_input"):
        await session.receive(event)


@contextmanager
def _panel_identity(pid, line):
    # Only Electron's main process can announce its native ID. Never accept
    # an owner from renderer commands, a title match or a persisted setting.
    frame = json.loads(line)
    window = frame.get("window") if isinstance(frame, dict) else None
    system = "MACOS" if sys.platform == "darwin" else "WINDOWS"
    bits = 32 if system == "MACOS" else 64
    if isinstance(window, bool) or not isinstance(window, int) or not 0 < window < 2**bits:
        raise RuntimeError("无法确认悬浮窗编号。")
    key = f"COMPUTER_USE_{system}_PASSIVE_WINDOW"
    old = os.environ.get(key)
    os.environ[key] = f"{pid}:{window}"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = old


@asynccontextmanager
async def _panel_channel(*, realtime=False, dev=False, async_agent=False):
    command = await asyncio.to_thread(desktop_command, dev=dev, realtime=realtime)
    overlay = async_agent and sys.platform in {"darwin", "win32"}
    if overlay:
        command = [*command, "--async-panel"]
    child = await asyncio.create_subprocess_exec(
        *command,
        env=child_environment(),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=65536,
    )
    try:
        # StreamWriter buffers in the event loop. The command stream stays independent of large replies.
        async with AsyncExitStack() as resources:
            if overlay:
                # Windows Electron can write a blank CRLF before announcing its native handle.
                async with asyncio.timeout(20):
                    first = await child.stdout.readline()
                    while first in (b"\r\n", b"\n"):
                        first = await child.stdout.readline()
                if not first:
                    raise RuntimeError("悬浮窗在返回窗口编号前退出。")
                resources.enter_context(_panel_identity(child.pid, first))
            yield child.stdout, child.stdin.write
    finally:
        child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), 4)
        except TimeoutError:
            child.kill()
            await child.wait()
    if child.returncode:
        raise RuntimeError("悬浮窗已退出")


def _from_realtime(settings):
    # A realtime launch did not authorize a custom MCP server or global input.
    return dict(settings, allow_global_input=False, input_mode="default", mcp=None)


@asynccontextmanager
async def _ordinary(settings, send, *, dev=False, command_only=True):
    from computer_use_agent import create_agent

    model, config = build(settings, workspace=Path.home() / ".computer-use" / "agent" / "workspace")
    extra = {}
    if command_only:
        extra["output_instructions"] = _SPEECH if dev else _COMMANDS
    trace = None
    if dev and not getattr(config, "browser", False):
        from .panel_trace import ordinary_trace

        def forward(event):
            if session.pending or session.closed:
                return
            if session.current or event.get("kind") == "cache":
                send(dict(event, id=str(session.revision)))

        trace, rail = ordinary_trace(forward)
        extra["rails"] = [rail]
    async with create_agent(
        model, config=config, completion_timeout=settings.get("model_timeout", 600), **extra
    ) as agent:
        compact = command_only and not dev

        def publish(text, busy, step=False):
            event = {"type": "status", "id": str(session.revision), "busy": busy, "text": text}
            if step:
                event["step"] = True
            if compact and not busy and not session.unconfirmed:
                event.update(_command_result(text))
            elif not busy and session.unconfirmed:
                event["outcome"] = "unverified"
            send(event)

        session = Session(
            agent,
            publish,
            report=send,
            trace=trace,
            stream_text=dev or not command_only,
            require_completion=compact,
        )
        if command_only and callable(getattr(model, "stream", None)):
            from .voice_cache import Warmup, supported

            prompt = getattr(agent, "desktop_prompt", None)
            if prompt and supported(settings) and not config.browser:
                session.warmup = Warmup(model, agent.toolkit, trace, prompt=prompt)
        session.model_name = settings.get("model")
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
    # One synchronous writer keeps the fragments of a receipt contiguous. Reserve room
    # for JSON escaping (up to six bytes per character) and the event envelope.
    if event.get("type") == "trace" and len(event.get("text", "")) > 10000:
        text = event["text"]
        for start in range(0, len(text), 10000):
            end = start + 10000
            part = dict(event, text=text[start:end])
            if end < len(text):
                part["more"] = True
            write(json.dumps(part, ensure_ascii=False).encode() + b"\n")
        return
    write(json.dumps(event, ensure_ascii=False).encode() + b"\n")


def _driver_permissions(guide):
    from computer_use.paths import MACOS_PARENT_DRIVER
    from computer_use_native_tools.native import read_permissions

    status = read_permissions(request=guide, timeout=4)
    # Keep the actual executable path local. A source-checkout driver inherits its
    # host's grants and only checks them, even when a guide was requested.
    if sys.platform == "win32" and "ready" in status:
        return {"ready": status["ready"] is True, "desktopState": status.get("desktopState", "unknown")}
    if sys.platform == "linux" and "ready" in status:
        return {
            key: status[key]
            for key in ("ready", "accessibility", "screenCapture", "input")
            if isinstance(status.get(key), bool)
        }
    flags = {key: status[key] for key in ("accessibility", "screenCapture", "input")}
    if not all(isinstance(value, bool) for value in flags.values()):
        raise ValueError("Invalid driver permission response")
    if sys.platform == "darwin" and Path(status.get("executable") or "").match(str(MACOS_PARENT_DRIVER)):
        if guide and not all(flags.values()):
            pane = "Privacy_ScreenCapture" if flags["accessibility"] and flags["input"] else "Privacy_Accessibility"
            subprocess.run(
                ["/usr/bin/open", "x-apple.systempreferences:com.apple.preference.security?" + pane],
                env=child_environment(),
                check=True,
                timeout=4,
            )
        flags["parentDriver"] = True
    return flags


async def _report_permissions(write, request, guide):
    try:
        result = await asyncio.to_thread(_driver_permissions, guide)
    except Exception:  # noqa: BLE001 - driver errors can include command lines and local paths
        result = {"error": "无法打开授权引导，请检查本机驱动。" if guide else "无法检查权限，请确认本机驱动已构建。"}
    _send(write, None, {"type": "permissions", "request": request, **result})


def _permission_command(write, event, current):
    # These commands belong to the local panel, independently of model generations and task IDs.
    request = event.get("request")
    if event.keys() != {"action", "request"} or not isinstance(request, str):
        return current
    try:
        UUID(request)
    except ValueError:
        return current
    if current is not None and not current.done():
        _send(write, None, {"type": "permissions", "request": request, "error": "正在检查权限，请稍后重试。"})
        return current
    return asyncio.create_task(_report_permissions(write, request, event["action"] == "open_permission_guide"))


async def _switch(key, active, open_model, write):
    if active.busy:
        return None, "请等待当前任务和语音处理结束。"
    generation = uuid4().hex
    async with AsyncExitStack() as stack:
        try:
            ready = await open_model(stack, key, partial(_send, write, generation))
            if getattr(ready, "config_error", None):
                return None, ready.config_error
        except SelectionError as error:
            return None, str(error)
        except ImportError:
            return None, "缺少模型或桌面依赖，请检查 agent 和 realtime 组件。"
        except Exception:  # noqa: BLE001 - configuration errors can contain provider secrets
            return None, "无法加载普通模式，请检查 Agent 模型配置。"
        return (ready, generation, stack.pop_all()), ""


async def _media_command(active, event, restricted):
    if restricted and event.get("action") == "start":
        active.send({"type": "error", "id": event.get("id"), "text": "当前启动范围仅允许实时观察。"})
    elif isinstance(event.get("action"), str):
        await active.receive(event)


def _selection(event, selected, modes, catalog):
    if event["action"] == "new_session":
        return selected
    # The legacy mode menu can still be visible before the first model list arrives.
    expected = "switch_model" if catalog else "switch_mode"
    key = event.get("modelId" if catalog else "mode") if event["action"] == expected else None
    if not isinstance(key, str) or key not in modes or key == selected:
        return None
    return key


def _ordinary_startup_fields(catalog, selected, settings):
    fields = catalog.panel(selected) if catalog else {}
    value = catalog.ordinary(selected) if catalog else settings
    if value:
        if not value.get("mcp"):
            fields["globalInput"] = value.get("allow_global_input", True)
        if not catalog and value.get("model"):
            fields["model"] = value["model"]
    return fields


async def serve(
    reader,
    write,
    *,
    normal=None,
    restricted=False,
    realtime_config=None,
    catalog=None,
    selected=None,
    dev=False,
    settings=None,
    ready=None,
):
    """One command reader. Only a successful selection replaces the current Session or Stream."""
    if catalog:
        modes = {key: catalog.mode(key) for key in catalog.entries}
        selected = catalog.select(selected)
    else:
        modes = {"normal": "normal", "realtime": "realtime"}
        selected = "normal" if normal else "realtime"

    active = None
    ordinary_settings = None

    async def open_model(stack, key, send, *, diagnostics=False, draft=None):
        nonlocal ordinary_settings
        if draft is not None:
            return await stack.enter_async_context(draft.open(send, key))
        if modes.get(key) == "normal":
            if normal is None:
                # A legacy realtime launch resolves ordinary settings on entry, not on conversation reset.
                if key != selected or ordinary_settings is None:
                    ordinary_settings = _from_realtime(settings_for(argparse.Namespace(config=None)))
                return await stack.enter_async_context(
                    _ordinary(ordinary_settings, send, **({"dev": True} if dev else {}))
                )
            if diagnostics:
                return await stack.enter_async_context(normal(send, key, diagnostics=True))
            context = normal(send, key) if catalog else normal(send)
            return await stack.enter_async_context(context)
        from .realtime_ui import Stream

        if key == selected and active is not None:
            # The previous turn has closed its socket. Keep the validated endpoint, never its media or callbacks.
            bridge = Stream(send, profile=active.profile)
        else:
            entry = catalog.realtime(key) if catalog else None
            bridge = Stream.prepare(send, realtime_config, entry=entry)
        bridge.dev = dev
        bridge.allow_global_input = bool(
            catalog and catalog.common.get("allow_global_input") is True and not restricted
        )
        stack.push_async_callback(bridge.close)
        return bridge

    def panel_fields():
        fields = catalog.panel(selected) if catalog else {}
        if dev and getattr(active, "conversation", None):
            fields["conversation"] = active.conversation
        if mode == "normal":
            config = getattr(getattr(getattr(active, "agent", None), "toolkit", None), "config", None)
            if config is not None and not config.mcp:
                fields["globalInput"] = config.allow_global_input
            if not catalog and getattr(active, "model_name", None):
                fields["model"] = active.model_name
        else:
            fields["globalInput"] = active.allow_global_input
        return fields

    mode = modes[selected]
    generation = None
    permission_task = None
    stack = AsyncExitStack()
    try:
        send = partial(_send, write, generation)
        if mode == "normal":
            # The window is already visible. Enable typing and dictation before the Agent import finishes.
            send(
                {
                    "type": "status",
                    "busy": False,
                    "text": "请输入或听写指令",
                    **_ordinary_startup_fields(catalog, selected, settings),
                }
            )
            if ready is not None:
                # Import stays off the event loop. A missing optional Agent is reported when the session starts.
                try:
                    await ready
                except ImportError:
                    pass
        active = await open_model(stack, selected, send)
        fields = panel_fields()
        configured = fields.get("configured", True) if mode == "normal" else not active.config_error
        if mode != "normal":
            send(
                {
                    "type": "config",
                    "configured": not active.config_error,
                    "restricted": restricted,
                    **active.configuration,
                    **fields,
                }
            )
        async for event in _commands(reader):
            if event.get("action") in ("check_permissions", "open_permission_guide"):
                permission_task = _permission_command(write, event, permission_task)
                continue
            if event.get("generation") != generation:
                continue
            if event.get("action") in ("export_diagnostics", "open_diagnostics") and fields.get("asyncAgent"):
                await active.diagnostic_action(event["action"])
                continue
            if event.get("action") in ("switch_model", "switch_mode", "new_session", "configure_model"):
                # Always acknowledge the request so the panel can leave its pending state on failure.
                key = _selection(event, selected, modes, catalog)
                fresh = event["action"] == "new_session"
                draft = None
                if event["action"] == "configure_model" and not active.busy and hasattr(catalog, "configure"):
                    try:
                        draft = deepcopy(catalog)
                        key = draft.configure(event)
                    except SelectionError as exc:
                        send({"type": "mode", "success": False, "request": event.get("request"), "text": str(exc)})
                        continue
                if key is None:
                    ready, reason = None, "请选择列表中的其他模型。"
                elif fresh and not configured:
                    ready, reason = None, getattr(active, "config_error", None) or "请先配置模型。"
                else:
                    record = fresh and fields.get("asyncAgent") and event.get("diagnostics") is True
                    opener = partial(open_model, diagnostics=record, draft=draft)
                    ready, reason = await _switch(key, active, opener, write)
                if ready:
                    if draft is not None:
                        catalog, normal = draft, draft.open
                    previous = stack
                    active, generation, stack = ready
                    await previous.aclose()
                    selected, mode, configured = key, modes[key], True
                    send = partial(_send, write, generation)
                    fields = panel_fields()
                    configured = fields.get("configured", True)
                    if not fresh and fields.get("asyncAgent"):
                        try:
                            catalog.remember(key, configured=event["action"] == "configure_model")
                        except SelectionError as error:
                            fields["saveWarning"] = str(error)
                if fresh:
                    send(
                        {
                            "type": "session",
                            "diagnostics": getattr(active, "diagnostics", False),
                            "success": bool(ready),
                            "request": event.get("request"),
                            "text": reason,
                            "conversation": fields.get("conversation") if ready else None,
                        }
                    )
                    continue
                send(
                    {
                        "type": "mode",
                        "success": bool(ready),
                        "request": event.get("request"),
                        "mode": mode,
                        "configured": configured,
                        "restricted": restricted,
                        "text": reason or _scope_hint(active, mode, restricted),
                        **(active.configuration if mode == "realtime" else {}),
                        **fields,
                    }
                )
            elif mode == "normal":
                await _normal_command(active, event)
            elif configured:
                await _media_command(active, event, restricted)
    finally:
        if permission_task is not None:
            permission_task.cancel()
            await asyncio.gather(permission_task, return_exceptions=True)
        await stack.aclose()


def _preload_ordinary_agent():
    # Importing the desktop agent costs several seconds. Start it beside the panel process
    # so the microphone can become available as soon as the window is shown.
    from computer_use_agent import create_agent

    return create_agent


def _scope_hint(active, mode, restricted):
    if getattr(active, "scope_hint", None):
        return active.scope_hint
    if mode == "realtime":
        return (
            "仅观察 · 未共享窗口"
            if restricted
            else ("操作桌面 · 全局键鼠开启" if active.allow_global_input else "操作桌面 · 全局键鼠关闭")
        )
    if restricted:
        return "普通模式 · 仅限原指定窗口"
    config = active.agent.toolkit.config
    if config.mcp is not None:
        return "普通模式 · 桌面操作，输入权限由目标 MCP 配置"
    if config.allow_global_input:
        return "普通模式 · 桌面操作，原配置允许全局键鼠"
    return "普通模式 · 桌面操作，禁止全局键鼠"


async def launch(args, settings):
    catalog = getattr(args, "catalog", None)
    selected = getattr(args, "model_id", None)
    realtime = bool(catalog and catalog.mode(selected) == "realtime")

    extra = {"dev": True} if getattr(args, "dev", False) and args.text is None else {}
    if getattr(args, "async_agent", False):
        from .async_session import AsyncModels

        models = AsyncModels()
        async with _panel_channel(async_agent=True, **extra) as (reader, write):
            await serve(reader, write, catalog=models, normal=models.open, **extra)
        return None

    def normal(send, key=None):
        options = {"command_only": False} if args.text is not None else extra
        if not catalog:
            return _ordinary(settings, send, **options)
        value = catalog.ordinary(key)
        value.setdefault("continuous_observation", True)
        return _ordinary(_from_realtime(value) if realtime else value, send, **options)

    if args.text is not None:
        async with normal(lambda _: None, selected) as session:
            return await session.run(args.text.strip())
    if getattr(args, "voice", False):
        from computer_use_agent.voice.console import run

        await run(serve, args, settings)
        return None
    preload = None if realtime else asyncio.get_running_loop().run_in_executor(None, _preload_ordinary_agent)
    async with _panel_channel(realtime=realtime, **extra) as (reader, write):
        await serve(
            reader,
            write,
            normal=normal,
            realtime_config=getattr(args, "realtime_config", None),
            catalog=catalog,
            selected=selected,
            settings=settings,
            ready=preload,
            **extra,
        )
    return None


async def _serve_media(realtime_config=None, **extra):
    async with _panel_channel(realtime=True, **extra) as (reader, write):
        await serve(reader, write, realtime_config=realtime_config, **extra)


def _realtime_panel(realtime_config, **extra):
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
            asyncio.run(_serve_media(realtime_config, **extra))
    except KeyboardInterrupt:
        return 130
    except DesktopBuildError:
        raise
    except (ImportError, OSError, RuntimeError):
        report("实时悬浮窗启动失败，请检查 Electron 环境以及 realtime 和 agent 组件。", stream=sys.stderr)
        return 1
    return 0


def _select_model(args):
    if args.realtime and args.text is not None:
        raise SelectionError("单次实时任务请用 computer-use-realtime。")
    old_path = args.realtime_config or os.getenv("JIUWEN_CUA_REALTIME_CONFIG")
    if args.realtime and old_path and not any((args.config, args.model_id)):
        return None
    try:
        catalog = ModelCatalog.parse(read(args.config))
    except FileNotFoundError:
        raise SelectionError("找不到指定的模型配置文件。") from None
    if not catalog:
        if args.model_id is not None:
            raise SelectionError("--model-id 需要配置 models。")
        if args.realtime and args.config is not None:
            raise SelectionError("旧版实时配置请使用 --realtime-config。")
        return None
    if args.realtime_config is not None:
        raise SelectionError("models 已指定模型，请移除 --realtime-config。")
    required = None
    if args.realtime:
        required = "realtime"
    elif args.text is not None:
        required = "normal"
    args.model_id = catalog.select(args.model_id, mode=required)
    args.realtime = catalog.mode(args.model_id) == "realtime"
    return catalog


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="openJiuwen CUA · 文字和本机听写操作桌面。指令和任务观察将发送给模型。",
        allow_abbrev=False,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--async-agent", action="store_true", help="使用独立桌面助手，启用全局键鼠及无障碍树和截图")
    mode.add_argument("--legacy", action="store_true", help="使用原版 ComputerUseAgent 悬浮窗")
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="实时悬浮窗，检测到人声后发送原始语音。模型可在说完前执行明确指令，全局键鼠遵循宿主授权",
    )
    parser.add_argument("--realtime-config", type=Path, help="实时模式专用的模型配置 JSON，进入实时模式时读取")
    parser.add_argument("--config", type=Path, help="与 computer-use-agent 共用的模型配置")
    parser.add_argument("--model-id", help="启动时选择配置中的模型 ID")
    parser.add_argument("--dev", action="store_true", help="打开含逐轮诊断信息的开发版悬浮窗")
    parser.add_argument("--text", help="在真实桌面执行一条指令后退出，不打开悬浮窗")
    voice_setup = parser.add_mutually_exclusive_group()
    voice_setup.add_argument("--import-voice", type=Path, metavar="DIR", help="校验并导入本地听写或选声模型后退出")
    voice_setup.add_argument("--prepare-speakers", action="store_true", help="下载并校验 Conv-TasNet 和 CAM++ 后退出")
    parser.add_argument("--voice", action="store_true", help="用控制台进入语音模式，不打开悬浮窗")
    args = parser.parse_args(argv)
    if args.import_voice is not None or args.prepare_speakers:
        from computer_use_agent.voice.model import import_voice, prepare_speakers

        try:
            path, speakers = (None, prepare_speakers()) if args.prepare_speakers else import_voice(args.import_voice)
        except (OSError, ValueError, RuntimeError, HTTPException) as exc:
            hint = " 可用 --import-voice DIR 离线导入。" if args.prepare_speakers else ""
            report(f"语音模型准备失败：{exc}{hint}", stream=sys.stderr)
            return 1
        if path is not None:
            report(f"SenseVoice Small 听写模型已就绪：{path}")
        for speaker in speakers:
            report(f"选声模型已就绪：{speaker}")
        return 0
    if args.text is not None and not args.text.strip():
        parser.error("请提供非空指令")
    if args.voice and args.text is not None:
        parser.error("语音模式和 --text 不能同时使用")
    traditional = any((args.config, args.model_id, args.realtime, args.realtime_config, args.voice, args.text))
    if args.async_agent and traditional:
        parser.error("--async-agent 仅用于独立桌面悬浮窗，不能与传统或实时入口参数混用。")
    error = "请检查 Agent 模型配置或 QWEN_BASE_URL、QWEN_API_KEY。"
    try:
        args.catalog = None if args.async_agent else _select_model(args)
        if args.realtime and not args.catalog and not args.voice:
            return _realtime_panel(args.realtime_config, **({"dev": True} if args.dev else {}))
        settings = None
        if not args.catalog and not args.async_agent:
            try:
                settings = settings_for(args)
            except ValueError:
                # Never broaden a legacy desktop permission or send a custom endpoint's credentials elsewhere.
                if traditional or args.legacy:
                    raise
                if read() or os.getenv("QWEN_BASE_URL"):
                    raise
                args.async_agent = True
        error = "启动或执行失败，请检查推理服务、驱动及桌面权限。" + _UNCONFIRMED
        # The framework may print unfiltered request details. Only the terminal answer goes to stdout.
        # The optional voice console is itself the terminal, so its prompts must stay visible.
        voice_console = args.text is None and args.voice
        if voice_console:
            result = asyncio.run(launch(args, settings))
        else:
            with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
                result = asyncio.run(launch(args, settings))
        if result:
            report(result)
    except DesktopBuildError as exc:
        report(str(exc), stream=sys.stderr)
        return 1
    except SelectionError as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        return 130
    except ModuleNotFoundError:
        extra = "agent" if args.text is not None else "live"
        report(f"请使用 Python 3.11～3.13，在源码目录运行 uv sync --extra {extra}。", stream=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001 - never expose provider credentials through a CLI error
        report(error, stream=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
