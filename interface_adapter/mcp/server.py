# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""MCP protocol endpoint in the parent process: tools, capabilities, and request validation."""

import argparse
import asyncio
import logging
import os
import signal
import sys
from uuid import UUID

from computer_use.compile import ExperienceLibrary
from computer_use.diagnostics import SDK_VERSION
from computer_use.native.preview import latest_preview_sink
from computer_use.protocol.primitives import trim
from computer_use.protocol.schema import obj, string

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server

from .instructions import CODE_DESCRIPTION, DESCRIPTION, EXPERIENCE_HINT, RESET_DESCRIPTION, TITLE_DESCRIPTION
from .preview import PreviewStream
from .preview.resources import UI_MIME, UI_URI
from .preview.resources import register as register_preview
from .session import ExecutionSession
from .windows_banner import DEFAULT_AGENT_DISPLAY_NAME, WindowsExecutionBanner

_input = obj(dict(title=string(min=1, max=200).optional(), code=string(min=1, max=65536)))
_empty = obj({})

_LOG = logging.getLogger(__name__)


def capabilities():
    platform = "macos" if sys.platform == "darwin" else "windows" if sys.platform == "win32" else sys.platform
    return types.ServerCapabilities(
        tools=types.ToolsCapability(),
        resources=types.ResourcesCapability(),
        experimental={
            "computer-use-host": dict(version=1, platform=platform),
            **({"computer-use-activity-scope": {"version": 1}} if platform == "macos" else {}),
            "computer-use-preview": dict(version=2),
            "computer-use-demo-foreground": dict(version=1),
        },
    )


def _supports(client_capabilities, key, version):
    value = client_capabilities.get(key, {})
    return isinstance(value, dict) and type(value.get("version")) in (int, float) and value["version"] == version


