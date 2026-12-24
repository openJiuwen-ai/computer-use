# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Protocol capabilities, never a client-selected mode, determine when decisions are possible."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.realtime.executor import ToolReply
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import Decision, RealtimeRuntime
from computer_use_agent.realtime.session import FunctionCall


@pytest.mark.parametrize("incremental", [False, True])
def test_new_speech_in_flight_respects_adapter_capabilities(incremental):
    async def run():
        session = SimpleNamespace(
            supports_incremental=incremental,
            push_audio=AsyncMock(),
            send_tool_result=AsyncMock(),
            clear_media=AsyncMock(),
        )
        runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, str, execute=True)
        runtime.pending["tool"] = Decision(1, 0, False, False, None, 0, 0)
        runtime.dispatched.add("tool")
        runtime._decide = AsyncMock()
        sender = asyncio.create_task(runtime._sender())
        try:
            await runtime.commands.put(("start", True))
            for _ in range(15):
                await runtime.commands.put(("audio", b"\x00\x10" * 1600))
            await asyncio.sleep(0)
            assert session.push_audio.await_count == 15
            assert runtime._decide.await_count == int(incremental)
            if not incremental:
                await runtime.commands.put(("end", None))
                await asyncio.sleep(0)
                runtime._decide.assert_not_awaited()
                call = FunctionCall("tool", "computer_use", {"code": "app.read()"})
                await runtime.result(call, ToolReply(True, "{}", {}))
                await asyncio.sleep(0)
                session.send_tool_result.assert_awaited_once_with("tool", "{}")
                session.clear_media.assert_not_awaited()
                runtime._decide.assert_awaited_once()
        finally:
            sender.cancel()
            with pytest.raises(asyncio.CancelledError):
                await sender

    asyncio.run(run())


def test_abort_cannot_clear_an_earlier_complete_phrase_while_model_is_busy():
    async def run():
        speech = SimpleNamespace(media=asyncio.Queue(), withdrawn={2}, starts=2)
        session = SimpleNamespace(supports_incremental=True, push_audio=AsyncMock(), clear_media=AsyncMock())
        runtime = RealtimeRuntime(session, RealtimeMetrics(), None, speech, str, str, execute=False)
        runtime.busy = True
        for event in (
            ("start", None),
            ("audio", b"ab"),
            ("end", None),
            ("start", None),
            ("audio", b"cd"),
            ("abort", None),
        ):
            speech.media.put_nowait(event)
        sender = asyncio.create_task(runtime._sender())
        source = asyncio.create_task(runtime._input(None, None))
        try:
            async with asyncio.timeout(2):
                while not session.push_audio.await_count:
                    await asyncio.sleep(0)
                await asyncio.sleep(0)
                session.push_audio.assert_awaited_once_with(b"ab")
                session.clear_media.assert_not_awaited()
        finally:
            for task in (sender, source):
                task.cancel()
            await asyncio.gather(sender, source, return_exceptions=True)

    asyncio.run(run())
