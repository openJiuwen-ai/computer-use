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

from computer_use.browser.worker import BrowserWorker
from computer_use.compile import ExperienceLibrary
from computer_use.diagnostics import SDK_VERSION
from computer_use.native.preview import latest_preview_sink
from computer_use.protocol.primitives import is_exact_type, trim
from computer_use.protocol.schema import obj, string

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server

from . import browser as browser_protocol
from .background_click import CAPABILITY as BACKGROUND_CLICK
from .instructions import CODE_DESCRIPTION, EXPERIENCE_HINT, RESET_DESCRIPTION, TITLE_DESCRIPTION, input_description
from .preview import PreviewStream
from .preview.resources import UI_MIME, UI_URI
from .preview.resources import register as register_preview
from .session import ExecutionSession, background_click_only, clear_tree_baselines, unsent_script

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
            **({BACKGROUND_CLICK: {"version": 1}} if platform == "macos" else {}),
            "computer-use-preview": {"version": 2, "metadata": True},
            "computer-use-observation-history": {"version": 1},
            "computer-use-demo-foreground": dict(version=1),
        },
    )


def _supports(client_capabilities, key, version):
    value = client_capabilities.get(key, {})
    return isinstance(value, dict) and type(value.get("version")) in (int, float) and value["version"] == version