class ComputerUseServer:
    def __init__(self, *, allow_global_input=True, agent_display_name=DEFAULT_AGENT_DISPLAY_NAME, browser=None):
        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        self.allow_global_input = allow_global_input and browser is None
        self.server = Server("computer-use", version=SDK_VERSION)
        self.session = None
        self._closing = None
        self.browser = browser
        if browser is not None:
            # Install a different surface at startup. No REPL, reset, preview or experience callbacks.
            browser.register(self.server)
            return
        self._banner = WindowsExecutionBanner(agent_display_name) if sys.platform == "win32" else None
        self.preview = PreviewStream(lambda output: self.session.configure_preview(output) if self.session else None)
        experiences = ExperienceLibrary() if os.environ.get("COMPUTER_USE_EXPERIENCE_DISABLED") != "1" else None
        register_preview(self.server, self.preview, experiences=experiences)

        @self.server.list_tools()
        async def list_tools():
            try:
                client = self.server.request_context.session.client_params
            except LookupError:
                client = None
            extensions = getattr(client.capabilities, "extensions", {}) if client else {}
            ui = extensions.get("io.modelcontextprotocol/ui", {}) if isinstance(extensions, dict) else {}
            supports_ui = isinstance(ui, dict) and UI_MIME in (ui.get("mimeTypes") or ())
            return [
                types.Tool(
                    name="computer_use",
                    _meta={"ui": {"resourceUri": UI_URI}} if supports_ui else None,
                    description=DESCRIPTION if experiences is not None else DESCRIPTION.replace(EXPERIENCE_HINT, ""),
                    inputSchema=dict(
                        type="object",
                        properties=dict(
                            title=dict(
                                type="string",
                                minLength=1,
                                maxLength=200,
                                description=TITLE_DESCRIPTION,
                            ),
                            code=dict(
                                type="string",
                                minLength=1,
                                maxLength=65536,
                                description=CODE_DESCRIPTION,
                            ),
                        ),
                        required=["code"],
                        additionalProperties=False,
                    ),
                    annotations=types.ToolAnnotations(
                        readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
                    ),
                ),
                types.Tool(
                    name="computer_use_reset",
                    description=RESET_DESCRIPTION,
                    inputSchema=dict(type="object", properties={}, additionalProperties=False),
                    annotations=types.ToolAnnotations(
                        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
                    ),
                ),
            ]

        @self.server.call_tool(validate_input=False)
        async def call_tool(name, arguments):
            if name == "computer_use_reset":
                _empty.parse(arguments)
                result = (
                    await self.session.reset()
                    if self.session is not None
                    else dict(
                        content=[
                            dict(
                                type="text",
                                text="Execution session: inactive. Capture streams: inactive.",
                            )
                        ]
                    )
                )
                return types.CallToolResult.model_validate(result)
            if name != "computer_use":
                raise ValueError("Unknown tool: " + name)
            context = self.server.request_context
            metadata = context.meta.model_dump() if context.meta is not None else {}
            activity = metadata.get("computer-use-activity-scope")
            scope = None
            if activity is not None:
                if not isinstance(activity, dict) or activity.keys() not in ({"id"}, {"id", "end"}):
                    raise ValueError("Invalid host activity scope")
                scope = str(UUID(activity["id"]))
                if "end" in activity:
                    if activity["end"] is not True or arguments:
                        raise ValueError("Ending host activity accepts no code")
                    result = await self._execution_session(context).end_activity_scope(scope)
                    return types.CallToolResult.model_validate(result)
            # Validate UTF-16 lengths consistently with the existing protocol;
            # the SDK's JSON Schema validation uses Python character counts.
            arguments = dict(arguments)
            if isinstance(arguments.get("title"), str):
                arguments["title"] = trim(arguments["title"])
            args = _input.parse(arguments)
            if not trim(args["code"]):
                raise ValueError("code must not be blank")
            session = self._execution_session(context)
            progress_token = metadata.get("progressToken")
            progress = 0

            async def report_progress():
                nonlocal progress
                progress += 1
                try:
                    await context.session.send_progress_notification(
                        progress_token, progress, related_request_id=context.request_id
                    )
                except Exception:
                    _LOG.debug("Progress notification could not be delivered.", exc_info=True)

            result = await session.execute(
                args["code"],
                title=args.get("title"),
                **({"activity_scope": scope} if scope is not None else {}),
                on_progress=report_progress if progress_token is not None else None,
            )
            return types.CallToolResult.model_validate(result)

    def _execution_session(self, context):
        if self.session is None:
            if self._closing is not None:
                raise ValueError("Execution session is closed.")
            client = context.session.client_params
            experimental = client.capabilities.experimental or {} if client is not None else {}

            async def preview(event):
                notice = types.ServerNotification.model_construct(
                    root=types.Notification(method="notifications/computer-use/preview", params=event)
                )
                await context.session.send_notification(notice)

            self.session = ExecutionSession(
                None,
                latest_preview_sink(preview) if _supports(experimental, "computer-use-preview", 2) else None,
                _supports(experimental, "computer-use-demo-foreground", 1)
                and experimental["computer-use-demo-foreground"].get("enabled") is True,
                allow_global_input=self.allow_global_input,
                banner=self._banner,
            )
            self.session.preview_stream = self.preview
        return self.session

    async def close(self):
        if self._closing is None:
            self._closing = asyncio.create_task(self._close())
        await asyncio.shield(self._closing)

    async def _close(self):
        if self.browser is not None:
            await self.browser.close()
            return
        try:
            if self.session is not None:
                await self.session.close()
        finally:
            try:
                await self.preview.close()
            finally:
                if self._banner is not None:
                    await self._banner.close()

    async def run(self):
        offered = (
            types.ServerCapabilities(tools=types.ToolsCapability())
            if self.browser is not None else capabilities()
        )
        try:
            async with stdio_server() as (read, write):
                await self.server.run(
                    read,
                    write,
                    InitializationOptions(
                        server_name="computer-use", server_version=SDK_VERSION, capabilities=offered
                    ),
                )
        finally:
            await self.close()


