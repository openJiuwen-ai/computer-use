# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows WGC confirmations keep the V1 stream owner and use compositor QPC timestamps."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from computer_use.client.watch import stop_watch, watch
from computer_use.errors import ComputerUseError
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.realtime_interface.desktop import Screen


@pytest.fixture
def desktop(monkeypatch):
    writer = FrameRing.create(new_ring_name(), width=2, height=1, kind="desktop")
    pixels = bytes(range(8))
    writer.publish(pixels, captured_ns=10_000_000_000, confirmed_monotonic_ns=1)
    commands = []

    async def request(method, params, _options):
        assert method == "frameStream"
        commands.append(params)
        if params["action"] == "confirm":
            assert params["subscription"] == writer.name
            writer.publish(
                pixels, previous=pixels, captured_ns=13_000_000_000, confirmed_monotonic_ns=int(params["checkpoint"])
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
        yield owner, commands
    finally:
        stop_watch(owner)
        writer.unlink()


def test_static_desktop_requests_a_fresh_frame_without_restarting(desktop):
    owner, commands = desktop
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


def test_qpc_checkpoint_on_both_desktop_readers_and_no_false_confirmation(desktop):
    owner, commands = desktop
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
    owner, _ = desktop
    if region is None:
        owner.transport.capabilities.remove("nativeDesktopFrameQpcV1")
    stream = asyncio.run(watch(owner, kind="desktop", region=region))
    assert stream.latest().confirmed_monotonic_ns is None
    with pytest.raises(ComputerUseError, match="confirm"):
        stream.checkpoint()
