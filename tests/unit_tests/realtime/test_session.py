# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A failed or partial response must never drive the desktop."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.realtime import FunctionCall, Response, run_response


class Script:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.results = []

    async def response(self):
        for event in next(self.responses):
            yield event

    async def submit_results(self, results):
        self.results.append(results)


CALL = FunctionCall("a", "lookup", {})


def test_stream_text_and_submit_one_batch_in_order():
    other = FunctionCall("b", "lookup", {})
    session = Script(["first", Response((CALL, other))], ["last", Response()])
    output = []
    execute = AsyncMock(side_effect=["one", "two"])
    asyncio.run(run_response(session, on_text=output.append, execute=execute))
    assert output == ["first", "last"]
    assert [args.args[0] for args in execute.await_args_list] == [CALL, other]
    assert session.results == [{"a": "one", "b": "two"}]


@pytest.mark.parametrize("events", [[], ["partial"], [Response((CALL,)), "extra"], [Response((CALL, CALL))]])
def test_bad_batch_never_dispatches(events):
    execute = AsyncMock()
    with pytest.raises(RuntimeError):
        asyncio.run(run_response(Script(events), on_text=str, execute=execute))
    execute.assert_not_called()


def test_repeated_id_in_continuation_does_not_replay():
    execute = AsyncMock(return_value="ok")
    with pytest.raises(RuntimeError, match="repeated"):
        asyncio.run(run_response(Script([Response((CALL,))], [Response((CALL,))]), on_text=str, execute=execute))
    execute.assert_awaited_once_with(CALL)


def test_no_execution_by_default_and_limit_checked_before_dispatch():
    with pytest.raises(RuntimeError, match="disabled"):
        asyncio.run(run_response(Script([Response((CALL,))]), on_text=str))
    execute = AsyncMock()
    with pytest.raises(RuntimeError, match="limit"):
        asyncio.run(run_response(Script([Response((CALL,))]), on_text=str, execute=execute, max_calls=0))
    execute.assert_not_called()
