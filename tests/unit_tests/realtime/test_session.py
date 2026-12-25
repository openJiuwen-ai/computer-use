# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A failed or partial response must never drive the desktop."""

import asyncio

import pytest

from computer_use_agent.realtime.session import FunctionCall, Response, read_response


class Script:
    def __init__(self, *responses):
        self.responses = iter(responses)

    async def response(self):
        for event in next(self.responses):
            yield event


CALL = FunctionCall("a", "lookup", {})


def test_text_deltas_and_completed_calls_keep_provider_order():
    other = FunctionCall("b", "lookup", {})
    final = Response((CALL, other))
    output = []
    completed = []
    seen = set()
    reply = asyncio.run(read_response(Script(["first", "last", final]), output.append, completed.append, seen))
    assert output == ["first", "last"]
    assert completed == [reply] == [final]
    assert seen == {"a", "b"}


@pytest.mark.parametrize("events", [[], ["partial"], [Response((CALL,)), "extra"], [Response((CALL, CALL))]])
def test_bad_batch_never_dispatches(events):
    seen = set()
    with pytest.raises(RuntimeError):
        asyncio.run(read_response(Script(events), str, None, seen))
    assert not seen


def test_repeated_id_in_continuation_does_not_replay():
    session = Script([Response((CALL,))], [Response((CALL,))])
    seen = set()
    assert asyncio.run(read_response(session, str, None, seen)).calls == (CALL,)
    with pytest.raises(RuntimeError, match="repeated"):
        asyncio.run(read_response(session, str, None, seen))
