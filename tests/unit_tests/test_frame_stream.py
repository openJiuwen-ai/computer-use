# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Latest-frame ring keeps only the newest published image."""

import pytest
from computer_use.frames.layout import dirty_regions
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream


def _pixels(width, height, value):
    return bytes([value, 0, 0, 255]) * (width * height)


def test_slow_reader_receives_only_the_latest_frame():
    name = new_ring_name()
    writer = FrameRing.create(name, width=2, height=2, kind="desktop")
    reader = FrameRing.open(name)
    try:
        first = _pixels(2, 2, 1)
        second = _pixels(2, 2, 2)
        third = _pixels(2, 2, 3)
        writer.publish(first)
        writer.publish(second, previous=first)
        writer.publish(third, previous=second)
        slot = reader.latest()
        assert slot is not None
        assert slot["seq"] == 3
        assert slot["pixels"] == third
    finally:
        reader.close()
        writer.unlink()


def test_latest_frame_maps_pixels_using_its_own_origin_and_scale():
    name = new_ring_name()
    writer = FrameRing.create(name, width=4, height=4, kind="window", origin=(-10.0, 20.0), scale=(2.0, 1.5))
    try:
        writer.publish(_pixels(4, 4, 7))
        with FrameStream(FrameRing.open(name), lambda: None) as stream:
            assert stream.latest().screen_point(2, 3) == (-9.0, 22.0)
    finally:
        writer.unlink()


def test_unchanged_confirmation_keeps_the_original_capture_time():
    name = new_ring_name()
    writer = FrameRing.create(name, width=2, height=1, kind="window")
    reader = FrameRing.open(name)
    stream = FrameStream(reader, lambda: None)
    try:
        pixels = _pixels(2, 1, 7)
        writer.publish(pixels)
        first = stream.latest()
        writer.publish(pixels, previous=pixels)
        again = stream.latest()
        assert again.frame_id == first.frame_id
        assert again.captured_at == first.captured_at
        assert again.confirmed_at >= first.confirmed_at
        assert again.changed is False
    finally:
        stream.close()
        writer.unlink()


def test_unchanged_pixels_confirm_the_current_frame_without_a_new_sequence():
    name = new_ring_name()
    writer = FrameRing.create(name, width=2, height=1, kind="window")
    reader = FrameRing.open(name)
    stream = FrameStream(reader, lambda: None)
    try:
        pixels = _pixels(2, 1, 7)
        writer.publish(pixels)
        first = stream.latest()
        seq, published = writer.publish(pixels, previous=pixels)
        again = stream.latest()
        assert published is False
        assert seq == 1
        assert first.changed is True
        assert again.changed is False
        assert again.frame_id == first.frame_id
        assert again.confirmed_at >= first.captured_at
    finally:
        stream.close()
        writer.unlink()


def test_dirty_regions_cover_only_the_changed_pixels():
    width, height, stride = 4, 2, 16
    previous = _pixels(width, height, 0)
    current = bytearray(previous)
    current[0:4] = bytes([9, 0, 0, 255])
    dirty = dirty_regions(previous, bytes(current), width, height, stride, tile=2)
    assert dirty
    left, top, box_width, box_height = dirty[0]
    assert left == 0 and top == 0
    assert box_width >= 1 and box_height >= 1
    assert dirty_regions(previous, previous, width, height, stride) == ()


