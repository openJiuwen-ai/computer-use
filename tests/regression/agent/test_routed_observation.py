# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify against the same observations that actually crossed the MCP boundary."""

import asyncio
import inspect
import json

import pytest

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.routing import PathKind, SdkSpec, TaskPath, VerifySpec

from ..compatibility.test_mcp_default_diff_delivery import fixture

pytestmark = pytest.mark.usefixtures("native_read")


def test_gui_observe_retains_the_current_read_without_replaying_input(tmp_path):
    async def run():
        events = []
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config, on_event=lambda kind, data: events.append((kind, data))) as toolkit:
            setup = inspect.getsource(fixture) + "\nobserve, write = fixture()\n"
            for number, (code, needle, expected, shown) in enumerate(
                (
                    ("print(observe('Saved 7314').text)", "Saved 7314", None, "Tree: unchanged"),
                    ("observe('Saved 7314')", "changed", None, "Tree: unchanged"),
                    ("observe('Saved 7314', short=True)", "absent", None, "Tree: diff"),
                    ("observe('Confirmed')", "Saved 7314", None, "Confirmed"),
                    ("observe('Confirmed')", "Confirmed", True, "Confirmed"),
                    ("observe('Confirmed')\nraise ValueError('late')", "Confirmed", None, "Confirmed"),
                    ("observe('Declined', full=True)", "Saved 7314", False, "Declined"),
                    ("observe('Saved 7314', full=True)", "Saved 7314", True, "Saved 7314"),
                    ("print('Saved 7314' in observe('Saved 7314').text)", "True", True, "Tree: unchanged"),
                    ("print('x'*262000)\nobserve('New' * 400)", "Saved 7314", None, "Tree: deferred"),
                    ("print('x'*262000)\nobserve('New' * 400)", "deferred", None, "Tree: deferred"),
                    ("print('deferred' + 'x'*261995)\nobserve('New' * 400)", "deferred", True, "Tree: deferred"),
                )
            ):
                path = TaskPath(
                    id=f"sdk.save{number}",
                    kind=PathKind.GUI,
                    app="test",
                    intent="save",
                    sdk=SdkSpec(code_template=setup + "write('Saved 7314')"),
                    verify=VerifySpec(kind="gui_observe", field=code, expect=needle),
                )
                toolkit.routing.registry.register(path)
                events.clear()
                result = await toolkit.call("route_task", {"task": "save", "choose": path.id})
                route = json.loads(result.data["content"])
                raw = [
                    data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "computer_use"
                ]
                assert [len(reply["_meta"]["computer-use"]["receipts"]) for reply in raw] == [1, 0]
                assert shown in "\n".join(b["text"] for b in raw[-1]["content"])
                assert route["outcome"]["success"] is expected, (code, needle)
                assert route["next"]["action"] == {True: "done", False: "replan", None: "observe"}[expected]
                (execution,) = route["outcome"]["executions"]
                assert execution["status"] == "completed" and "#1" in execution["output"]
                assert shown in execution["observation"] and "x" * 50 not in execution["observation"]
                if expected is None:
                    prior = toolkit.routing.store.snapshot(path.id, PathKind.GUI)
                    assert prior.attempts == prior.unknown_effects == 1
                if shown == "Confirmed":
                    follow = await toolkit.call("computer_use", {"code": "observe('Confirmed')"})
                    assert "Tree: unchanged" in follow.data["content"]
                if shown == "Tree: deferred":
                    assert raw[-1]["_meta"]["computer-use"]["observationBlocks"] == []
                    assert result.data["content"].count(".read_details()") == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "confirming, failure",
    [(False, ""), (False, "late"), (True, "late"), pytest.param(True, "late" * 80, id="shared-error-suffix")],
)
def test_route_defers_the_same_capture_even_when_the_script_then_fails(tmp_path, confirming, failure):
    async def run():
        events = []
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config, on_event=lambda kind, data: events.append((kind, data))) as toolkit:
            code = inspect.getsource(fixture) + "\nobserve, write = fixture()\nwrite('Updated')\n"
            read = "print('x' * 261950)\nobserve('Saved 7314' * 400, full=True, explicit_read=True)\n"
            if failure:
                read += f"raise ValueError({failure!r})"
            check = None
            if confirming:
                check = VerifySpec(kind="gui_observe", field=read, expect="Saved 7314")
            else:
                code += read
            toolkit.routing.registry.register(TaskPath(
                id="sdk.save", kind=PathKind.GUI, app="test", intent="save", sdk=SdkSpec(code_template=code),
                verify=check,
            ))
            result = await toolkit.call("route_task", {"task": "save", "choose": "sdk.save"})
            raw = [data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "computer_use"]
            assert [len(reply["_meta"]["computer-use"]["receipts"]) for reply in raw] == ([1, 0] if confirming else [1])
            alias = "captured_observation_1.read_details()"
            assert any(alias in block["text"] for block in raw[-1]["content"])
            route = json.loads(result.data["content"])
            assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"
            (execution,) = route["outcome"]["executions"]
            assert len(execution["output"]) <= 2000 and "#1 Subject" in execution["output"]
            if failure:
                assert result.data["content"].count("ValueError: late") == 1
            assert result.data["content"].count(alias) == 1
            page = await toolkit.call("computer_use", {"code": f"print({alias})"})
            assert page.success and "Saved 7314" in page.data["content"]

    asyncio.run(run())


