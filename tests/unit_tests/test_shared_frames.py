# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window subscriptions share pixels but retain independent positions and leases."""

import asyncio
import os
import struct
import time
from multiprocessing import shared_memory
from types import SimpleNamespace

import pytest
from computer_use import ImageSpec
from computer_use.client.watch import ensure_capture_frames, frame_controller, stop_watch, watch
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream
from computer_use.native.contracts import Binding
from computer_use.session.operations import operation_budget


@pytest.fixture
def writer():
    ring = FrameRing.create(new_ring_name(), width=2, height=1, kind="window", pid=91, window_id=73)
    try:
        ring.publish(b"A" * 8)
        yield ring
    finally:
        ring.unlink()


def test_static_confirmation_reuses_pixels_and_keeps_content_version(writer):
    with FrameStream(FrameRing.open(writer.name), lambda: None) as reader:
        old = reader.latest()
        mark = reader.checkpoint()
        with pytest.raises(ComputerUseError, match="confirm"):
            reader.latest(confirmed_after=mark, timeout=0)
        writer.publish(old.pixels, previous=old.pixels)
        new = reader.latest(confirmed_after=mark, timeout=0)
        assert new.frame_id == old.frame_id
        assert new.pixels is old.pixels
        assert not new.changed and not new.dirty
        assert reader.wait_changed(after=new.frame_id, timeout=0) is None


def test_encoding_cache_never_caches_confirmation_or_reader_progress(writer):
    pixels = b"B" * 8
    start = 10**16 + 1
    writer.publish(pixels, captured_ns=8_000_000_000, confirmed_monotonic_ns=start)
    with FrameStream(FrameRing.open(writer.name), lambda: None) as reader:
        first = reader.latest().render(ImageSpec())
        # The wall clock can move backwards while the host clock advances.
        writer.publish(pixels, previous=pixels, captured_ns=7_000_000_000, confirmed_monotonic_ns=start + 1)
        frame = reader.latest(confirmed_after=start + 1, timeout=0)
        second = frame.render(ImageSpec())
        assert second.data is first.data
        assert first.metadata.frame_id == second.metadata.frame_id == frame.frame_id
        assert first.metadata.captured_at == second.metadata.captured_at == 8
        assert first.metadata.confirmed_at == 8 and second.metadata.confirmed_at == 7
        assert second.metadata.captured_monotonic_ns == first.metadata.confirmed_monotonic_ns == start
        assert second.metadata.confirmed_monotonic_ns == start + 1
        assert first.metadata.changed and first.metadata.dirty == ((0, 0, 2, 1),)
        assert not second.metadata.changed and second.metadata.dirty == ()
        assert second.metadata == frame.metadata


def test_old_reader_never_invents_host_time_from_poll_or_wall_clock(writer):
    with FrameStream(FrameRing.open(writer.name), lambda: None, monotonic=False) as reader:
        metadata = reader.latest().metadata
        assert metadata.captured_monotonic_ns is metadata.confirmed_monotonic_ns is None
        assert metadata.captured_at and metadata.confirmed_at


def test_stale_confirmation_and_torn_geometry_do_not_count_as_fresh(writer):
    with FrameStream(FrameRing.open(writer.name), lambda: None) as reader:
        first = reader.latest()
        mark = reader.checkpoint()
        writer.publish(b"B" * 8)
        struct.pack_into("<Q", writer._mapping, 40, 1)
        assert reader.wait_changed(after=first.frame_id, timeout=0) is None
        with pytest.raises(ComputerUseError):
            reader.latest(confirmed_after=mark, timeout=0)
        struct.pack_into("<Q", writer._mapping, 40, 2)
        struct.pack_into("<Q", writer._mapping, 128, 3)
        assert reader.wait_changed(after=first.frame_id, timeout=0) is None
        struct.pack_into("<Q", writer._mapping, 128, 4)
        latest = reader.wait_changed(after=first.frame_id, timeout=0)
        assert latest.pixels == b"B" * 8


def test_wait_changed_skips_to_latest_and_rejects_foreign_cursor(writer):
    with FrameStream(FrameRing.open(writer.name), lambda: None) as reader:
        first = reader.latest()
        writer.publish(b"B" * 8)
        writer.publish(b"C" * 8)
        latest = reader.wait_changed(after=first.frame_id, timeout=0)
        assert latest.pixels == b"C" * 8
        assert latest.dirty == ((0, 0, 2, 1),)
        with pytest.raises(ComputerUseError):
            reader.wait_changed(after="foreign:3", timeout=0)


