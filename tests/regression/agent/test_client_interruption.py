# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A real reference client, public MCP endpoints, and controlled SDK operations only."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from mcp import McpError
from mcp.shared.memory import create_client_server_memory_streams

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.connection import _InterruptedScript

from ..compatibility.test_mcp_execution_progress import PROGRESS, SETUP


def test_client_timeout_recovers_only_the_same_late_failure_over_stdio(tmp_path):
    dispatched = tmp_path / "dispatched"
    code = SETUP + f"""
from pathlib import Path
step('defer')['capture']()
with Path({str(dispatched)!r}).open("a") as marker:
    marker.write('once')
print("Never deliver this lost observation")
step("read")
"""

    async def run():
        config = AgentConfig(workspace=str(tmp_path), allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            tool = toolkit.tools[0]
            await toolkit.connection.start()
            session = toolkit.connection.session
            original = session.call_tool
            replying = asyncio.Event()

            async def delayed_reply(name, **kwargs):
                result = await original(name, **kwargs)
                if kwargs["arguments"].get("code") == code:
                    replying.set()
                    await asyncio.Event().wait()
                return result

            session.call_tool = delayed_reply
            waiting = asyncio.create_task(tool.invoke({"code": code}))
            # The write and its late read failure reach the host but the
            # calling task can time out before it receives either fact.
            await asyncio.wait_for(replying.wait(), 15)
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0):
                    await waiting
            response = await session.read_resource(PROGRESS)
            finished = json.loads(response.contents[0].text)["progress"]
            assert finished["completion"] == "finished"
            assert finished["dispatchCount"] == 1
            assert finished["failure"]["effect"] == "none"
            probe = await tool.invoke({"code": "print('probe')"})
            assert probe.success and probe.data["content"].startswith("probe")
            assert finished["receipts"][0].pop("deliveredBlocks")
            assert probe.data["interrupted_progress"] == finished
            assert "Captured after batch" not in str(probe.data)
            assert probe.data["execution_progress"]["executionId"] != finished["executionId"]
            assert "1 dispatched" in probe.data["content"] and "Do not replay" in probe.data["content"]
            assert "Never deliver" not in str(probe.data)
            later = await tool.invoke({"code": "print('after')"})
            assert "interrupted_progress" not in later.data

    asyncio.run(run())
    assert dispatched.read_text() == "once"


