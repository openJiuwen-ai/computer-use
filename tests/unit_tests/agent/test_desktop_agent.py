# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit, activity, create_agent

from .conftest import answer, tool_call


def _images(request):
    return [
        block
        for message in request["messages"]
        if isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "image_url"
    ]


def test_agent_elides_only_superseded_screenshots_between_tool_calls(model_server, tmp_path):
    setup = """
from io import BytesIO
from PIL import Image
from computer_use.client.images import register_image
from computer_use.protocol.png import PNG

def capture(scope, color):
    buffer = BytesIO()
    Image.new('RGB', (8, 8), color).save(buffer, format='PNG')
    png = PNG(buffer.getvalue())
    if scope:
        register_image(png, dict(kind='window', selector=scope, mappingAvailable=False,
                                 coordinateScope=('window', scope)))
    print_image(png)

print('tree baseline')
capture('first window', 'red')
capture('first window', 'yellow')
capture('second window', 'blue')
capture(None, 'black')
"""
    refresh = tool_call("print('tree diff'); capture('first window', 'green')")
    server = model_server([tool_call(setup), refresh, refresh, answer("Observed")])
    events = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            await agent.invoke({"query": "Compare these window captures."})

    asyncio.run(run())
    first, second = (_images(request) for request in server.requests[1:3])
    assert len(first) == 4
    assert second[:2] == first[2:]
    assert len(second) == 3 and second[-1] not in first
    final_request = json.dumps(server.requests[2]["messages"])
    assert "tree baseline" in final_request and "tree diff" in final_request
    assert "Screenshot omitted from history" in final_request
    latest = server.requests[3]["messages"]
    assert _images(server.requests[3]) == second
    # Identical pixels stay at the latest capture so later history caps use
    # their current age, instead of evicting an older referenced bitmap.
    assert _images({"messages": latest[-1:]}) == second[-1:]
    assert _images({"messages": latest[:-1]}) == second[:-1]
    first_result = next(data["result"] for kind, data in events if kind == "tool_result")
    raw_images = [block for block in first_result["content"] if block["type"] == "image"]
    assert len(raw_images) == 4
    first_scope, same_scope, other_scope = [
        block["_meta"]["computer-use"]["observationScope"] for block in raw_images[:3]
    ]
    assert first_scope == same_scope and first_scope != other_scope


