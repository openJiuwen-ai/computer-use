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
from functools import partial
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from computer_use_native_tools.console import report

from computer_use_agent.cli import config as cli_config
from computer_use_agent.cli.config import MissingModel, build, load, read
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
async def _panel_channel(*, realtime=False, dev=False, async_agent=False, asr_model_dir=None):
    command = await asyncio.to_thread(desktop_command, dev=dev, realtime=realtime)
    overlay = async_agent and sys.platform in {"darwin", "win32"}
    if overlay:
        command = [*command, "--async-panel"]
    env = child_environment()
    if asr_model_dir is not None:
        env[cli_config.ASR_MODEL_DIR_ENV] = asr_model_dir
    child = await asyncio.create_subprocess_exec(
        *command,
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=65536,
    )
    try:
        # StreamWriter buffers in the event loop. The command stream stays independent of large replies.
        async with AsyncExitStack() as resources:
            if overlay:
                # Windows Electron can write a blank CRLF before the first protocol frame.
                async with asyncio.timeout(20):
                    first = await child.stdout.readline()
                    while first and not first.strip():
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
async def _ordinary(settings, send, *, dev=False, command_only=True, background=False):
    if background:
        from .background_session import BackgroundSession, background_settings

        settings = background_settings(settings)
        # Configure this panel host before the Harness initializes its default file handlers.
        from openjiuwen.core.common.logging.log_config import configure_log_config

        configure_log_config(
            {
                "level": "ERROR",
                "output": ["console"],
                "interface_output": ["console"],
                "performance_output": ["console"],
                "propagate": False,
            }
        )
    from openjiuwen.core.common.exception.errors import BaseError

    from computer_use_agent import create_agent

    try:
        model, config = build(settings, workspace=Path.home() / ".computer-use" / "agent" / "workspace")
    except (BaseError, ValueError, TypeError):
        if not command_only:
            raise
        raise SelectionError("无法初始化模型，请检查服务地址、模型名、协议和 API Key。") from None
    extra = {}
    if background:
        extra["output_instructions"] = (
            _SPEECH + '\nFor this background panel, prefer app.read(window=w, view="both") for window observations '
            "over the tree-only default above. Use directed App and Element operations. Preserve the user's focus."
        )
    elif command_only:
        extra["output_instructions"] = _SPEECH if dev else _COMMANDS
    trace = None
    if (dev or background) and not getattr(config, "browser", False):
        from .panel_trace import ordinary_trace

        def forward(event):
            if session.pending or session.closed:
                return
            if background and session.current:
                session.activity.event(event)
            if dev and (session.current or event.get("kind") == "cache"):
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

        if background:
            session = BackgroundSession(agent, send, settings, trace, model=model)
        else:
            session = Session(
                agent,
                publish,
                report=send,
                trace=trace,
                stream_text=dev or not command_only,
                require_completion=compact,
            )
        if not background and command_only and callable(getattr(model, "stream", None)):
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
    if background:
        from .desktop_activity import complete_sdk_logs

        try:
            await asyncio.to_thread(complete_sdk_logs, session.conversation)
        except OSError:
            send({"type": "diagnostics", "incomplete": True, "text": "后台日志未完整保存。"})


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


async def _switch(key, active, open_model, write, *, store=None, edit=None):
    if active and active.busy:
        return None, "请等待当前任务和语音处理结束。"
    generation = uuid4().hex
    async with AsyncExitStack() as stack:
        try:
            draft = await asyncio.to_thread(store.preview, edit) if edit is not None else None
            ready = await open_model(stack, key, partial(_send, write, generation), draft=draft)
            if getattr(ready, "config_error", None):
                return None, ready.config_error
            if edit is not None:
                # Keep the old conversation and file intact until the replacement can open.
                key = await asyncio.to_thread(store.save, edit)
        except SelectionError as error:
            return None, str(error)
        except ImportError:
            return None, "缺少模型或桌面依赖，请检查 agent 和 realtime 组件。"
        except Exception:  # noqa: BLE001 - configuration errors can contain provider secrets
            return None, "无法加载普通模式，请检查 Agent 模型配置。"
        return (key, ready, generation, stack.pop_all()), ""


async def _model_action(store, event, selected, active, send):
    """Probing and catalogue edits leave the current generation and its conversation intact."""
    action, key = event["action"], event.get("modelId")
    result = {"type": "model_result", "request": event.get("request")}
    try:
        if active and active.busy:
            raise SelectionError("请等待当前任务和语音处理结束。")
        if action == "test_model":
            from .model_probe import test_connection

            text = await test_connection(await asyncio.to_thread(store.preview, event), desktop=store.desktop)
        else:
            if action == "delete_model":
                await asyncio.to_thread(store.delete, key, selected)
                text = "已删除模型。"
            else:
                await asyncio.to_thread(store.set_default, key)
                text = "已设为默认模型，下次启动时生效。"
            result.update(store.panel(selected))
            if store.desktop and active and getattr(active, "execution_mode", None) != "background":
                result.update(executionMode="foreground", globalInput=True)
    except SelectionError as error:
        send(dict(result, success=False, text=str(error)))
    else:
        send(dict(result, success=True, text=text))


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


