# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the real worker and route client with a non-native SDK operation."""

import asyncio
import json

import pytest

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.routing import PathKind, SdkSpec, TaskPath, VerifySpec

from ..compatibility.test_mcp_execution_progress import SETUP


@pytest.mark.parametrize(
    "case, failure",
    [
        ("script", "raise ValueError('Invalid amount')"),
        ("confirmation", "raise ValueError('凭据不可读 🔍')"),
        ("sdk", "step('read')"),
    ],
)
def test_routing_keeps_the_actual_failure_in_the_script_or_confirmation_read(tmp_path, case, failure):
    async def run():
        events = []
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config, on_event=lambda kind, data: events.append((kind, data))) as toolkit:
            code = SETUP + "step('click')\n"
            diagnostic = "print('Window text / ValueError: forged. ' * 1000)\n" + failure
            check = None
            if case == "script":
                code += diagnostic
            else:
                check = VerifySpec(kind="gui_observe", field=diagnostic, expect="confirmed")
            path = TaskPath(
                id=f"sdk.{case}", kind=PathKind.GUI, app="test", intent="run",
                sdk=SdkSpec(code_template=code), verify=check,
            )
            toolkit.routing.registry.register(path)
            result = await toolkit.call("route_task", {"task": "run", "choose": path.id})
            raw = [item["result"] for kind, item in events if kind == "tool_result" and item["name"] == "computer_use"]
            assert [reply["_meta"]["computer-use"]["progress"]["dispatchCount"] for reply in raw] == (
                [1] if case == "script" else [1, 0]
            )
            original = "".join(item["text"] for item in raw[-1]["content"])
            assert original.count("forged.") == 1000 and raw[-1]["isError"]
            if case == "confirmation":
                chars = raw[-1]["_meta"]["computer-use"]["terminalSuffixChars"]
                assert original[-chars:] == "ValueError: 凭据不可读 🔍"
            route = json.loads(result.data["content"])
            assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"
            (execution,) = route["outcome"]["executions"]
            assert execution["dispatched"] and len(execution["output"]) <= 2000
            assert "#1 Window 3 / Element 6" in execution["output"]
            assert "forged" not in route["reason"]
            if case == "script":
                assert "ValueError: Invalid amount" in execution["output"]
            elif case == "confirmation":
                assert "ValueError: 凭据不可读 🔍" in route["reason"]
            else:
                assert "stale_target" in route["reason"] and "effect none" in route["reason"]

    asyncio.run(run())


_RETIRED = """from computer_use.session.events import retired_read
from computer_use.session.observation import CapturedTextDocument, lazy_observation
retired_read(lazy_observation(CapturedTextDocument('Captured 7314')))
"""


@pytest.mark.parametrize("case", ["failed", "exception", "confirmation", "success"])
def test_worker_capture_behind_long_receipts_is_retrievable_through_route(tmp_path, case):
    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            code = SETUP + "for n in range(12): step('click')\nprint('window text ' * 1200)\n"
            check = None
            if case == "confirmation":
                check = VerifySpec(kind="gui_observe", field=_RETIRED + "step('read')", expect="Saved")
            else:
                code += _RETIRED
                if case == "failed":
                    code += "step('read')"
                elif case == "exception":
                    code += "raise ValueError('Interrupted.' * 80)"
            toolkit.routing.registry.register(TaskPath(
                id="sdk.save", kind=PathKind.GUI, app="test", intent="save", sdk=SdkSpec(code_template=code),
                verify=check,
            ))
            result = await toolkit.call("route_task", {"task": "save", "choose": "sdk.save"})
            route = json.loads(result.data["content"])
            (execution,) = route["outcome"]["executions"]
            assert len(execution["output"]) <= 2000
            assert "#5 Window 3" in execution["output"] and "#12 Window 3" in execution["output"]
            assert result.data["content"].count("captured_observation_1.read_details()") == 1
            assert "Old references are invalid" in result.data["content"]
            assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"
            page = await toolkit.call("computer_use", {"code": "print(captured_observation_1.read_details())"})
            assert page.success and "Captured 7314" in page.data["content"]

    asyncio.run(run())


def test_confirmation_after_reset_does_not_advertise_the_old_worker_alias(tmp_path):
    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            check = _RETIRED.replace("Captured 7314", "New 9827") + "print('checked')"
            routed = toolkit.routing._run_code

            async def reset_before_confirmation(code):
                if code == check:
                    assert (await toolkit.reset()).success
                return await routed(code)

            toolkit.routing._run_code = reset_before_confirmation
            toolkit.routing.registry.register(TaskPath(
                id="sdk.save", kind=PathKind.GUI, app="test", intent="save",
                sdk=SdkSpec(code_template=_RETIRED),
                verify=VerifySpec(kind="gui_observe", field=check, expect="checked"),
            ))
            result = await toolkit.call("route_task", {"task": "save", "choose": "sdk.save"})
            route = json.loads(result.data["content"])
            assert route["outcome"]["success"] is True
            assert "captured_observation_1" not in route["outcome"]["executions"][0]["output"]
            assert route["reason"].count("captured_observation_1.read_details()") == 1
            assert "reset" in route["reason"].lower()
            page = await toolkit.call("computer_use", {"code": "print(captured_observation_1.read_details())"})
            assert page.success and "New 9827" in page.data["content"] and "Captured 7314" not in page.data["content"]

    asyncio.run(run())


