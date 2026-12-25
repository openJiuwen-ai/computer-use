# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Offline Toolkit calls that reach the dispatch boundary before returning a worker result."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from computer_use_agent.realtime.executor import DesktopExecutor


def desktop_call(*results, return_value=None):
    replies = iter(results)

    async def invoke(name, inputs, *, before_dispatch):
        result = next(replies) if results else call.return_value
        if isinstance(result, BaseException):
            assert before_dispatch()
            raise result
        if result.data.get("script_dispatched") is not False:
            assert before_dispatch()
        return result

    call = AsyncMock(side_effect=invoke, return_value=return_value)
    return call


def desktop_executor(*results, **options):
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    toolkit = SimpleNamespace(tools=[tool], call=desktop_call(*results))
    return DesktopExecutor(toolkit, **options)
