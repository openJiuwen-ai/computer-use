# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows WGC confirmations keep the V1 stream owner and use compositor QPC timestamps."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from computer_use.client.watch import stop_watch, watch
from computer_use.errors import ComputerUseError
from computer_use.frames import ring
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream
from computer_use.protocol.session import failure_error
from computer_use.realtime_interface import desktop as interface
from computer_use.realtime_interface.desktop import Screen


@pytest.fixture
def desktop(monkeypatch):
    writer = FrameRing.create(new_ring_name(), width=2, height=1, kind="desktop")
    pixels = bytes(range(8))
    writer.publish(pixels, captured_ns=10_000_000_000, confirmed_monotonic_ns=1)
    commands = []
    samples = []

    async def request(method, params, _options):
        assert method == "frameStream"
        commands.append(params)
        if params["action"] == "confirm":
            assert params["subscription"] == writer.name
            sample = samples.pop(0) if samples else "fresh"
            if sample == "missing":
                return {"confirmed": True}  # A reply alone cannot confirm a frame.
            checkpoint = int(params["checkpoint"])
            writer.publish(
                pixels, previous=pixels, captured_ns=13_000_000_000,
                confirmed_monotonic_ns=checkpoint - 1 if sample == "stale" else checkpoint,
            )
            return {"confirmed": False}  # Only the ring supplies the actual evidence.
        return {"name": writer.name}

    owner = SimpleNamespace(
        transport=SimpleNamespace(
            platform="windows", request=request, capabilities={"nativeFrameStreamV1", "nativeDesktopFrameQpcV1"}
        ),
        _executor=SimpleNamespace(run=lambda fn: asyncio.run(fn())),
    )
    # The mock service owns one existing ring for this subscription.
    monkeypatch.setattr("computer_use.client.watch.new_ring_name", lambda: writer.name)
    try:
        yield owner, commands, samples
    finally:
        stop_watch(owner)
        writer.unlink()


def test_static_desktop_requests_a_fresh_frame_without_restarting(desktop):
    owner, commands, _ = desktop
    camera = SimpleNamespace(watch=lambda fps: asyncio.run(watch(owner, kind="desktop", fps=fps)))
    screen = Screen(camera, 200)
    try:
        old = screen.read(0)
        new = screen.read(12)
        assert new.frame.frame_id == old.frame.frame_id
        assert new.jpeg is old.jpeg
        assert new.frame.captured_at == 10 and new.frame.confirmed_at == 13
        assert [item["action"] for item in commands] == ["start", "confirm"]
    finally:
        screen.close()


@pytest.mark.parametrize("first_sample", ["missing", "stale"])
def test_desktop_recovers_a_missed_confirmation_in_the_same_wait(desktop, first_sample):
    owner, commands, samples = desktop
    samples.append(first_sample)
    with asyncio.run(watch(owner, kind="desktop", fps=1)) as stream:
        old = stream.latest()
        mark = stream.checkpoint()
        new = stream.latest(confirmed_after=mark, timeout=0.5)
        assert new.confirmed_monotonic_ns == mark
        assert new.frame_id == old.frame_id and not new.changed
        assert [command["action"] for command in commands] == ["start", "confirm", "confirm"]
        assert commands[1] == commands[2]


@pytest.mark.parametrize(("timeout", "expected"), [(0.10, 1), (0.50, 2)])
def test_missing_desktop_sample_is_bounded_by_the_original_wait(desktop, monkeypatch, timeout, expected):
    owner, commands, samples = desktop
    samples.extend(["missing", "missing"])
    start = now = time.monotonic()

    def sleep(delay):
        nonlocal now
        now += delay

    monkeypatch.setattr("computer_use.frames.stream.time", SimpleNamespace(monotonic=lambda: now, sleep=sleep))
    with asyncio.run(watch(owner, kind="desktop")) as stream:
        with pytest.raises(ComputerUseError, match="confirm"):
            stream.latest(confirmed_after=stream.checkpoint(), timeout=timeout)
        assert now - start == pytest.approx(timeout)
        assert [command["action"] for command in commands] == ["start"] + ["confirm"] * expected