def _ordinary_startup_fields(source, selected, value):
    fields = source.panel(selected) if source else {}
    if fields.get("asyncAgent"):
        return fields
    if value:
        if not value.get("mcp"):
            fields["globalInput"] = value.get("allow_global_input", True)
        if not source and value.get("model"):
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
    store=None,
):
    """One command reader. Only a successful selection replaces the current Session or Stream."""
    if store:
        catalog = store.catalog
    if catalog:
        modes = {key: catalog.mode(key) for key in catalog.entries}
        selected = catalog.select(selected)
    elif store:
        modes, selected = {"": "normal"}, ""
    else:
        modes = {"normal": "normal", "realtime": "realtime"}
        selected = "normal" if normal else "realtime"

    active = standby = None
    desktop = bool(store and store.desktop)
    execution = "background" if desktop else "foreground"
    ordinary_settings = None
    common = store.common if store else catalog.common if catalog else {}

    async def open_model(stack, key, send, *, draft=None, diagnostics=False, target=None):
        nonlocal ordinary_settings
        realtime = draft.get("protocol") == "realtime" if draft else modes.get(key) == "realtime"
        if not realtime:
            if store:
                value = draft or await asyncio.to_thread(catalog.ordinary, key)
                if not desktop:
                    return await stack.enter_async_context(normal(send, value=value))

                def publish(event):
                    # A restored conversation follows the current panel generation. Ignore late
                    # callbacks from a previous model or the other execution mode.
                    if active is panel:
                        _send(write, generation, event)

                panel = None
                if (target or execution) == "background":
                    context = _ordinary(value, publish, dev=dev, background=True)
                else:
                    context = normal(publish, value=value, diagnostics=diagnostics)
                panel = await stack.enter_async_context(context)
                if hasattr(panel, "set_reasoning"):
                    panel.set_reasoning(store.reasoning)
                return panel
            if normal is None:
                # A legacy realtime launch resolves ordinary settings on entry, not on conversation reset.
                if key != selected or ordinary_settings is None:
                    ordinary_settings = _from_realtime(settings_for(argparse.Namespace(config=None)))
                return await stack.enter_async_context(
                    _ordinary(ordinary_settings, send, **({"dev": True} if dev else {}))
                )
            context = normal(send, key) if catalog else normal(send)
            return await stack.enter_async_context(context)
        from .realtime_ui import Stream

        if draft is None and key == selected and active is not None:
            # The previous turn has closed its socket. Keep the validated endpoint, never its media or callbacks.
            bridge = Stream(send, profile=active.profile)
        else:
            if draft:
                entry = {k: v for k, v in draft.items() if k != "protocol"}
            else:
                entry = await asyncio.to_thread(catalog.realtime, key) if catalog else None
            bridge = Stream.prepare(send, realtime_config, entry=entry)
        bridge.dev = dev
        bridge.allow_global_input = common.get("allow_global_input") is True and not restricted
        stack.push_async_callback(bridge.close)
        return bridge

    def panel_fields():
        source = store or catalog
        fields = source.panel(selected) if source else {}
        if desktop:
            fields.update(executionMode=execution, globalInput=execution == "foreground")
        if (dev or desktop) and getattr(active, "conversation", None):
            fields["conversation"] = active.conversation
        if mode == "normal":
            config = getattr(getattr(getattr(active, "agent", None), "toolkit", None), "config", None)
            if config is not None and not config.mcp:
                fields["globalInput"] = config.allow_global_input
            if not catalog and getattr(active, "model_name", None):
                fields["model"] = active.model_name
        elif active:
            fields["globalInput"] = active.allow_global_input
        return fields

    mode = modes[selected]
    generation = None
    permission_task = logs_task = None
    voice_settings = None
    stack = AsyncExitStack()
    try:
        send = partial(_send, write, generation)
        startup_error = ""
        try:
            if store and not catalog:
                raise SelectionError("请先配置模型。")
            initial = None
            if mode == "normal":
                # Resolve credentials once, then enable typing while the Agent finishes importing.
                initial = await asyncio.to_thread(catalog.ordinary, selected) if catalog else settings
                fields = _ordinary_startup_fields(store or catalog, selected, initial)
                send(dict(fields, type="status", busy=False, text="请输入或听写指令"))
                if ready is not None:
                    with suppress(ImportError):
                        await ready
            active = await open_model(stack, selected, send, draft=initial if store else None)
        except SelectionError as error:
            if not store:
                raise
            startup_error = str(error)
        configured = active is not None and (mode == "normal" or not active.config_error)
        fields = panel_fields()
        if startup_error:
            send(dict(fields, type="status", mode=mode, busy=False, configured=configured, configError=startup_error))
        elif mode != "normal":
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
            action = event.get("action")
            if action == "voice_settings":
                if voice_settings is None:
                    from .voice_settings import VoiceSettings

                    voice_settings = VoiceSettings(store)
                send(await asyncio.to_thread(voice_settings.handle, event))
                continue
            if desktop and action == "set_reasoning":
                reason = ""
                try:
                    if active and active.busy:
                        raise SelectionError("请等待当前任务和语音处理结束。")
                    store.set_reasoning(event.get("stage"), event.get("enabled"))
                    for panel in (active, standby[0] if standby else None):
                        if panel and hasattr(panel, "set_reasoning"):
                            panel.set_reasoning(store.reasoning)
                except SelectionError as error:
                    reason = str(error)
                send({
                    "type": "reasoning",
                    "request": event.get("request"),
                    "success": not reason,
                    "reasoning": store.reasoning,
                    "text": reason,
                })
                continue
            if desktop and action == "model_capabilities":
                from .model_store import inspect_profile

                try:
                    caps = inspect_profile(event)
                except (ValueError, TypeError, KeyError):
                    caps = {}
                send({"type": "model_caps", "request": event.get("request"), "capabilities": caps})
                continue
            if desktop and action == "frontend_event":
                data = event.get("data")
                if not active or not isinstance(event.get("kind"), str):
                    continue
                if isinstance(data, dict) and not {"kind", "self"} & data.keys():
                    active.frontend_event(event)
                continue
            if desktop and action == "switch_execution":
                target = event.get("executionMode")
                reason = ""
                if not isinstance(event.get("request"), str) or target not in ("background", "foreground"):
                    reason = "请选择前台或后台操作。"
                elif not configured:
                    # Remember the user's choice before the first connection is saved.
                    execution = target
                elif active.busy:
                    reason = "请等待当前任务和语音处理结束。"
                elif target != execution:
                    if standby is None:
                        ready, reason = await _switch(selected, active, partial(open_model, target=target), write)
                        if ready:
                            standby = ready[1], ready[3]
                    if standby is not None:
                        # Both modes share the panel counter, never a model history or tool producer.
                        standby[0].revision = active.revision
                        (active, stack), standby = standby, (active, stack)
                        execution = target
                        fields = panel_fields()
                send(
                    {
                        "type": "execution",
                        "request": event.get("request"),
                        "success": not reason,
                        "asyncAgent": True,
                        "executionMode": execution,
                        "globalInput": configured and execution == "foreground",
                        "conversation": fields.get("conversation"),
                        "diagnostics": getattr(active, "diagnostics", False),
                        "text": reason,
                    }
                )
                continue
            if desktop and action == "activity_logs":
                op = event.get("op")
                if op not in ("stats", "clean", "details", "export", "open"):
                    continue
                if logs_task and not logs_task.done():
                    send({"type": "log_result", "op": op, "success": False, "text": "日志处理中，请稍后重试。"})
                elif active:
                    logs_task = asyncio.create_task(active.activity_logs(op))
                else:
                    from .async_session import manage_logs

                    logs_task = asyncio.create_task(manage_logs(send, op))
                continue
            if action in ("export_diagnostics", "open_diagnostics") and active and fields.get("asyncAgent"):
                await active.diagnostic_action(action)
                continue
            if store and action in ("test_model", "delete_model", "default_model"):
                await _model_action(store, event, selected, active, send)
                if catalog is not store.catalog:
                    catalog = store.catalog
                    modes = {key: catalog.mode(key) for key in catalog.entries}
                    fields = panel_fields()
                continue
            edit = event if store and action == "save_model" else None
            if edit or action in ("switch_model", "switch_mode", "new_session"):
                # Always acknowledge the request so the panel can leave its pending state on failure.
                key = _selection(event, selected, modes, catalog)
                fresh = event["action"] == "new_session"
                if edit:
                    ready, reason = await _switch(None, active, open_model, write, store=store, edit=edit)
                elif key is None:
                    ready, reason = None, "请选择列表中的其他模型。"
                elif fresh and not configured:
                    ready, reason = None, startup_error or active.config_error
                else:
                    record = fresh and fields.get("asyncAgent") and event.get("diagnostics") is True
                    opener = partial(open_model, diagnostics=record)
                    ready, reason = await _switch(key, active, opener, write)
                if ready:
                    previous = stack
                    key, active, generation, stack = ready
                    if edit:
                        catalog = store.catalog
                        modes = {name: catalog.mode(name) for name in catalog.entries}
                    if not fresh and standby is not None:
                        await standby[1].aclose()
                        standby = None
                    await previous.aclose()
                    selected, mode, configured = key, modes[key], True
                    send = partial(_send, write, generation)
                    fields = panel_fields()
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
                        **(active.configuration if mode == "realtime" and active else {}),
                        **fields,
                    }
                )
            elif mode == "normal" and configured:
                await _normal_command(active, event)
            elif configured:
                await _media_command(active, event, restricted)
    finally:
        if permission_task is not None:
            permission_task.cancel()
            await asyncio.gather(permission_task, return_exceptions=True)
        try:
            await stack.aclose()
        finally:
            if standby is not None:
                await standby[1].aclose()
            if logs_task:
                await asyncio.gather(logs_task, return_exceptions=True)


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


