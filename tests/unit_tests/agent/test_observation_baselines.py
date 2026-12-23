# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Model history loss must not strand a subsequent tree diff without its base."""

import asyncio
import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult
from openjiuwen.core.foundation.llm import ToolMessage
from openjiuwen.core.single_agent.rail.base import ModelCallInputs, ToolCallInputs

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent
from computer_use_agent.connection import McpConnection
from computer_use_agent.rails import ComputerUseRail

from .conftest import answer, tool_call

_TREE = 'Window 0, App: "Notes"\nTree: full\n1 text field: Draft'
_CLEAR = "computer-use-clear-baselines"


async def _deliver(rail, messages, tree, result=None):
    message = ToolMessage(content=tree, tool_call_id=str(len(messages)))
    if result is None:
        raw = {"content": [{"type": "text", "text": tree}]}
        result = SimpleNamespace(data={"mcp_result": raw})
    inputs = ToolCallInputs(tool_name="computer_use", tool_result=result, tool_msg=message)
    await rail.after_tool_call(SimpleNamespace(inputs=inputs))
    messages.append(message)


async def _model(rail, messages):
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )
    await rail.before_model_call(SimpleNamespace(context=context))


def _connection():
    connection = McpConnection(AgentConfig().mcp_config())
    connection.start = AsyncMock()
    connection.session = SimpleNamespace(call_tool=AsyncMock(return_value=CallToolResult(content=[])))
    capabilities = {"computer-use-observation-history": {"version": 1}, "computer-use-activity-scope": {"version": 1}}
    connection.info = SimpleNamespace(capabilities=SimpleNamespace(experimental=capabilities))
    return connection


@pytest.mark.parametrize("loss", ["trim", "session", "summary", "missing-reply", "no-context"])
def test_lost_base_requests_one_full_read_without_consuming_it_on_cleanup(loss):
    async def run():
        connection = _connection()
        rail = ComputerUseRail(SimpleNamespace(connection=connection))
        messages = []
        await _deliver(rail, messages, _TREE + "\n2 text " + "x" * 2000)
        if loss != "missing-reply":
            await _model(rail, messages)
        if loss == "no-context":
            await rail.before_model_call(SimpleNamespace(context=None))
        elif loss == "trim":
            messages.append(ToolMessage(content="x" * 150000, tool_call_id="latest"))
        elif loss == "summary":
            messages[0].content = "Old windows summarized."
        else:
            messages.clear()
        await _model(rail, messages)
        await _model(rail, messages)
        cleanup = {"computer-use-activity-scope": {"id": "cleanup", "end": True}}
        await connection._invoke("computer_use", {}, meta=cleanup)
        async with connection.activity_turn() as turn:
            await turn.run(connection.call("computer_use", {"code": "app.read()"}))
            await turn.run(connection.call("computer_use", {"code": "app.read()"}))
        metadata = [call.kwargs.get("meta", {}) for call in connection.session.call_tool.await_args_list]
        assert [_CLEAR in item for item in metadata] == [False, True, False, False]
        assert metadata[1]["computer-use-activity-scope"] == {"id": turn.id}

    asyncio.run(run())


def test_superseded_turn_keeps_full_read_for_next_dispatch():
    async def run():
        connection = _connection()
        connection.require_full_tree()
        read = {"code": "app.read()"}
        async with connection.activity_turn() as stale:
            rejected = await stale.run(connection.call("computer_use", read, before_dispatch=lambda: False))
            assert rejected.isError and rejected.meta["computer-use"]["scriptDispatched"] is False
        connection.session.call_tool.assert_not_awaited()

        async with connection.activity_turn() as current:
            await current.run(connection.call("computer_use", read, before_dispatch=lambda: True))
            await current.run(connection.call("computer_use", read))
        sent, repeated, cleanup = connection.session.call_tool.await_args_list
        scope = "computer-use-activity-scope"
        assert sent.kwargs["meta"] == {scope: {"id": current.id}, _CLEAR: True}
        assert repeated.kwargs["meta"] == {scope: {"id": current.id}}
        assert cleanup.kwargs["meta"] == {scope: {"id": current.id, "end": True}}

    asyncio.run(run())


