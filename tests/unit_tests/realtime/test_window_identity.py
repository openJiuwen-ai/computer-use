# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise foreground and Worker window identity without accessing the desktop."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from computer_use.identity import FrozenRecord
from computer_use.session.window_catalogue import retain_window_identity
from PIL import Image

from computer_use_agent.live.follow import FollowingVision
from computer_use_agent.realtime.metrics import RealtimeMetrics


def _window(ref=3, *, pid=15, number=72, title="Draft"):
    row = FrozenRecord({"app_id": 0, "window_ref": ref, "title": title, "app_is_foreground": True})
    if number is not None:
        retain_window_identity(row, {"pid": pid, "windowId": number})
    return row


class Desktop:
    def __init__(self):
        self.windows = [_window()]
        self.queries = 0
        self.reads = []
        self.next_windows = None
        self.after_read = None

    def list_windows(self, *, app_name):
        assert app_name == "Editor"
        self.queries += 1
        result = SimpleNamespace(windows=self.windows, stop_reasons=())
        if self.next_windows is not None:
            self.windows, self.next_windows = self.next_windows, None
        return result

    def app(self, app_id):
        assert app_id == 0
        return self

    def read(self, *, window, view):
        assert view == "image"
        self.reads.append(window)
        if self.after_read is not None:
            self.windows = self.after_read
        pixels = BytesIO()
        Image.new("RGB", (20, 12), "green").save(pixels, "PNG")
        return SimpleNamespace(screenshot=pixels.getvalue())


def _initial(desktop):
    return FollowingVision(desktop, 1, RealtimeMetrics(), "Editor", "Draft", front_window=72, front_pid=15)


def test_mic_pin_does_not_capture_and_speech_revalidates_the_same_renamed_window():
    async def run():
        desktop = Desktop()
        desktop.windows.insert(0, _window(2, number=91))
        vision = _initial(desktop)
        await vision.pin()
        assert desktop.queries and not desktop.reads
        desktop.windows = [_window(2, number=91), _window(title="Renamed")]
        first = await vision.sampler.sample(force=True)
        assert first.binding == (0, 3)
        assert desktop.reads == [3]

    asyncio.run(run())


@pytest.mark.parametrize("replacement", [_window(pid=99), _window(number=91), _window(number=None)])
def test_replacement_or_unverifiable_window_at_speech_start_never_uses_a_matching_title(replacement):
    async def run():
        desktop = Desktop()
        vision = _initial(desktop)
        await vision.pin()
        desktop.windows = [replacement]
        assert await vision.sampler.sample(force=True) is None
        assert not desktop.reads and desktop.queries <= 4

    asyncio.run(run())


def test_transient_missing_pin_can_recover_at_speech_without_switching():
    async def run():
        desktop = Desktop()
        desktop.windows = []
        vision = _initial(desktop)
        await vision.pin()
        assert not desktop.reads
        desktop.next_windows = [_window(1, number=91), _window(title=None)]
        first = await vision.sampler.sample(force=True)
        assert first.binding == (0, 3)
        assert desktop.reads == [3] and desktop.queries <= 5

    asyncio.run(run())


def test_unbound_foreground_retries_are_bounded_and_a_later_worker_target_can_recover():
    async def run():
        desktop = Desktop()
        desktop.windows = []
        vision = _initial(desktop)
        await vision.pin()
        assert await vision.sampler.sample(force=True) is None
        assert 0 < desktop.queries <= 4
        desktop.windows = [_window()]
        assert await vision.sampler.sample(force=True) is None
        assert not desktop.reads
        vision.follow({"observedWindow": {"app": "Editor", "title": "Draft", "appId": 8, "windowRef": 9}})
        assert (await vision.sampler.sample(force=True)).binding == (0, 3)

    asyncio.run(run())


def test_panel_failure_is_authoritative_even_with_old_window_metadata():
    async def run():
        desktop = Desktop()
        metrics = RealtimeMetrics()
        vision = FollowingVision(desktop, 1, metrics, "Editor", "Draft", front_failure="foreground_changed")
        await vision.pin(capture_initial=True)
        assert await vision.sampler.sample(force=True) is None
        assert metrics.last_vision_error == "foreground_changed"
        assert desktop.queries == 0 and not desktop.reads

    asyncio.run(run())


def test_verified_worker_identity_disambiguates_duplicate_titles_and_detects_replacement_during_capture():
    async def run():
        desktop = Desktop()
        desktop.windows.insert(0, _window(1, number=91))
        vision = FollowingVision(desktop, 1, RealtimeMetrics(), "", "")
        target = {
            "app": "Editor",
            "title": "AX title",
            "catalogueTitle": "",
            "appId": 19,
            "windowRef": 56,
            "nativeIdentity": {"pid": 15, "windowId": 72},
        }
        vision.follow({"observedWindow": target})
        first = await vision.capture()
        assert first.binding == (0, 3)
        desktop.after_read = [_window(number=99)]
        assert await vision.capture() is None
        assert desktop.reads == [3, 3]
        desktop.after_read = None
        desktop.windows = [_window(title=None)]
        vision.follow({"observedWindow": {k: v for k, v in target.items() if k != "nativeIdentity"}})
        assert (await vision.capture()).binding == (0, 3)
        assert desktop.reads == [3, 3, 3]

    asyncio.run(run())