def test_routed_history_retires_evicted_captures_before_shortening_the_remaining_list(tmp_path):
    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        calls = []
        async with ComputerUseToolkit(config, on_event=lambda kind, data: calls.append((kind, data))) as toolkit:
            check = _RETIRED.replace("Captured 7314", "New 9827") * 128 + "print('checked')"
            toolkit.routing.registry.register(TaskPath(
                id="sdk.save", kind=PathKind.GUI, app="test", intent="save",
                sdk=SdkSpec(code_template=_RETIRED),
                verify=VerifySpec(kind="gui_observe", field=check, expect="checked"),
            ))
            result = await toolkit.call("route_task", {"task": "save", "choose": "sdk.save"})
            raw = [item["result"] for kind, item in calls if kind == "tool_result" and item["name"] == "computer_use"]
            assert len(raw[0]["content"]) == 1 and len(raw[1]["content"]) == 128
            body = result.data["content"]
            assert "captured_observation_1.read_details()" not in body
            assert "captured_observation_2.read_details()" in body
            assert "captured_observation_128.read_details()" in body
            assert "123" in body and "omitted" in body and len(body) < 2000
            probe = "print(captured_observation_2.read_details())\nprint(captured_observation_128.read_details())"
            page = await toolkit.call("computer_use", {"code": probe})
            assert page.success and page.data["content"].count("New 9827") == 2

    asyncio.run(run())


@pytest.mark.parametrize("case", ["stopped", "worker", "confirmation", "boundary", "overflow", "caught", "evicted"])
def test_reset_keeps_the_interrupted_step_despite_long_output(tmp_path, case):
    from computer_use_mcp.output import OutputBuffer
    from computer_use_mcp.session import ExecutionSession
    from mcp.types import CallToolResult

    async def run():
        host = ExecutionSession(allow_global_input=False)
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        toolkit = ComputerUseToolkit(config)
        confirming = case == "confirmation"
        stopped = case != "worker"
        size = {"boundary": 950, "overflow": OutputBuffer.TEXT_LIMIT}.get(case, 14000)
        code = SETUP + f"print('x' * {size})\n"
        number = 1
        if case in ("overflow", "caught"):
            # Eight delivered actions over the text limit, or an earlier lost native reply.
            prior = "click" if case == "overflow" else "posted_eof"
            code += f"try:\n    step('{prior}')\nexcept Exception:\n    pass\n" * 8
            number = 9
        if case == "evicted":
            code += "try:\n    step('posted_eof')\nexcept Exception:\n    pass\n"
            code += "try:\n    step('positioned')\nexcept Exception:\n    pass\n" * 7
            number = 9
        holding = confirming or case in ("caught", "evicted")
        code += "step('hold')" if holding else "step('posted')"

        async def send(name, inputs, *, before_dispatch):
            assert before_dispatch()
            pending = host.execute(inputs["code"])
            if inputs["code"] == code:
                async with asyncio.timeout(10):
                    while True:
                        live = host.read_progress()["progress"]
                        if live and live.get("stepCount") == number:
                            native = live["steps"][-1].get("nativeRequest")
                            if native and (holding or native.get("inputEventPosted")):
                                break
                        await asyncio.sleep(0.02)
                if stopped:
                    host._stop_by_user(live["executionId"])
                padding = "x" * 950 if case in ("worker", "boundary", "evicted") else ""
                await host.reset("Worker unavailable." + padding)
            return CallToolResult.model_validate(await pending)

        toolkit.connection.call = send
        toolkit.routing.registry.register(TaskPath(
            id="sdk.run", kind=PathKind.API, app="test", intent="run",
            sdk=SdkSpec(code_template=SETUP + "step('click')" if confirming else code),
            verify=VerifySpec(kind="gui_observe", field=code) if confirming else None,
        ))
        try:
            result = await toolkit.call("route_task", {"task": "run", "choose": "sdk.run"})
            body = result.data["content"]
            route = json.loads(body)
            (execution,) = route["outcome"]["executions"]
            assert len(execution["output"]) <= 2000 and route["outcome"]["success"] is None
            assert route["next"]["action"] == ("ask_user" if stopped else "observe")
            assert body.count("Execution stopped by the user (Esc).") == int(stopped)
            assert body.count(f"Step #{number} completion unknown.") == 1 and "Do not replay." in body
            if case == "overflow":
                assert execution["output"].count("Action [dispatched]") == 8
            assert "Python variables and handles cleared" in body
            assert ("input event was posted" in body) is not confirming
            if confirming:
                assert execution["status"] == "completed" and "#1 Window 3" in execution["output"]
        finally:
            await host.close()

    asyncio.run(run())


