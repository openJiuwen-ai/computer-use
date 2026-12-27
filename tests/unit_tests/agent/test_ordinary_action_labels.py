# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep pre-action labels in compact model receipts when control IDs are reused."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from compat_read_fixtures import children, element, scalar, snapshot
from computer_use import Computer, Element
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.native.contracts import Binding
from computer_use.session.observation import lazy_observation
from computer_use.session.results import action_result, displayed_read
from computer_use.short_commands import CommandExecutor

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def _screen(token, role, title, *, value=None, description=None):
    target = Binding("session", "app", "window", "surface", token)
    root = element("root", "AXWindow", "Editor")
    root["properties"].append(children([token]))
    child = element(token, role, title)
    for key, content in (("AXValue", value), ("AXDescription", description)):
        if content is not None:
            child["properties"].append({"key": ["macos.ax", key], "value": scalar(content)})
    tree = snapshot(Binding("session", "app", "window", "surface", "root"), nodes=[root, child])
    assert tree.aliases[token] == "1"
    return target, lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize(
    ("first", "expected"),
    [
        (("AXButton", "导出", None, None), "导出"),
        (("AXStaticText", "", "高质量", None), "高质量"),
        (("AXStaticText", "", None, "仅本地"), "仅本地"),
    ],
)
def test_semantic_receipts_use_the_pre_action_control_even_when_next_screen_reuses_id(first, expected):
    role, name, value, description = first
    left, initial = _screen("old", role, name, value=value, description=description)
    right, later = _screen("new", "AXButton", "检查权限")
    _, last = _screen("end", "AXStaticText", "操作结果")
    computer = Mock(spec=Computer)
    app = computer.app.return_value
    captures = iter([initial, later, last])
    app.read.side_effect = displayed_read(lambda **kw: next(captures))
    controls = []
    for target in (left, right):
        control = Mock(spec=Element)
        control.target = SimpleNamespace(_binding=target)
        control.click.return_value = action_result({"status": "dispatched", "target": "Element 1", "detail": "sent"})
        controls.append(control)
    app.element.side_effect = controls
    requests = []
    clicks = []
    replies = iter(["read", "click 1", "click[1]", "done", "done"])
    task = "导出文件并检查权限"

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=next(replies))

    def event(kind, data):
        if kind == "tool_result":
            rows = data["result"]["_meta"]["computer-use"]["receipts"]
            clicks.extend(row for row in rows if row["op"] == "click")

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(),
            executor=CommandExecutor(computer, app="Editor"),
            on_event=event,
        ) as agent:
            return await Session(agent, Mock()).run(task)

    assert "已派发" in asyncio.run(run())
    assert len(requests) == 5 and app.read.call_count == 3
    assert requests[4][-1].content[:-1] == requests[3][-1].content
    assert requests[4][-3].content == requests[3][-3].content
    assert all(not control.read.called for control in controls)
    immediate, last_click = clicks
    assert immediate["label"] == expected
    assert immediate["status"] == "dispatched" and immediate["target"] == "Element 1"
    assert last_click["label"] == "检查权限"
    current = json.loads(requests[2][-1].content[0]["text"])
    history = json.loads(requests[3][-3].content)
    assert current["receipts"] == history["receipts"] == [{"op": "click", "status": "dispatched", "label": expected}]
    assert "task" not in history
    final = json.loads(requests[3][-1].content[0]["text"])
    assert final["task"] == task
    assert final["receipts"] == [{"op": "click", "status": "dispatched", "label": "检查权限"}]
    assert "操作结果" in requests[3][-1].content[1]["text"]
    assert expected not in requests[3][0].content
