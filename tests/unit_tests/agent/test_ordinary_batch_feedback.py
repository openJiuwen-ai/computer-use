# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise both sides of the ordinary feedback boundary, including compact history."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session import events
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent, _feedback
from computer_use_agent.ordinary_display import CONTROL_HEADER
from computer_use_agent.ordinary_feedback import batch_extras


def _run(replies, execute, current="最终状态"):
    calls = []
    results = []
    device = Mock()
    device.execute.side_effect = execute
    device.observe.side_effect = displayed_read(current if callable(current) else lambda: current)

    def event(kind, data):
        if kind == "tool_result":
            results.extend(data["result"]["_meta"]["computer-use"]["receipts"])

    async def stream(messages, **kwargs):
        calls.append(messages)
        yield SimpleNamespace(content=replies[len(calls) - 1])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(replies)),
            executor=device,
            on_event=event,
        ) as agent:
            await Session(agent, Mock()).run("处理表单")

    asyncio.run(run())
    assert len(calls) == len(replies)
    return calls, results


def _dispatched(step):
    return {"status": "dispatched", "label": "内部目标", "target": "Element 1", "detail": "内部回执"}


@pytest.mark.parametrize("entry", ['type[3]"甲乙"', 'fill[3]"甲乙"', 'paste[3]"甲乙"', 'type[3]~"甲乙"'])
def test_partial_text_failure_adds_a_one_turn_repair_after_the_current_view(entry):
    failure = ValueError("keyboard focus changed")
    failure.effect = "partial"
    tree = CONTROL_HEADER + "3 text field Value: 甲\n4 button 推荐"
    calls, results = _run([entry + "|click 4", "read", "done"], [failure], tree)
    assert [r["op"] for r in results[1:]] == ["observe", "observe"]
    blocks = calls[1][-1].content
    assert json.loads(blocks[0]["text"])["receipts"][0]["effect"] == "partial"
    assert blocks[-2]["text"] == tree
    hint = blocks[-1]["text"]
    assert all(s in hint for s in ("原字段", "实际值", "焦点", "缺口", "粘贴", "提交", "建议", "重放"))
    assert hint not in str(calls[2])


@pytest.mark.parametrize(
    "command,effect", [('type[3]"甲乙"', "possible"), ("click 3", "partial"), ("key{Tab}", "partial")]
)
def test_uncertain_or_non_text_effects_do_not_suggest_replacing_text(command, effect):
    failure = ValueError("keyboard focus changed")
    failure.effect = effect
    calls, _ = _run([command, "done"], [failure])
    assert calls[1][-1].content[-1]["text"] == "最终状态"


def test_compact_success_receipts_survive_view_changes_while_events_retain_all_steps():
    actions = 'click[1]|key{Up}*12|type"明天"|click[2]'
    calls, results = _run([actions, "read", "done"], _dispatched)
    assert [row["op"] for row in results] == ["click"] + ["key"] * 12 + ["type", "click", "observe", "observe"]
    assert all(r["status"] == "dispatched" and r["label"] == "内部目标" for r in results[:-2])
    for messages in calls[1:]:
        assert actions in [m.content for m in messages if m.role == "assistant"]
        feedback = str([m.content for m in messages if m.role == "user"])
        assert "内部回执" not in feedback and feedback.count("最终状态") == 1
    current = json.loads(calls[1][-1].content[0]["text"])
    history = json.loads(calls[2][3].content)
    assert current["task"] == "处理表单" and "task" not in history
    assert current["receipts"] == history["receipts"]
    assert history["receipts"] == [
        {"op": "click", "status": "dispatched", "label": "内部目标"},
        {"op": "key", "status": "dispatched", "label": "内部目标", "count": 12},
        {"op": "type", "status": "dispatched", "label": "内部目标"},
        {"op": "click", "status": "dispatched", "label": "内部目标"},
    ]
    assert json.loads(calls[2][-1].content[0]["text"])["receipts"] == [{"op": "observe", "status": "observed"}]


def test_compact_receipts_distinguish_targets_and_effects_and_omit_stream_cleanup():
    results = [
        {"status": "verified", "target": "A"},
        {"status": "dispatched", "target": "A"},
        {"status": "dispatched", "target": "B"},
        {"status": "dispatched", "target": "B"},
        {"status": "ended"},
    ]
    calls, events = _run(['click[1]|click[1]|click[2]|type[2]~"值"', "done"], results)
    assert [r["op"] for r in events] == ["click", "click", "click", "type_part", "type_end", "observe"]
    assert json.loads(calls[1][-1].content[0]["text"])["receipts"] == [
        {"op": "click", "status": "verified", "target": "A"},
        {"op": "click", "status": "dispatched", "target": "A"},
        {"op": "click", "status": "dispatched", "target": "B"},
        {"op": "type_part", "status": "dispatched", "target": "B"},
    ]