class Wire:
    capabilities = frozenset({"nativeFrameStreamV1", "nativeFrameStreamV2"})
    platform = "macos"
    session_identity = (1, "session")
    session = "session"
    driver_pid = os.getpid()

    def __init__(self, writer):
        self.writer = writer
        self.commands = []
        self.grants = []

    async def request(self, method, params, options):
        assert method == "frameStream"
        self.commands.append(params)
        if params["action"] == "start":
            page = shared_memory.SharedMemory(name=new_ring_name(), create=True, size=8)
            self.grants.append(page)
            struct.pack_into("<B3xI", page.buf, 0, 1, self.driver_pid)
            return {
                "name": self.writer.name, "subscription": params["name"], "pid": 91, "windowId": 73,
                "validity": page.name,
            }
        return {}


@pytest.fixture
def controller(writer, monkeypatch):
    # This fixture produces its own ring and owns the Python resource tracker entry.
    original = FrameRing.open
    monkeypatch.setattr(FrameRing, "open", lambda name, **kwargs: original(name))
    owner = SimpleNamespace(transport=Wire(writer), _executor=SimpleNamespace(run=lambda fn: asyncio.run(fn())))
    try:
        yield owner
    finally:
        stop_watch(owner)
        for page in owner.transport.grants:
            page.close()
            page.unlink()


@pytest.fixture
def grants(monkeypatch):
    from computer_use.frames import ring

    read = ring._reader_page
    pages = []

    def observe(name):
        page = read(name)
        pages.append(page)
        return page

    monkeypatch.setattr(ring, "_reader_page", observe)
    return pages


def test_two_subscriptions_close_independently(controller, writer, grants):
    async def subscribe():
        return await watch(controller, kind="window", window="w", surface="s", native=(91, 73))

    first, second = asyncio.run(subscribe()), asyncio.run(subscribe())
    old, other = first.latest(), second.latest()
    with pytest.raises(TypeError):
        grants[0][0] = 0
    assert old.changed and other.changed
    assert old.frame_id == other.frame_id
    assert writer.name not in old.frame_id
    assert old.pixels is other.pixels
    assert old._content_key is other._content_key is not None
    assert not first.latest().changed
    first.close()
    assert grants[0].closed and not grants[1].closed
    writer.publish(b"B" * 8)
    latest = second.latest()
    assert latest.pixels == b"B" * 8
    assert latest._content_key is not old._content_key
    second.close()
    second.close()
    assert grants[1].closed
    commands = controller.transport.commands
    started = [item["name"] for item in commands if item["action"] == "start"]
    stopped = [item["subscription"] for item in commands if item["action"] == "stop"]
    assert started and sorted(started) == sorted(stopped)
    assert (commands[0]["pid"], commands[0]["windowId"], commands[0]["surface"]) == (91, 73, "s")


def test_revocation_ends_only_the_affected_subscription(controller, writer):
    first = asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    second = asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    initial = first.latest()
    controller.transport.grants[0].buf[0] = 0
    writer.publish(b"B" * 8)
    with pytest.raises(ComputerUseError) as failure:
        first.latest()
    assert failure.value.code == "stale_target"
    assert second.latest().pixels == b"B" * 8
    struct.pack_into("<I", writer._mapping, 76, 2)
    controller.transport.grants[0].buf[0] = 1
    with pytest.raises(ComputerUseError):
        first.checkpoint()
    with pytest.raises(ComputerUseError):
        first.wait_changed(after=initial.frame_id)
    assert [command["action"] for command in controller.transport.commands] == ["start", "start"]
    first.close()
    assert controller.transport.commands[-1]["action"] == "stop"


def test_validity_revoked_during_pixel_copy_cannot_deliver(controller, monkeypatch):
    read = FrameRing.latest

    def revoke(ring, **kwargs):
        result = read(ring, **kwargs)
        controller.transport.grants[0].buf[0] = 0
        return result

    with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
        monkeypatch.setattr(FrameRing, "latest", revoke)
        with pytest.raises(ComputerUseError) as failure:
            stream.latest()
        assert failure.value.code == "stale_target"


