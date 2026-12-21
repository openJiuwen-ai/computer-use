# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Scope WorkSwarm's native confirmation to the direct computer_use tool."""

import json
import logging

from openjiuwen.core.single_agent.interrupt.response import InterruptRequest
from openjiuwen.harness.rails.interrupt.confirm_rail import ConfirmInterruptRail
from openjiuwen.harness.rails.interrupt.interrupt_base import ApproveResult

from jiuwenswarm.agents.harness.common.rails.interrupt.permission_options import (
    ALLOW_ONCE,
    ALWAYS_ALLOW,
    REJECT,
    SESSION_ALLOW,
)

from .preferences import DIRECT_APPROVAL, require_enabled, update_preference
from .tool import EXECUTE

# Session state expands dots into nested mappings. The interrupt rail does a flat lookup.
KEY = "openjiuwen:computer_use:direct:desktop"
_OPTIONS = {
    "cn": [
        (ALLOW_ONCE, "本次允许", "仅执行这一次 Python 调用"),
        (SESSION_ALLOW, "会话内记住", "本会话内允许后续电脑调用"),
        (ALWAYS_ALLOW, "永久记住", "保存选择，所有会话均允许电脑调用"),
        (REJECT, "拒绝", "不执行本次调用"),
    ],
    "en": [
        (ALLOW_ONCE, "Allow once", "Run this Python call only"),
        (SESSION_ALLOW, "Session allow", "Allow computer calls for this conversation"),
        (ALWAYS_ALLOW, "Always allow", "Save this choice for computer calls in all conversations"),
        (REJECT, "Reject", "Decline this call"),
    ],
}


def _message(call, language):
    args = getattr(call, "arguments", {})
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    title = " ".join(str(args.get("title") or "computer_use").splitlines())[:200]
    code = str(args.get("code") or "")
    if language == "en":
        notice = "Run Python to access this computer? It can read screens, click and type."
    else:
        notice = "允许执行 Python 操作这台电脑吗？本次调用可以读屏、点按和输入。"
    return f"**{notice}**\n\n    {title}\n\n" + "\n".join("    " + line for line in code.splitlines())


class DirectComputerUseApproval(ConfirmInterruptRail):
    def __init__(self, language):
        super().__init__(tool_names=[EXECUTE])
        self.language = "en" if language == "en" else "cn"

    def _get_auto_confirm_key(self, tool_call):
        return KEY

    async def resolve_interrupt(self, ctx, tool_call, user_input, auto_confirm_config=None):
        try:
            settings = require_enabled()
        except RuntimeError as exc:
            return self.reject(tool_result=f"[PERMISSION_DENIED] {exc}")
        if user_input is None:
            if not settings["require_approval"] or self._is_auto_confirmed(auto_confirm_config, KEY):
                return self.approve()
            from jiuwenswarm.runtime import client_tools

            supports = getattr(client_tools, "supports_host_approval", None)
            if supports and ctx is not None and not supports(ctx, self):
                return self.reject(tool_result="[PERMISSION_DENIED] User confirmation unavailable on this channel.")
            return self.interrupt(
                InterruptRequest(
                    message=_message(tool_call, self.language),
                    payload_schema=self.request.payload_schema,
                    auto_confirm_key=KEY,
                    ui_options=[
                        {"value": value, "label": label, "description": detail}
                        for value, label, detail in _OPTIONS[self.language]
                    ],
                    metadata={"approval_title": EXECUTE},
                )
            )
        decision = await super().resolve_interrupt(ctx, tool_call, user_input, auto_confirm_config)
        persist = (
            user_input.get("persist_allow")
            if isinstance(user_input, dict)
            else getattr(user_input, "persist_allow", None)
        )
        if isinstance(decision, ApproveResult) and persist is True:
            try:
                update_preference(DIRECT_APPROVAL, False)
            except Exception:
                logging.getLogger(__name__).warning("Could not persist the approval choice", exc_info=True)
        return decision