@pytest.mark.parametrize(
    ("command", "expected", "image_count"),
    [
        ("read@w1|read@w2", "已读来源乙", 2),
        ("apps|windows", "已读来源乙", 2),
        ("read@w1|click[2]", "最终状态", 1),
        ("read@w1|read", "最终状态", 1),
    ],
)
def test_multiple_explicit_reads_keep_earlier_source_and_pair_final_view_once(command, expected, image_count):
    reads = iter(["已读来源甲", "已读来源乙"])

    @displayed_read
    def show():
        return SimpleNamespace(text=next(reads), screenshot=b"png")

    def execute(step):
        if step.op == "click":
            return _dispatched(step)
        show()
        return {"status": "observed", "observed": True}

    calls, _ = _run([command, "read", "done"], execute)
    latest = calls[1][-1].content
    text = "\n".join(b["text"] for b in latest if b["type"] == "text")
    assert text.count("已读来源甲") == text.count(expected) == 1
    assert text.index("已读来源甲") < text.index(expected)
    assert command.split("|")[0] in text
    assert all(s in text for s in ("编号", "坐标"))
    assert sum(b["type"] == "image_url" for b in latest) == image_count
    assert "已读来源甲" not in str(calls[2]) and "已读来源乙" not in str(calls[2])


def test_intermediate_notice_survives_without_implicit_view_or_private_saved_text():
    @displayed_read
    def show():
        return CONTROL_HEADER + "不应保留的中间界面\nApp notice (AX, observed after input) 请输入日期"

    def execute(step):
        if step.op == "open":
            show()
            return {"status": "observed", "observed": True}
        if step.op == "read":
            return {"status": "read", "saved": 2, "detail": "不应保留的原文"}
        return _dispatched(step)

    calls, _ = _run(["open@w1|read[2]>$2|click[1]", "read", "done"], execute)
    for messages in calls[1:]:
        assert "请输入日期" in str(messages)
        assert "已保存 $2" in messages[0].content
        assert "不应保留" not in str(messages)
        content = messages[3].content
        batch = json.loads(content[0]["text"] if isinstance(content, list) else content)
        assert batch["receipts"][1] == {"op": "read", "status": "read", "saved": 2}


def test_delayed_failure_does_not_mark_later_dispatched_actions_as_skipped():
    receipts = [{"index": i, "op": "click", "ok": True, "status": "dispatched"} for i in (6, 7, 8)]
    decision = SimpleNamespace(
        error="应用拒绝",
        receipts=receipts,
        failed_index=7,
        syntax_error=False,
        agent=SimpleNamespace(panel=False),
        output=["click 1|click 2|click 3|click 4"],
        notices=[],
    )
    parsed = json.loads(_feedback(decision, task="处理表单").content)
    assert parsed["failed_index"] == 7 and parsed["receipts"] == receipts
    assert "8" in parsed["remaining"] and "未派发" in parsed["remaining"]


def test_batch_notices_merge_by_text_without_duplicating_the_final_view():
    shown = "App notice (AX, observed after input) 已保存"
    background = "App notice (AX event, observed after input) 名称为空"
    view = [{"type": "text", "text": CONTROL_HEADER + shown}]
    decision = SimpleNamespace(
        blocks=view, reads=[], notices=[background, shown.replace("AX,", "AX event,"), background]
    )
    earlier, all_notices, unseen = batch_extras(decision, view)
    assert not earlier and all_notices == ["名称为空", "已保存"] and unseen == ["名称为空"]


def test_delayed_failure_and_failed_refresh_keep_both_errors_without_the_queued_suffix():
    callbacks = []

    def execute(step):
        callbacks.append(events.input_check())
        if len(callbacks) == 2:
            callbacks[0]("failed", "应用未接受首个输入")
        return _dispatched(step)

    def observe():
        raise RuntimeError("恢复观察失败")

    calls, results = _run(["click 41|click 42|click 43", "done"], execute, observe)
    assert [result["op"] for result in results] == ["click", "click", "observe"]
    error = json.loads(calls[1][-1].content)
    assert "应用未接受首个输入" in error["error"] and error["failed_index"] == 1
    assert error["receipts"] == results and "恢复观察失败" in results[-1]["error"]
    assert "2" in error["remaining"] and "3" not in error["remaining"]
    assert "未派发" in error["remaining"] and "click 43" not in str(calls[1])


def test_failed_final_observation_does_not_make_a_prior_read_post_input_evidence():
    @displayed_read
    def show():
        return CONTROL_HEADER + "6 window (reports focus) 旧提示\n1 button 确定"

    def execute(step):
        if step.op == "read":
            show()
            return {"status": "observed", "observed": True}
        return _dispatched(step)

    def observe():
        raise RuntimeError("末次观察失败")

    calls, _ = _run(["read@w1|click[1]", "read", "done"], execute, observe)
    blocks = calls[1][-1].content
    assert "旧提示" in blocks[1]["text"] and "仅供参考" in blocks[1]["text"]
    assert "最新结果" not in str(blocks)
    assert "observed_window_title" not in str(calls[2])
