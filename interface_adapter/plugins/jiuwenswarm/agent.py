# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Build the desktop child with the host's task protocol and the bundled SDK."""

from uuid import uuid4

from openjiuwen.core.single_agent.rail.base import ToolCallInputs
from openjiuwen.harness.rails.multimodal_context_summarizer_rail import MultimodalContextSummarizerRail
from openjiuwen.harness.schema.config import SubAgentConfig
from openjiuwen.harness.tools.cua.rails import CuaProgressRail

from jiuwenswarm.agents.harness.common.cua_defaults import (
    DEFAULT_CUA_AGENT_MAX_ITERATIONS,
    DEFAULT_CUA_SNAPSHOT_KEEP_LAST_K,
    build_cua_agent_card,
    resolve_cua_factory_options,
)
from jiuwenswarm.agents.harness.common.prompt.cua_task_prompt import build_cua_app_launch_prompt
from jiuwenswarm.agents.harness.common.rails.subagent_tool_activity_rail import SubagentToolActivityRail

from .preferences import require_enabled
from .tool import EXECUTE, RESET, CuaReplTool, ResetTool


class DesktopProgress(CuaProgressRail):
    """Report SDK failures in the task result returned to the delegating agent."""

    def __init__(self):
        super().__init__("")

    def fork_for_agent(self):
        return DesktopProgress()

    def init(self, agent):
        # TaskTool unbinds the child session but leaves stateful tools in Runner.
        # Only the parent conversation owns the Python worker.
        agent.register_task_resource_cleanup(agent.aclose)

    async def before_model_call(self, ctx):
        # The user may have disabled the extension during the approval interrupt.
        try:
            require_enabled()
        except RuntimeError as exc:
            self._note_blocker(EXECUTE, str(exc))
            ctx.request_force_finish({"result_type": "error", "output": str(exc)})

    async def after_tool_call(self, ctx):
        inputs = ctx.inputs
        if isinstance(inputs, ToolCallInputs) and inputs.tool_name in (EXECUTE, RESET):
            result = inputs.tool_result
            if getattr(result, "success", None) is False:
                self._note_blocker(inputs.tool_name, str(result.error))


def build_child(runtime, language, options, existing):
    settings = resolve_cua_factory_options(options)
    pause = settings.get("cua_pause_on_user_input", False)
    keep = settings.get("cua_snapshot_keep_last_k", DEFAULT_CUA_SNAPSHOT_KEEP_LAST_K)
    owner = "cua_" + uuid4().hex
    prompt = (
        "Use cua_repl for the requested desktop task. Python runs with the host user's permissions. "
        "Variables persist across delegations in this conversation. Verify the outcome and report what you observed."
        if language == "en"
        else "用 cua_repl 完成委派的桌面任务。Python 以宿主用户权限运行。同一对话内可跨任务复用变量和应用对象。"
        "操作后观察结果，向主智能体报告实际进展和未完成的步骤。"
    )
    card = build_cua_agent_card(language)
    if runtime.compile_enabled:
        card.description += (
            " Delegate requests to save, update or reuse desktop procedures with Compile."
            if language == "en"
            else " 使用 Compile 保存、更新或复用用户指定的桌面操作流程。"
        )
    return SubAgentConfig(
        agent_card=card,
        system_prompt=prompt + "\n\n" + build_cua_app_launch_prompt(language),
        language=language,
        workspace=existing.workspace if existing else None,
        sys_operation=existing.sys_operation if existing else None,
        max_iterations=(existing and existing.max_iterations) or DEFAULT_CUA_AGENT_MAX_ITERATIONS,
        parallel_tool_calls=False,
        enable_read_image_multimodal=True,
        tools=[CuaReplTool(runtime, owner, pause_on_user_input=pause), ResetTool(runtime, owner)],
        rails=[DesktopProgress(), SubagentToolActivityRail(), MultimodalContextSummarizerRail(keep)],
    )
