# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Stream ordinary commands against a synthetic desktop and a real SDK display tree."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from compat_read_fixtures import element, snapshot
from computer_use import Computer
from computer_use.identity import FrozenRecord
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.numbering.references import DisplayReferences
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.native.contracts import Binding
from computer_use.session.observation import lazy_observation
from computer_use.session.results import action_result, displayed_read
from computer_use.short_commands import CommandExecutor

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def _desktop():
    computer = Mock(spec=Computer)
    row = FrozenRecord({"id": 5, "display_name": "日历"}, display="app=5 '日历' (running)")
    computer.list_apps.side_effect = displayed_read(lambda: [row])
    app = computer.app.return_value
    refs = DisplayReferences("session")
    refs.reference_batch(range(147))
    labels = iter(["开始时间", "开始时间 分钟已选中"])

    @displayed_read
    def read(**kwargs):
        tree = snapshot(
            Binding("session", "instance", "window", "surface", "time"),
            nodes=[element("time", "AXTextField", next(labels))],
            references=refs,
        )
        return lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))

    app.read.side_effect = read
    app.element.return_value.click.return_value = action_result(
        {"status": "verified", "target": "开始时间", "detail": "clicked"}
    )
    app.press_key.return_value = action_result({"status": "dispatched", "target": "焦点", "detail": "sent"})
    return computer


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("retry", [False, True])
def test_ordinary_stream_resolves_numbers_in_the_last_displayed_view(retry):
    computer = _desktop()
    outputs = [("apps",)]
    if retry:
        outputs.append(("open[5]",))
    outputs.extend([("open ", "5"), ("click 1", "47|", "key{Right}"), ("do", "ne")])
    requests = []
    receipts = []

    def event(kind, data):
        if kind == "tool_result":
            receipts.extend(data["result"]["_meta"]["computer-use"]["receipts"])

    async def stream(*, messages, **kwargs):
        requests.append(messages[-1].content)
        for part in outputs[len(requests) - 1]:
            yield SimpleNamespace(content=part)

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(outputs)),
            executor=CommandExecutor(computer),
            on_event=event,
        ) as agent:
            return await Session(agent, Mock()).run("点一下日历的开始时间，再按右方向键")

    result = asyncio.run(run())
    assert len(requests) == len(outputs)
    assert "应用列表" in requests[1][1]["text"] and "@5 '日历'" in requests[1][1]["text"]
    if retry:
        failure = json.loads(requests[2])["receipts"][-1]
        assert failure["code"] == "stale_target" and failure["effect"] == "none"
        assert "open 5" in failure["error"]
    controls = requests[-2][1]["text"]
    assert "控件" in controls and "[编号]" in controls and "147 " in controls and "开始时间" in controls
    assert "分钟已选中" not in controls
    feedback, latest = requests[-1]
    assert "分钟已选中" in latest["text"]
    compact = json.loads(feedback["text"])["receipts"]
    assert [(r["op"], r["status"]) for r in compact] == [("click", "verified"), ("key", "dispatched")]
    assert compact[1]["target"] == "焦点"
    assert [(r["op"], r["status"]) for r in receipts[-3:]] == [
        ("click", "verified"),
        ("key", "dispatched"),
        ("observe", "observed"),
    ]
    assert computer.mock_calls == [
        call.list_apps(),
        call.app(5),
        call.app().read(view="both", window=None),
        call.app().element(147, window=None),
        call.app().element().click(observe=False),
        call.app().press_key("Right", window=None),
        call.app().read(view="both", window=None),
    ]
    assert result == "按键已派发，效果未确认。"


@pytest.mark.usefixtures("native_read")
def test_window_controls_identified_by_captured_subrole_not_order_or_caption():
    from compat_read_fixtures import children, scalar

    from computer_use_agent.ordinary_display import observation_text

    root = element("root", "AXWindow", "Editor")
    buttons = [element(str(index), "AXButton", "") for index in range(4)]
    for button, subrole in zip(
        buttons, ["AXFullScreenButton", "AXCloseButton", "AXMinimizeButton", "AXZoomButton"], strict=True
    ):
        button["properties"].append({"key": ["macos.ax", "AXSubrole"], "value": scalar(subrole)})
    buttons.append(element("plain", "AXButton", "Close"))
    root["properties"].append(children([button["id"] for button in buttons]))
    tree = snapshot(Binding("session", "instance", "window", "surface", "root"), nodes=[root, *buttons])
    obs = lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))
    body = observation_text(obs)
    assert "窗口按钮" in body
    for index, caption in enumerate(("全屏", "关闭", "最小化", "缩放")):
        assert f"{tree.aliases[str(index)]} {caption}" in body
    assert f"{tree.aliases['plain']} 关闭" not in body
    assert str(obs.text) in body
