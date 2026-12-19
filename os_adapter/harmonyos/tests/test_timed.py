# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Timed mobile input is planned completely before the UITest extension starts."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use_harmonyos import timed
from computer_use_harmonyos.hdc import Hdc


def touch(kind, at, x=None):
    event = {"kind": kind, "at": at}
    if x is not None:
        event["point"] = (x, 240)
    return event


def test_stationary_motion_before_release_has_real_stationary_samples():
    track = [touch("down", 0, 200), touch("move", 140, 50), touch("hold", 260), touch("up", 260)]
    events = list(timed.single_events(track))
    assert events[0] == (0, 1, 200, 240)
    assert events[-1] == (260, 3, 50, 240)
    assert any(at >= 240 and kind == 2 and x == 50 for at, kind, x, _ in events)


def test_waiting_finger_stays_at_initial_point_until_its_first_move():
    left = [touch("down", 0, 80), touch("hold", 250), touch("move", 350, 520), touch("up", 350)]
    right = [touch("down", 0, 930), touch("move", 350, 950), touch("up", 350)]
    events = list(timed.matrix_events([left, right]))
    now = 0
    for i in range(0, len(events), 2):
        if now <= 250:
            assert events[i][2] == 80
        now += events[i][0] + events[i + 1][0]
    assert now == 350 and events[-2][2] == 520 and events[-1][2] == 950


def test_non_overlapping_contacts_are_serializable_in_one_program():
    left = [touch("down", 0, 80), touch("up", 50)]
    right = [touch("down", 210, 76), touch("up", 340)]
    data = timed.encode_tracks([right, left])
    assert data.index(b"0 1 80 240") < data.index(b"210 1 76 240")
    assert b"340 3 76 240" in data


def test_partial_overlap_without_independent_touch_support_refused_before_upload():
    left = [touch("down", 0, 80), touch("up", 310)]
    right = [touch("down", 210, 76), touch("up", 340)]
    with pytest.raises(ComputerUseError) as err:
        timed.encode_tracks([left, right])
    assert err.value.code == "unsupported_operation" and err.value.effect == "none"


@pytest.mark.parametrize("reply, effect", [("partial", "partial"), ("refused", "none"), ("", "possible")])
def test_disposition_and_removal_even_when_no_confirmed_lift(monkeypatch, reply, effect):
    # Pin the inline transfer here. The bulk tests below cover its extra
    # staging file independently of which cross-compiler built the module.
    monkeypatch.setattr(timed, "touch_extension", lambda: b"small")
    bridge = Hdc("dummy", "hdc")
    bridge.remove_temporary = AsyncMock()
    inputs = SimpleNamespace(
        device=SimpleNamespace(shell=AsyncMock(), hdc=bridge), steps=[], send_guarded=AsyncMock(return_value=reply)
    )
    with pytest.raises(ComputerUseError) as err:
        asyncio.run(
            timed.execute(inputs, SimpleNamespace(bundle="test"), (), [[touch("down", 0, 50), touch("up", 80)]])
        )
    assert err.value.effect == effect
    assert bridge.retired == (effect == "possible")
    assert inputs.send_guarded.await_count == bridge.remove_temporary.await_count == 1


def test_separate_multi_finger_phases_compile_before_any_dispatch():
    first = [touch("down", 100, 50), touch("up", 200), touch("down", 310, 40), touch("up", 440)]
    second = [touch("down", 100, 150), touch("up", 200), touch("down", 310, 190), touch("up", 440)]
    data = timed.encode_tracks([first, second])
    assert data.index(b"100 2 ") < data.index(b"310 2 ")
    second[-1]["at"] = 490
    with pytest.raises(ComputerUseError) as caught:
        timed.encode_tracks([first, second])
    assert caught.value.effect == "none"


def test_large_program_keeps_bulk_coordinates_out_of_hdc_command(monkeypatch):
    bridge = Hdc("dummy", "hdc")
    bridge.run_hdc = AsyncMock(return_value=b"")
    bridge.remove_temporary = AsyncMock()
    device = SimpleNamespace(shell=AsyncMock(), hdc=bridge)
    inputs = SimpleNamespace(device=device, steps=[], send_guarded=AsyncMock(return_value="complete"))
    track = [touch("down", 0, 50), touch("move", 8900, 1200), touch("move", 17000, 40), touch("up", 17000)]
    asyncio.run(timed.execute(inputs, SimpleNamespace(bundle="test"), (), [track]))
    assert len(device.shell.await_args.args[1]) < 16384
    assert inputs.send_guarded.await_count == 1 and inputs.steps == ["gesture"]
    assert bridge.remove_temporary.await_count


def test_new_device_program_larger_than_hdc_argument_limit_still_runs(monkeypatch):
    bridge = Hdc("dummy", "hdc")
    bridge.run_hdc = AsyncMock(return_value=b"")
    bridge.remove_temporary = AsyncMock()
    device = SimpleNamespace(shell=AsyncMock(), hdc=bridge)
    inputs = SimpleNamespace(device=device, steps=[], send_guarded=AsyncMock(return_value="complete"))
    monkeypatch.setattr(timed, "touch_extension", lambda: b"x" * 16000)
    track = [touch("down", 0, 50), touch("hold", 540), touch("up", 540)]
    asyncio.run(timed.execute(inputs, SimpleNamespace(bundle="test"), (), [track]))
    assert len(device.shell.await_args.args[1]) < 16000
    assert bridge.run_hdc.await_count == 1 and inputs.steps == ["gesture"]
    assert [call.args[0] for call in bridge.remove_temporary.await_args_list] == ["removeTouch", "removeTouch"]
    assert bridge.remove_temporary.await_args_list[0].args[1].endswith(".dat")
    assert bridge.remove_temporary.await_args_list[1].args[1].endswith(".touch")


def test_short_strokes_do_not_need_a_file_transfer_on_devices_with_gzip():
    import base64
    import gzip
    import re

    bridge = Hdc("dummy", "hdc")
    bridge.run_hdc = AsyncMock(return_value=b"")
    bridge.remove_temporary = AsyncMock()
    device = SimpleNamespace(shell=AsyncMock(), hdc=bridge, gzip=True)
    inputs = SimpleNamespace(device=device, steps=[], send_guarded=AsyncMock(return_value="complete"))
    track = [touch("down", 0, 50), touch("move", 120, 75), touch("move", 240, 80), touch("up", 240)]
    asyncio.run(timed.execute(inputs, SimpleNamespace(bundle="test"), (), [track]))
    assert bridge.run_hdc.await_count == 0
    command = device.shell.await_args.args[1]
    assert len(command) < 16000
    match = re.search(r"echo (\S+) \| base64 -d \| gzip -dc", command)
    assert match and gzip.decompress(base64.b64decode(match[1])) == timed.touch_extension()


def test_later_move_interpolates_between_the_updated_start_and_fixed_image_endpoint():
    node = SimpleNamespace(attrs={"accessibilityId": "37"}, center=(35, 240), slot=False)
    track = [
        dict(touch("down", 200, 35), node=node),
        touch("hold", 320),
        dict(touch("move", 360, 235), image=True),
        touch("up", 360),
    ]
    program = timed.encode_tracks([track]).decode().splitlines()
    assert "37 35 240 0" in program
    assert "340 2 135 240 1 0 5000" in program
    assert "360 3 235 240 0 0 0" in program
