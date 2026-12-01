# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from computer_use_mcp.preview import PreviewStream
from computer_use_mcp.server import ComputerUseServer
from computer_use_mcp.session import ExecutionSession


def test_cancelled_close_retires_the_worker_while_the_preview_is_starting(monkeypatch):
    async def run():
        host = ComputerUseServer()
        session = host.session = ExecutionSession()
        started, release = asyncio.Event(), asyncio.Event()
        start_server = asyncio.start_server
        preview_closed = asyncio.Event()
        close_preview = host.preview.close

        async def delayed_start(*args, **kwargs):
            started.set()
            await release.wait()
            return await start_server(*args, **kwargs)

        async def observed_close():
            await close_preview()
            preview_closed.set()

        try:
            assert not (await session.execute("print('started')")).get("isError")
            worker = session._child
            monkeypatch.setattr(asyncio, "start_server", delayed_start)
            monkeypatch.setattr(host.preview, "close", observed_close)
            viewer = asyncio.create_task(host.preview.snapshot())
            await started.wait()
            shutting_down = asyncio.create_task(host.close())
            await asyncio.sleep(0)
            shutting_down.cancel()
            with pytest.raises(asyncio.CancelledError):
                await shutting_down
            await asyncio.wait_for(worker.wait(), 2)
            release.set()
            await viewer
            await asyncio.wait_for(preview_closed.wait(), 2)
            assert host.preview.closed and host.preview.server is None
        finally:
            release.set()
            await host.close()

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["host_target", "producer_output"])
def test_preview_failure_preserves_the_in_flight_operation_and_worker(failure):
    async def run():
        session = ExecutionSession()
        scope = str(uuid4())
        delivered = asyncio.Event()

        def configure(output):
            if output is not None:
                delivered.set()
                if failure == "host_target":
                    raise BrokenPipeError("preview consumer disconnected")
            session.configure_preview(output)

        stream = session.preview_stream = PreviewStream(configure)
        script = (
            "from computer_use.client.execution import session_executor\n"
            "from threading import Event\n"
            "effects = ['sent once']\n"
            "received = Event()\n"
            "class Producer:\n"
            "    def configure_preview(self, output):\n"
            "        if output is not None:\n"
            "            received.set()\n"
            "            raise BrokenPipeError('native preview producer disconnected')\n"
            "executor = session_executor()\n"
            "executor.call(executor.preview_targets.select, Producer(), 'document')\n"
        )
        if failure == "producer_output":
            script += "assert received.wait(3), 'producer received no configuration'\n"
        try:
            await stream.snapshot()
            reply = await session.execute(script + "print(effects)", activity_scope=scope)
            assert delivered.is_set()
            assert not reply.get("isError") and reply["content"][0]["text"] == "['sent once']"
            progress = reply["_meta"]["computer-use"]["progress"]
            assert progress["completion"] == "finished"
            end = await session.end_activity_scope(scope)
            assert end["_meta"]["computer-use"]["activityCleanup"] == []
            assert session._last_progress == progress
            second = await session.execute("print(effects)")
            assert not second.get("isError") and second["content"][0]["text"] == "['sent once']"
        finally:
            await session.close()
            await stream.close()

    asyncio.run(run())


def test_reset_retires_the_worker_when_clearing_the_preview_fails():
    async def run():
        session = ExecutionSession()
        try:
            assert not (await session.execute("print('started')")).get("isError")
            worker = session._child

            def select(target, application):
                assert target is None and not application
                raise OSError("preview consumer disconnected")

            session.preview_stream = SimpleNamespace(select=select)
            reply = await session.reset()
            assert not reply.get("isError") and worker.returncode is not None
        finally:
            session.preview_stream = None
            await session.close()

    asyncio.run(run())


def test_closed_host_rejects_a_late_first_call_without_starting_a_worker(tmp_path):
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        host = ComputerUseServer()
        marker = tmp_path / "late-input"
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                await host.close()
                reply = await client.call_tool("computer_use", {
                    "code": f"from pathlib import Path\nPath({str(marker)!r}).touch()",
                })
                assert reply.isError and "closed" in reply.content[0].text
                assert not marker.exists() and host.session is None
        finally:
            if host.session is not None:
                await host.session.close()
            await host.close()

    asyncio.run(run())