def test_expired_validity_refuses_start_and_releases_subscription(controller):
    request = controller.transport.request

    async def expired(method, params, options):
        reply = await request(method, params, options)
        if params["action"] == "start":
            controller.transport.grants[-1].buf[0] = 0
        return reply

    controller.transport.request = expired
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    assert failure.value.code == "stale_target"
    assert [command["action"] for command in controller.transport.commands] == ["start", "stop"]


@pytest.mark.parametrize("defect", ["missing", "dead", "foreign"])
def test_macos_shared_start_requires_the_issuing_driver_validity(controller, defect):
    request = controller.transport.request

    async def damaged(method, params, options):
        reply = await request(method, params, options)
        if params["action"] != "start":
            return reply
        if defect == "missing":
            del reply["validity"]
        elif defect == "dead":
            reply["validity"] = "missing-private-name"
        else:
            struct.pack_into("<I", controller.transport.grants[-1].buf, 4, 17 + os.getpid())
        return reply

    controller.transport.request = damaged
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    assert failure.value.code == "stale_target"
    assert "missing-private-name" not in str(failure.value)
    assert [command["action"] for command in controller.transport.commands] == ["start", "stop"]


def test_macos_bound_target_must_not_fall_back_to_title(controller):
    controller.transport.capabilities = {"nativeFrameStreamV1"}
    with pytest.raises(ComputerUseError):
        asyncio.run(watch(controller, kind="window", window="w", surface="s", title="same title"))
    assert controller.transport.commands == []


def test_adaptive_read_counts_once_and_releases_only_its_subscription(controller, monkeypatch):
    from computer_use.client import watch as module

    monkeypatch.setattr(module, "_IDLE_SECONDS", 0.03)
    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    target = Binding("session", "instance", "window", "s")

    async def run():
        with frame_controller(controller):
            with operation_budget():
                await ensure_capture_frames(kind="window", target=target)
                await ensure_capture_frames(kind="window", target=target)
            assert not controller.transport.commands
            with operation_budget():
                await ensure_capture_frames(kind="window", target=target)
            assert len(controller.transport.commands) == 1
            explicit = await watch(controller, kind="window", window="window", surface="s")
            await asyncio.sleep(0.09)
            assert explicit.latest().pixels == b"A" * 8
            return explicit

    stream = asyncio.run(run())
    stream.close()
    actions = [item["action"] for item in controller.transport.commands]
    assert actions.count("start") == actions.count("stop")


def test_invalidated_session_cannot_return_cached_pixels(controller):
    stream = asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    stream.latest()
    controller.transport.session_identity = (2, "other")
    started = time.monotonic()
    with pytest.raises(ComputerUseError):
        stream.latest()
    assert time.monotonic() - started < 0.5


def test_driver_protocol_decodes_both_versions_and_does_not_admit_partial_images():
    from computer_use.protocol.execution import decode_execution_result

    original = {"kind": "window", "name": "ring", "width": 4, "height": 2, "fps": 30}
    start = {
        **original, "subscription": "/ticket", "pid": 91, "windowId": 73,
        "incarnation": "original", "servicePID": 123, "validity": "authority",
    }
    encoded = {"width": 1, "height": 2, "image": "AAAA", "cached": False}
    for response in (original, start, encoded, {}, {"stopped": True}, {"confirmed": True}):
        assert decode_execution_result("frameStream", response) == response
    with pytest.raises(ValueError):
        decode_execution_result("frameStream", {"image": "AAAA"})


