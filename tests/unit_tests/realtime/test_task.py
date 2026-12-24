# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""No model, desktop, audio capture or network. Exercise the real panel/task loop."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import realtime_ui
from computer_use_agent.realtime import FunctionCall, Response


def desktop(key, code):
    return FunctionCall(key, "computer_use", {"code": code})


def finish(status, message, evidence="", key="final"):
    return FunctionCall(key, "finish_task", {"status": status, "message": message, "evidence": evidence})


def result(text, *, read=True, success=True, **progress):
    raw = {"content": [{"type": "text", "text": text}], "_meta": {"computer-use": {}}}
    if read:
        raw["_meta"]["computer-use"]["readback"] = [[0, 0, len(text)]]
    data = {"content": text, "mcp_result": raw, "execution_progress": {"completion": "finished", **progress}}
    return SimpleNamespace(success=success, data=data, error=None)


class Script:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.sent = []
        self.checks = []
        self.audio = []
        self.commits = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        self.closed = True

    async def push_audio(self, chunk):
        self.audio.append(chunk)

    async def commit(self):
        self.commits += 1

    async def response(self):
        reply = next(self.replies)
        if isinstance(reply, str):
            yield reply
            yield Response()
        else:
            yield Response(reply)

    async def submit_results(self, results):
        self.sent.append(results)

    async def reprompt(self, instruction):
        self.checks.append(instruction)


def simulate(monkeypatch, replies, outputs, *, voice=False):
    session = Script(replies)
    events = []
    session.call = AsyncMock(side_effect=outputs)

    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    monkeypatch.setattr(ComputerUseToolkit, "call", session.call)
    monkeypatch.setattr(ComputerUseToolkit, "system_prompt", "original")

    def connect(**options):
        session.options = options
        return session

    async def run():
        bridge = realtime_ui.Stream(events.append)
        await bridge.receive(
            {
                "action": "start",
                "id": "test",
                "kind": "voice" if voice else "text",
                "execute": True,
                "text": "" if voice else "打开应用并预订会议",
            }
        )
        if voice:
            await bridge.receive({"action": "audio", "id": "test", "pcm": "YWI="})
            await bridge.receive({"action": "finish", "id": "test"})
        await bridge.job

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", connect)
    asyncio.run(run())
    assert session.closed
    session.events = events
    return session, events[-1]


@pytest.mark.parametrize("voice", [True, False])
def test_narration_after_listing_is_not_completion(monkeypatch, voice):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "computer.list_apps()"),),
            "我看到列表中有腾讯会议，让我打开它。",
            (desktop("b", "open_target()"),),
            (finish("needs_input", "已打开。会议的时间和主题是什么？"),),
        ],
        [result("TencentMeeting"), result("应用首页")],
        voice=voice,
    )
    assert session.call.await_count == 2
    assert final["type"] == "done" and final["outcome"] == "needs_input"
    assert final["text"].endswith("？") and final["corrections"] == 1
    assert [event["type"] for event in session.events].count("checking") == 1
    assert [list(group) for group in session.sent] == [["a"], ["b"]]
    assert session.commits == 1 and len(session.checks) == 1
    assert session.audio == ([b"ab"] if voice else [])
    assert session.options["text"] == (None if voice else "打开应用并预订会议")
    assert "finish_task" in {t.name for t in session.options["tools"]}
    assert "original" in session.options["instructions"]


def test_check_requires_actual_new_readback_after_action(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "read_before()"),),
            (desktop("b", "save()"),),
            (finish("completed", "已保存", "原稿", key="wrong"),),
            (desktop("c", "read_after()"),),
            (finish("completed", "收件箱中出现新文件", "新文件"),),
        ],
        [result("原稿"), result("原稿", read=False, receipts=[{"status": "dispatched"}]), result("收件箱 新文件")],
    )
    assert final["type"] == "done" and final["outcome"] == "completed"
    assert final["calls"] == 3 and final["corrections"] == 1
    assert "wrong" in session.sent[2]
    assert session.call.await_count == 3


