# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local provider and fake desktop. Verify the payload sent by openJiuwen itself."""

import asyncio
import base64
import io
from collections import deque
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent
from openjiuwen.core.single_agent import create_agent_session
from PIL import Image

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.realtime_adapter import _effect
from computer_use_agent.realtime_context import (
    Budget,
    Control,
    Frame,
    Goal,
    Pointer,
    Receipt,
    ReferenceMarker,
    Scope,
    Speech,
    open_session,
)
from computer_use_agent.routing import ExecutionStatus, PathKind, SdkSpec, TaskPath

from .conftest import answer, tool_call


def _frame(scope, tick):
    data = io.BytesIO()
    Image.new("RGB", (64, 64), (tick, 77, 120)).save(data, format="PNG")
    return Frame(scope, tick, f"F{tick}", data.getvalue())


def _session():
    return open_session("board", scope=Scope("local", "board", 1))


def test_marker_reuses_only_identical_pixels_and_location_within_budget():
    frame = _frame(_session().scope, 1)
    other = _frame(frame.scope, 2)
    point = Pointer(frame.scope, 1, 32, 32, "user")
    moved = Pointer(frame.scope, 2, 18, 16, "user")
    marker = ReferenceMarker()
    first = marker.render(frame, point, 10000)
    assert first and marker.render(frame, point, len(first)) is first
    assert marker.render(frame, point, len(first) - 1) is None
    second = marker.render(other, point, 10000)
    assert second and second != first
    third = marker.render(other, moved, 10000)
    assert third and third != second


@pytest.mark.parametrize("height", [319, 320])
def test_reference_caption_matches_rendered_detail_even_on_cache_hit(height):
    session = _session()
    data = io.BytesIO()
    Image.new("RGB", (480, height), "white").save(data, format="PNG")
    session.publish(Frame(session.scope, 5, "F1", data.getvalue()))
    session.publish(Pointer(session.scope, 5, 80, 80, "user"))
    session.publish(Speech(session.scope, 6, "s1", 1, "this", (4, 5), final=True))
    marker = ReferenceMarker()
    view = session.snapshot()
    for _ in range(2):
        content = view.content(marker=marker)
        (marked,) = _images([{"content": content}])
        caption = next(part["text"] for part in content if part.get("text", "").startswith("reference:"))
        assert "pink ring" in caption
        with Image.open(io.BytesIO(marked)) as annotated:
            assert ("strip above a dark divider" in caption) == (annotated.height > height)


@pytest.mark.parametrize("x,y", [(280, 240), (0, 0), (639, 479)])
def test_pointer_projection_keeps_full_frame_and_honors_byte_budget(x, y):
    session = _session()
    data = io.BytesIO()
    Image.new("RGB", (640, 480), (67, 77, 120)).save(data, format="PNG")
    raw = data.getvalue()
    session.publish(Frame(session.scope, 5, "F1", raw))
    session.publish(Pointer(session.scope, 5, x, y, "user"))
    session.publish(Speech(session.scope, 6, "s1", 1, "this", (4, 5), final=True))
    view = session.snapshot()
    marker = ReferenceMarker()
    (marked,) = _images([{"content": view.content(marker=marker)}])
    with Image.open(io.BytesIO(marked)) as annotated:
        assert annotated.size == (640, 646)
        assert annotated.getpixel((x, 166 + y))[:3] == (67, 77, 120)
        assert annotated.getpixel((20, 163))[:3] == (37, 56, 75)
    small = session.snapshot(budget=Budget(image_bytes=len(raw)))
    fallback = small.content(marker=marker)
    assert _images([{"content": fallback}]) == [raw]
    for item in fallback:
        assert "pink ring" not in item.get("text", "")
        assert "strip above" not in item.get("text", "")
    assert _images([{"content": view.content()}]) == [raw]


def _images(messages):
    return [
        base64.b64decode(part["image_url"]["url"].split(",")[1])
        for msg in messages
        if isinstance(msg["content"], list)
        for part in msg["content"]
        if part.get("type") == "image_url"
    ]


def _receipts(session):
    return [item.event for item in session.snapshot().changes if isinstance(item.event, Receipt)]


def _during_generation(server, publish):
    class Replies(deque):
        def popleft(self):
            # The provider has received the first request but has not returned its tool call yet.
            if len(server.requests) == 1:
                publish()
            return super().popleft()

    server.replies = Replies(server.replies)


def _desktop(agent):
    client = agent.toolkit.connection
    client.start = AsyncMock()
    progress = {"executionId": 1, "completion": "finished", "receipts": [{"status": "dispatched"}]}
    result = CallToolResult(
        content=[TextContent(type="text", text="Input sent")],
        _meta={"computer-use": {"progress": progress}},
    )
    client.session = SimpleNamespace(call_tool=AsyncMock(return_value=result))
    return client