@pytest.mark.parametrize("summarized", [False, True])
def test_final_model_window_controls_the_immediately_following_read(summarized):
    async def run():
        connection = _connection()
        rail = ComputerUseRail(SimpleNamespace(connection=connection))
        messages = []
        await _deliver(rail, messages, _TREE)
        await _model(rail, messages)
        # The Harness builds the final window after the before-model callbacks.
        final = messages[0].model_copy(update={"content": "Old window summarized."} if summarized else {})
        await rail.after_model_call(SimpleNamespace(inputs=ModelCallInputs(messages=[final])))
        assert messages[0].content == _TREE
        await connection.call("computer_use", {"code": "app.read()"})
        metadata = connection.session.call_tool.await_args.kwargs.get("meta", {})
        assert bool(metadata.get(_CLEAR)) is summarized

    asyncio.run(run())


def test_invalidation_only_targets_negotiated_server_and_survives_rejected_script():
    async def run():
        connection = _connection()
        rail = ComputerUseRail(SimpleNamespace(connection=connection))
        messages = []
        await _deliver(rail, messages, _TREE)
        await _model(rail, [])
        connection.session.call_tool.side_effect = [
            CallToolResult(content=[], isError=True),
            CallToolResult(content=[]),
        ]
        await connection.call("computer_use", {"code": " "})
        await connection.call("computer_use", {"code": "app.read()"})
        assert all(call.kwargs["meta"][_CLEAR] for call in connection.session.call_tool.await_args_list)
        connection.info.capabilities.experimental.clear()
        connection.session.call_tool.side_effect = None
        await _deliver(rail, messages, _TREE)
        await _model(rail, [])
        await connection.call("computer_use", {"code": "app.read()"})
        assert "meta" not in connection.session.call_tool.await_args.kwargs

    asyncio.run(run())


def test_duplicate_replaced_by_identical_full_tree_preserves_diffs():
    async def run():
        connection = _connection()
        rail = ComputerUseRail(SimpleNamespace(connection=connection))
        messages = []
        for text in (_TREE, _TREE, 'Window 0, App: "Notes"\nTree: diff\n~1 text field: Updated'):
            await _deliver(rail, messages, text)
            await _model(rail, messages)
        assert "identical full tree" in messages[0].content
        await connection.call("computer_use", {"code": "app.read()"})
        assert _CLEAR not in connection.session.call_tool.await_args.kwargs.get("meta", {})
        # The task state card can follow the last tool result.
        (diff,) = [m for m in messages if m.role == "tool" and "Tree: diff" in m.content]
        messages.remove(diff)
        await _model(rail, messages)
        await connection.call("computer_use", {"code": "app.read()"})
        assert connection.session.call_tool.await_args.kwargs["meta"][_CLEAR] is True

    asyncio.run(run())


def test_native_diff_after_history_loss_preserves_handles_and_rebuilds_once(native_read, tmp_path):
    from regression.compatibility.test_mcp_popup_delivery import popup_fixture

    setup = inspect.getsource(popup_fixture) + "\nglobals().update(vars(popup_fixture()))\ninitial = app.read()"

    async def run():
        messages = []
        async with ComputerUseToolkit(AgentConfig(workspace=str(tmp_path))) as toolkit:
            rail = ComputerUseRail(toolkit)

            async def read(code):
                result = await toolkit.call("computer_use", {"code": code})
                text = result.data["content"]
                assert result.success, text
                await _deliver(rail, messages, text, result)
                await _model(rail, messages)
                return text

            assert "Unchanged parent control" in await read(setup)
            assert "Tree: unchanged" in await read("app.read()")
            messages.clear()
            await _model(rail, messages)
            restored = await read("app.read()")
            assert "Tree: full" in restored and "Unchanged parent control" in restored
            assert "Tree: unchanged" in await read("app.read()")

    asyncio.run(run())


def test_new_conversation_receives_the_actual_full_tree_in_the_model_request(model_server, native_read, tmp_path):
    from regression.compatibility.test_mcp_popup_delivery import popup_fixture

    setup = inspect.getsource(popup_fixture) + "\nglobals().update(vars(popup_fixture()))\napp.read()"
    server = model_server(
        [tool_call(setup), tool_call("app.read()"), answer("Done"), tool_call("app.read()"), answer("Done")]
    )

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path))) as agent:
            for conversation in ("first", "next"):
                await agent.invoke({"query": "Read the fixture", "conversation_id": conversation})

    asyncio.run(run())

    def replies(index):
        return [m["content"] for m in server.requests[index]["messages"] if m["role"] == "tool"]

    assert "Tree: unchanged" in replies(2)[-1]
    assert "Unchanged parent control" in replies(-1)[-1]
