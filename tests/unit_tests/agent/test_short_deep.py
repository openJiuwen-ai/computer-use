# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the real DeepAgent, substituting only the upstream model and the desktop."""

import asyncio
import json
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session.results import displayed_read
from openjiuwen.core.session.checkpointer import CheckpointerFactory
from openjiuwen.core.single_agent.rail.base import AgentRail

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.short_deep import DeepCommandAgent


class Counter(AgentRail):
    def __init__(self):
        self.calls = []
        self.models = 0
        self.results = []

    async def before_model_call(self, ctx):
        self.models += 1
        self.session_id = ctx.session.get_session_id()

    async def before_tool_call(self, ctx):
        self.calls.append(ctx.inputs.tool_name)

    async def after_tool_call(self, ctx):
        self.results.append(ctx.inputs.tool_result)


def test_one_deepagent_tool_per_live_batch_and_no_extra_inference():
    device = Mock()
    started = threading.Event()
    rail = Counter()
    requests = []

    def apply(step):
        assert rail.calls == ["desktop_batch"]
        started.set()
        return {"status": "verified"}

    device.execute.side_effect = apply
    device.observe.side_effect = displayed_read(lambda: "已选择 B")

    async def stream(messages, tools):
        assert tools == []
        requests.append(messages)
        if len(requests) == 1:
            yield SimpleNamespace(content="click 7|", reasoning_content="click 99")
            assert await asyncio.to_thread(started.wait, 2)
            yield SimpleNamespace(content="key{Right}")
        else:
            assert "已选择 B" in str(messages[-1].content)
            yield SimpleNamespace(content="done")

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(max_iterations=2), rails=[rail]
        ) as agent:
            assert await Session(agent, Mock()).run("选择 B") == "按键已确认。"
            assert not await CheckpointerFactory.get_checkpointer().session_exists(rail.session_id)

    asyncio.run(run())
    assert len(requests) == rail.models == 2
    assert rail.calls == ["desktop_batch"]
    assert [call.args[0].op for call in device.execute.call_args_list] == ["click", "key"]
    device.observe.assert_called_once()


def test_deepagent_text_recovery_and_failed_prefix():
    device = Mock()
    device.execute.side_effect = [ValueError("目标失效"), {"status": "verified"}]
    requests = []
    replies = iter(["click[", "click 4|click 5", "click 6", "done"])
    rail = Counter()

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=next(replies))

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(max_iterations=4), rails=[rail]
        ) as agent:
            assert await Session(agent, Mock()).run("选择") == "点击已确认。"

    asyncio.run(run())
    assert rail.models == 4
    assert len(rail.calls) == 2
    assert [output.success for output in rail.results] == [False, True]
    assert [r["op"] for r in rail.results[0].data["receipts"]] == ["click", "observe"]
    assert "repair" in json.loads(requests[1][-1].content)
    assert "目标失效" in str(requests[2][-1].content)
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [4, 6]


@pytest.mark.parametrize("exception", [ConnectionError, ValueError])
def test_transport_loss_cannot_replay_dispatched_prefix(exception):
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    count = 0

    async def stream(**kwargs):
        nonlocal count
        count += 1
        yield SimpleNamespace(content="click 4|")
        raise exception("test loss")

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(max_iterations=2)
        ) as agent:
            with pytest.raises(exception, match="test loss"):
                await Session(agent, Mock()).run("选择")

    asyncio.run(run())
    device.execute.assert_called_once()
    assert count == 1


def test_refused_tool_cancels_pending_generation_without_any_dispatch():
    closed = asyncio.Event()
    device = Mock()

    class Stop(AgentRail):
        async def before_tool_call(self, ctx):
            ctx.request_force_finish({"result_type": "error", "output": "Refused"})

    async def stream(**kwargs):
        try:
            yield SimpleNamespace(content="click 8|")
            await asyncio.Event().wait()
        finally:
            closed.set()

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(), rails=[Stop()]
        ) as agent:
            with pytest.raises(RuntimeError, match="Refused"):
                await asyncio.wait_for(Session(agent, Mock()).run("打开"), 3)
        assert closed.is_set()

    asyncio.run(run())
    device.execute.assert_not_called()
    device.observe.assert_not_called()