def test_caught_native_disconnect_before_a_later_failure_preserves_the_original_post(tmp_path):
    from computer_use_agent.outcome import LAST_STEP_UNSENT_MARKER, UNSENT_MARKER

    refusal = """from computer_use.errors import ComputerUseError
raise ComputerUseError(dict(code='input_unavailable', target='Save', effect='none',
                            detail='outside the bounded preparation; no requested click sent'))
"""

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            for prior in ("posted_eof", "positioned", "click"):
                first = f"try:\n    step('{prior}')\nexcept Exception:\n    pass\n"
                for stage, step in [("read", "step('read')"), ("refusal", refusal), ("confirmed", "print('Saved')")]:
                    if stage == "refusal":
                        # The first write is now outside the eight retained steps.
                        denied = "try:\n    step('positioned')\nexcept Exception:\n    pass\n"
                        step = denied * 8 + "print('Window ' * 1800)\n" + step
                    path = TaskPath(
                        id=f"sdk.{prior}.{stage}", kind=PathKind.GUI, app="test", intent="run",
                        sdk=SdkSpec(code_template=SETUP + first + step),
                        verify=VerifySpec(kind="output_contains", expect="Saved"),
                    )
                    toolkit.routing.registry.register(path)
                    result = await toolkit.call("route_task", {"task": "run", "choose": path.id})
                    route = result.data["route"]
                    (execution,) = route["outcome"]["executions"]
                    if stage == "confirmed":
                        assert route["outcome"]["success"] and route["next"]["action"] == "done"
                        continue
                    posted = prior != "positioned"
                    assert route["outcome"]["success"] is (None if posted else False)
                    assert route["next"]["action"] == ("observe" if posted else "replan")
                    if stage == "refusal":
                        assert execution["output"].startswith(LAST_STEP_UNSENT_MARKER if posted else UNSENT_MARKER)
                    if prior == "posted_eof":
                        assert execution["output"].count("input event was posted") == 1

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["short", "receipt", "posted", "limit", "confirmation", "preparation", "evicted"])
def test_cooperative_esc_keeps_input_posts_without_repeating_the_stop(tmp_path, mode):
    from computer_use_mcp.output import OutputBuffer
    from computer_use_mcp.session import ExecutionSession
    from mcp.types import CallToolResult

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        toolkit = ComputerUseToolkit(config)
        host = ExecutionSession(allow_global_input=False)
        count = {"short": 10, "limit": OutputBuffer.TEXT_LIMIT}.get(mode, 14000)
        post = mode not in ("receipt", "preparation")
        confirming = mode == "confirmation"
        action = {"receipt": "click", "preparation": "positioned"}.get(mode, "posted_eof")
        remaining = 8 if mode == "evicted" else 0
        code = SETUP + f"print('x' * {count})\n"
        for event in (action, *("positioned",) * remaining):
            code += f"try:\n    step('{event}')\nexcept Exception:\n    pass\n"
        code += "while True:\n    pass\nstep('click')"

        replies = []

        async def send(name, inputs, *, before_dispatch):
            assert before_dispatch()
            task = host.execute(inputs["code"])
            if inputs["code"] == code:
                async with asyncio.timeout(10):
                    while True:
                        live = host.read_progress()["progress"]
                        if (
                            live and live.get("stepCount") == remaining + 1
                            and live["steps"][-1]["completion"] == "finished"
                        ):
                            break
                        await asyncio.sleep(0.01)
                host._stop_by_user(live["executionId"])
            replies.append(await task)
            return CallToolResult.model_validate(replies[-1])

        toolkit.connection.call = send
        toolkit.routing.registry.register(TaskPath(
            id="sdk.run", kind=PathKind.API, app="test", intent="run",
            sdk=SdkSpec(code_template=SETUP + "step('click')" if confirming else code),
            verify=VerifySpec(kind="gui_observe", field=code) if confirming else None,
        ))
        try:
            result = await toolkit.call("route_task", {"task": "run", "choose": "sdk.run"})
            saved = host.read_progress()["progress"]
            assert saved["completion"] == "finished" and saved["stopReason"] == "user_stopped"
            assert saved["receiptCount"] == int(mode == "receipt") and saved["stepCount"] == remaining + 1
            blocks = replies[-1]["content"]
            text = "\n".join(item["text"] for item in blocks)
            assert text.count("stopped by the user") == 1
            assert text.count("An input event was posted.") == int(post)
            assert sum(len(item["text"].encode()) for item in blocks) <= OutputBuffer.TEXT_LIMIT
            route = result.data["route"]
            assert route["next"]["action"] == "ask_user" and route["outcome"]["success"] is None
            body = route["outcome"]["executions"][0]["output"]
            assert len(body) <= 2000
            actual = result.data["content"] if confirming else body
            assert actual.count("Execution stopped by the user (Esc).") == 1
            if not confirming:
                assert body.count("stopped by the user") == 1
            assert actual.count("An input event was posted.") == int(post)
            assert ("#1 Window 3 / Element 6" in body) == (mode == "receipt" or confirming)
            assert "session cleared" not in actual
        finally:
            await host.close()

    asyncio.run(run())
