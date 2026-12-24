# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise foreground and Worker window identity without accessing the desktop."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from computer_use.identity import FrozenRecord
from computer_use.session.window_catalogue import retain_window_identity
from PIL import Image

from computer_use_agent.realtime.follow import FollowingVision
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
