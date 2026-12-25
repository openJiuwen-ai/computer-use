# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the production runtime's visual sampling, completion and cancellation boundaries."""

import asyncio
import threading
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.live.vision import ActionVision, Frame, FrameSampler, _finish_read
from computer_use_agent.realtime import FunctionCall, Response
from computer_use_agent.realtime.executor import ToolReply
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import RealtimeRuntime

CALL = FunctionCall("a", "computer_use", {})
NEXT = FunctionCall("b", "computer_use", {})


class Script:
    supports_incremental = True
    audio_bytes = 0

    def __init__(self, *calls):
        self.batches = iter(calls)
        self.results = []
        self.frames = []
        self.decisions = 0

    @staticmethod
    def start_reader(group, on_output):
        return group.create_task(asyncio.Event().wait())

    async def response(self):
        yield Response(next(self.batches, ()))

    async def decide(self, guidance, *, available):
        self.decisions += 1

    async def send_tool_result(self, key, value):
        self.results.append((key, value))

    async def stream_frame(self, jpeg, *, on_sent):
        self.frames.append(jpeg)
        on_sent()

    async def clear_media(self):
        self.frames.append(None)


def frame(value):
    return Frame(bytes([value]), value, (20, 20), (20, 20), 1, 1)


def _runtime(session, source, *, fps=1):
    vision = ActionVision(FrameSampler(source, fps=fps))
    return RealtimeRuntime(session, RealtimeMetrics(), vision, None, str, str, execute=True)


def test_next_tool_uses_the_final_frame_and_unchanged_pixels_are_not_resent():
    async def run():
        session = Script((CALL,), (NEXT,))
        middle = asyncio.Event()
        current = frame(1)

        async def capture(*, final=False):
            if current.captured_at == 2:
                middle.set()
            return current

        source = AsyncMock()
        source.capture.side_effect = capture
        runtime = _runtime(session, source, fps=100)
        async with asyncio.timeout(3), runtime.running(None, None):
            assert (await runtime.next_decision()).calls == (CALL,)
            assert runtime.before_dispatch("a")
            current = frame(2)
            await middle.wait()
            # The periodic frame has reached the wire. The original action still uses frame 1.
            while runtime.vision.reference != frame(2):
                await asyncio.sleep(0)
            assert not session.results and runtime.reference == frame(1)
            current = frame(3)
            await runtime.result(CALL, ToolReply(True, "advanced", {}))
            assert (await runtime.next_decision()).calls == (NEXT,)
            assert runtime.reference == frame(3) and runtime.before_dispatch("b")
            await runtime.result(NEXT, ToolReply(True, "checked", {}))
            assert not (await runtime.next_decision()).calls
        assert session.results == [("a", "advanced"), ("b", "checked")]
        assert session.frames == [b"\x01", b"\x02", None, b"\x03"]

    asyncio.run(run())


def test_fast_batch_returns_each_result_and_uses_one_final_decision():
    async def run():
        calls = tuple(FunctionCall(str(i), "computer_use", {}) for i in range(8))
        session = Script(calls)
        source = AsyncMock()
        source.capture.side_effect = [frame(i) for i in range(9)]
        runtime = _runtime(session, source)
        async with asyncio.timeout(3), runtime.running(None, None):
            assert (await runtime.next_decision()).calls == calls
            for call in calls:
                assert runtime.reference == frame(0) and runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, call.call_id, {}))
            assert not (await runtime.next_decision()).calls
            assert runtime.reference == frame(8)
        assert session.decisions == 2
        assert session.results == [(call.call_id, call.call_id) for call in calls]

    asyncio.run(run())


def test_capture_failure_does_not_repeat_or_lose_a_dispatched_action():
    async def run():
        session = Script((CALL, NEXT))
        source = AsyncMock()
        source.capture.side_effect = [frame(1), RuntimeError("window disappeared")]
        runtime = _runtime(session, source)
        with pytest.raises(RuntimeError, match="window disappeared"):
            async with asyncio.timeout(3), runtime.running(None, None):
                await runtime.next_decision()
                assert runtime.before_dispatch("a")
                await runtime.result(CALL, ToolReply(True, "done", {}))
        assert runtime.dispatched == {"a"}
        assert session.decisions == 1 and source.capture.await_count == 2

    asyncio.run(run())


def test_cancellation_joins_the_inflight_reader_without_committing_or_retrying():
    async def run():
        session = Script((CALL,))
        started = threading.Event()
        release = threading.Event()

        def read():
            started.set()
            release.wait(timeout=4)
            return frame(2)

        async def capture(*, final=False):
            return await _finish_read(read)

        source = AsyncMock()
        source.capture.return_value = frame(1)
        runtime = _runtime(session, source, fps=30)

        async def consume():
            async with runtime.running(None, None):
                await runtime.next_decision()
                assert runtime.before_dispatch("a")
                source.capture.side_effect = capture
                await asyncio.Event().wait()

        task = asyncio.create_task(consume())
        try:
            assert await asyncio.to_thread(started.wait, 2)
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not session.results and session.frames == [b"\x01"]
        assert session.decisions == 1 and runtime.dispatched == {"a"}

    asyncio.run(run())


@pytest.mark.parametrize("failure", [OSError, asyncio.CancelledError])
def test_failed_image_send_does_not_advance_the_delivery_cursor(failure):
    async def run():
        session = Script()
        sample = frame(4)
        source = AsyncMock()
        source.capture.return_value = sample
        runtime = _runtime(session, source)
        sampler = runtime.vision.sampler
        assert await sampler.sample() is sample
        session.stream_frame = AsyncMock(side_effect=failure)
        with pytest.raises(failure):
            await runtime._stream_frame(sample.jpeg, frame=sample)
        assert runtime.metrics.frames == 0 and sampler.cursor.delivered is None
        assert await sampler.sample(final=True) is sample

    asyncio.run(run())
