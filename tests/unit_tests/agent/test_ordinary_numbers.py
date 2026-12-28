# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Stream ordinary commands against a synthetic desktop and a real SDK display tree."""

import asyncio
import json
from datetime import UTC, datetime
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
@pytest.mark.parametrize("op", ["click", "double", "right"])
def test_single_pointer_argument_only_suggests_a_current_control_and_never_dispatches_it(op):
    computer = _desktop()
    outputs = ["apps", "open 5", f"key{{Tab}}|{op}(147)|click 147", "apps|click(147)", "click(5)", "done"]
    requests = []

    async def stream(*, messages, **kwargs):
        requests.append(messages)
        for char in outputs[len(requests) - 1]:
            yield SimpleNamespace(content=char)

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(outputs)),
            executor=CommandExecutor(computer),
        ) as agent:
            await Session(agent, Mock()).run("检查输入框")

    asyncio.run(run())
    app = computer.app.return_value
    app.press_key.assert_called_once_with("Tab", window=None)
    app.element.assert_not_called()
    app.click.assert_not_called()
    assert app.read.call_count == 2
    assert requests[3][-2].content == "key{Tab}"
    feedback = json.loads(requests[3][-1].content[0]["text"])
    assert "不要重放" in feedback["remaining"]
    assert f"{op} 147" in feedback["repair"] and f"{op}(x,y)" in feedback["repair"]
    assert f"{op}(147)" not in str(requests[3])
    # The app directory supersedes the control tree, even if an ID still exists in either catalogue.
    for messages, number in zip(requests[4:], (147, 5), strict=True):
        body = messages[-1].content
        info = json.loads(body[0]["text"] if isinstance(body, list) else body)
        assert "未确认" in info["repair"] and "click(x,y)" in info["repair"]
        assert str(number) not in info["repair"]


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


@pytest.mark.usefixtures("native_read")
def test_date_time_and_reversed_stepper_buttons_use_published_native_facts():
    from compat_read_fixtures import children, scalar

    from computer_use_agent.ordinary_display import observation_text

    instant = datetime(2026, 12, 20, 16, tzinfo=UTC)
    seconds = (instant - datetime(2001, 1, 1, tzinfo=UTC)).total_seconds()
    date = element("date", "AXDateTimeArea", "")
    date["properties"].extend(
        [
            {"key": ["macos.ax", "AXValue"], "value": {"nativeType": "CFDate", "data": seconds}},
            children(["stepper"]),
        ]
    )
    stepper = element("stepper", "AXIncrementor", "")
    buttons = [element("less", "AXButton", ""), element("more", "AXButton", "")]
    for button, subrole in zip(buttons, ("AXDecrementArrow", "AXIncrementArrow"), strict=True):
        button["properties"].append({"key": ["macos.ax", "AXSubrole"], "value": scalar(subrole)})
    buttons.append(element("plain", "AXButton", "AXIncrementArrow"))
    stepper["properties"].append(children([button["id"] for button in buttons]))
    tree = snapshot(Binding("session", "instance", "window", "surface", "date"), nodes=[date, stepper, *buttons])
    obs = lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))
    body = observation_text(obs)
    assert f"{tree.aliases['date']} 日期时间（本机时区）{instant.astimezone().isoformat(sep=' ')}" in body
    assert f"{tree.aliases['less']} 递减" in body
    assert f"{tree.aliases['more']} 递增" in body
    assert f"{tree.aliases['plain']} 递增" not in body
    assert instant.isoformat() in obs.text and str(obs.text) in body


@pytest.mark.usefixtures("native_read")
def test_date_like_text_does_not_claim_a_local_time_conversion():
    from compat_read_fixtures import scalar

    from computer_use_agent.ordinary_display import observation_text

    date = element("date", "AXDateTimeArea", "")
    date["properties"].append({"key": ["macos.ax", "AXValue"], "value": scalar("2026-12-20T16:00:00+00:00")})
    tree = snapshot(Binding("session", "instance", "window", "surface", "date"), nodes=[date])
    obs = lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))
    assert "本机时区" not in observation_text(obs)


def _form_item(token, role, text, x, y, *, title=""):
    from compat_read_fixtures import scalar

    row = element(token, role, title)
    row["properties"].append({"key": ["macos.ax", "AXValue"], "value": scalar(text)})
    for name, kind, args in (
        ("AXPosition", "AXValue.CGPoint", {"x": x, "y": y}),
        ("AXSize", "AXValue.CGSize", {"width": 60, "height": 20}),
    ):
        fields = [[key, scalar(value)] for key, value in args.items()]
        row["properties"].append({"key": ["macos.ax", name], "value": {"nativeType": kind, "data": {"fields": fields}}})
    return row


def _form_hint(items):
    from compat_read_fixtures import children

    from computer_use_agent.ordinary_display import observation_text

    root = element("box", "AXWindow", "Form")
    root["properties"].append(children([item["id"] for item in items]))
    tree = snapshot(Binding("session", "instance", "window", "surface", "box"), nodes=[root, *items])
    obs = lazy_observation(DisplayDocument.tree(prepare_snapshot(tree)))
    return tree.aliases, observation_text(obs).removesuffix(str(obs.text))


