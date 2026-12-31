# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise realtime background commands through the panel, provider wire format and real Agent."""

import asyncio

import pytest

pytest.importorskip("openjiuwen")

from openjiuwen.core.foundation.tool.schema import ToolOutput
from peer import PCM, stream_fixture

from computer_use_agent import ComputerUseToolkit


def desktop_tool(peer):
    session = next(item["session"] for item in peer.outgoing if item["type"] == "session.update")
    tools = [item.get("function", item) for item in session["tools"]]
    return next(tool for tool in tools if tool["name"] == "computer_use")


@pytest.mark.parametrize("provider", ["openai", "dashscope"])
@pytest.mark.parametrize("kind", ["text", "voice"])
def test_background_commands_and_scripts_use_the_same_restricted_toolkit(monkeypatch, provider, kind):
    calls = []

    async def call(self, name, inputs, *, before_dispatch):
        assert name == "computer_use" and not self.config.allow_global_input
        assert before_dispatch()
        calls.append((self, inputs))
        content = "W1 Draft" if len(calls) == 1 else "Value: confirmed"
        raw = {
            "content": [{"type": "text", "text": content}],
            "_meta": {"computer-use": {"readback": [[0, 0, len(content)]]}},
        }
        return ToolOutput(success=True, data={"content": content, "mcp_result": raw})

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "local")

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch, provider=provider)
        stream.input_mode = "background"
        async with asyncio.timeout(10):
            await emit("start", kind=kind, text="查看草稿", execute=True)
            if kind == "voice":
                await emit("audio", pcm=PCM)
                await emit("finish")
            await peer.requests.get()
            parameters = desktop_tool(peer)["parameters"]
            assert set(parameters["properties"]) == {"commands", "code", "title"}
            assert "code" not in parameters.get("required", ())
            peer.complete(("computer_use", "windows", {"commands": "list_windows"}))
            await peer.requests.get()
            assert peer.outputs()["windows"]["content"] == "W1 Draft"
            assert "list_windows" in calls[0][1]["code"] and "commands" not in calls[0][1]
            script = {"code": "computer.list_apps()", "title": "核对应用"}
            peer.complete(("computer_use", "script", script))
            await peer.requests.get()
            assert calls[1] == (calls[0][0], script)
            peer.complete(("finish_task", "done", {"status": "completed", "evidence": "confirmed", "message": "OK"}))
            await stream.job
        assert events[-1]["outcome"] == "completed" and peer.closed
        assert len(calls) == 2

    asyncio.run(run())


def test_legacy_panel_keeps_its_script_contract(monkeypatch):
    async def run():
        peer, stream, emit, _ = stream_fixture(monkeypatch)
        async with asyncio.timeout(10):
            await emit("start", kind="text", text="查看草稿", execute=True)
            await peer.requests.get()
            parameters = desktop_tool(peer)["parameters"]
            assert set(parameters["properties"]) == {"code", "title"}
            assert parameters["required"] == ["code"]
            peer.complete(("finish_task", "end", {"status": "blocked", "message": "No window"}))
            await stream.job

    asyncio.run(run())


def test_background_cancel_skips_the_remainder_of_an_inflight_batch(monkeypatch):
    entered = asyncio.Event()
    calls = []

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        entered.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(ComputerUseToolkit, "call", call)

    async def run():
        peer, stream, emit, _ = stream_fixture(monkeypatch)
        stream.input_mode = "background"
        async with asyncio.timeout(10):
            await emit("start", kind="text", text="查看窗口和应用", execute=True)
            await peer.requests.get()
            assert "commands" in desktop_tool(peer)["parameters"]["properties"]
            peer.complete(
                ("computer_use", "windows", {"commands": "list_windows"}),
                ("computer_use", "apps", {"code": "computer.list_apps()"}),
            )
            await entered.wait()
            await emit("cancel")
        assert peer.closed and not stream.busy
        assert len(calls) == 1 and "list_windows" in calls[0]

    asyncio.run(run())