@pytest.mark.parametrize("viewer", [None, object()])
def test_image_observation_reuses_one_live_stream(viewer):
    import asyncio

    from computer_use.client.watch import ensure_observation_frames, stop_watch
    from computer_use.interaction.agent.requests import ObserveDesktop

    calls = []
    rings = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}
            self.preview_targets = viewer

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()

    controller = Controller()

    async def run():
        await ensure_observation_frames(controller, ObserveDesktop("tree", False))
        await ensure_observation_frames(controller, ObserveDesktop("both", False))
        await ensure_observation_frames(controller, ObserveDesktop("image", False))

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["kind"] == "desktop"
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_window_capture_starts_a_live_stream_for_post_write_reads():
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_capture_frames, frame_controller, stop_watch
    from computer_use.native.contracts import Binding

    calls = []
    rings = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()
        interfaces = SimpleNamespace(
            windows=SimpleNamespace(
                _entries={
                    0: SimpleNamespace(
                        name="计算器",
                        application="application:calc",
                        identity=SimpleNamespace(window="window:calc", instance="instance:calc"),
                        directory={"surfaces": [{"window": "window:calc", "title": "计算器"}]},
                    )
                }
            )
        )

    controller = Controller()
    target = Binding("session", "instance:calc", "window:calc", "surface:calc")

    async def run():
        await ensure_capture_frames(kind="window", target=target)
        with frame_controller(controller):
            await ensure_capture_frames(kind="window", target=target)
            await ensure_capture_frames(kind="window", target=target)

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["kind"] == "window"
        assert starts[0]["selector"] == "计算器"
        assert starts[0]["title"] == "计算器"
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_app_image_read_reuses_the_same_window_stream_as_capture():
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_capture_frames, ensure_observation_frames, frame_controller, stop_watch
    from computer_use.interaction.agent.requests import ObserveUI
    from computer_use.native.contracts import Binding

    calls = []
    rings = []
    owner = object()

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()
        interfaces = SimpleNamespace(
            windows=SimpleNamespace(
                _entries={
                    0: SimpleNamespace(
                        name="计算器",
                        application="application:calc",
                        identity=SimpleNamespace(window="window:calc", instance="instance:calc"),
                        directory={"surfaces": [{"window": "window:calc", "title": "计算器"}]},
                    )
                }
            )
        )

        def state(self, request_owner):
            assert request_owner is owner
            return SimpleNamespace(
                name="计算器",
                selector="计算器",
                windows={},
                directory={"surfaces": [{"window": "window:calc", "title": "计算器"}]},
                selection=SimpleNamespace(root=Binding("session", "instance:calc", "window:calc", "surface:calc")),
            )

    controller = Controller()
    target = Binding("session", "instance:calc", "window:calc", "surface:calc")

    async def run():
        await ensure_observation_frames(controller, ObserveUI(owner, "image", False, None))
        await ensure_observation_frames(controller, ObserveUI(owner, "image", False, None))
        with frame_controller(controller):
            await ensure_capture_frames(kind="window", target=target)

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["kind"] == "window"
        assert starts[0]["title"] == "计算器"
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_host_preview_does_not_start_side_streams_for_each_window(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from computer_use.client.watch import ensure_capture_frames, ensure_observation_frames, frame_controller
    from computer_use.interaction.agent.requests import ObserveUI
    from computer_use.native.contracts import Binding

    # An app observation can collect several window images, including the
    # sharing control itself. Each failed attachment used to start and stop a stream.
    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    monkeypatch.setattr(FrameRing, "open", Mock(side_effect=FileNotFoundError))
    wire = SimpleNamespace(platform="macos", preview_targets=object(), capabilities=set(), request=AsyncMock())

    async def connect():
        wire.capabilities.update({"nativeFrameStreamV1", "nativeWindowPreviewV1"})

    wire.connect = connect
    state = SimpleNamespace(selection=None, name="UseCase", selector="app")
    entries = {
        key: SimpleNamespace(
            name=state.name,
            identity=SimpleNamespace(window=key, instance="instance"),
            directory={"surfaces": [{"window": key, "title": key}]},
        )
        for key in ("document", "panel")
    }
    controller = SimpleNamespace(
        transport=wire,
        state=lambda _: state,
        interfaces=SimpleNamespace(windows=SimpleNamespace(_entries=entries)),
    )

    async def run():
        with frame_controller(controller):
            for _ in range(3):
                await ensure_observation_frames(controller, ObserveUI(object(), "both", False, None))
                for window in entries:
                    target = Binding("session", "instance", window, "surface")
                    await ensure_capture_frames(kind="window", target=target)
        wire.request.assert_not_awaited()
        # A legacy macOS driver can only guess a window by title. Leave its exact
        # one-shot screenshot path intact even after the viewer is released.
        wire.preview_targets = None
        await ensure_observation_frames(controller, ObserveUI(object(), "image", False, None))
        wire.request.assert_not_awaited()

    asyncio.run(run())


def test_windows_preview_host_keeps_live_frames_for_window_captures(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from computer_use.client.watch import ensure_observation_frames, frame_controller, stop_watch
    from computer_use.interaction.agent.requests import ObserveUI

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    open_ring = Mock()
    monkeypatch.setattr(FrameRing, "open", open_ring)
    wire = SimpleNamespace(
        platform="windows",
        preview_targets=SimpleNamespace(active=False),
        capabilities={"nativeFrameStreamV1", "nativeWindowPreviewV1"},
        request=AsyncMock(),
    )
    state = SimpleNamespace(
        selection=SimpleNamespace(root=SimpleNamespace(root_window="window")),
        name="UseCase",
        selector="app",
        directory={"surfaces": [{"window": "window", "title": "UseCase"}]},
    )
    entries = {
        "window": SimpleNamespace(
            name=state.name,
            identity=SimpleNamespace(window="window", instance="instance"),
            directory=state.directory,
        )
    }
    controller = SimpleNamespace(
        transport=wire,
        state=lambda _: state,
        interfaces=SimpleNamespace(windows=SimpleNamespace(_entries=entries)),
        _executor=SimpleNamespace(run=lambda fn: asyncio.run(fn())),
    )

    async def run():
        with frame_controller(controller):
            await ensure_observation_frames(controller, ObserveUI(object(), "both", False, None))

    try:
        asyncio.run(run())
        starts = [call.args[1] for call in wire.request.await_args_list if call.args[1].get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["selector"] == "UseCase"
        assert starts[0]["title"] == "UseCase"
    finally:
        stop_watch(controller)


def test_explicit_mac_watch_uses_the_posix_name_and_survives_preview_reads(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from computer_use.client.watch import ensure_observation_frames, stop_watch, watch
    from computer_use.interaction.agent.requests import ObserveUI

    wire = SimpleNamespace(
        platform="macos",
        preview_targets=object(),
        capabilities={"nativeFrameStreamV1", "nativeWindowPreviewV1"},
        request=AsyncMock(),
    )
    state = SimpleNamespace(selection=None, name="UseCase", selector="app")
    controller = SimpleNamespace(
        transport=wire,
        state=lambda _: state,
        _executor=SimpleNamespace(run=lambda fn: asyncio.run(fn())),
    )
    open_ring = Mock()
    monkeypatch.setattr(FrameRing, "open", open_ring)

    async def run():
        await watch(controller, kind="desktop", region=(0, 0, 2, 2))
        assert wire.request.await_args.args[1]["name"] == "/" + open_ring.call_args.args[0]
        assert open_ring.call_args.kwargs == {"track": False}
        await ensure_observation_frames(controller, ObserveUI(object(), "both", False, None))
        wire.request.assert_awaited_once()
        open_ring.return_value.close.assert_not_called()

    try:
        asyncio.run(run())
    finally:
        stop_watch(controller)
    open_ring.return_value.close.assert_called_once_with()


@pytest.mark.parametrize("supports_track", [False, True])
def test_external_producer_alone_owns_shared_memory_cleanup(monkeypatch, supports_track):
    from multiprocessing import resource_tracker, shared_memory
    from types import SimpleNamespace
    from unittest.mock import Mock

    from computer_use.frames import ring

    monkeypatch.setattr(ring, "sys", SimpleNamespace(platform="darwin", version_info=(3, 13 if supports_track else 12)))
    attach = Mock()
    unregister = Mock()
    monkeypatch.setattr(shared_memory, "SharedMemory", attach)
    monkeypatch.setattr(resource_tracker, "unregister", unregister)
    reader = FrameRing.open("cuatest", track=False)
    reader.close()
    attach.return_value.close.assert_called_once_with()
    attach.return_value.unlink.assert_not_called()
    if supports_track:
        attach.assert_called_once_with(name="cuatest", create=False, track=False)
        unregister.assert_not_called()
    else:
        attach.assert_called_once_with(name="cuatest", create=False)
        unregister.assert_called_once_with("/cuatest", "shared_memory")


def test_live_observation_can_stay_on_the_original_capture(monkeypatch):
    import asyncio

    from computer_use.client.watch import ensure_observation_frames
    from computer_use.interaction.agent.requests import ObserveDesktop

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "0")
    calls = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            return {"ok": True}

    class Controller:
        transport = Transport()
        _executor = None

    asyncio.run(ensure_observation_frames(Controller(), ObserveDesktop("image", False)))
    assert calls == []


def test_failed_live_stream_leaves_the_original_observation():
    import asyncio

    from computer_use.client.watch import ensure_observation_frames
    from computer_use.interaction.agent.requests import ObserveDesktop

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            raise RuntimeError("frame stream unavailable")

    class Controller:
        transport = Transport()
        _executor = None

    asyncio.run(ensure_observation_frames(Controller(), ObserveDesktop("both", False)))


def test_watch_rejects_an_out_of_range_frame_rate():
    from computer_use.client.watch import watch
    from computer_use.errors import ComputerUseError

    class Controller:
        transport = None
        _executor = None

    with pytest.raises(ComputerUseError):
        import asyncio

        asyncio.run(watch(Controller(), kind="desktop", fps=0))


def test_incomplete_frame_header_is_rejected():
    from computer_use.frames.layout import pack_header, read_header

    header = pack_header(width=2, height=2, stride=8, slots=3, kind="desktop")
    header[20:24] = (1).to_bytes(4, "little")
    with pytest.raises(ValueError, match="incomplete"):
        read_header(header)


def test_watch_closes_the_ring_when_stream_setup_fails(monkeypatch):
    import asyncio

    from computer_use.client import watch as watch_module
    from computer_use.client.watch import watch

    closed = []
    rings = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}
            self.actions = []

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            self.actions.append(params.get("action"))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Controller:
        transport = Transport()
        _executor = None

    original_open = FrameRing.open

    def open_and_track(name):
        ring = original_open(name)
        original_close = ring.close

        def close():
            closed.append(name)
            original_close()

        ring.close = close
        return ring

    def fail_stream(_ring, _stop, **_options):
        raise RuntimeError("stream setup failed")

    monkeypatch.setattr(watch_module.FrameRing, "open", open_and_track)
    monkeypatch.setattr(watch_module, "FrameStream", fail_stream)
    controller = Controller()
    try:
        with pytest.raises(RuntimeError, match="stream setup failed"):
            asyncio.run(watch(controller, kind="desktop"))
        assert closed
        assert controller.transport.actions == ["start", "stop"]
    finally:
        for ring in rings:
            ring.unlink()


def test_watch_rejects_an_out_of_range_region():
    import asyncio

    from computer_use.client.watch import watch
    from computer_use.errors import ComputerUseError

    class Controller:
        transport = None
        _executor = None

    with pytest.raises(ComputerUseError):
        asyncio.run(watch(Controller(), kind="desktop", region=(0, 0, 40000, 10)))


def test_legacy_identical_watches_share_one_start_and_stop_after_last_close():
    import asyncio

    from computer_use.client.watch import stop_watch, watch

    calls = []
    rings = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()

    controller = Controller()

    async def run():
        first = await watch(controller, kind="desktop")
        second = await watch(controller, kind="desktop")
        return first, second

    try:
        first, second = asyncio.run(run())
        actions = [params.get("action") for method, params in calls if method == "frameStream"]
        assert actions == ["start"]
        from computer_use.errors import ComputerUseError

        assert first.latest().changed
        with pytest.raises(ComputerUseError):
            asyncio.run(watch(controller, kind="desktop", region=(0, 0, 1, 1)))
        first.close()
        assert len(calls) == 1
        with pytest.raises(ComputerUseError):
            first.latest()
        assert second.latest().pixels == _pixels(2, 2, 4)
        second.close()
        assert [params["action"] for _, params in calls] == ["start", "stop"]
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_region_stream_is_not_reused_for_desktop_observation():
    import asyncio

    from computer_use.client.watch import ensure_observation_frames, stop_watch, watch
    from computer_use.interaction.agent.requests import ObserveDesktop

    calls = []
    rings = []

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()

    controller = Controller()

    async def run():
        await watch(controller, kind="desktop", region=(0, 0, 2, 2))
        await ensure_observation_frames(controller, ObserveDesktop("image", False))

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert [item["kind"] for item in starts] == ["region"]
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_same_window_keeps_its_live_stream_when_the_title_changes():
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_capture_frames, frame_controller, stop_watch
    from computer_use.native.contracts import Binding

    calls = []
    rings = []
    title = {"value": "新标签页 - Google Chrome"}

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()
        interfaces = SimpleNamespace(
            windows=SimpleNamespace(
                _entries={
                    0: SimpleNamespace(
                        name="chrome",
                        application="application:chrome",
                        identity=SimpleNamespace(window="window:chrome", instance="instance:chrome"),
                        directory={"surfaces": [{"window": "window:chrome", "title": title["value"]}]},
                    )
                }
            )
        )

    controller = Controller()
    target = Binding("session", "instance:chrome", "window:chrome", "surface:chrome")

    async def run():
        with frame_controller(controller):
            await ensure_capture_frames(kind="window", target=target)
            controller.interfaces.windows._entries[0].directory = {
                "surfaces": [{"window": "window:chrome", "title": "颐和园 - Google 搜索 - Google Chrome"}]
            }
            await ensure_capture_frames(kind="window", target=target)

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["title"] == "新标签页 - Google Chrome"
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_window_capture_starts_a_live_stream_from_the_bound_application_directory():
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_capture_frames, frame_controller, stop_watch
    from computer_use.native.contracts import Binding
    from computer_use.native.scopes import WorkingWindow

    calls = []
    rings = []
    owner = object()
    root = Binding("session", "instance:chrome", "window:chrome", "surface:chrome")

    class Transport:
        def __init__(self):
            self.capabilities = {"nativeFrameStreamV1"}

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    class Bindings:
        def __init__(self):
            self._states = SimpleNamespace(
                _items={
                    id(owner): (
                        None,
                        SimpleNamespace(
                            name="chrome",
                            selector="chrome",
                            directory={"surfaces": [{"window": "window:chrome", "title": "新标签页 - Google Chrome"}]},
                            selection=WorkingWindow("application:chrome", "chrome", root),
                        ),
                    )
                }
            )

    class Executor:
        def run(self, callback):
            return asyncio.run(callback())

    class Controller:
        transport = Transport()
        _executor = Executor()
        interfaces = SimpleNamespace(windows=SimpleNamespace(_entries={}))
        bindings = Bindings()

    controller = Controller()

    async def run():
        with frame_controller(controller):
            await ensure_capture_frames(kind="window", target=root)

    try:
        asyncio.run(run())
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["selector"] == "chrome"
        assert starts[0]["title"] == "新标签页 - Google Chrome"
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_observation_frame_stream_serializes_with_protected_foreground_return():
    """Starting live observation frames must hold ScriptObservations._lock so idle foreground cleanup cannot collide."""
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.factory import session_controller
    from computer_use.client.watch import stop_watch
    from computer_use.diagnostics import local_failure
    from computer_use.interaction.agent.observations import ScriptObservations, _script
    from computer_use.interaction.agent.requests import ObserveUI
    from computer_use.interaction.read.views.changes import PostwriteChanges
    from computer_use.native.contracts import Binding
    from regression.test_compat_observation_budget_delivery import Port

    in_flight = False
    rings = []
    collisions = []

    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.capabilities.update({"nativeFrameStreamV1"})

    async def guarded_request(method, params, options=None, **_kw):
        nonlocal in_flight
        if in_flight:
            collisions.append(method)
            raise local_failure("another system call is in progress")
        in_flight = True
        try:
            if method == "frameStream" and params.get("action") == "start":
                await asyncio.sleep(0.05)
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
                return {"name": params["name"], "kind": params["kind"], "width": 2, "height": 2, "fps": 60}
            if method == "frameStream":
                return {"ok": True}
            if method == "finishForegroundReturn":
                return {"cleanup": "complete"}
            return {"ok": True}
        finally:
            in_flight = False

    native.connection.request = guarded_request
    native.connection.capabilities = native.capabilities
    native.connection.platform = "windows"

    class Owner:
        pass

    controller = session_controller(native)
    owner = Owner()
    controller.bindings.register(owner, {"selector": "Code"})
    owner._instance = controller.state(owner)
    controller.pipeline = SimpleNamespace(arun=lambda _req, _ctrl: asyncio.sleep(0, result="observed"))

    class FakeExecutor:
        is_owner = True

        def register_foreground_return(self, _obs):
            pass

        def forget_foreground_return(self, _obs):
            pass

    observations = ScriptObservations(controller, FakeExecutor())

    async def scenario():
        import time

        async def _noop_settle(**_kw):
            return None

        response = SimpleNamespace(release_at=time.monotonic() + 0.01, presentation=False, settle=_noop_settle)
        related = SimpleNamespace(
            original=Binding("session", "instance:code", "window:code", "surface:code"),
            changes=PostwriteChanges(None, response=response),
            window_family_only=False,
        )
        request = ObserveUI(owner=owner, view="both", full=False, menu_path=None)
        pending_req = SimpleNamespace(
            owner=owner,
            intent="key",
            target=None,
            window=None,
            global_input=False,
        )
        from computer_use.session.operations import operation_budget

        with operation_budget():
            observations.defer(
                pending_req,
                native.connection.session_identity,
                {"intent": "key"},
                related,
                lambda: asyncio.sleep(0, result=None),
            )

        async def complete(_outcome, _primary):
            return await controller.transport.request("finishForegroundReturn", {}, {"timeoutMs": 1000})

        observations.protect(SimpleNamespace(seal_impact=lambda: None, on_impact=lambda *_: None), complete)
        token = _script.set(SimpleNamespace(closed=False, queues={controller: observations}))
        try:
            return await controller.run(request)
        finally:
            _script.reset(token)

    try:
        assert asyncio.run(scenario()) == "observed"
        assert collisions == []
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()


def test_action_starts_the_window_stream_before_input(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_action_frames, stop_watch
    from computer_use.native.contracts import Binding

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    calls = []

    class Transport:
        capabilities = {"nativeFrameStreamV1"}  # noqa: RUF012 - local test double
        preview_targets = None

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                return {"name": "cu-action", "kind": "window", "width": 8, "height": 8, "fps": 8}
            return {"ok": True}

    target = Binding("session", "instance:calc", "window:calc", "surface:calc")
    controller = SimpleNamespace(
        transport=Transport(),
        interfaces=SimpleNamespace(
            windows=SimpleNamespace(
                _entries={
                    0: SimpleNamespace(
                        name="计算器",
                        application="application:calc",
                        identity=SimpleNamespace(window="window:calc", instance="instance:calc"),
                        directory={"surfaces": [{"window": "window:calc", "title": "计算器"}]},
                    )
                }
            )
        ),
        bindings=SimpleNamespace(_states=SimpleNamespace(_items={})),
    )
    request = SimpleNamespace(target=target, snapshot=None)
    try:
        asyncio.run(ensure_action_frames(controller, SimpleNamespace(target=target, observe=False)))
        assert calls == []
        asyncio.run(ensure_action_frames(controller, request))
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["title"] == "计算器"
    finally:
        stop_watch(controller)


def test_window_stream_starts_with_the_title_after_navigation(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from computer_use.client.watch import ensure_observation_frames, stop_watch
    from computer_use.interaction.agent.requests import ObserveUI
    from computer_use.native.contracts import Binding
    from computer_use.native.query.directory import SurfaceReadProfile

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    calls = []
    rings = []
    owner = object()
    stale = "booking.com/index.zh-cn.html"
    current = "冰岛的酒店"

    class Transport:
        capabilities = {"nativeFrameStreamV1"}  # noqa: RUF012 - local test double
        preview_targets = None

        async def connect(self):
            return None

        async def request(self, method, params, options=None):
            calls.append((method, dict(params)))
            if params.get("action") == "start":
                ring = FrameRing.create(params["name"], width=2, height=2, kind=params["kind"])
                ring.publish(_pixels(2, 2, 4))
                rings.append(ring)
            return {"ok": True}

    async def scoped_surfaces(application, *, profile, capabilities, root_window=None):
        assert application == "application:chrome"
        assert profile is SurfaceReadProfile.VISUAL
        return {"surfaces": [{"window": "window:booking", "title": current}]}

    controller = SimpleNamespace(
        transport=Transport(),
        reader=SimpleNamespace(directory=SimpleNamespace(scoped_surfaces=scoped_surfaces)),
        state=lambda request_owner: SimpleNamespace(
            name="Google Chrome",
            selector="Google Chrome",
            windows={"1": "window:booking"},
            directory={
                "application": "application:chrome",
                "surfaces": [{"window": "window:booking", "title": stale}],
            },
            selection=SimpleNamespace(root=Binding("session", "instance:chrome", "window:booking", "surface:booking")),
        ),
    )
    try:
        asyncio.run(ensure_observation_frames(controller, ObserveUI(owner, "image", False, None, window=1)))
        starts = [params for method, params in calls if method == "frameStream" and params.get("action") == "start"]
        assert len(starts) == 1
        assert starts[0]["title"] == current
    finally:
        stop_watch(controller)
        for ring in rings:
            ring.unlink()