def test_sdk_catalogue_window_ref_binds_only_its_native_identity(controller):
    from computer_use.client.computer import computer_for_controller
    from computer_use.client.factory import session_controller
    from regression.test_compat_d34_read_contracts import window
    from regression.test_compat_observation_budget_delivery import Port

    port = Port(SimpleNamespace(now=100.0), expired_at="none")
    port.connection = controller.transport
    session = session_controller(port)

    async def catalogue(app_name):
        return {
            "appName": app_name, "session": "session", "platform": "macos",
            "stopReasons": [], "observed": {"id": "read", "startedAt": 1, "completedAt": 2},
            "windows": [
                {
                    "selector": "application", "appIsForeground": True,
                    "window": window(key), "nativeIdentity": {"pid": 91, "windowId": number},
                }
                for key, number in (("other", 74), ("original", 73))
            ],
        }

    session.reader.directory.window_catalogue = catalogue
    with computer_for_controller(session) as computer:
        selected = computer.list_windows(app_name="Editor").windows[1]
        with computer.app(selected.app_id).watch(window=selected.window_ref, require_exact=True) as stream:
            assert stream.latest().window_id == 73
            first = controller.transport.commands[0]
            assert (first["surface"], first["pid"], first["windowId"]) == ("surface:original", 91, 73)
            assert "title" not in first and "selector" not in first


def test_stream_refreshes_only_the_same_native_window_after_resize(controller, writer, grants):
    replacement = FrameRing.create(new_ring_name(), width=3, height=1, kind="window", pid=91, window_id=73)
    try:
        replacement.publish(b"B" * 12)
        with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
            first = stream.latest()
            controller.transport.writer = replacement
            struct.pack_into("<I", writer._mapping, 76, 2)  # V2 exact resize
            latest = stream.wait_changed(after=first.frame_id)
            assert latest.frame_id != first.frame_id and latest.width == 3
            start = controller.transport.commands[1]
            assert (start["pid"], start["windowId"], start["surface"]) == (91, 73, "s")
            assert grants[0].closed and not grants[1].closed
            controller.transport.grants[0].buf[0] = 0
            assert stream.latest().pixels == b"B" * 12
            controller.transport.grants[1].buf[0] = 0
            with pytest.raises(ComputerUseError):
                stream.checkpoint()
            replacement.mark_ended()
            with pytest.raises(ComputerUseError) as failure:
                stream.latest()
            assert failure.value.code == "stale_target"
            assert len([item for item in controller.transport.commands if item["action"] == "start"]) == 2
    finally:
        replacement.unlink()


@pytest.mark.parametrize("code", ["observation_incomplete", "stale_target", "cancelled"])
def test_failed_resize_preserves_original_lease(controller, writer, grants, monkeypatch, code):
    wire = controller.transport
    request = wire.request

    async def refuse_resize(method, params, options):
        if params["action"] == "start":
            raise local_failure("renewal failed", code)
        return await request(method, params, options)

    with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
        token = wire.commands[0]["name"]
        struct.pack_into("<I", writer._mapping, 76, 2)
        with monkeypatch.context() as patch:
            patch.setattr(wire, "request", refuse_resize)
            with pytest.raises(ComputerUseError) as failure:
                stream.latest()
        expected = "observation_unavailable" if code == "observation_incomplete" else code
        assert failure.value.code == expected
        assert not grants[0].closed
        assert all(command.get("subscription") != token for command in wire.commands)
        if code == "observation_incomplete":
            wire.writer = FrameRing.create(new_ring_name(), width=3, height=1, kind="window", pid=91, window_id=73)
            try:
                wire.writer.publish(b"B" * 12)
                assert stream.latest().pixels == b"B" * 12
                assert wire.commands[-1] == {"action": "stop", "subscription": token}
                assert grants[0].closed
            finally:
                wire.writer.unlink()


