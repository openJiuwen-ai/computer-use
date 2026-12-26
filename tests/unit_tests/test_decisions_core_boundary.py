# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import sys

import pytest
from computer_use.decisions import DecisionQuestion, connect
from decisions_http_fixture import response


def test_native_provider_calls_core_once_for_a_pair(decision_server, monkeypatch):
    from openjiuwen.core.foundation.llm.decisions import OpenAIDecisionsClient

    calls = []
    original = OpenAIDecisionsClient.create_raw

    async def record(client, **payload):
        calls.append(payload)
        return await original(client, **payload)

    monkeypatch.setattr(OpenAIDecisionsClient, "create_raw", record)
    config = decision_server("decisions", lambda _: response("decisions", {"operation": "open", "target": "row"}))
    with connect(config) as model:
        op = DecisionQuestion("operation", "What now?", {}, {"open": "Open"})
        target = DecisionQuestion("target", "Which item?", {}, {"row": "Row"})
        assert model.choose_step(op, target) == ("open", "row")
    assert calls == [decision_server.requests[0].json]
    assert len(decision_server.requests) == 1


@pytest.mark.parametrize("provider", ["decisions", "systemone", "chat", "responses", "anthropic"])
def test_only_native_openai_requires_the_new_core_entry_point(decision_server, monkeypatch, provider):
    monkeypatch.setitem(sys.modules, "openjiuwen.core.foundation.llm.decisions", None)
    config = decision_server(provider, lambda _: response(provider, {"next": "row"}))
    if provider == "decisions":
        with pytest.raises(RuntimeError, match="OpenAIDecisionsClient"), connect(config):
            pytest.fail("a native session requires the upstream client")
        assert not decision_server.requests
    else:
        with connect(config) as model:
            assert model.choose(DecisionQuestion("pick", "Which item?", {}, {"row": "Row"})) == "row"
        assert len(decision_server.requests) == 1
