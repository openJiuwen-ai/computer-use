# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The next decision receives changes from the action, never a speculative tool replay."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.realtime import FunctionCall, Response, run_response
from computer_use_agent.realtime.vision import ActionVision, Frame, FrameSampler

CALL = FunctionCall("a", "advance", {})
NEXT = FunctionCall("b", "check", {})


class Script:
    def __init__(self, *calls):
        self.batches = iter(calls)
        self.results = []

    async def response(self):
        yield Response(next(self.batches, ()))

    async def submit_results(self, results, *, frames=()):
        self.results.append((results, frames))


def frame(value):
    return Frame(bytes([value]), value, (20, 20), (20, 20), 1, 1)


def test_next_tool_uses_the_final_frame_and_unchanged_pixels_are_not_resent():
    async def run():
        session = Script((CALL,), (NEXT,))
        middle = asyncio.Event()
        current = frame(1)

        async def capture():
            if current.captured_at == 2:
                middle.set()
            return current

        source = AsyncMock()
        source.capture.side_effect = capture
        sent = []
        vision = ActionVision(FrameSampler(source, fps=100), on_sent=sent.append)
        vision.submitted(await vision.sampler.sample(force=True))

        async def execute(call):
            nonlocal current
            if call == CALL:
                current = frame(2)
                await asyncio.wait_for(middle.wait(), 2)
                assert not session.results and vision.reference == frame(1)
                current = frame(3)
                return "advanced"
            assert call == NEXT and vision.reference == frame(3)
            return "checked"

        await run_response(session, on_text=str, execute=execute, vision=vision)
        assert session.results == [({"a": "advanced"}, (b"\x02", b"\x03")), ({"b": "checked"}, ())]
        assert sent == [1, 2, 3]

    asyncio.run(run())


def test_many_fast_tools_keep_only_recent_changes_and_one_batch_decision():
    async def run():
        calls = tuple(FunctionCall(str(i), "set", {}) for i in range(8))
        session = Script(calls)
        source = AsyncMock()
        source.capture.side_effect = [frame(i) for i in range(9)]
        vision = ActionVision(FrameSampler(source))
        vision.submitted(await vision.sampler.sample(force=True))

        async def execute(call):
            assert vision.reference == frame(0)
            return call.call_id

        await run_response(session, on_text=str, execute=execute, vision=vision)
        assert session.results == [({str(i): str(i) for i in range(8)}, tuple(frame(i).jpeg for i in range(5, 9)))]
        assert vision.reference == frame(8)

    asyncio.run(run())


def test_capture_failure_does_not_interrupt_or_repeat_a_dispatched_action():
    async def run():
        session = Script((CALL, NEXT))
        failed = asyncio.Event()
        dispatched = []

        async def capture():
            failed.set()
            raise RuntimeError("window disappeared")

        source = AsyncMock()
        source.capture.side_effect = capture
        vision = ActionVision(FrameSampler(source))

        async def execute(call):
            await asyncio.wait_for(failed.wait(), 2)
            dispatched.append(call)
            return "done"

        with pytest.raises(RuntimeError, match="window disappeared"):
            await run_response(session, on_text=str, execute=execute, vision=vision)
        assert dispatched == [CALL] and not session.results
        source.capture.assert_awaited_once()

    asyncio.run(run())


def test_cancellation_joins_the_inflight_reader_without_committing_or_retrying():
    async def run():
        session = Script((CALL,))
        started = asyncio.Event()
        release = asyncio.Event()

        async def capture():
            started.set()
            await release.wait()
            return frame(1)

        source = AsyncMock()
        source.capture.side_effect = capture
        vision = ActionVision(FrameSampler(source))
        execute = AsyncMock(side_effect=lambda _: None)

        async def action(call):
            await execute(call)
            await asyncio.Event().wait()

        task = asyncio.create_task(run_response(session, on_text=str, execute=action, vision=vision))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not session.results and vision.reference is None
        execute.assert_awaited_once_with(CALL)
        source.capture.assert_awaited_once()

    asyncio.run(run())