def test_adaptive_stream_recovers_after_geometry_change(controller, writer, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    target = Binding("session", "instance", "window", "s")
    replacement = FrameRing.create(new_ring_name(), width=3, height=1, kind="window", pid=91, window_id=73)

    async def read():
        with operation_budget():
            await ensure_capture_frames(kind="window", target=target)

    async def run():
        with frame_controller(controller):
            await read()
            await read()
            assert len(controller.transport.commands) == 1
            controller.transport.writer = replacement
            struct.pack_into("<I", writer._mapping, 76, 2)  # V2 exact resize
            await read()
            await read()
            assert [command["action"] for command in controller.transport.commands] == ["start", "stop", "start"]

    try:
        asyncio.run(run())
    finally:
        replacement.unlink()


def test_native_ring_identity_must_match_response_even_when_only_surface_is_known(controller, writer):
    struct.pack_into("<Q", writer._mapping, 64, 100)
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    assert failure.value.code == "stale_target"
    assert [command["action"] for command in controller.transport.commands] == ["start", "stop"]


def test_invalidation_does_not_send_old_release_to_new_session(controller, grants):
    from computer_use.client.watch import invalidate_watches

    stream = asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    invalidate_watches(controller)
    assert grants[0].closed
    with pytest.raises(ComputerUseError) as failure:
        stream.latest()
    assert failure.value.code == "stale_target"
    stream.close()
    assert [command["action"] for command in controller.transport.commands] == ["start"]


def test_failed_attachment_allows_same_target_fallback_and_releases_subscription(controller, monkeypatch, grants):
    def unavailable(*_args, **_kwargs):
        raise FileNotFoundError("gone")

    monkeypatch.setattr(FrameRing, "open", unavailable)
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(watch(controller, kind="window", window="w", surface="s"))
    assert failure.value.code == "observation_unavailable"
    assert grants[0].closed
    assert [command["action"] for command in controller.transport.commands] == ["start", "stop"]


@pytest.mark.parametrize("advance", [True, False])
def test_native_confirmation_is_requested_once_but_only_ring_facts_count(controller, writer, advance):
    request = controller.transport.request
    checks = []

    async def confirm(method, params, options):
        if params["action"] == "confirm":
            checks.append(params)
            if advance:
                writer.publish(b"A" * 8, previous=b"A" * 8)
            return {"confirmed": True}
        return await request(method, params, options)

    controller.transport.request = confirm
    with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
        first = stream.latest()
        mark = stream.checkpoint()
        if advance:
            latest = stream.latest(confirmed_after=mark, timeout=0.3)
            assert latest.frame_id == first.frame_id
            assert latest.confirmed_monotonic >= mark / 1e9
            assert latest.changed is False
        else:
            with pytest.raises(ComputerUseError, match="confirm"):
                stream.latest(confirmed_after=mark, timeout=0.15)
        token = controller.transport.commands[0]["name"]
        assert checks == [{"action": "confirm", "subscription": token, "checkpoint": str(mark)}]


@pytest.mark.skipif(os.name != "posix", reason="POSIX shared memory only")
def test_driver_exit_cleans_only_its_own_validity_grant(controller, monkeypatch, grants):
    import _posixshmem

    from computer_use.frames import ring

    unlinked = []

    def missing_process(pid, signal):
        assert (pid, signal) == (os.getpid(), 0)
        raise ProcessLookupError

    with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
        stream.latest()
        with monkeypatch.context() as pid_patch:
            pid_patch.setattr(ring, "os", SimpleNamespace(name="posix", kill=missing_process))
            pid_patch.setattr(_posixshmem, "shm_unlink", unlinked.append)
            with pytest.raises(ComputerUseError) as failure:
                stream.latest()
            assert failure.value.code == "stale_target"
        assert unlinked == ["/" + controller.transport.grants[0].name]
        assert grants[0].closed


def test_known_dead_native_producer_cannot_leave_readable_or_named_pixels(controller, writer, monkeypatch):
    from computer_use.frames import ring

    if os.name != "posix":
        pytest.skip("POSIX shared memory only")
    pid = os.getppid()
    struct.pack_into("<I", writer._mapping, 136, pid)
    request = controller.transport.request

    async def start(method, params, options):
        return {**await request(method, params, options), "servicePID": pid}

    def missing_process(number, signal):
        if number == os.getpid():
            return
        assert (number, signal) == (pid, 0)
        raise ProcessLookupError

    controller.transport.request = start
    with asyncio.run(watch(controller, kind="window", window="w", surface="s")) as stream:
        stream.latest()
        monkeypatch.setattr(ring, "os", SimpleNamespace(name="posix", kill=missing_process))
        with pytest.raises(ComputerUseError):
            stream.latest()
        with pytest.raises(FileNotFoundError):
            FrameRing.open(writer.name)
        # Reuse of the original PID cannot make the abandoned mapping current.
        monkeypatch.setattr(ring, "os", os)
        with pytest.raises(ComputerUseError):
            stream.latest()


@pytest.mark.parametrize(("ref", "expected"), [(0, "root"), (1, "attached"), (None, "root")])
def test_scoped_auto_watch_excludes_incidental_child_but_preserves_its_still(controller, ref, expected, monkeypatch):
    from computer_use.client.factory import session_controller
    from computer_use.interaction.agent.requests import ObserveUI
    from regression.test_compat_d34_read_contracts import directory, window
    from regression.test_compat_observation_budget_delivery import Port

    class Owner:
        pass

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.connection = controller.transport
    session = session_controller(native)
    session._executor = controller._executor
    owner = Owner()
    session.bindings.register(owner, {"selector": "application"})
    windows = directory(window("root"), window("attached", parent="root"))
    session.interfaces.windows.register_directory(windows)
    if ref is None:
        session.state(owner).selection = SimpleNamespace(root=SimpleNamespace(root_window="root"))
    shots = []

    async def capture(_request, _control):
        for row in windows["surfaces"][:1 if ref is None else 2]:
            target = Binding("session", row["instance"], row["window"], row["surface"])
            await ensure_capture_frames(kind="window", target=target)
            shots.append(target.root_window)

    session.pipeline = SimpleNamespace(arun=capture)

    async def burst():
        for _ in range(2):
            await session.run(ObserveUI(owner, "image", False, None, window=ref))

    try:
        asyncio.run(burst())
        assert shots == (["root"] if ref is None else ["root", "attached"]) * 2
        assert [item["surface"] for item in controller.transport.commands] == ["surface:" + expected]
    finally:
        stop_watch(session)


@pytest.mark.parametrize(
    ("first", "second"), [("capture", "frameStream"), ("frameStream", "capture"), ("frameStream", "frameStream")]
)
def test_frame_rpc_joins_the_current_call_without_blocking_independent_reads(first, second):
    from computer_use.native.connection import Connection

    async def run():
        connection = Connection(lambda: None)
        calls = []

        async def transport(method, _params, _budget, **_options):
            calls.append(("start", method))
            await asyncio.sleep(0.01)
            calls.append(("end", method))

        connection._request = transport
        await asyncio.gather(
            connection.request(first, {"action": "confirm"}),
            connection.request(second, {"action": "stop"}),
        )
        assert calls == [("start", first), ("end", first), ("start", second), ("end", second)]
        other = asyncio.create_task(connection.request("capture", {}))
        await asyncio.sleep(0)
        with pytest.raises(ComputerUseError, match="another system call"):
            await connection.request("capture", {})
        await other

    asyncio.run(run())


def test_unrelated_command_never_requires_capture_capabilities(monkeypatch):
    from computer_use.client.watch import ensure_observation_frames
    from computer_use.interaction.agent.requests import ObserveUI

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    controller = SimpleNamespace(transport=SimpleNamespace())
    asyncio.run(ensure_observation_frames(controller, object()))
    asyncio.run(ensure_observation_frames(controller, ObserveUI(object(), "tree", False, None)))


def test_v1_geometry_loss_marks_stream_ended_for_legacy_readers(writer):
    writer.mark_ended(geometry=True)
    assert writer.header()["flags"] & 1
    with pytest.raises(RuntimeError, match="ended"):
        writer.latest()


@pytest.mark.parametrize("region", [None, (0, 0, 2, 1)])
@pytest.mark.parametrize("advance", [False, True])
def test_idle_desktop_requires_actual_pixels_on_first_read(controller, region, advance):
    ring = FrameRing.create(new_ring_name(), width=2, height=1, kind="region" if region else "desktop")
    wire = controller.transport
    wire.writer = ring
    request = wire.request
    checks = []

    async def refresh(method, params, options):
        if params["action"] == "confirm":
            checks.append(int(params["checkpoint"]))
            if advance:
                ring.publish(b"B" * 8, previous=b"A" * 8)
            return {"confirmed": True}
        return dict(await request(method, params, options), pid=0, windowId=0)

    wire.request = refresh
    try:
        ring.publish(b"A" * 8, confirmed_monotonic_ns=1)
        with asyncio.run(watch(controller, kind="desktop", fps=30, region=region)) as stream:
            if advance:
                fresh = stream.latest(timeout=0.3)
                assert fresh.pixels == b"B" * 8
                assert fresh.confirmed_monotonic_ns >= checks[0]
                assert not stream.latest(timeout=0).changed
            else:
                with pytest.raises(ComputerUseError) as failure:
                    stream.latest(timeout=0.15)
                assert failure.value.code == "observation_unavailable"
            assert len(checks) == 1
    finally:
        ring.unlink()