@pytest.mark.parametrize("streaming", [False, True])
def test_snapshot_only_in_current_request(model_server, tmp_path, streaming):
    session = _session()
    reference, first, second = [_frame(session.scope, tick) for tick in (1, 2, 3)]
    session.publish(reference)
    session.publish(Pointer(session.scope, 1, 32, 32, "user"))
    session.publish(first)
    session.publish(Speech(session.scope, 2, "s1", 1, "this card", (1, 1), final=True))
    server = model_server([tool_call("open_card()"), answer("Opened")])
    _during_generation(server, lambda: session.publish(second))
    observations = []
    checks = []

    def observe(kind, data):
        if kind == "realtime_request":
            observations.append(data)

    async def check(ctx):
        checks.append(ctx.inputs.messages)

    async def run():
        config = AgentConfig(workspace=str(tmp_path))
        async with create_agent(server.model(), config=config, on_event=observe, realtime=session) as agent:
            agent.react_agent.set_final_request_check(check)
            _desktop(agent)
            if streaming:
                chunks = [chunk async for chunk in agent.stream({"query": "Open this card"})]
                assert chunks
            else:
                await agent.invoke({"query": "Open this card"})

    asyncio.run(run())
    calls = [r["messages"] for r in server.requests if r.get("tools")]
    assert len(checks) == len(calls) == 2
    marked, current = _images(calls[0])
    assert marked != reference.data
    with Image.open(io.BytesIO(marked)) as annotated:
        # Leave the target itself visible. Only the surrounding ring changes.
        assert annotated.getpixel((32, 32))[:3] == (1, 77, 120)
        assert len(annotated.getcolors()) > 1
    assert current == first.data
    assert _images(calls[1]) == [marked, second.data]
    assert session.snapshot().images[0].frame.data == reference.data
    tools = [m["tool_call_id"] for m in calls[1] if m["role"] == "tool"]
    assert tools == ["call_computer"]
    assert [r["frame_ids"] for r in observations] == [["F1", "F2"], ["F1", "F3"]]
    assert all(set(r) == {"request_id", "cut", "frame_ids"} for r in observations)
    receipts = _receipts(session)
    assert [(r.stage, r.effect) for r in receipts] == [("requested", "unknown"), ("returned", "possible")]
    assert receipts[0].call_id == receipts[1].call_id
    assert receipts[0].call_id == observations[0]["request_id"] + ":call_computer"
    assert receipts[0].request_id == receipts[1].request_id == observations[0]["request_id"]


@pytest.mark.parametrize("timing", ["during_generation", "while_waiting", "after_start", "during_recovery"])
def test_obsolete_action_does_not_reach_mcp(model_server, tmp_path, timing):
    session = _session()
    server = model_server([tool_call("open_card()"), answer("Stopped")])

    def pause_resume():
        session.publish(Control(session.scope, 5, "pause"))
        session.publish(Control(session.scope, 6, "resume"))

    if timing == "during_generation":
        _during_generation(server, pause_resume)

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path)), realtime=session) as agent:
            client = _desktop(agent)
            if timing == "while_waiting":
                agent.toolkit._pause = SimpleNamespace(wait=AsyncMock(side_effect=lambda _: pause_resume()))
            elif timing == "after_start":
                client.start = AsyncMock(side_effect=lambda: session.publish(Goal(session.scope, 6, 1, "Copy link")))
            elif timing == "during_recovery":
                client._needs_reset = True

                async def reset(name, **kwargs):
                    pause_resume()
                    return CallToolResult(content=[TextContent(type="text", text="Reset")])

                client.session.call_tool.side_effect = reset
            conversation = create_agent_session(card=agent.card)
            await agent.invoke({"query": "Open this card"}, session=conversation)
            sent = [call.args[0] for call in client.session.call_tool.await_args_list]
            assert sent == (["computer_use_reset"] if timing == "during_recovery" else [])
            client.session.call_tool.side_effect = None
            assert len(server.requests) == 1
            followup = create_agent_session(session_id=conversation.get_session_id(), card=agent.card)
            result = await agent.invoke({"query": "What can you see now?"}, session=followup)
            assert result["output"] == "Stopped"

    asyncio.run(run())
    followup = server.requests[1]["messages"]
    calls = [tool["id"] for message in followup for tool in (message.get("tool_calls") or [])]
    assert calls == [msg["tool_call_id"] for msg in followup if msg["role"] == "tool"]
    assert session.snapshot().pending == ()
    assert (_receipts(session)[-1].stage, _receipts(session)[-1].effect) == ("blocked", "none")