@pytest.mark.parametrize("mode", ["deadline", "cancel_current", "mcp_timeout", "reset", "close"])
def test_stdio_interruption_stops_a_running_script_without_waiting_for_another_call(tmp_path, mode):
    dispatched, release = tmp_path / "dispatched", tmp_path / "release"
    code = SETUP + f"""
import time
from pathlib import Path
step('click')
marker = Path({str(dispatched)!r})
marker.write_text("first")
until = time.monotonic() + 10
while not Path({str(release)!r}).exists() and time.monotonic() < until:
    time.sleep(0.01)
step('click')
marker.write_text("second")
"""

    async def run():
        config = AgentConfig(workspace=str(tmp_path), allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            tool = toolkit.tools[0]
            await tool.invoke({"code": "print('ready')"})
            session = toolkit.connection.session
            original = session.call_tool

            async def call_with_timeout(name, **kwargs):
                if kwargs["arguments"].get("code") == code:
                    kwargs["read_timeout_seconds"] = timedelta(seconds=1)
                return await original(name, **kwargs)

            if mode == "mcp_timeout":
                session.call_tool = call_with_timeout
            waiting = asyncio.create_task(tool.invoke({"code": code}))
            async with asyncio.timeout(5):
                while not dispatched.exists():
                    if waiting.done():
                        raise AssertionError(await waiting)
                    await asyncio.sleep(0.01)
            if mode == "close":
                await asyncio.wait_for(toolkit.close(), 10)
                release.touch()
                assert waiting.cancelled() and toolkit.connection.session is None
                assert dispatched.read_text() == "first"
                return
            if mode == "mcp_timeout":
                with pytest.raises(McpError) as error:
                    await waiting
                assert error.value.error.code == 408
            elif mode == "deadline":
                with pytest.raises(TimeoutError):
                    async with asyncio.timeout(0):
                        await waiting
            else:
                await asyncio.gather(toolkit.connection.cancel_current(), toolkit.connection.cancel_current())
                with pytest.raises(asyncio.CancelledError):
                    await waiting
            if mode == "reset":
                await toolkit.reset()
            # Read only the supervisor's progress. No subsequent tool call is
            # necessary for cancellation to reach the worker.
            for _ in range(60):
                response = await session.read_resource(PROGRESS)
                record = json.loads(response.contents[0].text)["progress"]
                if record["completion"] != "running":
                    break
                await asyncio.sleep(0.02)
            release.touch()
            await asyncio.sleep(0.1)
            assert dispatched.read_text() == "first"
            assert record["completion"] == "unknown" and record["dispatchCount"] == 1
            probe = await tool.invoke({"code": "print('next script')"})
            assert probe.success and "next script" in probe.data["content"]
            if mode != "reset":
                assert probe.data["interrupted_progress"] == record
                assert "1 dispatched" in probe.data["content"]
            else:
                assert "interrupted_progress" not in probe.data

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["before_send", "stalled_notice", "after_send"])
def test_cancel_does_not_reset_another_script_or_reuse_its_progress(monkeypatch, tmp_path, phase):
    from computer_use_mcp.server import ComputerUseServer

    entered = asyncio.Event()
    sent, cancelled = [], []

    @asynccontextmanager
    async def transport(*args, **kwargs):
        host = ComputerUseServer(allow_global_input=False)
        async with create_client_server_memory_streams() as ((reader, writer), remote):
            server = asyncio.create_task(host.server.run(*remote, host.server.create_initialization_options()))
            send = writer.send

            async def blocked(message):
                request = message.message.root
                if request.method == "tools/call":
                    script = request.params["arguments"].get("code")
                    if script:
                        sent.append((request.id, script))
                        if script == "marker = 'first'":
                            if phase == "after_send":
                                await send(message)
                                async with asyncio.timeout(10):
                                    while host.session is None or not host.session.read_progress()["progress"]:
                                        await asyncio.sleep(0.01)
                                    while host.session.read_progress()["progress"]["completion"] == "running":
                                        await asyncio.sleep(0.01)
                            entered.set()
                            await asyncio.Event().wait()
                if request.method == "notifications/cancelled":
                    cancelled.append(request.params["requestId"])
                    if phase == "stalled_notice":
                        await asyncio.Event().wait()
                await send(message)

            monkeypatch.setattr(writer, "send", blocked)
            try:
                yield reader, writer
            finally:
                server.cancel()
                await asyncio.gather(server, return_exceptions=True)
                await host.close()

    monkeypatch.setattr("computer_use_agent.connection.stdio_client", transport)

    async def run():
        async with ComputerUseToolkit(AgentConfig(workspace=str(tmp_path))) as toolkit:
            tool = toolkit.tools[0]
            waiting = asyncio.create_task(tool.invoke({"code": "marker = 'first'"}))
            await asyncio.wait_for(entered.wait(), 5)
            # Another real JSON-RPC request can advance the sequence while
            # the original send is blocked. It must retain its Python state.
            other = await toolkit.connection.session.call_tool("computer_use", {"code": "marker = 'kept'"})
            assert not other.isError
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(waiting, 2)
            probe = await tool.invoke({"code": "print(marker)"})
            assert probe.success and probe.data["content"] == "kept"
            assert "interrupted_progress" not in probe.data
            assert sent[0][1] == "marker = 'first'" and sent[1][0] != sent[0][0]
            assert cancelled == [sent[0][0]]

    asyncio.run(run())