def test_unverified_after_bounded_checks(monkeypatch):
    session, final = simulate(monkeypatch, ["准备执行", "让我操作", "已经完成"], [])
    assert len(session.checks) == 2 and not session.sent
    assert final["type"] == "done" and final["outcome"] == "unverified" and not final["text"]
    assert final["calls"] == 0 and final["corrections"] == 2


def test_successful_action_restarts_checks_without_proving_completion(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            "准备保存",
            "让我操作",
            (desktop("a", "save()"),),
            (finish("completed", "已保存", "新文件", key="early"),),
            (desktop("b", "read_after()"),),
            (finish("completed", "已确认", "新文件"),),
        ],
        [result("已派发", read=False, receipts=[{"status": "dispatched"}]), result("新文件")],
    )
    assert final["outcome"] == "completed" and final["corrections"] == 3
    assert not json.loads(session.sent[1]["early"])["dispatched"]
    assert session.call.await_count == 2


def test_sdk_readback_restarts_checks_only_once(monkeypatch):
    session, final = simulate(
        monkeypatch,
        ["准备查询", (desktop("a", "inspect()"),), "继续查询", "让我操作", "已经完成"],
        [result("应用首页")],
    )
    assert final["outcome"] == "unverified" and final["corrections"] == 3
    assert len(session.checks) == 3


@pytest.mark.parametrize(
    "output",
    [
        result("仅打印", read=False),
        result("失败", success=False),
        result("未知", completion="unknown"),
        result("部分执行", failure={"effect": "partial"}, receipts=[{"status": "dispatched"}]),
    ],
)
def test_call_without_reliable_progress_keeps_check_limit(monkeypatch, output):
    session, final = simulate(monkeypatch, ["准备执行", "继续", (desktop("a", "step()"),), "完成"], [output])
    assert final["outcome"] == "unverified" and final["corrections"] == 2
    assert len(session.checks) == 2 and session.call.await_count == 1


def test_verified_receipt_with_no_input_keeps_check_limit(monkeypatch):
    output = result("目标状态已满足", read=False, verifiedCount=1, receipts=[{"status": "verified"}])
    actual = {"coverage": "complete", "omitted_effects": 0, "effects": []}
    impact = {"attempts": [{"dispatch": "notDispatched", "actual": actual}]}
    output.data["mcp_result"]["_meta"]["computer-use"]["receipts"] = [{"status": "verified", "impact": impact}]
    _, final = simulate(monkeypatch, ["准备执行", "继续", (desktop("a", "step()"),), "完成"], [output])
    assert final["outcome"] == "unverified" and final["corrections"] == 2


@pytest.mark.parametrize("status", ["needs_input", "blocked", "answered"])
def test_request_for_details_or_plain_answer_does_not_trigger_action(monkeypatch, status):
    session, final = simulate(monkeypatch, [(finish(status, "请先补充信息。"),)], [])
    assert final["type"] == "done" and final["outcome"] == status
    assert not session.checks and not session.sent and final["calls"] == 0


def test_action_with_another_id_is_not_replayed_after_uncertain_write(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "save()"),),
            "我来保存。",
            (desktop("b", "save()"),),
            (desktop("c", "read_after()"),),
            (finish("completed", "已确认", "新文件"),),
        ],
        [result("可能已派发", read=False, success=False, completion="unknown"), result("新文件")],
    )
    assert final["outcome"] == "completed"
    assert [c.args[1]["code"] for c in session.call.await_args_list] == ["save()", "read_after()"]
    assert not json.loads(session.sent[1]["b"])["success"]


def test_user_stop_ends_batch_without_correction(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [(desktop("a", "start()"), desktop("b", "next_step()")), "完成"],
        [result("stopped", success=False, stopReason="user_stopped"), result("not allowed")],
    )
    assert final["type"] == "cancelled" and session.call.await_count == 1
    assert not session.checks and not session.sent