def test_cancel_during_batch_closes_stream_before_reusing_session():
    closed = asyncio.Event()
    started = threading.Event()
    device = Mock()
    requests = []

    def execute(step):
        started.set()
        return {"status": "dispatched"}

    async def stream(messages, **kwargs):
        requests.append(messages)
        if len(requests) == 1:
            try:
                yield SimpleNamespace(content="click 1|")
                await asyncio.Event().wait()
            finally:
                closed.set()
        else:
            yield SimpleNamespace(content='"取消成功"')

    async def run():
        device.execute.side_effect = execute
        rail = Counter()
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(), rails=[rail]
        ) as agent:
            session = Session(agent, Mock())
            task = asyncio.create_task(session.run("执行"))
            assert await asyncio.to_thread(started.wait, 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert closed.is_set()
            assert not await CheckpointerFactory.get_checkpointer().session_exists(rail.session_id)
            assert await session.run("确认") == "取消成功"

    asyncio.run(asyncio.wait_for(run(), 5))
    device.execute.assert_called_once()
    assert len(requests) == 2 and len(requests[1]) == 2


def test_concurrent_task_isolation():
    async def run():
        barrier = asyncio.Barrier(2)

        async def one(index):
            device = Mock()
            device.execute.return_value = {"status": "verified"}
            count = 0

            async def stream(messages, **kwargs):
                nonlocal count
                count += 1
                await barrier.wait()
                yield SimpleNamespace(content=f"click {index}" if count == 1 else "done")

            async with DeepCommandAgent(SimpleNamespace(stream=stream), executor=device, config=AgentConfig()) as agent:
                assert await Session(agent, Mock()).run(f"选择 {index}") == "点击已确认。"
            device.execute.assert_called_once()
            assert device.execute.call_args.args[0].target.value == index

        await asyncio.gather(one(1), one(2))

    asyncio.run(asyncio.wait_for(run(), 5))


def test_only_explicit_local_opt_in_changes_cli_and_panel(monkeypatch):
    import computer_use_agent
    from computer_use_agent import McpConfig
    from computer_use_agent.ordinary import OrdinaryAgent, create_cli_agent

    def select(config):
        return create_cli_agent(None, config=config, completion_timeout=10)

    monkeypatch.delenv("COMPUTER_USE_SHORT_COMMAND_AGENT", raising=False)
    assert isinstance(select(AgentConfig()), OrdinaryAgent)
    monkeypatch.setenv("COMPUTER_USE_SHORT_COMMAND_AGENT", "deep")
    assert isinstance(select(AgentConfig()), DeepCommandAgent)
    existing = Mock()
    monkeypatch.setattr(computer_use_agent, "create_agent", existing)
    for config in (AgentConfig(browser=True), AgentConfig(mcp=McpConfig(command="example"))):
        assert select(config) is existing.return_value


def test_rejected_second_batch_keeps_reason_and_prior_dispatch():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    replies = iter(["click 1", "click 2"])

    class Limit(AgentRail):
        async def before_tool_call(self, ctx):
            if device.execute.called:
                ctx.request_force_finish({"result_type": "error", "output": "second batch refused"})

    async def stream(**kwargs):
        yield SimpleNamespace(content=next(replies))

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=device, config=AgentConfig(), rails=[Limit()]
        ) as agent:
            with pytest.raises(RuntimeError, match="second batch refused.*点击已派发"):
                await Session(agent, Mock()).run("选择")

    asyncio.run(run())
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].target.value == 1


def test_internal_iterations_do_not_checkpoint_task_data_to_the_host():
    present = []

    class Check(AgentRail):
        async def before_model_call(self, ctx):
            present.append(await CheckpointerFactory.get_checkpointer().session_exists(ctx.session.get_session_id()))

    async def stream(**kwargs):
        yield SimpleNamespace(content='"ok"')

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), executor=Mock(), config=AgentConfig(), rails=[Check()]
        ) as agent:
            assert await Session(agent, Mock()).run("确认") == "ok"

    asyncio.run(run())
    assert present == [False]


def test_developer_panel_traces_each_real_step_once(monkeypatch, tmp_path):
    from computer_use_agent.cli import live

    trace_events = []
    device = Mock()
    device.execute.return_value = {"status": "verified"}
    device.observe.side_effect = displayed_read(lambda: "新界面")
    replies = iter(["click 2|click 3", "done"])

    async def stream(**kwargs):
        yield SimpleNamespace(content=next(replies))

    def build(*args, **kwargs):
        return SimpleNamespace(stream=stream), AgentConfig(workspace=str(tmp_path))

    monkeypatch.setenv("COMPUTER_USE_SHORT_COMMAND_AGENT", "deep")
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(live, "build", build)
    monkeypatch.setattr("computer_use_agent.ordinary.CommandExecutor", lambda *args, **kwargs: device)
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", Mock())

    async def run():
        async with live._ordinary({"model": "test-only"}, trace_events.append, dev=True) as panel:
            panel.submit("选择")
            await panel.worker
            assert not panel.unconfirmed
            assert panel.trace.round == 2

    asyncio.run(run())
    assert device.execute.call_count == 2
    assert sum(f.get("kind") == "result" for f in trace_events) == 3
    assert "desktop_batch" not in str(trace_events)