def test_qpc_checkpoint_on_both_desktop_readers_and_no_false_confirmation(desktop):
    owner, commands, _ = desktop
    for _ in range(2):
        stream = asyncio.run(watch(owner, kind="desktop"))
        before = time.perf_counter_ns()
        mark = stream.checkpoint()
        assert before <= mark <= time.perf_counter_ns()
        with pytest.raises(ComputerUseError, match="confirm"):
            stream.latest(confirmed_after=mark, timeout=0)
    assert [item["action"] for item in commands] == ["start"]


@pytest.mark.parametrize("region", [None, (0, 0, 2, 1)])
def test_legacy_windows_ring_keeps_original_contract(desktop, region):
    owner, _, _ = desktop
    if region is None:
        owner.transport.capabilities.remove("nativeDesktopFrameQpcV1")
    stream = asyncio.run(watch(owner, kind="desktop", region=region))
    assert stream.latest().confirmed_monotonic_ns is None
    with pytest.raises(ComputerUseError, match="confirm"):
        stream.checkpoint()


@pytest.fixture
def wgc(monkeypatch):
    writer = FrameRing.create(new_ring_name(), width=2, height=1, kind="desktop")
    writer.publish(b"A" * 8, captured_ns=10_000_000_000, confirmed_monotonic_ns=100)
    clock = SimpleNamespace(now=0.0, tick=lambda: None)

    def sleep(delay):
        clock.now += delay
        clock.tick()

    timer = SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep)
    monkeypatch.setattr(interface, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(interface, "time", timer)
    monkeypatch.setattr("computer_use.frames.stream.time", timer)
    monkeypatch.setattr("computer_use.frames.stream.frame_clock_ns", lambda: 150)
    try:
        yield writer, clock
    finally:
        writer.unlink()


def test_screen_accepts_in_flight_confirmation_without_copying_the_stale_slot(wgc, monkeypatch):
    writer, clock = wgc
    copied = []
    read_slot = ring.read_slot

    def read(*args):
        copied.append(args[1]["confirmed_ns"])
        return read_slot(*args)

    def confirm(mark, _deadline):
        writer.publish(b"C" * 8, captured_ns=13_000_000_000, confirmed_monotonic_ns=mark)

    stream = FrameStream(FrameRing.open(writer.name), lambda: None, confirm=confirm)
    screen = Screen(SimpleNamespace(watch=lambda fps: stream), 200)
    try:
        screen.read(0)
        monkeypatch.setattr(ring, "read_slot", read)
        writer.publish(b"B" * 8, captured_ns=11_000_000_000, confirmed_monotonic_ns=110)
        # WGC sampled at the UIA floor but readback completes after the reader checks the ring.
        clock.tick = lambda: writer.publish(
            b"B" * 8, previous=b"B" * 8, captured_ns=12_000_000_000, confirmed_monotonic_ns=120
        )
        frame = screen.read(12).frame
        assert copied == [12_000_000_000]
        assert frame.frame_id.endswith(":2") and frame.changed
        assert frame.captured_at == 11 and frame.confirmed_at == 12
        assert frame.confirmed_monotonic_ns == 120 < frame.read_started_monotonic_ns
        assert clock.now < 0.025
    finally:
        screen.close()


@pytest.mark.parametrize("code,fresh", [
    ("observation_unavailable", True), ("stale_target", True), ("execution_failed", True), ("execution_failed", False),
])
def test_screen_recovers_failed_confirmation_on_original_display(wgc, code, fresh):
    writer, _ = wgc
    starts = []

    def confirm(_mark, _deadline):
        # The public exception has already passed through the native protocol decoder.
        raise failure_error("frameStream", {
            "code": code, "target": "request", "effect": "none", "detail": "frame stream ended",
        })

    def watch_display(display, _fps):
        starts.append(display)
        if len(starts) == 2 and fresh:
            writer.publish(b"B" * 8, captured_ns=13_000_000_000, confirmed_monotonic_ns=200)
        return FrameStream(FrameRing.open(writer.name), lambda: None, confirm=confirm)

    screen = Screen(SimpleNamespace(_watch_display=watch_display), 200)
    screen.display = {"id": "display-2"}
    try:
        screen.read(0)
        if fresh:
            assert screen.read(12).frame.confirmed_at == 13
        else:
            with pytest.raises(RuntimeError, match="required at least"):
                screen.read(12)
        assert starts == ["display-2", "display-2"]
    finally:
        screen.close()


@pytest.mark.parametrize("code,effect", [("permission_required", "none"), ("execution_failed", "possible")])
def test_failed_confirmation_does_not_mask_denial_or_uncertain_effect(wgc, code, effect):
    writer, _ = wgc
    error = failure_error("frameStream", {
        "code": code, "target": "request", "effect": effect, "detail": "not a stream loss",
    })

    def confirm(_mark, _deadline):
        raise error

    stream = FrameStream(FrameRing.open(writer.name), lambda: None, confirm=confirm)
    screen = Screen(SimpleNamespace(watch=lambda fps: stream), 200)
    try:
        screen.read(0)
        with pytest.raises(ComputerUseError) as caught:
            screen.read(12)
        assert caught.value is error
    finally:
        screen.close()


def test_screen_stale_utc_retries_in_one_budget_then_reopens_once(wgc):
    writer, clock = wgc
    requests = []
    starts = []

    def confirm(mark, deadline):
        requests.append((mark, deadline))
        writer.publish(b"A" * 8, previous=b"A" * 8, captured_ns=11_000_000_000, confirmed_monotonic_ns=mark)
        return 0.120

    def watch_desktop(*, fps):
        starts.append(clock.now)
        if len(starts) == 2:
            writer.publish(b"B" * 8, captured_ns=13_000_000_000, confirmed_monotonic_ns=200)
        return FrameStream(FrameRing.open(writer.name), lambda: None, confirm=confirm)

    screen = Screen(SimpleNamespace(watch=watch_desktop), 200)
    try:
        screen.read(0)
        assert screen.read(12).frame.confirmed_at == 13
        assert starts == [0, 0.25]
        assert requests == [(150, 0.25), (150, 0.25)]
    finally:
        screen.close()


@pytest.mark.parametrize("platform,timed", [("darwin", True), ("win32", False)])
def test_other_screens_retain_checkpoint_or_legacy_polling(wgc, monkeypatch, platform, timed):
    writer, clock = wgc
    monkeypatch.setattr(interface, "sys", SimpleNamespace(platform=platform))

    def confirm(mark, _deadline):
        assert timed
        writer.publish(b"C" * 8, captured_ns=13_000_000_000, confirmed_monotonic_ns=mark)

    stream = FrameStream(FrameRing.open(writer.name), lambda: None, confirm=confirm, monotonic=timed)
    screen = Screen(SimpleNamespace(watch=lambda fps: stream), 200)
    try:
        screen.read(0)
        clock.tick = lambda: writer.publish(b"B" * 8, captured_ns=12_000_000_000, confirmed_monotonic_ns=120)
        frame = screen.read(12).frame
        assert frame.confirmed_at == (13 if timed else 12)
        assert frame.confirmed_monotonic_ns == (150 if timed else None)
    finally:
        screen.close()


def test_named_display_survives_desktop_start_and_release(desktop):
    owner, commands, _ = desktop
    name = r"\\.\DISPLAY2"
    stream = asyncio.run(watch(owner, kind="desktop", display=name))
    try:
        assert commands[0]["displayId"] == name
        assert commands[0]["kind"] == "desktop"
        assert "selector" not in commands[0]
    finally:
        stream.close()