def test_stream_pins_without_opening_and_checks_freshness_without_polling_read():
    from computer_use_agent.live.vision import FrameSampler, WindowSource

    class Stream:
        closed = False

        def checkpoint(self):
            return "post-action"

        def latest(self, *, timeout, confirmed_after=None):
            assert timeout > 0
            calls.append(confirmed_after)
            return SimpleNamespace(
                pid=15,
                window_id=72,
                frame_id="stream:1",
                captured_at=1000000000.0,
                confirmed_monotonic=12.5,
                width=8,
                height=8,
                render=lambda spec: SimpleNamespace(
                    data=b"preview", size=(8, 8), source_size=(8, 8), content_version="stream:1"
                ),
            )

        def close(self):
            self.closed = True

    async def run():
        desktop = Desktop()
        stream = Stream()
        desktop.watch = lambda **kwargs: calls.append(kwargs) or stream
        source = WindowSource(desktop, "Editor", "Draft")
        sampler = FrameSampler(source, 2)
        await source.pin()
        assert not calls and not desktop.reads
        first = await sampler.sample(force=True)
        assert first.jpeg == b"preview" and first.captured_at == 12.5
        assert await sampler.sample(final=True) is None
        await source.close()
        assert not desktop.reads and stream.closed
        assert calls == [{"window": 3, "fps": 5, "require_exact": True}, None, "post-action"]

    calls = []
    asyncio.run(run())


def test_no_fallback_to_read_if_sharing_was_revoked():
    from computer_use_agent.live.vision import WindowSource

    desktop = Desktop()

    def denied(**kwargs):
        raise PermissionError("sharing stopped")

    desktop.watch = denied
    with pytest.raises(PermissionError):
        asyncio.run(WindowSource(desktop, "Editor", "Draft").capture())
    assert not desktop.reads


def test_late_delivery_callback_cannot_advance_the_new_targets_cursor():
    async def run():
        desktop = Desktop()
        vision = _initial(desktop)
        first = await vision.sampler.sample(force=True)
        vision.follow({"observedWindow": None})
        vision.sent(first)
        assert vision.sampler.cursor.delivered is None
        assert vision.sampler.cursor.staged is None
        await vision.close()

    asyncio.run(run())


def test_same_title_replacement_is_rejected_before_a_timeout_fallback():
    from computer_use.diagnostics import local_failure

    from computer_use_agent.live.vision import WindowSource

    async def run():
        desktop = Desktop()

        def watch(**kwargs):
            desktop.windows = [_window(number=98)]
            raise local_failure("no pixels", "observation_unavailable")

        desktop.watch = watch
        source = WindowSource(desktop, "Editor", "Draft", native_identity=(15, 72))
        with pytest.raises(RuntimeError, match="replaced"):
            await source.capture()
        assert desktop.reads == []

    asyncio.run(run())


def test_dispatch_guard_checks_geometry_without_encoding_a_model_image():
    from unittest.mock import Mock

    from computer_use_agent.live.vision import WindowSource

    async def run():
        desktop = Desktop()
        pixels = Mock(pid=15, window_id=72, width=8, height=8, captured_at=12.5)
        pixels.render.return_value = SimpleNamespace(
            data=b"preview", size=(8, 8), source_size=(8, 8), content_version="stream:1"
        )
        stream = Mock()
        stream.latest.return_value = pixels
        desktop.watch = Mock(return_value=stream)
        source = WindowSource(desktop, "Editor", "Draft")
        reference = await source.capture()
        await source.check_target(reference)
        pixels.render.assert_called_once()
        pixels.width = 9
        with pytest.raises(RuntimeError, match="size"):
            await source.check_target(reference)
        await source.close()
        stream.close.assert_called_once()

    asyncio.run(run())


def test_stream_timeout_uses_the_source_screenshot_without_presentation_margins():
    from computer_use.diagnostics import local_failure

    from computer_use_agent.live.vision import WindowSource

    async def run():
        desktop = Desktop()
        read = desktop.read

        def timeout(**kwargs):
            raise local_failure("frame not ready", "observation_unavailable")

        def fallback(**kwargs):
            pixels = read(**kwargs).screenshot
            return SimpleNamespace(source_screenshot=pixels, screenshot=b"scaled presentation with rulers")

        desktop.watch = timeout
        desktop.read = fallback
        source = WindowSource(desktop, "Editor", "Draft", native_identity=(15, 72))
        frame = await source.capture(final=True)
        assert frame.source_size == (20, 12)
        assert desktop.reads == [3]

    asyncio.run(run())


@pytest.mark.parametrize("stream_first", [True, False])
def test_retina_and_fallback_compare_window_geometry_instead_of_pixel_grids(stream_first):
    from unittest.mock import Mock

    from computer_use.diagnostics import local_failure
    from computer_use.frames import Frame

    from computer_use_agent.live.vision import WindowSource

    def frame(width):
        return Frame(
            "ring:1", 1, 1, True, "window", 72, 15, width, 24, (0, 0), (2, 2), (),
            b"\0\0\xff\xff" * width * 24,
        )

    async def run():
        desktop = Desktop()
        stream = Mock()
        slow = local_failure("late", "observation_unavailable")
        pair = (frame(40), slow) if stream_first else (slow, frame(40))
        stream.latest.side_effect = [*pair, frame(42)]
        desktop.watch = Mock(return_value=stream)
        source = WindowSource(desktop, "Editor", "Draft")
        reference = await source.capture()
        assert reference.source_size == ((40, 24) if stream_first else (20, 12))
        await source.check_target(reference)
        with pytest.raises(RuntimeError, match="size"):
            await source.check_target(reference)
        await source.close()

    asyncio.run(run())