async def main(*, allow_global_input=True, agent_display_name=DEFAULT_AGENT_DISPLAY_NAME, browser=None):
    host = ComputerUseServer(
        allow_global_input=allow_global_input, agent_display_name=agent_display_name, browser=browser
    )
    task = asyncio.current_task()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, task.cancel)
        except RuntimeError:
            _LOG.debug("Progress notification could not be delivered.", exc_info=True)
    try:
        await host.run()
    except asyncio.CancelledError:
        _LOG.debug("Progress notification could not be delivered.", exc_info=True)


def cli(argv=None):
    parser = argparse.ArgumentParser(description="Computer Use stdio MCP host")
    parser.add_argument(
        "--allow-global-input",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Allow global mouse and keyboard input (default: enabled); qualified low-impact routes remain preferred",
    )
    browser = parser.add_argument_group("browser-only session")
    browser.add_argument("--browser", action="store_true", help="Expose only browser_action in a managed window.")
    browser.add_argument(
        "--browser-headless", action="store_true", help="Use browser mode without native window input."
    )
    browser.add_argument("--browser-backend", choices=("playwright", "cdp"), help="Host choice for this session.")
    browser.add_argument("--browser-executable", help="Host-selected Chrome executable for browser mode.")
    browser.add_argument("--browser-timeout-ms", type=int, help="Per-action budget, including grounding (default 15000).")
    display = parser.add_argument_group("optional display settings")
    display.add_argument(
        "--agent-display-name", default=DEFAULT_AGENT_DISPLAY_NAME,
        help="Name shown in the Windows activity banner (default: %(default)s)",
    )
    isolated = parser.add_argument_group("isolated desktop")
    isolated.add_argument(
        "--desktop", choices=("main", "isolated"), default="main",
        help="Run the worker on the main desktop (default) or in a Windows child session.",
    )
    isolated.add_argument(
        "--isolated-preview", choices=("visible", "hidden"), default="visible",
        help="Show a live preview of the isolated desktop (default: visible).",
    )
    isolated.add_argument(
        "--isolated-size",
        default="1872x1248",
        help="Isolated desktop size (default: %(default)s).",
    )
    isolated.add_argument(
        "--isolated-topmost",
        action="store_true",
        help="Keep the isolated preview above other windows.",
    )
    isolated.add_argument(
        "--isolated-timeout",
        type=int,
        default=120,
        help="Seconds to wait for the isolated desktop (default: %(default)s).",
    )
    args = parser.parse_args(argv)
    if args.browser or args.browser_headless:
        from .browser import BrowserWorker

        if args.desktop != "main":
            parser.error("Browser mode requires the main desktop.")
        if args.browser_timeout_ms is not None and args.browser_timeout_ms <= 0:
            parser.error("--browser-timeout-ms must be positive.")
        worker = BrowserWorker(
            backend=args.browser_backend or "playwright",
            headless=args.browser_headless, executable=args.browser_executable, timeout_ms=args.browser_timeout_ms or 15000
        )
        asyncio.run(main(allow_global_input=False, browser=worker))
        return
    if args.browser_backend or args.browser_executable is not None or args.browser_timeout_ms is not None:
        parser.error("Browser options require --browser or --browser-headless.")
    if args.desktop == "isolated":
        from .isolated import run_isolated

        try:
            width, height = (int(value) for value in args.isolated_size.lower().split("x", 1))
        except ValueError:
            parser.error("--isolated-size must look like 1872x1248")
        if width < 320 or height < 240:
            parser.error("--isolated-size must be at least 320x240")
        if args.isolated_timeout < 10:
            parser.error("--isolated-timeout must be at least 10 seconds")
        worker_args = [
            "--allow-global-input" if args.allow_global_input else "--no-allow-global-input",
            "--agent-display-name",
            args.agent_display_name,
        ]
        try:
            run_isolated(
                preview=args.isolated_preview == "visible",
                size=(width, height),
                topmost=args.isolated_topmost,
                worker_args=tuple(worker_args),
                timeout=args.isolated_timeout,
            )
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
        return
    asyncio.run(main(allow_global_input=args.allow_global_input, agent_display_name=args.agent_display_name))


if __name__ == "__main__":
    cli()