@pytest.mark.usefixtures("native_read")
def test_anonymous_selectors_use_the_same_row_instead_of_tree_order_or_current_value():
    refs, hint = _form_hint(
        [
            _form_item("top", "AXPopUpButton", "默认", 100, 5),
            _form_item("bottom_label", "AXStaticText", "排序", 30, 46),
            _form_item("bottom", "AXPopUpButton", "默认", 100, 44),
            _form_item("top_label", "AXStaticText", "分组", 30, 7),
        ]
    )
    assert "同一行" in hint
    for position, caption in (("top", "分组"), ("bottom", "排序")):
        assert f"{refs[position]} ← {refs[position + '_label']}「{caption}」" in hint


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("relation", ["AXTitleUIElement", "AXServesAsTitleForUIElements"])
def test_explicit_selector_title_takes_precedence_over_an_adjacent_label(relation):
    from compat_read_fixtures import children

    control = _form_item("menu", "AXPopUpButton", "默认", 100, 10)
    label = _form_item("title", "AXStaticText", "方向", 30, 50)
    owner, target = (control, "title") if relation == "AXTitleUIElement" else (label, "menu")
    link = children([target])
    link["key"][-1] = relation
    owner["properties"].append(link)
    refs, hint = _form_hint([control, label, _form_item("near", "AXStaticText", "单位", 30, 10)])
    assert f"{refs['menu']} ← {refs['title']}「方向」" in hint
    assert "同一行" not in hint


@pytest.mark.usefixtures("native_read")
def test_incomplete_title_relationship_cannot_assert_a_unique_label_or_infer_one_from_geometry():
    from compat_read_fixtures import children, scalar

    control = _form_item("menu", "AXPopUpButton", "默认", 100, 5)
    link = children(["label"])
    link["key"][-1] = "AXTitleUIElement"
    link["read"]["complete"] = False
    details = dict(link["read"]["details"])
    details.update(state=scalar("partial"), total=scalar(2))
    link["read"]["details"] = list(details.items())
    control["properties"].append(link)
    _, hint = _form_hint([control, _form_item("label", "AXStaticText", "排序", 30, 5)])
    assert "←" not in hint


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("case", ["named", "right", "distant", "two_labels", "two_controls", "different_row"])
def test_no_layout_hint_if_selector_is_named_or_the_left_neighbor_is_not_unique(case):
    x, y = {"right": (175, 5), "distant": (-190, 5), "different_row": (30, 40)}.get(case, (30, 5))
    items = [
        _form_item("menu", "AXPopUpButton", "默认", 100, 5, title="分组" if case == "named" else ""),
        _form_item("label", "AXStaticText", "排序", x, y),
    ]
    if case == "two_labels":
        items.append(_form_item("alt", "AXStaticText", "日期", 31, 6))
    if case == "two_controls":
        items.append(_form_item("other", "AXComboBox", "默认", 102, 7))
    _, hint = _form_hint(items)
    assert "←" not in hint


@pytest.mark.usefixtures("native_read")
def test_multiline_caption_is_not_expanded_in_a_selector_hint():
    _, hint = _form_hint(
        [
            _form_item("menu", "AXPopUpButton", "默认", 100, 5),
            _form_item("label", "AXStaticText", "第一行\n第二行", 30, 5),
        ]
    )
    assert "第一行" not in hint and "第二行" not in hint


@pytest.mark.parametrize("missing", ["x", "y", "width", "height", "space"])
def test_incomplete_geometry_skips_only_the_row_hint_and_keeps_explicit_links(missing):
    from computer_use.interaction.read.presentation.document import DisplayTree
    from computer_use.session.observation import LazyObservation
    from computer_use.short_commands.bindings import control_hints

    box = {"valid": True, "space": "screen", "x": 0, "y": 0, "width": 50, "height": 24}
    menu = {"role": "popup_button", "geometry": {"bounds": {**box, "x": 55}}}
    del box[missing]
    items = {"menu": menu, "title": {"role": "static_text", "name": "方向", "geometry": {"bounds": box}}}
    capture = SimpleNamespace(scope_kind="window", node_view=lambda token, fields: items[token])
    tree = SimpleNamespace(capture=capture, refs={"1": "menu", "2": "title"})
    part = DisplayTree(SimpleNamespace(snapshot=tree, refs=tuple(tree.refs)))
    view = LazyObservation(DisplayDocument((part,)))
    assert not control_hints(view, "方向").same_row
    menu["relations"] = {"labelled_by": {"targets": ["title"]}}
    assert control_hints(view, "方向").selector_labels == {1: (2, "方向")}


def test_selector_caption_must_be_visible_under_the_exact_label_id():
    from computer_use.short_commands.bindings import ControlHints

    from computer_use_agent.ordinary_display import _selector_lines

    hints = ControlHints(same_row={4: (7, "排序：")})
    for text in ("8 static text Value: 排序：", "7 static text Value: 排序：其他", "7 static text Value: 排…"):
        assert "排序：" not in next(_selector_lines(hints, text))
    assert "4 ← 7「排序：」" in next(_selector_lines(hints, "\t7 static text Value: 排序："))
