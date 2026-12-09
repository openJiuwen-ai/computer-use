"""Expose the desktop sub-agent and its settings through JiuwenSwarm's extension bus."""

import asyncio
import logging
import subprocess
from pathlib import Path

from openjiuwen.core.events import HandlerLevel
from openjiuwen.core.single_agent import AgentCard
from openjiuwen.harness.schema.config import SubAgentConfig

from jiuwenswarm.extensions_v2.subagents import SUBAGENT_CONTRIBUTIONS, SubagentContribution
from jiuwenswarm.extensions_v2.webui.constants import WebUIEvent
from jiuwenswarm.extensions_v2.webui.models import RenderNode, RenderStatus, UiActionOutput, UiRenderInput

from .backend import backend_reason, load_runtime
from .preferences import PACKAGE_ID, preferences, update_preference
from .prompt import (
    build_cua_app_launch_prompt,
    build_cua_repl_prompt,
    build_cua_task_prompt,
    build_cua_unavailable_prompt,
)

logger = logging.getLogger(__name__)

SETTINGS = "computer-use.enabled"
REASONS = {
    "backend_missing": {"zh": "没有可用的桌面驱动或桌面会话。", "en": "No desktop driver or session is available."},
    "unsupported_platform": {"zh": "当前平台暂不支持电脑操作。", "en": "Computer Use does not support this platform."},
    "runtime_restart_required": {"zh": "重启 JiuwenSwarm 后即可使用更新的插件。",
                                 "en": "Restart JiuwenSwarm to use the updated plugin."},
    "native_build_failed": {"zh": "电脑操作驱动构建失败。", "en": "The desktop driver build failed."},
}


def _positive_int(value, default):
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    if isinstance(value, str) and value.isdecimal() and int(value) > 0:
        return int(value)
    return default


def _build_subagent(context, options):
    from computer_use_mcp.instructions import DESCRIPTION
    from openjiuwen.harness.rails.model_anomaly_detection_rail import ModelAnomalyDetectionRail
    from openjiuwen.harness.rails.multimodal_context_summarizer_rail import MultimodalContextSummarizerRail
    from openjiuwen.harness.rails.tool_call_resilience_rail import ToolCallResilienceRail

    from .rail import CuaExtensionRail, DesktopProgressRail
    from .tool import repl_card

    language = context.language
    policy = (build_cua_app_launch_prompt(language), build_cua_repl_prompt(language), DESCRIPTION)
    pause = options.get("pause_on_user_input") in (True, "true")
    keep = _positive_int(options.get("snapshot_keep_last_k"), 3)
    description = (
        "Operate and inspect local desktop apps with cua_repl."
        if language == "en" else "使用 cua_repl 查看和操作本机桌面应用。"
    )
    return SubAgentConfig(
        agent_card=AgentCard(name="cua_agent", description=description),
        model=context.model,
        system_prompt="\n\n".join(policy),
        language=language,
        max_iterations=_positive_int(options.get("max_iterations"), 100),
        parallel_tool_calls=False,
        enable_read_image_multimodal=True,
        tools=[repl_card("desktop")],
        rails=[
            DesktopProgressRail(),
            CuaExtensionRail(pause_on_user_input=pause),
            MultimodalContextSummarizerRail(keep),
            ModelAnomalyDetectionRail(),
            ToolCallResilienceRail(),
        ],
    )


class ComputerUseExtension:
    """One installation contributes settings and session-local desktop delegation."""

    def register(self, registrar):
        load_runtime()
        registrar.register_event_handler(SUBAGENT_CONTRIBUTIONS, self.collect, {}, HandlerLevel.USER)
        target = {
            "target.slot_id": "application.settings",
            "target.instance_key": SETTINGS,
            "target.package_id": PACKAGE_ID,
        }
        registrar.register_event_handler(WebUIEvent.READY.value, self.settings, target, HandlerLevel.USER)
        registrar.register_event_handler(WebUIEvent.CHANGE.value, self.settings, target, HandlerLevel.USER)

    async def collect(self, event, ops, next_handler):
        contributions = await next_handler(event)
        options = preferences()
        if options.get("enabled") is not True:
            return contributions
        context = event.event_input
        from openjiuwen.harness.image_modality_probe import get_cached_image_support

        reason = await asyncio.to_thread(backend_reason)
        missing_vision = context.model is None or get_cached_image_support(context.model) is False
        revision = (type(self), context.language, context.browser_available, reason, missing_vision, repr(options))
        if reason or missing_vision:
            return (*contributions, SubagentContribution(
                PACKAGE_ID,
                revision,
                None,
                guidance=build_cua_unavailable_prompt(context.language, backend_available=not reason),
            ))
        from .approval import CuaDelegationApprovalRail

        return (*contributions, SubagentContribution(
            PACKAGE_ID,
            revision,
            _build_subagent(context, options),
            parent_rail=CuaDelegationApprovalRail(context.language),
            guidance=build_cua_task_prompt(context.language, browser_available=context.browser_available),
            synchronous=True,
            managed_cancellation=True,
        ))

    @staticmethod
    async def settings(event, ops, next_handler):
        receipt = await next_handler(event)
        if not receipt.accepted:
            return receipt
        request = event.event_input
        reason = await asyncio.to_thread(backend_reason)
        if request.event_type == WebUIEvent.CHANGE.value and not reason:
            value = request.payload.get("checked")
            if not isinstance(value, bool):
                return UiActionOutput(accepted=False, status="invalid_payload")
            await asyncio.to_thread(update_preference, "enabled", value)
            if value:
                try:
                    await asyncio.to_thread(_show_permissions)
                except (ImportError, LookupError, OSError, ValueError, subprocess.SubprocessError):
                    logger.warning("Could not open the desktop permissions guide", exc_info=True)
        root = RenderNode(
            "Switch",
            {"checked": preferences().get("enabled") is True, "disabled": bool(reason),
             "ariaLabel": {"zh": "电脑操作", "en": "Computer Use"}},
            events={"ui.change": {"id": "toggle"}},
        )
        if reason:
            label = REASONS.get(reason, REASONS["backend_missing"])
            root = RenderNode(
                "Box", {"direction": "column", "gap": "sm"},
                children=(root, RenderNode("Text", {"value": label, "type": "secondary"})),
            )
        output = await ops.ui.render(UiRenderInput(target=request.target, root=root))
        if output.status is not RenderStatus.DELIVERED:
            return UiActionOutput(accepted=False, status="render_failed")
        return receipt


def _show_permissions():
    """Show the existing native onboarding when the capability is enabled."""
    import sys

    if sys.platform == "darwin":
        from computer_use.native.macos_app import open_permission_guide
        from computer_use.paths import native_driver

        open_permission_guide(Path(native_driver()["command"]).parents[2], timeout=5)


def create_extension():
    return ComputerUseExtension()