def test_agent_reports_uncertain_sdk_effect_to_model(model_server, tmp_path):
    code = """
from computer_use.errors import ComputerUseError
error = ComputerUseError(dict(code='input_unavailable', target='Test window',
                              effect='possible', detail='The receiving control did not confirm input'))
error.action_receipt = dict(status='dispatched', target='Test window', detail='Input sent before observation failed')
raise error
"""
    server = model_server([tool_call(code), answer("I will inspect the window.")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False)
        async with create_agent(server.model(), config=config) as agent:
            await agent.invoke({"query": "Write to the test window."})
            reset = await agent.toolkit.reset()
            assert reset.success
            assert reset.data["execution_progress"]["failure"]["receipt"]["status"] == "dispatched"

    asyncio.run(run())
    assert "Observe the affected state before retrying" in json.dumps(server.requests[1]["messages"])


def _model_tool_reply(model_server, tmp_path, code):
    server = model_server([tool_call(code), answer("I will inspect the editor.")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False)
        async with create_agent(server.model(), config=config) as agent:
            await agent.invoke({"query": "Enter text in the editor."})

    asyncio.run(run())
    (reply,) = [message["content"] for message in server.requests[1]["messages"] if message["role"] == "tool"]
    return reply


@pytest.mark.parametrize("earlier_output", [
    "ComputerUseError: click [Past action]: no requested input sent",
    "Window 0: Editor\n1 text Help: A point outside the captured windows causes an error.",
])
def test_prior_output_cannot_turn_an_uncertain_write_into_a_refusal(model_server, tmp_path, earlier_output):
    code = f"""
from computer_use.errors import ComputerUseError
print({earlier_output!r})
raise ComputerUseError(dict(code='input_unavailable', target='foreground return', effect='possible',
                            detail='The foreground could not be restored'), method='write')
"""
    reply = _model_tool_reply(model_server, tmp_path, code)
    assert reply.startswith("OUTCOME: unconfirmed")
    assert earlier_output in reply
    assert "The foreground could not be restored\nEffect: possible" in reply


@pytest.mark.parametrize("coverage", ["complete", "partial"])
def test_agent_uses_full_failure_evidence_for_preparation_only_input(model_server, tmp_path, coverage):
    code = f"""
from computer_use.errors import ComputerUseError
error = ComputerUseError(dict(code='input_unavailable', target='Editor', effect='possible', detail='Editor not ready'))
actual = dict(coverage={coverage!r}, omitted_effects=0, effects=[
    dict(stage='preparation', device='mouse', transport='globalHID', state='invoked')
])
error.impact = dict(attempts=[dict(dispatch='notDispatched', cleanup='complete', actual=actual)])
raise error
"""
    reply = _model_tool_reply(model_server, tmp_path, code)
    assert "Effect: possible" in reply
    if coverage == "complete":
        assert "Requested input was not dispatched." in reply
        assert reply.startswith("NOT SENT.") and "may already have been delivered" not in reply
    else:
        assert reply.startswith("OUTCOME: unconfirmed") and "NOT SENT" not in reply


def _mcp_text(*texts, is_error=False):
    return CallToolResult(isError=is_error, content=[TextContent(type="text", text=text) for text in texts])


@pytest.mark.parametrize("status", ["verified", "dispatched"])
def test_model_receives_unchanged_pixels_without_losing_action_evidence(model_server, tmp_path, status):
    import base64
    from io import BytesIO

    from mcp.types import ImageContent
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
    pixels = base64.b64encode(buffer.getvalue()).decode()

    def result(after_action):
        scope = {"observationScope": "editor-window"}
        receipts = []
        text = "Editor is visible"
        if after_action:
            scope["capturedAfterAction"] = 1
            receipts = [{"number": 1, "status": status, "target": "Editor", "intent": "key"}]
            text = f"Action [{status}]: Save input"
        return CallToolResult(
            content=[TextContent(type="text", text=text), ImageContent(
                type="image", mimeType="image/png", data=pixels, **{"_meta": {"computer-use": scope}},
            )],
            **{"_meta": {"computer-use": {"progress": {
                "executionId": 2 if after_action else 1, "completion": "finished", "receipts": receipts,
            }}}},
        )

    server = model_server([tool_call("observe()"), tool_call("save()"), answer("I will inspect the saved result.")])
    events = []

    async def run():
        async with create_agent(
            server.model(), config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=[result(False), result(True)])
            await agent.invoke({"query": "Save the document."})

    asyncio.run(run())
    delivered = "\n".join(message["content"] for message in server.requests[2]["messages"] if message["role"] == "tool")
    assert f"Action [{status}]: Save input" in delivered
    assert "This does not establish that the action had no effect" in delivered
    assert "click moved nothing" not in delivered
    raw = [data["result"] for kind, data in events if kind == "tool_result"][-1]
    assert raw["_meta"]["computer-use"]["progress"]["receipts"][0]["status"] == status


def test_agent_keeps_distinct_tree_baselines_and_diffs(model_server, tmp_path):
    def tree(window, mode, body):
        return (
            f"Window {window}, App: \"Notes\" (window scope); computer.app('instance:notes').read(window={window}).\n"
            f"Tree: {mode}\n{body}"
        )

    original = tree(0, "full", "1 text field: Initial title")
    delta = tree(0, "diff", "~1 text field: Edited title")
    separate = tree(0, "full", "1 text field: Other baseline title")
    other = tree(1, "full", "2 text field: Other window title")
    scripts = ["initial", "edit", "read_other_handle", "read_initial_again"]
    server = model_server([*(tool_call(code) for code in scripts), answer("Observed")])
    events = []

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False)
        async with create_agent(
            server.model(), config=config, on_event=lambda kind, data: events.append((kind, data))
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(
                side_effect=[
                    _mcp_text(original, other, "Printed evidence"),
                    _mcp_text("Action #1 verified", delta),
                    _mcp_text(separate),
                    _mcp_text(original),
                ]
            )
            await agent.invoke({"query": "Inspect the two windows and update the title."})

    asyncio.run(run())
    after_new_tree, after_duplicate = (json.dumps(request["messages"]) for request in server.requests[3:5])
    assert "Initial title" in after_new_tree and "Other baseline title" in after_new_tree
    assert after_duplicate.count("Initial title") == 1
    assert "An identical full tree is retained" in after_duplicate
    for evidence in ("Other baseline title", "Edited title", "Other window title", "Printed evidence", "Action #1"):
        assert evidence in after_duplicate
    assert next(data for kind, data in events if kind == "tool_result")["result"]["content"][0]["text"] == original


def test_agent_guides_repeated_no_effect_failure_without_blocking_calls(model_server, tmp_path):
    failure = """
from computer_use.errors import ComputerUseError
raise ComputerUseError(dict(code='input_unavailable', target='Test window', effect='none', detail='Not ready'))
"""
    scripts = [failure, "# different script\n" + failure, "print('Observed')", failure, failure, failure]
    server = model_server([*(tool_call(code) for code in scripts), answer("I will change the approach.")])
    events = []

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False)
        async with create_agent(
            server.model(), config=config, on_event=lambda kind, data: events.append((kind, data))
        ) as agent:
            await agent.invoke({"query": "Try the operation."})

    asyncio.run(run())
    advisory = "returned the same no-effect failure 3 times"
    assert advisory not in json.dumps(server.requests[3]["messages"])
    assert advisory in json.dumps(server.requests[4]["messages"])
    assert sum(kind == "tool_result" and data["name"] == "computer_use" for kind, data in events) == len(scripts)


@pytest.mark.parametrize("diagnose", [False, True])
def test_unavailable_catalogue_does_not_block_agent_turns(model_server, tmp_path, diagnose):
    server = model_server([answer("Ready"), answer("Still ready")])
    events = []

    async def run():
        settings = {"check_desktop": True} if diagnose else {}
        config = AgentConfig(workspace=str(tmp_path), **settings)
        async with create_agent(
            server.model(), config=config, on_event=lambda kind, data: events.append((kind, data))
        ) as agent:
            probe = agent.toolkit.connection.call = AsyncMock(
                return_value=_mcp_text("Catalogue unavailable", is_error=True)
            )
            await agent.invoke({"query": "First turn", "conversation_id": "check-desktop"})
            await agent.invoke({"query": "Second turn", "conversation_id": "check-desktop"})
            if diagnose:
                probe.assert_awaited_once()
            else:
                probe.assert_not_awaited()

    asyncio.run(run())
    assert len(server.requests) == 2
    failed = [data for kind, data in events if kind == "desktop_check_failed"]
    assert failed == ([{"error": "Catalogue unavailable"}] if diagnose else [])


def test_pause_refreshes_after_user_activity_without_dispatching_stale_code(monkeypatch):
    samples = iter((0.2, 5.5, 6.0))
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", lambda: lambda: next(samples))
    monkeypatch.setattr(activity, "_POLL_INTERVAL", 0.0)
    events = []

    async def run():
        async with ComputerUseToolkit(
            AgentConfig(pause_on_user_input=True), on_event=lambda kind, data: events.append((kind, data))
        ) as toolkit:
            connection = toolkit.connection.call = AsyncMock(return_value=_mcp_text("Current observation"))
            held = await toolkit.call("computer_use", {"code": "computer.click(at=(10, 10))"})
            assert not held.success and "This call was not sent" in held.data["content"]
            connection.assert_not_awaited()
            fresh = await toolkit.call("computer_use", {"code": "computer.read(view='tree')"})
            assert fresh.success
            connection.assert_awaited_once_with("computer_use", {"code": "computer.read(view='tree')"})

    asyncio.run(run())
    assert [kind for kind, _ in events if kind.startswith("desktop_")] == ["desktop_paused", "desktop_resumed"]


def test_pause_timeout_leaves_code_unsent(monkeypatch):
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", lambda: lambda: 0.2)
    monkeypatch.setattr(activity, "_MAX_WAIT", 0.0)

    async def run():
        async with ComputerUseToolkit(AgentConfig(pause_on_user_input=True)) as toolkit:
            connection = toolkit.connection.call = AsyncMock()
            held = await toolkit.call("computer_use", {"code": "computer.click(at=(10, 10))"})
            assert not held.success and "The desktop is still busy" in held.data["content"]
            connection.assert_not_awaited()

    asyncio.run(run())