@pytest.mark.parametrize(
    "source, rpc, completion, expected",
    [
        ("same", None, "unknown", True),  # Legacy host.
        ("same", None, "finished", False),
        ("same", 7, "finished", True),
        ("same", 8, "finished", False),
        ("same", 8, "unknown", False),
        ("replaced", 7, "finished", False),
    ],
)
def test_reset_evidence_is_bound_to_the_original_transport_and_request(source, rpc, completion, expected):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult

    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(AgentConfig().mcp_config())
        connection.start = AsyncMock()
        calls = []

        async def invoke(name, **kwargs):
            calls.append(name)
            metadata = {"progress": {"sessionId": "original", "executionId": 3, "completion": completion}}
            if rpc is not None:
                metadata["progressRequestId"] = rpc
            return CallToolResult(content=[], _meta={"computer-use": metadata if name == "computer_use_reset" else {}})

        original = SimpleNamespace(call_tool=invoke)
        connection.session = original if source == "same" else SimpleNamespace(call_tool=invoke)
        connection._needs_reset = True
        connection._interrupted = _InterruptedScript(original, 7)
        result = await connection.call("computer_use", {"code": "probe"})
        assert ("interruptedProgress" in result.meta["computer-use"]) is expected
        assert calls == (["computer_use_reset", "computer_use"] if source == "same" else ["computer_use"])

    asyncio.run(run())


