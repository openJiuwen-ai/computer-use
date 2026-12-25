# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""No model, desktop, audio capture or network. Exercise the real panel/task loop."""

import asyncio
from base64 import b64encode
from types import SimpleNamespace

import pytest
from desktop_fixture import desktop_call
from peer import stream_fixture

from computer_use_agent.realtime import FunctionCall
from computer_use_agent.realtime.dashscope_realtime import SILENT_CHUNK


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


def simulate(monkeypatch, replies, outputs, *, voice=False, **settings):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    peer, bridge, emit, events = stream_fixture(monkeypatch, **settings)
    responses = iter(replies)
    call = desktop_call(*outputs)

    def respond():
        reply = next(responses)
        if isinstance(reply, str):
            peer.reply("response.text.delta", delta=reply)
            peer.complete()
        else:
            peer.complete(*[(item.name, item.call_id, item.arguments) for item in reply])

    async def run():
        async with asyncio.timeout(15):
            await emit(
                "start", kind="voice" if voice else "text", execute=True, text="" if voice else "打开应用并预订会议"
            )
            if voice:
                await emit("audio", pcm="YWI=")
                await emit("finish")
            await bridge.job

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    peer.on_request = respond
    asyncio.run(run())
    assert peer.closed and peer.connect.await_count == 1
    session = SimpleNamespace(call=call, events=events, sent=peer.outputs(), outgoing=peer.outgoing)
    session.checks = [event for event in events if event["type"] == "checking"]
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
    assert list(session.sent) == ["a", "b", "final"]
    assert len(session.checks) == 1
    assert sum(event["type"] == "input_audio_buffer.commit" for event in session.outgoing) == 1
    pcm = [event["audio"] for event in session.outgoing if event["type"] == "input_audio_buffer.append"]
    assert pcm == ["YWI=" if voice else b64encode(SILENT_CHUNK).decode()]
    options = next(event["session"] for event in session.outgoing if event["type"] == "session.update")
    assert ("打开应用并预订会议" in options["instructions"]) is not voice
    assert "finish_task" in {t["function"]["name"] for t in options["tools"]}
    assert "computer.list_apps()" in options["instructions"]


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
    assert list(session.sent) == ["a", "b", "wrong", "c", "final"]
    assert session.call.await_count == 3


def test_unverified_after_bounded_checks(monkeypatch):
    session, final = simulate(monkeypatch, ["准备执行", "让我操作", "已经完成"], [])
    assert len(session.checks) == 2 and not session.sent
    assert final["type"] == "done" and final["outcome"] == "unverified" and not final["text"]
    assert final["calls"] == 0 and final["corrections"] == 2


@pytest.mark.parametrize("status", ["needs_input", "blocked", "answered"])
def test_request_for_details_or_plain_answer_does_not_trigger_action(monkeypatch, status):
    session, final = simulate(monkeypatch, [(finish(status, "请先补充信息。"),)], [])
    assert final["type"] == "done" and final["outcome"] == status
    assert not session.checks and final["calls"] == 0
    assert session.sent == {"final": {"success": True, "status": status}}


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
    assert not session.sent["b"]["success"]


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
    assert not session.sent["final"]["dispatched"]


def test_rejected_mixed_batch_runs_no_side_effects(monkeypatch):
    session, final = simulate(
        monkeypatch,
        [
            (desktop("a", "save()"), finish("answered", "OK")),
            (finish("needs_input", "是否继续？", key="b"),),
        ],
        [],
    )
    assert not session.call.await_count and list(session.sent) == ["a", "final", "b"]
    assert all(not session.sent[key]["dispatched"] for key in ("a", "final"))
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
    assert list(session.sent) == ["a", "b", "c", "final"]
    assert all(not session.sent[key]["dispatched"] for key in ("b", "c"))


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
    session, final = simulate(
        monkeypatch, [(desktop("a", "inspect()"),), "继续", (desktop("b", "write()"),)], [result("原稿")], max_calls=1
    )
    assert session.call.await_count == 1 and final["outcome"] == "unverified"
    assert final["corrections"] == 1
    _, checked = simulate(
        monkeypatch,
        [(desktop("a", "inspect()"),), (finish("completed", "已查到原稿", "原稿"),)],
        [result("原稿")],
        max_calls=1,
    )
    assert checked["outcome"] == "completed" and checked["calls"] == 1
    assert "原稿" in checked["text"]


def test_unbounded_budget_also_accepts_a_single_batch_over_forty(monkeypatch):
    calls = tuple(desktop(str(i), f"read({i})") for i in range(42))
    replies = [calls, (finish("completed", "核对完成", "末条已读"),)]
    session, final = simulate(monkeypatch, replies, [result("末条已读") for _ in calls])
    assert session.call.await_count == final["calls"] == len(calls)
    assert list(session.sent) == [*(call.call_id for call in calls), "final"]
    assert final["outcome"] == "completed"


@pytest.mark.parametrize(
    "limit, requested, expected", [(None, 42, "completed"), (2, 2, "completed"), (2, 3, "unverified")]
)
def test_limit_counts_real_dispatches_across_decisions(monkeypatch, limit, requested, expected):
    replies = [(desktop(str(i), f"read({i})"),) for i in range(requested)]
    replies.append((finish("completed", "完成", "核对通过"),))
    settings = {} if limit is None else {"max_calls": limit}
    session, final = simulate(monkeypatch, replies, [result("核对通过") for _ in range(requested)], **settings)
    assert final["calls"] == session.call.await_count == min(requested, limit or requested)
    assert final["outcome"] == expected


def test_one_refused_call_does_not_consume_the_only_dispatch(monkeypatch):
    refused = result("未派发", read=False, success=False)
    refused.data["script_dispatched"] = False
    session, final = simulate(
        monkeypatch,
        [(desktop("stale", "stale()"),), (desktop("read", "read()"),), (finish("completed", "完成", "核对通过"),)],
        [refused, result("核对通过")],
        max_calls=1,
    )
    assert session.sent["stale"]["dispatched"] is False
    assert session.call.await_args.args[1]["code"] == "read()"
    assert final["calls"] == 1 and final["outcome"] == "completed"
