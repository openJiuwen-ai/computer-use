# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.execution import SessionExecutor
from computer_use.native.connection import Connection
from computer_use.native.contracts import Binding, GlobalTarget, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort, encode_target
from computer_use_mcp.preview.targets import PreviewTargets


def test_preview_registration_and_shutdown_accept_a_resource_without_transport():
    async def run():
        executor = SessionExecutor(loop=asyncio.get_running_loop())
        executor.preview_targets = PreviewTargets(lambda *_: None)
        controller = SimpleNamespace()
        executor.register(controller)
        assert executor._resources[id(controller)] is controller
        await executor.aclose()
        assert controller._sdk_closed and not executor._resources

    asyncio.run(run())


@pytest.mark.parametrize("exception", [BrokenPipeError, LookupError])
def test_preview_publisher_failure_never_interrupts_admission_or_close(exception):
    async def run():
        def broken(*_):
            raise exception("viewer disconnected")

        wire = Connection(lambda: None)
        wire._hello = {"session": "s", "platform": "macos", "capabilities": []}
        wire.preview_targets = PreviewTargets(broken)
        target = Binding("s", "instance", "win", "surface", "input")
        operations = []

        async def request(method, params, _metadata):
            operations.append(method)
            if method == "begin":
                return {"operation": "op", "target": params["target"]}
            assert method == "finish"
            return {"cleanup": "complete"}

        wire.request = request
        port = ConnectionPort(wire, HostPolicy(allow_global_input=True))
        for bound in [target, GlobalTarget("s"), target]:
            with port.calls.claim(5000) as remaining:
                intent = Intent("key", {"key": "enter"}, global_input=isinstance(bound, GlobalTarget))
                async with port.calls.operation(bound, remaining, intent=intent):
                    pass
        assert operations == ["begin", "finish"] * 3
        assert not port.calls.retired
        wire.close()
        assert wire.session is None and wire._generation == 1

    asyncio.run(run())


def test_failed_viewer_notification_is_retried_without_restarting_the_same_window():
    attempts = []

    def publish(token, _application):
        attempts.append(token)
        if len(attempts) == 1:
            raise BrokenPipeError("viewer disconnected")

    connection = SimpleNamespace(configure_preview=lambda _: None)
    viewer = PreviewTargets(publish)
    viewer.select(connection, "window")
    viewer.select(connection, "window")
    viewer.select(connection, "window")
    assert len(attempts) == 2
    assert attempts[0] == attempts[1] == viewer.token


def test_desktop_write_and_internal_reads_keep_the_last_selected_application():
    async def run():
        wire = Connection(lambda: None)
        wire._hello = {"session": "s", "platform": "windows", "capabilities": []}
        changes = []
        viewer = wire.preview_targets = PreviewTargets(lambda token, _: changes.append(token))
        viewer.select(wire, "original")
        port = ConnectionPort(wire, HostPolicy(allow_global_input=True))
        desktop = Binding("s", None, None, None, capture="desktop")
        other = Binding("s", "peer", "sibling", "other")
        for target, intent in [(other, None), (desktop, Intent("click", {"x": 2, "y": 4}, True))]:
            wire.request = AsyncMock(side_effect=[
                {"operation": "admit", "target": encode_target(target)},
                {"cleanup": "complete"},
            ])
            with port.calls.claim(5000) as remaining:
                async with port.calls.operation(target, remaining, intent=intent):
                    pass
            if intent is None:
                assert viewer.surface == "original"
        assert changes == [viewer.token] and viewer.surface == "original"

    asyncio.run(run())


def test_explicit_app_read_preserves_the_stream_for_its_same_principal():
    from computer_use.interaction.agent.pipeline import AgentDispatch
    from computer_use.interaction.agent.requests import ObserveUI
    from computer_use.native.preview import follow_window_preview

    wire = SimpleNamespace(configure_preview=lambda _: None)
    updates = []
    viewer = wire.preview_targets = PreviewTargets(lambda token, _: updates.append(token))
    app = SimpleNamespace(_instance=SimpleNamespace(anchor=SimpleNamespace(root=SimpleNamespace(surface="main"))))
    viewer.select(wire, "main")
    original = viewer.token

    async def read(*_, **__):
        # The real collector publishes its principal after resolving the directory.
        follow_window_preview(wire, "main")
        return "observed"

    api = SimpleNamespace(controller=SimpleNamespace(transport=wire), read=read, write=None, lookup=None)
    request = ObserveUI(app, "tree", False, None)
    assert asyncio.run(AgentDispatch(api)._dispatch(request, None, app)) == "observed"
    assert updates == [original] and viewer.token == original


def test_unavailable_producer_cannot_block_target_retirement():
    def close_producer(_):
        raise OSError("preview transport has closed")

    producer = SimpleNamespace(configure_preview=close_producer)
    changes = []
    viewer = PreviewTargets(lambda token, _: changes.append(token))
    viewer.select(producer, "surface")
    viewer.retired(producer)
    assert changes[-1] is None and viewer.connection is None


def test_different_native_admission_never_publishes_the_rejected_window():
    async def run():
        wire = Connection(lambda: None)
        wire._hello = {"session": "s", "platform": "macos", "capabilities": []}
        changes = []
        viewer = wire.preview_targets = PreviewTargets(lambda token, _: changes.append(token))
        viewer.select(wire, "old")
        port = ConnectionPort(wire, HostPolicy(allow_global_input=False))
        requested = Binding("s", "i", "window", "new", "field")
        wrong = Binding("s", "replacement", "window", "new", "field")
        wire.request = AsyncMock(side_effect=[
            {"operation": "op", "target": encode_target(wrong)}, {"cleanup": "complete"},
        ])
        with pytest.raises(ValueError, match="changed an already bound target"), port.calls.claim(5000) as remaining:
            async with port.calls.operation(requested, remaining, intent=Intent("key", {"key": "enter"})):
                pytest.fail("unexpected write admission")
        assert [call.args[0] for call in wire.request.await_args_list] == ["begin", "finish"]
        assert changes == [viewer.token] and viewer.surface == "old"

    asyncio.run(run())


def test_next_turn_can_subscribe_to_same_app_without_restarting_the_worker():
    changes = []
    viewer = PreviewTargets(lambda token, application: changes.append((token, application)))
    producer = SimpleNamespace(capabilities={"nativeApplicationPreviewV1"}, configure_preview=lambda _: None)
    viewer.select(producer, "target", "app")
    viewer.configure(None)  # The old per-turn viewer closed.
    viewer.select(producer, "target", "app")
    viewer.select(producer, "sibling", "app")
    assert changes == [(viewer.token, True)] * 2