def _panel_options(store, **options):
    # A standalone realtime panel can switch to ordinary dictation using the default configuration.
    directory = store.asr_model_dir if store else cli_config.asr_model_dir()
    if directory is not None:
        options["asr_model_dir"] = directory
    return options


async def launch(args, settings):
    catalog = getattr(args, "catalog", None)
    selected = getattr(args, "model_id", None)
    store = getattr(args, "store", None)
    realtime = bool(catalog and catalog.mode(selected) == "realtime")

    extra = {"dev": True} if getattr(args, "dev", False) and args.text is None else {}
    if getattr(args, "async_agent", False):
        from .async_session import AsyncModels

        models = AsyncModels()
        async with _panel_channel(**_panel_options(models, async_agent=True, **extra)) as (reader, write):
            await serve(reader, write, store=models, normal=models.open, **extra)
        return None

    def normal(send, key=None, *, value=None):
        options = {"command_only": False} if args.text is not None else extra
        if value is None:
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
    async with _panel_channel(**_panel_options(store, realtime=realtime, **extra)) as (reader, write):
        await serve(
            reader,
            write,
            normal=normal,
            realtime_config=getattr(args, "realtime_config", None),
            catalog=catalog,
            selected=selected,
            settings=settings,
            ready=preload,
            store=store,
            **extra,
        )
    return None


