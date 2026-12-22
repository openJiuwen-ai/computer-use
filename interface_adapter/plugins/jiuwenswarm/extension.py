# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Provide desktop delegation, settings and preview through WorkSwarm events."""

import asyncio
from collections.abc import Mapping
from weakref import finalize

from openjiuwen.core.events import HandlerLevel

from jiuwenswarm.extensions_v2.webui.constants import WebUIEvent
from jiuwenswarm.extensions_v2.webui.models import (
    RenderNode,
    RenderStatus,
    UiActionOutput,
    UiRenderInput,
)

from .backend import backend_reason
from .permissions import desktop_status
from .preferences import PACKAGE_ID, preferences, update_preference
from .sdk import release_imports
from .turn import TurnBindings

SWITCHES = {
    "computer-use.enabled": ("enabled", {"zh": "启用电脑操作", "en": "Enable Computer Use"}),
    "computer-use.compile": ("compile_enabled", {"zh": "启用 Compile", "en": "Enable Compile"}),
}
PERMISSIONS = "computer-use.permissions"
REASONS = {
    "desktop_unavailable": {
        "zh": "请登录并解锁 Windows 桌面，完成系统确认后重新检测。",
        "en": "Sign in, unlock the Windows desktop, finish any system prompts and recheck.",
    },
    "backend_invalid": {
        "zh": "驱动校验失败，请重新安装「电脑操作」插件。",
        "en": "Driver verification failed. Reinstall Computer Use.",
    },
    "backend_missing": {"zh": "没有可用的桌面驱动或桌面会话。", "en": "No desktop driver or session is available."},
    "unsupported_platform": {"zh": "当前平台暂不支持电脑操作。", "en": "Computer Use does not support this platform."},
    "native_build_failed": {"zh": "电脑操作驱动构建失败。", "en": "The desktop driver build failed."},
}


class ComputerUseExtension:
    def __init__(self):
        self.bindings = TurnBindings()

    def register(self, registrar):
        bindings = self.bindings
        finalize(self, release_imports).atexit = False
        finalize(self, bindings.unregister).atexit = False
        registrar.register_event_handler("session.end", bindings.end, {}, HandlerLevel.USER)
        registrar.register_event_handler("turn.start", bindings.start, {}, HandlerLevel.USER)
        registrar.register_event_handler("turn.complete", bindings.complete, {}, HandlerLevel.USER)
        for item in (*SWITCHES, PERMISSIONS):
            target = {
                "target.slot_id": "application.settings",
                "target.instance_key": item,
                "target.package_id": PACKAGE_ID,
            }
            action = WebUIEvent.CLICK if item == PERMISSIONS else WebUIEvent.CHANGE
            registrar.register_event_handler(WebUIEvent.READY.value, self.settings, target, HandlerLevel.USER)
            registrar.register_event_handler(action.value, self.settings, target, HandlerLevel.USER)

    async def settings(self, event, ops, next_handler):
        receipt = await next_handler(event)
        if not receipt.accepted:
            return receipt
        request = event.event_input
        item = request.target.instance_key
        if item == PERMISSIONS:
            root = await self._permissions(request)
        else:
            key, label = SWITCHES[item]
            reason = await asyncio.to_thread(backend_reason) if key == "enabled" else None
            if request.event_type == WebUIEvent.CHANGE.value:
                data = request.payload.get("data")
                value = data.get("checked") if isinstance(data, Mapping) else None
                if not isinstance(value, bool):
                    return UiActionOutput(accepted=False, status="invalid_payload")
                if value and reason:
                    return UiActionOutput(accepted=False, status="unavailable")
                await asyncio.to_thread(update_preference, key, value)
                if key == "enabled" and not value:
                    await self.bindings.disable()
            checked = preferences()[key] is True
            switch = RenderNode(
                "Switch",
                {"checked": checked, "disabled": bool(reason) and not checked, "ariaLabel": label},
                events={"ui.change": {"id": "toggle"}},
            )
            root = self._with_message(switch, REASONS.get(reason))
        output = await ops.ui.render(UiRenderInput(target=request.target, root=root))
        if output.status is not RenderStatus.DELIVERED:
            return UiActionOutput(accepted=False, status="render_failed")
        return receipt

    @staticmethod
    def _with_message(control, label):
        if not label:
            return control
        return RenderNode(
            "Box",
            {"direction": "column", "gap": "sm"},
            children=(control, RenderNode("Text", {"value": label, "type": "secondary"})),
        )

    async def _permissions(self, request):
        button = RenderNode(
            "Button",
            {"value": {"zh": "检查权限", "en": "Check permissions"}},
            events={"ui.click": {"id": "check"}},
        )
        if request.event_type == WebUIEvent.READY.value:
            return button
        reason = await asyncio.to_thread(backend_reason)
        message = REASONS.get(reason) or await asyncio.to_thread(desktop_status)
        return self._with_message(button, message)


def create_extension():
    return ComputerUseExtension()
