# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the messages delivered to the ordinary model across desktop decisions."""

import asyncio
import base64
import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

from computer_use.session.results import displayed_read
from computer_use.short_commands import DataRef

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def test_only_the_latest_paired_view_survives_while_commands_and_errors_remain():
    task = "选中订单并打开详情，然后核对配送方式"
    replies = ["read", "click 4", "click 5", "click 6", '"已查看详情"']
    views = [
        SimpleNamespace(text="订单列表", screenshot=b"list"),
        SimpleNamespace(text="订单已选中", screenshot=b"selected"),
        SimpleNamespace(text="选择已改变", screenshot=b"changed"),
        SimpleNamespace(text="详情页面", screenshot=b"details"),
    ]
    captures = iter(views)
    device = Mock()
    device.observe.side_effect = displayed_read(lambda: next(captures))
    device.execute.side_effect = [{"status": "dispatched"}, ValueError("目标失效"), {"status": "verified"}]
    requests = []

    async def stream(messages, **kwargs):
        assert device.observe.call_count == len(requests)
        requests.append(deepcopy(messages))
        yield SimpleNamespace(content=replies[len(requests) - 1])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=len(replies)), executor=device
        ) as agent:
            assert await Session(agent, Mock()).run(task) == "已查看详情"

    asyncio.run(run())
    assert device.observe.call_count == 4
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [4, 5, 6]
    assert len(requests) == len(replies)
    assert "截图像素" not in requests[0][0].content
    # The failed click gets its own new frame, even if the previous selection was still visible.
    for turn, view in enumerate(views, start=1):
        messages = requests[turn]
        assert [m.role for m in messages] == ["system", "user"] + ["assistant", "user"] * turn
        assert "截图像素" in messages[0].content
        assert messages[1].content == task
        assert [m.content for m in messages[2::2]] == replies[:turn]
        feedback = [m.content for m in messages[3::2]]
        payloads = [json.loads(item[0]["text"] if isinstance(item, list) else item) for item in feedback]
        assert payloads[-1]["task"] == task
        assert all("task" not in row for row in payloads[:-1])
        assert task not in messages[0].content
        assert all(other.text not in str(feedback) for other in views if other is not view)
        assert [content[1:] for content in feedback if isinstance(content, list)] == [
            [
                {"type": "text", "text": view.text},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64," + base64.b64encode(view.screenshot).decode()},
                },
            ]
        ]
        assert payloads[0]["receipts"] == [{"op": "observe", "status": "observed"}]
        if turn >= 2:
            assert payloads[1]["receipts"] == [{"op": "click", "status": "dispatched"}]
        if turn >= 3:
            assert "目标失效" in str(feedback[2]) and payloads[2]["receipts"]
        if turn == 4:
            assert payloads[3]["receipts"] == [{"op": "click", "status": "verified"}]


def test_latest_feedback_tracks_each_task_even_without_an_image_or_a_valid_command():
    queries = ['打开“归档”后核对备注 | "A"\n不要删除', "将视图切换到紧凑模式"]
    calls = []
    replies = iter(["click[", "done", "done", "read", "done"])

    async def stream(messages, **kwargs):
        calls.append(deepcopy(messages))
        yield SimpleNamespace(content=next(replies))

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=Mock()) as agent:
            session = Session(agent, Mock())
            for query in queries:
                await session.run(query)

    asyncio.run(run())
    assert len(calls) == 5
    assert calls[2][-1].content[0]["text"] == calls[1][-1].content
    for query, request in zip(queries, (calls[1], calls[4]), strict=True):
        assert json.loads(request[-1].content)["task"] == query
        assert query not in request[0].content
    assert json.loads(calls[1][-1].content)["error"]


def test_long_bound_text_is_referenced_in_the_task_reminder_and_retained_in_the_query():
    payload = "原样写入的内容 " * 120
    query = f"填写正文〔{payload}〕，然后检查排版"
    calls = []
    device = Mock()
    device.bind_text.return_value = DataRef(3)

    async def stream(messages, **kwargs):
        calls.append(messages)
        yield SimpleNamespace(content="read" if len(calls) == 1 else "done")

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            await Session(agent, Mock()).run(query)

    asyncio.run(run())
    assert calls[1][1].content == query
    assert json.loads(calls[1][-1].content)["task"] == "填写正文〔$3〕，然后检查排版"