class ComputerUseServer:
    def __init__(self, *, allow_global_input=True, input_mode="default", browser=None, with_browser=False):
        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        self.allow_global_input = allow_global_input and browser is None
        self.input_mode = input_mode
        description = input_description(input_mode)
        self.server = Server("computer-use", version=SDK_VERSION)
        self.session = None
        self._closing = None
        self.browser = browser
        self.web = None
        if with_browser:
            if browser is not None:
                raise ValueError("Choose either a mixed or a browser-only host")
            # The worker opens its private Chrome only on first use.
            self.web = BrowserWorker(backend="cdp", headless=not self.allow_global_input)
        if browser is not None:
            # Install a different surface at startup. No REPL, reset, preview or experience callbacks.
            browser_protocol.register(self.server, browser)
            return
        self.preview = PreviewStream(lambda output: self.session.configure_preview(output) if self.session else None)
        experiences = ExperienceLibrary() if os.environ.get("COMPUTER_USE_EXPERIENCE_DISABLED") != "1" else None

        def read_progress(**identity):
            if self.session is None or self._closing is not None:
                return {"progress": None}
            return self.session.read_progress(**identity)

        register_preview(self.server, self.preview, experiences=experiences, progress=read_progress)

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
                    description=description if experiences is not None else description.replace(EXPERIENCE_HINT, ""),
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
                *([browser_protocol.tool(self.web)] if self.web else []),
            ]

        @self.server.call_tool(validate_input=False)
        async def call_tool(name, arguments):
            if name == browser_protocol.TOOL_NAME and self.web:
                return browser_protocol.project(await self.web.call(arguments))
            if name == "computer_use_reset":
                _empty.parse(arguments)
                recovery = None
                if self.session is not None:
                    meta = self.server.request_context.meta
                    recovery = meta.model_dump().get("computer-use-recover-request") if meta else None
                    if recovery is not None and not is_exact_type(recovery, int):
                        raise ValueError("Invalid interrupted request ID")
                if self.web and recovery is None:
                    # A recovery reset must never throw away an unrelated browser task.
                    await self.web.close()
                    self.web = BrowserWorker(backend="cdp", headless=not self.allow_global_input)
                result = (
                    await self.session.reset(recover_request=recovery)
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
            try:
                args = _input.parse(arguments)
                if not trim(args["code"]):
                    raise ValueError("code must not be blank")
                session = self._execution_session(context)
            except ValueError as error:
                return types.CallToolResult.model_validate(unsent_script(str(error)))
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

            click = background_click_only.set(metadata.get(BACKGROUND_CLICK) is True)
            token = clear_tree_baselines.set(metadata.get("computer-use-clear-baselines") is True)
            try:
                result = await session.execute(
                    args["code"],
                    title=args.get("title"),
                    request_id=context.request_id,
                    **({"activity_scope": scope} if scope is not None else {}),
                    on_progress=report_progress if progress_token is not None else None,
                )
            finally:
                clear_tree_baselines.reset(token)
                background_click_only.reset(click)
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
                allow_global_input=self.allow_global_input, input_mode=self.input_mode,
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
                if self.web:
                    await self.web.close()
            finally:
                await self.preview.close()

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


async def main(*, allow_global_input=True, input_mode="default", browser=None, with_browser=False):
    host = ComputerUseServer(
        allow_global_input=allow_global_input, input_mode=input_mode, browser=browser, with_browser=with_browser,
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
    parser.add_argument("--input-mode", choices=("default", "foreground"), default="default",
                        help="Use the foreground mouse and keyboard for macOS and Windows app input.")
    parser.add_argument("--with-browser", action="store_true", help="Add managed CDP actions to the desktop session.")
    browser = parser.add_argument_group("browser-only session")
    browser.add_argument("--browser", action="store_true", help="Expose only browser_action in a managed window.")
    browser.add_argument(
        "--browser-headless", action="store_true", help="Use browser mode without native window input."
    )
    browser.add_argument("--browser-backend", choices=("playwright", "cdp"), help="Host choice for this session.")
    browser.add_argument("--browser-chooser-cancel", action="store_true",
                         help="Allow one verified Open panel check with Cancel only (Mac, headed CDP).")
    browser.add_argument("--browser-executable", help="Host-selected Chrome executable for browser mode.")
    browser.add_argument(
        "--browser-timeout-ms", type=int, help="Per-action budget, including grounding (default 15000)."
    )
    # Existing MCP launch configurations may still pass the retired display name.
    parser.add_argument("--agent-display-name", help=argparse.SUPPRESS)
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
        help="Isolated desktop size, such as 1872x1248. Omit to fit the primary screen.",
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
    browser_only = args.browser or args.browser_headless
    if args.with_browser and (browser_only or args.desktop != "main"):
        parser.error("--with-browser requires the ordinary desktop host.")
    headed_cdp = args.browser and not args.browser_headless and args.browser_backend == "cdp"
    if args.browser_chooser_cancel and not headed_cdp:
        parser.error("--browser-chooser-cancel requires --browser --browser-backend cdp with a visible window.")
    if browser_only:
        if args.input_mode != "default":
            parser.error("Browser mode does not support foreground desktop input.")

        if args.desktop != "main":
            parser.error("Browser mode requires the main desktop.")
        if args.browser_timeout_ms is not None and args.browser_timeout_ms <= 0:
            parser.error("--browser-timeout-ms must be positive.")
        worker = BrowserWorker(
            backend=args.browser_backend or "playwright",
            headless=args.browser_headless,
            executable=args.browser_executable,
            timeout_ms=args.browser_timeout_ms or 15000,
            **({"chooser_cancel": True} if args.browser_chooser_cancel else {}),
        )
        asyncio.run(main(allow_global_input=False, browser=worker))
        return
    if args.browser_backend or args.browser_executable is not None or args.browser_timeout_ms is not None:
        parser.error("Browser options require --browser or --browser-headless.")
    if args.desktop == "isolated":
        from .isolated import run_isolated

        size = None
        if args.isolated_size:
            try:
                width, height = (int(value) for value in args.isolated_size.lower().split("x", 1))
            except ValueError:
                parser.error("--isolated-size must look like 1872x1248")
            if width < 320 or height < 240:
                parser.error("--isolated-size must be at least 320x240")
            size = (width, height)
        if args.isolated_timeout < 10:
            parser.error("--isolated-timeout must be at least 10 seconds")
        try:
            run_isolated(
                preview=args.isolated_preview == "visible",
                size=size,
                topmost=args.isolated_topmost,
                worker_args=(
                    "--allow-global-input" if args.allow_global_input else "--no-allow-global-input",
                    *(("--input-mode", args.input_mode) if args.input_mode != "default" else ()),
                ),
                timeout=args.isolated_timeout,
            )
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
        return
    options = {"with_browser": True} if args.with_browser else {}
    asyncio.run(main(allow_global_input=args.allow_global_input, input_mode=args.input_mode, **options))


if __name__ == "__main__":
    cli()