@pytest.mark.parametrize("evidence", ["虚构结果", "FRAME: 会议首页", " "])
def test_fabricated_evidence_and_unshared_frame_cannot_complete(monkeypatch, evidence):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "inspect()"),),
            (finish("completed", "成功", evidence),),
            (finish("blocked", "需要重新检查目标窗口。", key="stop"),),
        ],
        [result("未打开")],
    )
    assert final["outcome"] == "blocked" and final["corrections"] == 1
    assert not json.loads(session.sent[-1]["final"])["dispatched"]


def test_rejected_mixed_batch_runs_no_side_effects(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "save()"), finish("answered", "OK")),
            (finish("needs_input", "是否继续？", key="b"),),
        ],
        [],
    )
    assert not session.call.await_count and set(session.sent[0]) == {"a", "final"}
    assert final["outcome"] == "needs_input"


def test_no_followup_after_transport_error(monkeypatch):
    session, final = simulate(monkeypatch, [(desktop("a", "save()"),), "success"], [OSError("disconnect")])
    assert final["type"] == "error" and final["calls"] == 1
    assert not session.checks and not session.sent


def test_correction_does_not_reset_call_ids(monkeypatch):
    session, final = simulate(
        monkeypatch, [(desktop("a", "read()"),), "接下来", (desktop("a", "save()"),)], [result("原稿")]
    )
    assert final["type"] == "error" and session.call.await_count == 1


def test_finish_cannot_quote_printed_text_alongside_a_genuine_read(monkeypatch):
    output = result("未保存\n保存成功")
    output.data["mcp_result"]["_meta"]["computer-use"]["readback"] = [[0, 0, 3]]
    _, final = simulate(
        monkeypatch,
        [
            (desktop("a", "read_and_print()"),),
            (finish("completed", "已保存", "保存成功"),),
            (finish("blocked", "未能确认保存", key="b"),),
        ],
        [output],
    )
    assert final["outcome"] == "blocked" and final["corrections"] == 1


def test_second_write_in_same_batch_not_replayed_after_unknown_first(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "save()"), desktop("b", "save()"), desktop("c", "next_step()")),
            (finish("blocked", "需核对保存结果。"),),
        ],
        [result("未知", read=False, completion="unknown"), result("重复"), result("还有下一步")],
    )
    assert session.call.await_count == 1 and final["calls"] == 1
    assert set(session.sent[0]) == {"a", "b", "c"}
    assert all(not json.loads(session.sent[0][key])["dispatched"] for key in ("b", "c"))


def test_cannot_truncate_the_negative_from_observed_state(monkeypatch):
    _, final = simulate(
        monkeypatch,
        [
            (desktop("a", "read()"),),
            (finish("completed", "已保存", "保存"),),
            (finish("blocked", "未保存", key="b"),),
        ],
        [result("状态 未保存")],
    )
    assert final["outcome"] == "blocked"


def test_task_budget_is_not_reset_by_a_correction(monkeypatch):
    options = realtime_ui.options

    def one_call(request, *, profile):
        args = options(request, profile=profile)
        args.max_calls = 1
        return args

    monkeypatch.setattr(realtime_ui, "options", one_call)
    session, final = simulate(
        monkeypatch, [(desktop("a", "inspect()"),), "继续", (desktop("b", "write()"),)], [result("原稿")]
    )
    assert session.call.await_count == 1 and final["outcome"] == "unverified"
    assert final["corrections"] == 1
    _, checked = simulate(
        monkeypatch, [(desktop("a", "inspect()"),), (finish("completed", "已查到原稿", "原稿"),)], [result("原稿")]
    )
    assert checked["outcome"] == "completed" and checked["calls"] == 1
    assert "原稿" in checked["text"]
