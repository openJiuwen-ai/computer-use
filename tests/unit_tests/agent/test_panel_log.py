# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Read the developer panel's actual on-disk evidence after a streamed task."""

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli import live

SETTINGS = {"model": "test-model", "api_key": "test-private-key", "model_client_config": {"api_key": "client-secret"}}


def setup_panel(monkeypatch, tmp_path, stream):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    config = AgentConfig(allow_global_input=False, max_iterations=4)
    monkeypatch.setattr(live, "build", lambda *a, **kw: (SimpleNamespace(stream=stream), config))
    device = Mock()
    monkeypatch.setattr("computer_use_agent.ordinary.CommandExecutor", lambda *a, **kw: device)
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", Mock())
    return device


def entries(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("dev", [False, True])
def test_session_log_follows_the_actual_stale_target_and_observations(monkeypatch, tmp_path, dev):
    calls, events = [], []
    pixels = b"private-screen-pixels"

    async def stream(*, messages, **kwargs):
        calls.append(tuple(messages))
        reply = ["read", "click[340]", '"结束"' if dev else "BLOCKED"][len(calls) - 1]
        if len(calls) == 1:
            yield SimpleNamespace(content=None, reasoning_content="click[99] test-pri")
            yield SimpleNamespace(content="", reasoning_content="vate-key\n")
        reason = {1: "首轮", 2: "  ", 3: "本轮 client-secret"}[len(calls)]
        yield SimpleNamespace(content=reply, reasoning_content=reason, usage_metadata={"total_tokens": 17})

    device = setup_panel(monkeypatch, tmp_path, stream)
    frames = iter(["339 button 预定会议 test-private-key", "351 button 新目标"])

    @displayed_read
    def observe():
        return SimpleNamespace(text=next(frames), screenshot=pixels)

    device.observe.side_effect = observe
    stale = ValueError("element reference was not observed in this application")
    stale.code, stale.effect = "stale_target", "none"
    device.execute.side_effect = stale

    async def commands():
        yield b'{"type":"text","text":"schedule client-secret"}\n'
        async with asyncio.timeout(3):
            while not any(e.get("id") and e.get("busy") is False for e in events):
                await asyncio.sleep(0.01)

    asyncio.run(
        live.serve(
            commands(),
            lambda b: events.append(json.loads(b)),
            normal=lambda send: live._ordinary(SETTINGS, send, dev=dev),
            dev=dev,
        )
    )
    assert len(calls) == 3
    assert device.observe.call_count == 2
    device.execute.assert_called_once()
    assert "339 button" in str(calls[1]) and "stale_target" in str(calls[2])
    assert "351 button" in str(calls[2]) and "339 button" not in str(calls[2])
    assert "339 button" not in str(events) and "351 button" not in str(events)
    assert "click[99]" not in str(calls)
    thoughts = [e for e in events if e.get("kind") == "reasoning"]
    assert "click[99]" not in str([e for e in events if e.get("kind") != "reasoning"])
    assert events[0]["type"] == "status" and "tracePath" not in events[0]
    logs = [e for e in events if e["type"] == "trace_log"]
    if not dev:
        assert not thoughts
        assert not logs and not list(tmp_path.rglob("events.jsonl"))
        return
    expected = [(1, "click[99] [REDACTED]\n首轮", False), (3, "本轮 [REDACTED]", False)]
    assert [(e["round"], e["text"], e["partial"]) for e in thoughts] == expected
    (initial,) = logs
    path = Path(initial["tracePath"])
    assert path.is_file() and path.parent.parent == tmp_path / "panel"
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600 and path.parent.stat().st_mode & 0o777 == 0o700
    body = path.read_text(encoding="utf-8")
    assert all(s not in body for s in ("test-private-key", "client-secret", base64.b64encode(pixels).decode()))
    assert list(path.parent.iterdir()) == [path]
    rows = entries(path)
    reasons = [r["data"] for r in rows if r["kind"] == "reasoning"]
    assert [(e["round"], e["value"], e["partial"]) for e in reasons] == expected
    assert "click[99]" not in str([r for r in rows if r["kind"] != "reasoning"])
    assert rows[0]["data"]["conversation"] == initial["conversation"]
    assert rows[0]["data"]["allow_global_input"] is False
    observations = [r["data"] for r in rows if r["kind"] == "observation"]
    assert [o["round"] for o in observations] == [1, 2]
    assert "351 button" in str(observations[1])
    assert "339 button" in str(observations) and hashlib.sha256(pixels).hexdigest() in str(observations)
    starts = [r["data"] for r in rows if r["kind"] == "model_input"]
    assert [x["round"] for x in starts] == [1, 2, 3]
    assert "schedule" in str(starts[0]) and "stale_target" in str(starts[2])
    assert [r["data"]["round"] for r in rows if r["kind"] == "first_delta"] == [1, 2, 3]
    (error,) = [r["data"] for r in rows if r["kind"] == "error"]
    assert error["value"]["code"] == "stale_target" and error["value"]["effect"] == "none"
    assert error["callId"] == next(e["callId"] for e in events if e.get("kind") == "error")
    assert any(r["kind"] == "output" and r["data"]["value"] == "click[340]" and r["data"]["tokens"] == 17 for r in rows)
    assert [r["data"]["end"] for r in rows if r["kind"] == "command_ready"] == ["observe", "observe", "finish"]
    assert rows[-1]["kind"] == "task_end" and rows[-1]["data"]["status"] == "returned"


def test_trace_distinguishes_streamed_prefix_auto_observation_and_finish(monkeypatch, tmp_path):
    replies = iter(["read", "click[6]|click[7]", "done"])
    views = iter(["6 button 设置\n7 button 预览", "预览已打开"])
    calls = []

    async def stream(*, messages, **kwargs):
        calls.append(tuple(messages))
        yield SimpleNamespace(content=next(replies))

    device = setup_panel(monkeypatch, tmp_path, stream)
    device.execute.return_value = {"status": "dispatched"}
    device.observe.side_effect = displayed_read(lambda: SimpleNamespace(text=next(views), screenshot=None))

    async def run():
        async with live._ordinary(SETTINGS, Mock(), dev=True) as panel:
            panel.submit("打开设置再预览")
            await asyncio.wait_for(panel.worker, 5)

    asyncio.run(run())
    (path,) = tmp_path.rglob("events.jsonl")
    rows = entries(path)
    ends = ["observe", "observe", "finish"]
    assert [r["data"]["end"] for r in rows if r["kind"] == "command_ready"] == ["observe", "|", *ends[1:]]
    assert [r["data"]["round"] for r in rows if r["kind"] == "observation"] == [1, 2]
    assert [r["data"]["end"] for r in rows if r["kind"] == "round_end"] == ends
    assert not any(r["kind"] == "completion_review" for r in rows)
    assert len(calls) == 3 and "预览已打开" in str(calls[-1][-1])
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [6, 7]
    assert device.observe.call_count == 2


def test_stopped_call_is_recorded_before_starting_the_next_task(monkeypatch, tmp_path):
    started = asyncio.Event()
    attempts = []

    async def stream(**kw):
        attempts.append(1)
        if len(attempts) == 1:
            yield SimpleNamespace(content="click[6]|", reasoning_content="第一项")
            started.set()
            await asyncio.Future()
        yield SimpleNamespace(content='"完成"')

    device = setup_panel(monkeypatch, tmp_path, stream)
    device.execute.return_value = {"status": "dispatched"}
    frames = []

    async def run():
        async with live._ordinary(SETTINGS, frames.append, dev=True) as panel:
            panel.submit("first")
            await asyncio.wait_for(started.wait(), 2)
            while not any(e.get("kind") == "result" for e in frames):
                await asyncio.sleep(0)
            panel.submit(None)
            await panel.worker
            panel.submit("second")
            await panel.worker

    asyncio.run(asyncio.wait_for(run(), 4))
    (path,) = tmp_path.rglob("events.jsonl")
    rows = entries(path)
    assert [(r["data"]["task"], r["data"]["status"]) for r in rows if r["kind"] == "task_end"] == [
        (1, "cancelled"),
        (3, "returned"),
    ]
    assert [(r["data"]["task"], r["data"]["round"]) for r in rows if r["kind"] == "model_start"] == [(1, 1), (3, 1)]
    (reason,) = [r["data"] for r in rows if r["kind"] == "reasoning"]
    assert (reason["task"], reason["round"], reason["value"], reason["partial"]) == (1, 1, "第一项", True)
    device.execute.assert_called_once()


@pytest.mark.parametrize("disconnect", [False, True])
def test_partial_reasoning_is_separate_from_commands_on_stream_failure(monkeypatch, tmp_path, disconnect):
    events = []

    async def stream(**kwargs):
        if any(event.get("kind") == "reasoning" for event in events):
            yield SimpleNamespace(content='"未执行"')
            return
        yield SimpleNamespace(content="", reasoning_content="click[91]")
        if disconnect:
            raise ConnectionError("transport failed")
        yield SimpleNamespace(content="", finish_reason="length")

    device = setup_panel(monkeypatch, tmp_path, stream)

    async def run():
        async with live._ordinary(SETTINGS, events.append, dev=True) as panel:
            panel.submit("读取")
            await asyncio.wait_for(panel.worker, 5)

    asyncio.run(run())
    (path,) = tmp_path.rglob("events.jsonl")
    rows = entries(path)
    (reason,) = [r["data"] for r in rows if r["kind"] == "reasoning"]
    assert (reason["round"], reason["value"], reason["partial"]) == (1, "click[91]", True)
    assert "click[91]" not in str([r for r in rows if r["kind"] != "reasoning"])
    device.execute.assert_not_called()


def test_external_panel_reply_only_traces_provider_reasoning_after_dev_opt_in():
    from computer_use_agent.cli.panel_trace import ordinary_trace

    events = []
    trace, rail = ordinary_trace(events.append)
    trace.log = Mock()
    reply = SimpleNamespace(content="回答", reasoning_content="返回摘要", finish_reason="stop")
    ctx = SimpleNamespace(inputs=SimpleNamespace(response=reply))
    asyncio.run(rail.after_model_call(ctx))
    assert "返回摘要" not in str(events) and "返回摘要" not in str(trace.log.record.call_args_list)
    trace.reasoning_filter = str.strip
    asyncio.run(rail.after_model_call(ctx))
    assert [(e["round"], e["kind"], e["text"]) for e in events] == [
        (1, "output", "回答"),
        (2, "reasoning", "返回摘要"),
        (2, "output", "回答"),
    ]


def test_new_session_rotates_the_file_and_exhaustion_is_visible(monkeypatch, tmp_path):
    events = []

    async def stream(**kwargs):
        yield SimpleNamespace(content="click[340]")

    device = setup_panel(monkeypatch, tmp_path, stream)
    device.execute.side_effect = ValueError("not observed")

    async def commands():
        yield b'{"type":"text","text":"first"}\n'
        async with asyncio.timeout(3):
            while not any(e.get("id") and e.get("busy") is False for e in events):
                await asyncio.sleep(0.01)
        yield b'{"action":"new_session","request":"fresh"}\n'

    asyncio.run(
        live.serve(
            commands(),
            lambda b: events.append(json.loads(b)),
            normal=lambda send: live._ordinary(SETTINGS, send, dev=True),
            dev=True,
        )
    )
    assert events[-1]["type"] == "session" and events[-1]["success"] is True
    startup = next(event for event in events if event["type"] == "trace_log")
    initial, fresh = [Path(event["tracePath"]) for event in (startup, events[-1])]
    assert initial != fresh and startup["conversation"] != events[-1]["conversation"]
    assert entries(initial)[-1]["data"]["status"] == "iteration_limit"
    assert len(entries(fresh)) == 1
    assert entries(fresh)[0]["data"]["conversation"] == events[-1]["conversation"]
    assert device.execute.call_count == 4
    assert device.observe.call_count == 4


@pytest.mark.parametrize("failure", ["open", "write", "submit"])
def test_log_failure_does_not_fail_the_task(monkeypatch, tmp_path, failure):
    from computer_use_agent.cli import panel_log

    async def stream(**kwargs):
        yield SimpleNamespace(content='"可继续"', reasoning_content="核对 test-private-key")

    device = setup_panel(monkeypatch, tmp_path, stream)
    if failure == "open":
        (tmp_path / "panel").write_bytes(b"busy")
    elif failure == "write":
        monkeypatch.setattr(panel_log.Journal, "record", Mock(side_effect=OSError("private diagnostic detail")))
    else:
        writer = Mock()
        writer.submit.side_effect = RuntimeError("private diagnostic detail")
        monkeypatch.setattr(panel_log, "ThreadPoolExecutor", lambda **kw: writer)
    events = []

    async def run():
        async with live._ordinary(SETTINGS, events.append, dev=True) as panel:
            panel.submit("只需回复")
            await panel.worker
        assert panel.trace_fields["traceError"]

    asyncio.run(run())
    assert any(e["type"] == "status" and e.get("text") == "可继续" for e in events)
    assert [e["text"] for e in events if e.get("kind") == "reasoning"] == ["核对 [REDACTED]"]
    assert "private diagnostic detail" not in str(events)
    device.execute.assert_not_called()
    if failure != "open":
        assert sum(e["type"] == "trace_log" for e in events) == 1


def test_trace_matches_transport_after_feedback_without_extra_calls(model_server, monkeypatch, tmp_path):
    from .conftest import answer

    server = model_server(
        [dict(answer("read"), reasoning_content="模型返回摘要"), answer("click[9,8]"), answer('"不继续"')]
    )
    device = setup_panel(monkeypatch, tmp_path, None)
    model = server.model()
    monkeypatch.setattr(live, "build", lambda *a, **kw: (model, AgentConfig()))

    @displayed_read
    def observe():
        return SimpleNamespace(text="9 button 设置\n8 button 预览", screenshot=None)

    device.observe.side_effect = observe

    async def run():
        async with live._ordinary(SETTINGS, Mock(), dev=True) as panel:
            panel.submit("查看设置")
            await asyncio.wait_for(panel.worker, 5)

    asyncio.run(run())
    (path,) = tmp_path.rglob("events.jsonl")
    rows = entries(path)
    snapshots = [r["data"]["messages"] for r in rows if r["kind"] == "model_input"]
    assert [r["data"]["value"] for r in rows if r["kind"] == "reasoning"] == ["模型返回摘要"]
    assert "模型返回摘要" not in str(server.requests)
    assert len(snapshots) == len(server.requests) == 3
    by_id = {}
    for messages, request in zip(snapshots, server.requests, strict=True):
        contents = []
        for item in messages:
            if "ref" in item:
                contents.append(by_id[item["ref"]])
            else:
                by_id[item["id"]] = {"role": item["role"], "content": item["content"]}
                contents.append(by_id[item["id"]])
        assert contents == request["messages"]
    assert any("ref" in item for item in snapshots[-1])
    assert [r["data"]["error"] for r in rows if r["kind"] == "round_end"][1]
    device.observe.assert_called_once()
    device.execute.assert_not_called()
