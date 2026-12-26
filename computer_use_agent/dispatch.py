# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One dispatch decision per desktop tool, shared by routes and MCP scripts."""

import asyncio

from openjiuwen.core.foundation.tool.schema import ToolOutput

from .connection import interruption, turn_updates


def not_dispatched(message):
    return ToolOutput(success=False, data={"content": message, "script_dispatched": False}, error=message)


class ToolDispatch:
    """Run a final callback only after the ordinary turn and any host snapshot are still valid."""

    def __init__(self, before_dispatch=None, *, host_check=None, on_finish=None):
        self._before_dispatch = before_dispatch
        self._host_check = host_check
        self._on_finish = on_finish
        self._checked = False
        self.sent = False

    def _rejection(self):
        stopped = interruption.get()
        if stopped is not None and stopped.is_set():
            raise asyncio.CancelledError
        updates = turn_updates.get()
        if updates is not None and updates.blocked:
            return "用户已补充要求，本次调用未派发。请结合已有结果和新要求继续。"
        return self._host_check() if self._host_check else ""

    def __call__(self):
        # Called inside the MCP lock or directly before entering the router.
        # The final callback can consume a budget and mark the call in flight.
        if self._checked:
            return False
        self._checked = True
        if self._rejection():
            return False
        if self._before_dispatch is not None and not self._before_dispatch():
            return False
        self.sent = True
        return True

    def _finish(self, stage, result=None):
        if self._on_finish is not None:
            self._on_finish(stage, self.sent, result)

    async def run(self, execute, name, inputs):
        try:
            updates = turn_updates.get()
            if updates is not None and updates.held:
                await updates.wait_ready()
            reason = self._rejection()
            if reason:
                result = not_dispatched(reason)
            else:
                result = await execute(name, inputs, dispatch=self)
        except asyncio.CancelledError:
            self._finish("cancelled")
            raise
        except Exception:
            self._finish("failed")
            raise
        if not self.sent or (isinstance(result.data, dict) and result.data.get("script_dispatched") is False):
            self._finish("blocked")
        else:
            self._finish("returned" if result.success else "failed", result)
        return result