@pytest.mark.parametrize("explicit", [False, True])
def test_recovery_survives_another_lost_reply_without_linking_blocks_to_the_next_result(tmp_path, explicit):
    dispatched = tmp_path / "dispatched"

    async def run():
        config = AgentConfig(workspace=str(tmp_path), allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            tool = toolkit.tools[0]
            await toolkit.connection.start()
            session = toolkit.connection.session
            send = session.call_tool
            received = asyncio.Event()
            resets = []

            async def lose_reply(name, **kwargs):
                result = await send(name, **kwargs)
                if name == "computer_use_reset":
                    resets.append(result.meta["computer-use"]["progress"])
                if "lose reply" in kwargs["arguments"].get("code", ""):
                    received.set()
                    await asyncio.Event().wait()
                return result

            session.call_tool = lose_reply

            async def timeout(code):
                received.clear()
                running = asyncio.create_task(tool.invoke({"code": code + "\n# lose reply"}))
                await asyncio.wait_for(received.wait(), 15)
                with pytest.raises(TimeoutError):
                    async with asyncio.timeout(0):
                        await running
                evidence = await session.read_resource(PROGRESS)
                return json.loads(evidence.contents[0].text)["progress"]

            click = await timeout(SETUP + f"""
from pathlib import Path
step('defer')['capture']()
with Path({str(dispatched)!r}).open('a') as marker:
    marker.write('sent')
""")
            assert click["receipts"][0].pop("deliveredBlocks")
            if explicit:
                result = await toolkit.reset()
                assert result.data["interrupted_progress"] == click
                assert "execution_progress" not in result.data
                assert "Execution session reset" in result.data["content"]
            else:
                probe = await timeout("print('lost probe')")
                result = await tool.invoke({"code": "print('current')"})
                assert result.data["earlier_interrupted_progress"] == [click]
                assert result.data["interrupted_progress"] == probe and probe["dispatchCount"] == 0
                assert result.data["execution_progress"]["executionId"] > probe["executionId"]
                assert result.data["content"].startswith("current")
                assert f"Execution #{probe['executionId']}" in result.data["content"]
            assert resets[0] == click  # Reset delivers no blocks from the lost response.
            assert f"Execution #{click['executionId']}" in result.data["content"]
            assert "1 dispatched" in result.data["content"] and "Do not replay" in result.data["content"]
            assert "Captured after batch" not in str(result.data) and "lost probe" not in str(result.data)
            later = await tool.invoke({"code": "print('later')"})
            assert later.data["content"] == "later"
            assert "interrupted_progress" not in later.data and "earlier_interrupted_progress" not in later.data

    asyncio.run(run())
    assert dispatched.read_text() == "sent"


@pytest.mark.parametrize("next_source", ["same", "new-connection", "new-session"])
@pytest.mark.parametrize("posted", [False, True])
def test_undelivered_recovery_limit_preserves_counts_and_never_crosses_a_session(next_source, posted):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use_mcp.progress import interruption_notice
    from mcp.types import CallToolResult

    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(AgentConfig().mcp_config())
        connection.start = AsyncMock()
        session = "original"
        request = 0

        async def invoke(name, **_kwargs):
            if name != "computer_use_reset" and request < 19:
                raise TimeoutError
            number = request if name == "computer_use_reset" else 20
            record = {
                "sessionId": session, "executionId": number, "completion": "finished",
                "dispatchCount": int(number == 1), "receiptCount": int(number == 1),
            }
            if posted and number == 2:
                native = {"inputEventPosted": True, "mouseReleasePosted": True}
                step = {"number": 1, "completion": "unknown", "nativeRequest": native}
                record.update(completion="unknown", steps=[step])
            if posted and number == 3:
                partial = {"number": 1, "completion": "unknown", "nativeRequest": {"dispatch": "partial"}}
                record.update(completion="unknown", steps=[partial])
            metadata = {"progressRequestId": number, "progress": record}
            return CallToolResult(content=[], _meta={"computer-use": metadata})

        original = connection.session = SimpleNamespace(call_tool=invoke)
        for request in range(1, 20):
            connection._needs_reset = True
            connection._interrupted = _InterruptedScript(original, request)
            if request == 19:
                if next_source == "new-connection":
                    connection.session = SimpleNamespace(call_tool=invoke)
                if next_source == "new-session":
                    session = "other"
                break
            with pytest.raises(TimeoutError):
                await connection.call("computer_use", {"code": "probe"})
        result = await connection.call("computer_use", {"code": "final"})
        metadata = result.meta["computer-use"]
        if next_source == "same":
            assert metadata["interruptedProgress"]["executionId"] == 19
            assert [r["executionId"] for r in metadata["earlierInterruptedProgress"]] == list(range(4, 19))
            expected = {"count": 3, "dispatchCount": 1, "verifiedCount": 0}
            if posted:
                expected.update(inputEventPosted=True, mouseReleasePosted=True, partialDispatch=True)
            assert metadata["omittedInterruptions"] == expected
            notice = interruption_notice(metadata)
            assert ("input event was posted" in notice) is posted
            assert ("mouse release was posted" in notice) is posted
            assert ("native request was partially dispatched" in notice) is posted
            assert ("separate actions" in notice) is posted
            assert "3 earlier" in notice and "1 dispatched" in notice and "Do not replay" in notice
        else:
            assert "earlierInterruptedProgress" not in metadata and "omittedInterruptions" not in metadata
            assert "original" not in str(metadata.get("interruptedProgress"))
            if next_source == "new-connection":
                assert "interruptedProgress" not in metadata

    asyncio.run(run())


def test_reference_client_keeps_observation_text_apart_from_actual_input_failures(native_read, tmp_path):
    import inspect

    from computer_use_agent.outcome import LAST_STEP_UNSENT_MARKER, MARKER, SCOPE_MARKER, UNSENT_MARKER

    from ..compatibility.test_mcp_default_diff_delivery import fixture

    async def run():
        config = AgentConfig(workspace=str(tmp_path), allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            tool = toolkit.tools[0]

            async def call(code):
                return await tool.invoke({"code": code})

            setup = SETUP + inspect.getsource(fixture) + """
from computer_use.errors import ComputerUseError
observe, _write = fixture()
def refused(detail, effect='possible'):
    raise ComputerUseError(dict(code='input_unavailable', target='Save', effect=effect, detail=detail))
"""
            label = "Saved #20. No requested click sent"
            read = await call(setup + f"observe({label!r})")
            assert read.success and label in read.data["content"]
            assert read.data["execution_progress"]["receiptCount"] == 0
            assert not read.data["content"].startswith(("OUTCOME", "NOT SENT", "SCOPE"))
            action = await call(f"step('click')\nstep('click')\nobserve({label!r}, full=True)")
            assert action.success and action.data["execution_progress"]["dispatchCount"] == 2
            assert action.data["content"].startswith(MARKER) and label in action.data["content"]
            assert "a later action in this call was refused" not in action.data["content"]
            unrelated = await call(f"observe({label!r}, full=True)\nrefused('Subtree retired.', 'none')")
            assert not unrelated.success and "Subtree retired." in unrelated.data["content"]
            assert "NOT SENT" not in unrelated.data["content"] and "NOT SENT" not in unrelated.error

            point = "the point is outside the selected window's captured scope"
            shown = await call(f"observe({point!r}, full=True)")
            assert shown.success and not shown.data["content"].startswith(SCOPE_MARKER)
            failed = await call(f"refused({point!r}, 'none')")
            assert not failed.success and failed.data["content"].startswith(SCOPE_MARKER)

            viewport = "the original element made viewport progress but is still outside the bounded preparation"
            failure = f"refused('{viewport}; no requested click sent')"
            click = await call(failure)
            assert not click.success and click.data["content"].startswith(UNSENT_MARKER)
            mixed = await call("step('click')\n" + failure)
            assert not mixed.success and mixed.data["content"].startswith(LAST_STEP_UNSENT_MARKER)
            keyboard = await call("refused('editor selection restoration failed; no requested input sent')")
            assert not keyboard.success and "editor selection restoration failed" in keyboard.data["content"]
            assert "scroll" not in keyboard.data["content"].lower() and "click" not in keyboard.data["content"].lower()

    asyncio.run(run())


@pytest.mark.parametrize("cancel_reset", [True, False])
def test_reading_a_lost_reply_does_not_consume_or_duplicate_pending_recoveries(tmp_path, cancel_reset):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use_mcp.progress import ProgressHistory, interruption_notice
    from mcp.types import CallToolResult, TextContent

    async def run():
        history = ProgressHistory()
        history.start(1, 1)
        history.current.record_receipt({"number": 1, "target": "toggle", "status": "dispatched"})
        history.finish("unknown", stopped=True)
        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path), check_desktop=False))
        connection = toolkit.connection
        connection.start = AsyncMock()
        connection._requests = SimpleNamespace(task=None, request_id=None)
        started = asyncio.Event()
        reads = []

        async def invoke(name, *, arguments, **_kwargs):
            if name == "computer_use_reset":
                meta = history.read()
                meta["progressRequestId"] = 40 + meta["progress"]["executionId"]
                body = "Execution session reset." + interruption_notice(meta)
            else:
                reads.append(arguments["code"])
                history.start(len(reads) + 1, 2)
                meta = {"progress": history.finish("finished")}
                if reads == ["lost"]:
                    connection._requests.request_id = 42
                    started.set()
                    await asyncio.Event().wait()
                body = "Current window"
            return CallToolResult(content=[TextContent(type="text", text=body)], _meta={"computer-use": meta})

        session = connection.session = SimpleNamespace(call_tool=invoke, send_notification=AsyncMock())
        connection._interrupted = _InterruptedScript(session, 41)
        connection._needs_reset = True
        lost = asyncio.create_task(toolkit.call("computer_use", {"code": "lost"}))
        await asyncio.wait_for(started.wait(), 5)
        reset = asyncio.create_task(toolkit.call("computer_use_reset", {}))
        later = asyncio.create_task(toolkit.call("computer_use", {"code": "read"}))
        await asyncio.sleep(0)
        key = {"session_id": history.session_id, "execution_id": 1}
        history.read(**key)["progress"]["receipts"].clear()
        assert history.read(**key)["progress"]["dispatchCount"] == 1
        if cancel_reset:
            reset.cancel()
        await connection.cancel_current()
        with pytest.raises(asyncio.CancelledError):
            await lost
        if cancel_reset:
            with pytest.raises(asyncio.CancelledError):
                await reset
            reply = await later
        else:
            reply = await reset
            assert "interrupted_progress" not in (await later).data
        assert reads == ["lost", "read"]
        session.send_notification.assert_awaited_once()
        assert session.send_notification.await_args.args[0].root.params.requestId == 42
        assert history.read(**key)["progress"]["receipts"][0]["target"] == "toggle"
        body = reply.data["content"]
        assert body.count("Execution #1 ") == body.count("Execution #2 ") == 1, body
        assert "1 dispatched" in body and "Received 0 action receipts" in body and body.endswith("Do not continue.")
        assert "interrupted_progress" not in (await toolkit.call("computer_use", {"code": "last"})).data

    asyncio.run(run())


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("completion", ["finished", "unknown"])
def test_reset_cleanup_failure_keeps_lost_receipt_apart_from_unsent_code(tmp_path, monkeypatch, explicit, completion):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use_mcp.session import ExecutionSession
    from mcp.types import CallToolResult, TextContent

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        host = ExecutionSession(allow_global_input=False)
        host._history.start(9, 1)
        host._history.current.record_receipt({"number": 1, "target": "toggle", "status": "dispatched"})
        prior = host._history.finish(completion)
        host._request = (57, prior["sessionId"], 9)
        # The script reply was lost, but the server recorded its input. Only
        # worker retirement times out. The new script has not reached the host.
        host._retiring = asyncio.get_running_loop().create_future()
        host._retiring.set_exception(TimeoutError())
        scripts, resets = [], []

        async def invoke(name, *, arguments, meta=None):
            if name == "computer_use_reset":
                request = (meta or {}).get("computer-use-recover-request")
                resets.append(request)
                return CallToolResult.model_validate(await host.reset(recover_request=request))
            scripts.append(arguments["code"])
            return CallToolResult(content=[TextContent(type="text", text="Current view")])

        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path), check_desktop=False))
        connection = toolkit.connection
        connection.start = AsyncMock()
        connection.session = SimpleNamespace(call_tool=invoke)
        connection._interrupted = _InterruptedScript(connection.session, 57)
        connection._needs_reset = True
        result = await toolkit.reset() if explicit else await toolkit.call("computer_use", {"code": "not sent"})
        assert not result.success and not scripts
        assert "execution_progress" not in result.data
        assert result.data["interrupted_progress"] == prior
        tool = toolkit.tools[1] if explicit else toolkit.tools[0]
        body = tool.render_for_llm(result)
        assert "Native cleanup: pending" in body
        assert body.count("Execution #9 ") == body.count("1 dispatched") == 1
        assert "Do not replay" in body
        if not explicit:
            assert "script was not sent" in body
        later = await toolkit.call("computer_use", {"code": "probe"})
        assert scripts == ["probe"] and resets == [None if explicit else 57, 57]
        assert later.success and "interrupted_progress" not in later.data
        assert later.data["content"] == "Current view"

    asyncio.run(run())


def test_caught_native_post_reaches_the_model_even_if_the_script_finishes_normally(tmp_path):
    async def run():
        config = AgentConfig(workspace=str(tmp_path), allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            tool = toolkit.tools[0]
            # Both scripts handle their own SDK error and return the same stdout.
            for request in ("positioned", "posted_eof"):
                code = SETUP + f"try:\n    step('{request}')\nexcept Exception:\n    pass\nprint('handled')"
                output = await tool.invoke({"code": code})
                assert output.success and output.error is None
                progress = output.data["execution_progress"]
                assert progress["completion"] == "finished" and progress["receiptCount"] == 0
                native = progress["steps"][0]["nativeRequest"]
                assert bool(native.get("inputEventPosted")) is (request == "posted_eof")
                assert output.data["mcp_result"]["content"][0]["text"] == "handled"
                delivered = tool.render_for_llm(output)
                if request == "positioned":
                    assert delivered == "handled"
                else:
                    assert delivered.count("An input event was posted.") == 1
                    assert "Do not replay" in delivered and delivered.endswith("handled")
                    assert "private-field-value" not in delivered
            following = await tool.invoke({"code": "print('current')"})
            assert tool.render_for_llm(following) == "current"

    asyncio.run(run())
