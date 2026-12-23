# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import runpy
from pathlib import Path

import httpx


def runner():
    return runpy.run_path(str(Path(__file__).parents[1] / "manual/live/run_pairs.py"))


def test_usage_keeps_transport_failures_and_does_not_consume_response():
    module = runner()

    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"usage":{"prompt_tok'
            yield b'ens":13,"completion_tokens":5}}\n\ndata: [DONE]\n'

    async def run():
        calls = []
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, stream=Body()))
        ) as c:
            with module["measure_requests"](calls):
                async with c.stream("POST", "https://example.invalid/v1/chat/completions") as resp:
                    assert b"[DONE]" in await resp.aread()
        assert module["usage"](calls) == {"calls": 1, "input_tokens": 13, "output_tokens": 5}
        assert module["usage"](calls + [{}]) == {"calls": 2, "input_tokens": None, "output_tokens": None}

    asyncio.run(run())


def test_no_actions_before_verified_receipt():
    m = runner()["Trace"]()
    m.event("tool_call", {"name": "computer_use"})
    m.event("tool_result", {"result": {"_meta": {"computer-use": {"receipts": []}}}})
    assert m.first_action is None
    m.event("tool_call", {"name": "computer_use"})
    m.event("tool_result", {"result": {"_meta": {"computer-use": {"receipts": [{"status": "dispatched"}]}}}})
    assert m.first_action is not None


def test_measures_observation_and_batch_cost_without_logging_code_or_screen():
    trace = runner()["Trace"]()
    trace.event("preview_changed", {"image": "secret"})
    trace.event("tool_call", {"name": "computer_use", "arguments": {"code": "save('secret')"}})
    trace.event("preview_changed", {"image": "secret"})
    trace.event(
        "tool_result",
        {
            "result": {
                "content": [{"type": "text", "text": "Window 0, App: secret\nTree: diff\n+0 text secret"}],
                "_meta": {"computer-use": {"receipts": [{"status": "verified"}, {"status": "dispatched"}]}},
            }
        },
    )
    assert trace.tools[0]["trees"] == ["diff"]
    assert trace.tools[0]["preview_changes_before"] == 1
    assert trace.tools[0]["preview_changes_during"] == 1
    assert "secret" not in repr(vars(trace))


def test_pair_stop_prevents_any_fixture_or_agent_call(tmp_path, monkeypatch):
    import sys
    from unittest.mock import Mock

    import pytest

    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "manual/live"))
    module = runner()
    run = Mock(return_value={})
    monkeypatch.setitem(module["main"].__globals__, "run", run)
    (tmp_path / ".stop-after-pair").write_text("3\n")
    monkeypatch.setattr(sys, "argv", ["run_pairs.py", "cars", "4", "unified", str(tmp_path)])
    with pytest.raises(SystemExit) as stopped:
        module["main"]()
    assert stopped.value.code == 75
    run.assert_not_called()
    assert not (tmp_path / "cars-4-unified").exists()
