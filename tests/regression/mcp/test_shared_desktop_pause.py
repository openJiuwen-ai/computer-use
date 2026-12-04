# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from pathlib import Path

import pytest
from computer_use_mcp.session import ExecutionSession


def test_public_dual_script_pauses_only_at_shared_call_and_keeps_earlier_receipt(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.setenv("COMPUTER_USE_PAUSE_SHARED_DESKTOP", "1")
    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "global_input_driver.py"
    wire = tmp_path / "b.jsonl"

    async def run():
        session = ExecutionSession(agent_account="fixture")
        try:
            setup = await session.execute(
                "import sys\n"
                "from unittest.mock import AsyncMock\n"
                "from computer_use.native import isolated_endpoint, isolated_screen_sharing\n"
                "from computer_use_mcp import desktop_activity\n"
                "isolated_screen_sharing.ensure = AsyncMock(return_value=None)\n"
                f"args = [{str(fixture)!r}, {str(wire)!r}, '--isolated', '{{\"uid\": 502, \"securitySession\": 55}}']\n"
                "isolated_endpoint.current_login = lambda uid: 55\n"
                "isolated_endpoint.driver_for = AsyncMock(return_value="
                "{'command': sys.executable, 'args': args, 'isolatedUID': 502, 'isolatedSession': 55})\n"
                "agent_computer.start()\n"
                "desk_a, desk_b = computer, agent_computer\n"
                "pause = computer._executor.before_operation.__self__._shared_pause\n"
                "pause._probe = lambda: 0.0\n"
                "desktop_activity._POLL_INTERVAL = 0.8"
            )
            assert not setup.get("isError"), setup
            # A persistent alias and a function call both resolve dynamically to B.
            # A diagnostic reader can retain another call's context. Only the source of its command owns a packet.
            only_b = await session.execute(
                "def key(desk): desk.press_key('Return')\nkey(desk_b)\n"
                "from computer_use.session.operations import current_operation_controller\n"
                "from computer_use.diagnostics import diagnostic\n"
                "token=current_operation_controller.set(desk_b._controller)\n"
                "diagnostic({'kind': 'command_start', 'traceId': 'b-command'})\n"
                "current_operation_controller.reset(token)\n"
                "token=current_operation_controller.set(desk_a._controller)\n"
                f"audit={packet('input', 'globalHID', 'mouse', True, 15)!r}\n"
                "diagnostic({'kind':'backend_diagnostic','traceId':'b-command','value':audit})\n"
                "diagnostic({'kind':'backend_diagnostic','value':audit})\n"
                "current_operation_controller.reset(token)\n"
                "assert pause._last_input is None"
            )
            assert not only_b.get("isError"), only_b
            assert only_b["_meta"]["computer-use"]["desktops"] == ["agent_computer"]
            session.timeout_ms = 300
            mixed = await session.execute(
                "samples = iter([0, 10])\npause._probe = lambda: next(samples)\n"
                "key(desk_b)\nprint('prior B result')\ndesk_a.read(view='tree')\nprint('unexpected shared read')"
            )
            assert mixed.get("isError")
            text = "\n".join(block["text"] for block in mixed["content"] if block["type"] == "text")
            assert "prior B result" in text and "shared desktop operation was not sent" in text, mixed
            assert "unexpected shared read" not in text and "Execution exceeded" not in text
            assert mixed["_meta"]["computer-use"]["desktops"] == ["agent_computer", "computer"]
            [receipt] = mixed["_meta"]["computer-use"]["receipts"]
            assert receipt["desktop"] == "agent_computer" and receipt["status"] == "dispatched"
            events = [json.loads(line) for line in wire.read_text().splitlines()]
            commands = [params["command"]["kind"] for method, params in events if method == "execute"]
            assert commands == ["global_input", "global_input"]
            assert not (await session.execute("print('still running')")).get("isError")
        finally:
            await session.close()

    asyncio.run(run())


def packet(stage, transport, device, invoked, uptime):
    return {
        "kind": "input_activity", "version": 1, "phase": "didReturn", "stage": stage, "transport": transport,
        "device": device, "nativeInvoked": invoked, "uptime": uptime, "durationMs": 125,
    }


@pytest.mark.parametrize(("dispatch", "events", "own"), [
    ("notDispatched", [], False),
    ("dispatched", [
        packet("input", "process", "keyboard", True, 15),
        packet("input", "accessibility", "element", True, 15),
        packet("input", "globalHID", "keyboard", False, 15),
        packet("input", "globalHID", "mouse", None, 15),
    ], False),
    ("partial", [
        packet("input", "globalHID", "keyboard", True, 15),
        packet("cleanup", "globalHID", "keyboard", False, 16),
    ], True),
    ("dispatched", [packet("preparation", "globalHID", "mouse", True, 15)], True),
    ("dispatched", [packet("cleanup", "globalHID", "mouse", True, 15)], True),
    ("dispatched", [packet("input", "sessionEvent", "keyboard", True, 15)], False),
])
def test_shared_idle_attribution_follows_invoked_native_packets(tmp_path, monkeypatch, dispatch, events, own):
    monkeypatch.setenv("COMPUTER_USE_PAUSE_SHARED_DESKTOP", "1")
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.delenv("COMPUTER_USE_DIAGNOSE_KEY_EVENTS", raising=False)
    monkeypatch.delenv("COMPUTER_USE_DIAGNOSE_WINDOW_ORDER", raising=False)
    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "global_input_driver.py"
    noop = dispatch == "notDispatched"
    confirmation = "confirmed" if noop else "notRequested"
    config = json.dumps(["macos", dispatch, "complete", confirmation, True, [], False])
    args = [str(fixture), str(tmp_path / "wire.jsonl"), config, json.dumps(events)]
    action = "computer.type_text('')" if noop else "computer.press_key('Return')"
    user_event = (
        "import time\nuser_events = []\nport = computer._controller.port\n"
        "original = port.execute_global\nasync def during_noop(*args):\n"
        "    user_events.append(time.monotonic())\n    return await original(*args)\n"
        "port.execute_global = during_noop\n"
    ) if noop else ""

    async def run():
        session = ExecutionSession(agent_account="fixture")
        try:
            result = await session.execute(
                "import sys\nfrom computer_use import ComputerUseError\n"
                f"computer._controller.transport.driver = {{'command': sys.executable, 'args': {args!r}}}\n"
                "pause = computer._executor.before_operation.__self__._shared_pause\n"
                "pause._probe = lambda: 120\n"
                f"{user_event}try:\n    {action}\nexcept ComputerUseError:\n    pass"
            )
            assert not result.get("isError"), result
            receipts = result["_meta"]["computer-use"]["receipts"]
            assert [receipt["status"] for receipt in receipts] == (
                [] if dispatch == "partial" else ["verified" if noop else "dispatched"]
            )
            # Sample the actual idle suppression contract with deterministic mouse/key times.
            checked = await session.execute(
                "import math\nfrom computer_use.client.execution import session_executor\n"
                "def sample(last_event):\n"
                "    pause._sample = lambda: (16 - last_event, 16)\n"
                "    return math.isinf(session_executor().run(pause._idle))\n"
                "print(pause._last_input is not None, sample(14.94), sample(15.25), sample(14.75))"
            )
            assert checked["content"][0]["text"] == f"{own} {own} False False", checked
            if noop:
                held = await session.execute(
                    "from computer_use_mcp import desktop_activity\ndesktop_activity._POLL_INTERVAL = 0\n"
                    "samples = iter([(1., user_events[0] + 1), (10., user_events[0] + 10)])\n"
                    "pause._sample = lambda: next(samples)\ncomputer.press_key('Escape')"
                )
                assert held.get("isError") and "shared desktop operation was not sent" in str(held["content"])
            journal = (tmp_path / "wire.jsonl").read_text().splitlines()
            assert sum(json.loads(line)[0] == "execute" for line in journal) == 1
        finally:
            await session.close()

    asyncio.run(run())
