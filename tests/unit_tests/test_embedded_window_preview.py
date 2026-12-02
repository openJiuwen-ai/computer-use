# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import threading

import pytest
from computer_use import Computer
from computer_use_mcp.preview import window_preview


def test_cancel_pending_preview_entry_allows_next_subscription(monkeypatch):
    async def run():
        with Computer(allow_global_input=False) as computer:
            executor = computer._executor
            original = executor.call
            queued, completed = asyncio.Event(), asyncio.Event()
            release = threading.Event()
            loop = asyncio.get_running_loop()

            def wait_for_owner(function, *args, **kwargs):
                loop.call_soon_threadsafe(queued.set)
                assert release.wait(5)
                try:
                    return original(function, *args, **kwargs)
                finally:
                    loop.call_soon_threadsafe(completed.set)

            with monkeypatch.context() as patch:
                patch.setattr(executor, "call", wait_for_owner)
                pending = asyncio.create_task(window_preview(computer).__aenter__())
                await asyncio.wait_for(queued.wait(), 5)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                await asyncio.wait_for(completed.wait(), 5)
            assert computer._controller.transport.preview_targets is None
            async with window_preview(computer):
                assert computer._controller.transport.preview_targets is not None

    asyncio.run(run())


def test_cancel_preview_exit_waits_for_close_and_allows_next_subscription():
    async def run():
        with Computer(allow_global_input=False) as computer:
            owner = window_preview(computer)
            stream = await owner.__aenter__()
            async with stream.lock:
                leaving = asyncio.create_task(owner.__aexit__(None, None, None))
                await asyncio.sleep(0)
                leaving.cancel()
            with pytest.raises(asyncio.CancelledError):
                await leaving
            assert stream.closed
            assert computer._controller.transport.preview_targets is None
            async with window_preview(computer):
                with pytest.raises(RuntimeError, match="already has a preview owner"):
                    async with window_preview(computer):
                        pytest.fail("Two viewers acquired the same Computer")
                assert computer._controller.transport.preview_targets is not None

    asyncio.run(run())


def test_mcp_preview_document_survives_optional_local_media_start_failure(monkeypatch):
    import json

    from computer_use_mcp.preview.resources import FRAME_URI, SOURCE_URI, UI_MIME, UI_URI
    from computer_use_mcp.server import ComputerUseServer
    from mcp.shared.memory import create_connected_server_and_client_session

    async def unavailable():
        raise OSError("No local listener available")

    async def run():
        host = ComputerUseServer()
        monkeypatch.setenv("COMPUTER_USE_PREVIEW_LOCAL_MEDIA", "1")
        monkeypatch.setattr(host.preview, "local_url", unavailable)
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                document = (await client.read_resource(UI_URI)).contents[0]
                assert document.mimeType == UI_MIME and "ComputerUsePreview.mount" in document.text
                assert not document.meta or not document.meta.get("ui", {}).get("csp", {}).get("connectDomains")
                source = (await client.read_resource(SOURCE_URI)).contents[0]
                assert json.loads(source.text)["url"] is None
                frame = (await client.read_resource(FRAME_URI)).contents[0]
                assert not json.loads(frame.text)["available"]
        finally:
            await host.close()

    asyncio.run(run())


def test_closing_owned_computer_inside_viewer_releases_closed_subscription():
    async def run():
        computer = Computer()
        async with window_preview(computer) as stream:
            await asyncio.to_thread(computer.close)
        assert stream.closed
        assert computer._controller.transport.preview_targets is None

    asyncio.run(run())


def test_subscription_can_end_while_shared_executor_drains(monkeypatch):
    from computer_use.client.execution import SessionExecutor, execution_scope

    async def run():
        executor = SessionExecutor(loop=asyncio.get_running_loop())
        with execution_scope(executor):
            computer = Computer()
        transport = computer._controller.transport
        draining, finish = asyncio.Event(), asyncio.Event()
        original = transport.wait_closed

        async def wait_closed():
            draining.set()
            await finish.wait()
            await original()

        monkeypatch.setattr(transport, "wait_closed", wait_closed)
        owner = window_preview(computer)
        view = await owner.__aenter__()
        shutting_down = asyncio.create_task(executor.aclose())
        try:
            await asyncio.wait_for(draining.wait(), 5)
            await owner.__aexit__(None, None, None)
            assert view.closed and transport.preview_targets is None
        finally:
            finish.set()
            await shutting_down

    asyncio.run(run())


def test_preview_document_completes_when_its_listener_closes_mid_read(monkeypatch):
    import json

    from computer_use_mcp.preview.resources import SOURCE_URI, UI_MIME, UI_URI
    from computer_use_mcp.server import ComputerUseServer
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        host = ComputerUseServer()
        started = asyncio.Event()
        original = host.preview.local_url

        async def read_local_url():
            started.set()
            return await original()

        monkeypatch.setenv("COMPUTER_USE_PREVIEW_LOCAL_MEDIA", "1")
        monkeypatch.setattr(host.preview, "local_url", read_local_url)
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                async with host.preview.lock:
                    closing = asyncio.create_task(host.preview.close())
                    document = asyncio.create_task(client.read_resource(UI_URI))
                    await asyncio.wait_for(started.wait(), 5)
                await closing
                assert (await document).contents[0].mimeType == UI_MIME
                source = (await client.read_resource(SOURCE_URI)).contents[0]
                assert json.loads(source.text)["url"] is None
        finally:
            await host.close()

    asyncio.run(run())