def test_updated_window_and_equivalent_speech_commands_share_replay_checks(monkeypatch):
    from peer import speak, wait_output

    from computer_use_agent.live.follow import FollowingVision

    sent = []
    followed = []

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        sent.append(inputs["code"])
        target = {"appId": 1, "windowRef": 10} if len(sent) == 1 else {"appId": 9, "windowRef": 0}
        raw = {"_meta": {"computer-use": {"observedWindow": target}}}
        receipts = [{"status": "dispatched"}] if len(sent) == 3 else []
        return ToolOutput(
            success=True,
            data={"content": "Window 5", "mcp_result": raw, "execution_progress": {"receipts": receipts}},
        )

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    monkeypatch.setattr(FollowingVision, "follow", lambda self, meta, **kw: followed.append(meta["observedWindow"]))

    async def run():
        peer, stream, emit, _ = stream_fixture(monkeypatch)
        stream.input_mode = "background"
        async with asyncio.timeout(10):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "open", {"commands": 'open "Editor"'}))
            await peer.requests.get()
            peer.complete(("computer_use", "switch", {"code": "computer.app(9).read(window=0)"}))
            await peer.requests.get()
            peer.complete(("computer_use", "early", {"commands": "right_click 12"}))
            await peer.requests.get()
            peer.complete(("update_intent", "pause", {"decision": "WAIT"}))
            await wait_output(peer, "pause")
            await emit("finish")
            await peer.requests.get()
            peer.complete(("computer_use", "repeat", {"commands": "click 12 button=right"}))
            result = await wait_output(peer, "repeat")
            await emit("cancel")
        assert result["dispatched"] is False and len(sent) == 3
        assert "computer.app(9)" in sent[2] and "_cu_window = 0" in sent[2]
        assert "ClickOption(button='right')" in sent[2]
        assert [row["windowRef"] for row in followed] == [10, 0, 0]

    asyncio.run(run())


def test_invalid_background_command_rejects_whole_decision_then_recovers(monkeypatch):
    sent = []

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        sent.append(inputs)
        return ToolOutput(success=True, data={"content": "Editor"})

    monkeypatch.setattr(ComputerUseToolkit, "call", call)

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        stream.input_mode = "background"
        async with asyncio.timeout(10):
            await emit("start", kind="text", execute=True, text="查看窗口")
            await peer.requests.get()
            peer.complete(
                ("computer_use", "first", {"commands": "list_apps"}),
                ("computer_use", "bad", {"commands": "click_xy 45 28"}),
            )
            await peer.requests.get()
            assert not sent
            assert all(peer.outputs()[key]["dispatched"] is False for key in ("first", "bad"))
            peer.complete(("computer_use", "valid", {"commands": 'list_windows "Editor"'}))
            await peer.requests.get()
            peer.complete(("finish_task", "end", {"status": "needs_input", "message": "请选择窗口"}))
            await stream.job
        assert len(sent) == 1 and events[-1]["outcome"] == "needs_input"

    asyncio.run(run())


def test_background_finish_from_real_readback_during_continuation(monkeypatch):
    from manual.qwen_realtime import circle

    from computer_use_agent.live.follow import FollowingVision
    from computer_use_agent.live.vision import Frame

    calls = []

    async def capture(self, *, final=False):
        color = "blue" if final else "red"
        return Frame(circle(color), int(final), (512, 384), (512, 384), 1, 1, epoch=self._epoch)

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        text = "Window: Welcome"
        raw = {
            "content": [{"type": "text", "text": text}],
            "_meta": {"computer-use": {"readback": [[0, 0, len(text)]]}},
        }
        return ToolOutput(success=True, data={"content": text, "mcp_result": raw})

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    monkeypatch.setattr(FollowingVision, "capture", capture)

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        stream.input_mode = "background"
        finish = ("finish_task", "done", {"status": "completed", "message": "已打开", "evidence": "Welcome"})
        peer.on_continuation = lambda: peer.complete(finish)
        async with asyncio.timeout(6):
            await emit("start", kind="text", text="打开编辑器", execute=True)
            await peer.requests.get()
            peer.complete(("computer_use", "open", {"commands": 'open "Editor"'}))
            await stream.job
            assert events[-1]["outcome"] == "completed"
            assert len(calls) == 1 and "list_windows" in calls[0]
            assert list(peer.outputs()) == ["open", "done"] and peer.outputs()["done"]["success"]
            assert stream.metrics.responses == 2 and stream.metrics.continuations_with_calls == 1
            assert stream.metrics.frames == 1 and peer.connect.await_count == 1

    asyncio.run(run())