async def _serve_media(realtime_config=None, **extra):
    async with _panel_channel(**_panel_options(None, realtime=True, **extra)) as (reader, write):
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


def _desktop_store(args, settings):
    from .model_store import ModelStore

    path = args.config or cli_config.config_path()
    profile = None
    if not args.catalog and not args.config:
        # A separate realtime profile joins the editable list only on the first explicit save.
        legacy = args.realtime_config or os.getenv("JIUWEN_CUA_REALTIME_CONFIG") or path.with_name("realtime.json")
        if args.realtime or (settings and Path(legacy).is_file()):
            from .realtime_config import ProfileError, load_profile

            try:
                profile = load_profile(args.realtime_config)
            except ProfileError as error:
                if args.realtime:
                    raise SelectionError(str(error)) from None
    return ModelStore(path, args.catalog, settings=settings, realtime=profile)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="openJiuwen CUA · 文字和本机听写操作桌面。指令和任务观察将发送给模型。",
        allow_abbrev=False,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--async-agent", action="store_true", help="使用独立桌面悬浮窗，默认后台操作，可切换至前台操作")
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
        if args.catalog and not (traditional or args.legacy or args.catalog.common):
            # Saving the first desktop model should keep the next plain launch in the same mode.
            entry = args.catalog.entries[args.model_id]
            client = entry.get("model_client_config")
            base = entry.get("api_base") or (client.get("api_base") if isinstance(client, dict) else None)
            args.async_agent = (
                args.catalog.protocol(args.model_id) != "realtime"
                and isinstance(base, str)
                and bool(base.strip())
                and cli_config.desktop_by_default()
            )
        separate = args.realtime_config or os.getenv("JIUWEN_CUA_REALTIME_CONFIG")
        standalone_realtime = args.realtime and separate and not args.catalog
        if standalone_realtime and not args.voice:
            return _realtime_panel(args.realtime_config, **({"dev": True} if args.dev else {}))
        desktop = args.text is None and not args.voice
        settings = None
        if not args.async_agent and not args.catalog and not (desktop and args.realtime):
            try:
                settings = settings_for(args)
            except MissingModel:
                if not desktop:
                    raise
                # Only an unconfigured desktop can default to the full-input AsyncAgent.
                args.async_agent = not (traditional or args.legacy or read() or os.getenv("QWEN_BASE_URL"))
        if desktop and not args.async_agent:
            args.store = _desktop_store(args, settings)
            if args.realtime and not args.catalog:
                args.catalog = args.store.catalog
                args.model_id = args.catalog.select(mode="realtime")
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