def test_window_rebuild_preserves_basis_and_overlapping_turns_fail(model_server, tmp_path):
    session = _session()
    first = _frame(session.scope, 1)
    session.publish(first)
    server = model_server([tool_call("open_card()"), answer("Ready")])
    records = []

    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def check(ctx):
            if entered.is_set():
                return
            entered.set()
            await release.wait()
            # A stats/usage inspection must not advance the already-built request to the new goal.
            await ctx.context.get_context_window()

        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path)),
            realtime=session,
            on_event=lambda kind, data: records.append(data) if kind == "realtime_request" else None,
        ) as agent:
            agent.react_agent.set_final_request_check(check)
            client = _desktop(agent)
            task = asyncio.create_task(agent.invoke({"query": "Open this card"}))
            async with asyncio.timeout(15):
                await entered.wait()
                with pytest.raises(RuntimeError, match="overlapping"):
                    await anext(agent.stream({"query": "Other request"}))
                session.publish(_frame(session.scope, 2))
                session.publish(Goal(session.scope, 5, 1, "Stop opening cards"))
                release.set()
                await task
            client.session.call_tool.assert_not_awaited()
            await agent.invoke({"query": "Are you ready?"})

    asyncio.run(run())
    assert [record["frame_ids"] for record in records] == [["F1"], ["F2"]]
    assert _images(server.requests[0]["messages"]) == [first.data]


@pytest.mark.parametrize("change", [None, "before_call", "during_startup"])
def test_routed_script_checks_request_before_dispatch(model_server, tmp_path, change):
    session = _session()
    server = model_server([])
    current = change is None
    update = Goal(session.scope, 6, 1, "Copy link")

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path)), realtime=session) as agent:
            client = _desktop(agent)
            if change == "during_startup":
                client.start = AsyncMock(side_effect=lambda: session.publish(update))
            router = agent.toolkit.routing
            router.registry.register(
                TaskPath(
                    id="card.open",
                    kind=PathKind.GUI,
                    app="board",
                    intent="open",
                    sdk=SdkSpec(code_template="open_card()"),
                )
            )
            with agent.toolkit.realtime.turn(agent.react_agent.context_engine):
                await agent.toolkit.realtime.before_model_call(SimpleNamespace(context=None))
                if change == "before_call":
                    session.publish(update)
                result = await router.route("open", choose="card.open")
                (execution,) = result.executions
                assert execution.dispatched is current
                assert execution.status == (ExecutionStatus.COMPLETED if current else ExecutionStatus.FAILED)
                assert client.session.call_tool.await_count == int(current)

    asyncio.run(run())
    last = session.snapshot().last_receipt
    assert (last.stage, last.effect) == (("returned", "possible") if current else ("blocked", "none"))


@pytest.mark.parametrize("in_flight", [False, True])
def test_cancel_keeps_effect_and_cleanup_reset(model_server, tmp_path, in_flight):
    session = _session()
    server = model_server([tool_call("open_card()")])

    async def run():
        entered = asyncio.Event()

        async def wait(*_args, **_kwargs):
            entered.set()
            await asyncio.Event().wait()

        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path)),
            realtime=session,
        ) as agent:
            client = _desktop(agent)
            if in_flight:
                client.session.call_tool.side_effect = wait
            else:
                agent.toolkit._pause = SimpleNamespace(wait=wait)
            task = asyncio.create_task(agent.invoke({"query": "Open this card"}))
            async with asyncio.timeout(15):
                await entered.wait()
                session.publish(Control(session.scope, 7, "stop"))
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            client.session.call_tool.side_effect = None
        return [call.args[0] for call in client.session.call_tool.await_args_list]

    assert asyncio.run(run()) == (["computer_use"] if in_flight else []) + ["computer_use_reset"]
    last = session.snapshot().last_receipt
    assert last.stage == "cancelled"
    assert last.effect == ("possible" if in_flight else "none")


def test_closed_session_ignores_late_mcp_receipt(model_server, tmp_path):
    session = _session()
    server = model_server([tool_call("open_card()")])

    async def run():
        async def late_result(name, **kwargs):
            if name == "computer_use":
                session.close()
            return CallToolResult(content=[TextContent(type="text", text="OK")])

        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path)),
            realtime=session,
        ) as agent:
            client = _desktop(agent)
            client.session.call_tool.side_effect = late_result
            await agent.invoke({"query": "Open this card"})
        return [call.args[0] for call in client.session.call_tool.await_args_list]

    assert asyncio.run(run()) == ["computer_use", "computer_use_reset"]
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("data", "effect"),
    [
        ({}, "unknown"),
        ({"mcp_result": {"_meta": None}}, "unknown"),
        ({"mcp_result": {"_meta": {"computer-use": None}}}, "unknown"),
        ({"execution_progress": {"completion": "finished"}}, "unknown"),
        ({"execution_progress": {"completion": "finished", "receipts": []}}, "none"),
        ({"execution_progress": {"completion": "not_started"}}, "none"),
        ({"execution_progress": {"receipts": [{}], "failure": {"effect": "none"}}}, "possible"),
    ],
)
def test_incomplete_metadata_never_confirms_a_tool_effect(data, effect):
    assert _effect(SimpleNamespace(data=data)) == effect