@pytest.mark.parametrize("case", ["printed", "failed", "repeated"])
def test_shortened_script_keeps_its_last_read_and_diff_separate_from_current_verification(tmp_path, case):
    failed = case == "failed"

    async def run():
        events = []
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False, allow_global_input=False)
        async with ComputerUseToolkit(config, on_event=lambda kind, data: events.append((kind, data))) as toolkit:
            code = inspect.getsource(fixture) + "\nobserve, write = fixture()\nwrite('Submitted')\n"
            if case == "repeated":
                # Both unchanged reads must stay on the correct side of the change.
                code += "observe('Pending', explicit_read=True)\n" * 2
                code += "observe('Other', scope='other', notice='x' * 2300, explicit_read=True)\n"
                code += "observe('Saved 7314', explicit_read=True)\n" * 2
            else:
                code += "print('x' * 2300)\nobserve('Pending', explicit_read=True)\n"
                code += "observe('Saved 7314', explicit_read=True)"
            if failed:
                code += "\nraise ValueError('Late')"
            check = VerifySpec(kind="gui_observe", field="observe('Saved 7314')", expect="Saved 7314")
            toolkit.routing.registry.register(TaskPath(
                id="sdk.save", kind=PathKind.GUI, app="test", intent="save", sdk=SdkSpec(code_template=code),
                verify=check,
            ))
            result = await toolkit.call("route_task", {"task": "save", "choose": "sdk.save"})
            raw = [data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "computer_use"]
            assert [len(reply["_meta"]["computer-use"]["receipts"]) for reply in raw] == ([1] if failed else [1, 0])
            frames = [block["text"] for block in raw[0]["content"][1:]]
            baseline, delta = frames[0], frames[3 if case == "repeated" else 1]
            assert "Pending" in baseline and "Tree: diff" in delta and "Saved 7314" in delta
            route = json.loads(result.data["content"])
            assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"
            (execution,) = route["outcome"]["executions"]
            assert execution.get("observation") == (None if failed else "Tree: unchanged")
            body = execution["output"]
            assert len(body) <= 2000 and "#1 Subject" in body
            assert body.count("ValueError: Late") == int(failed)
            assert body.count(baseline) == body.count(delta) == 1 and body.index(baseline) < body.index(delta)
            if case == "repeated":
                assert body.index("Tree: unchanged") < body.index(delta) < body.rindex("Tree: unchanged")

    asyncio.run(run())
