# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A retail device can support the video provider but reject the unsigned still-frame extension."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use_harmonyos.device import Device


def test_retail_display_reads_and_visible_preview_share_one_stream_no_screenshot(monkeypatch):
    async def check():
        device = Device("test", "hdc", False, False)
        device.session = "session"
        device.shell = AsyncMock(return_value="unavailable\n")
        mirror = AsyncMock()
        mirror.read.side_effect = [b"first", b"fresh"]
        device.frames.mirror = mirror
        device.frames.watching = True
        assert await device.frames.read() == b"first"
        assert await device.frames.read() == b"fresh"
        device.shell.assert_not_called()
        mirror.close.assert_not_called()
        await device.shutdown()
        mirror.close.assert_awaited_once()

    monkeypatch.delenv("CUA_HARMONYOS_CAPTURE", raising=False)
    asyncio.run(check())


def test_retail_failure_closes_video_and_retains_a_working_single_frame_route():
    async def check():
        device = Device("test", "hdc", False, False)
        device.session = "session"
        mirror = AsyncMock()
        mirror.read.side_effect = OSError("transport stopped")
        device.frames.mirror = mirror
        device.frames.capture_still = AsyncMock(return_value=b"still")
        assert await device.frames.read() == b"still"
        mirror.close.assert_awaited_once()
        device.frames.capture_still.assert_awaited_once()

    asyncio.run(check())


def test_cancelled_mirror_releases_resources_without_switching_to_screenshot():
    async def check():
        device = Device("test", "hdc", False, False)
        mirror = AsyncMock()
        mirror.read.side_effect = asyncio.CancelledError
        device.frames.mirror = mirror
        device.frames.capture_still = AsyncMock()
        with pytest.raises(asyncio.CancelledError):
            await device.frames.read()
        mirror.close.assert_awaited_once()
        device.frames.capture_still.assert_not_called()

    asyncio.run(check())


def test_a_frame_failure_does_not_start_a_system_screenshot():
    async def check():
        device = Device("test", "hdc", False, False)
        device.session = "session"
        device.shell = AsyncMock(return_value="unavailable\n")
        mirror = AsyncMock()
        mirror.read.side_effect = OSError("decoded no frame")
        device.frames.mirror = mirror
        with pytest.raises(ComputerUseError, match="UITest"):
            await device.frames.read()
        mirror.close.assert_awaited_once()
        assert not any("screenCap" in cmd.args[1] for cmd in device.shell.await_args_list)

    asyncio.run(check())


def test_invalid_frame_encoding_reports_an_observation_error():
    device = Device("test", "hdc", False, False)
    device.frames.mirror = None
    device.shell = AsyncMock(return_value="invalid!")
    with pytest.raises(ComputerUseError, match="Invalid HarmonyOS frame transfer") as error:
        asyncio.run(device.frames.read())
    assert error.value.code == "observation_incomplete"
    device.shell.assert_awaited_once()


def test_stalled_preview_reopens_once_before_reading_a_fresh_frame(monkeypatch):
    from computer_use_harmonyos.mirror import VideoMirror

    stream = VideoMirror(Device("test", "hdc", False, False), None, None)
    stream.tasks = [object()]
    stream.close = AsyncMock()
    reopen = AsyncMock()
    monkeypatch.setattr(stream, "_open", reopen)
    monkeypatch.setattr(stream, "_next", AsyncMock(side_effect=[TimeoutError(), b"fresh"]))
    assert asyncio.run(stream.read()) == b"fresh"
    stream.close.assert_awaited_once()
    reopen.assert_awaited_once()


def test_independent_image_request_does_not_keep_mirroring():
    async def check():
        device = Device("test", "hdc", False, False)
        mirror = AsyncMock()
        mirror.read.return_value = b"image"
        device.frames.mirror = mirror
        assert await device.frames.read() == b"image"
        mirror.close.assert_awaited_once()

    asyncio.run(check())


def test_video_rejects_an_existing_session_without_stopping_it(tmp_path, monkeypatch):
    from computer_use_harmonyos import mirror

    async def check():
        device = Device("test", "hdc", False, False)
        device.hdc.run_hdc = AsyncMock()
        device.shell = AsyncMock(return_value="11 uitest start-daemon singleness --extension-name other.z.so")
        lib = tmp_path / "library"
        lib.write_bytes(b"test")
        monkeypatch.setattr(mirror, "LIBRARY_SHA256", mirror.hashlib.sha256(b"test").hexdigest())
        client = mirror.VideoMirror(device, lib, "ffmpeg")
        with pytest.raises(OSError, match="already active"):
            await client.read()
        await client.close()
        device.hdc.run_hdc.assert_not_called()
        assert device.shell.await_count == 1

    pytest.importorskip("grpc")
    pytest.importorskip("google.protobuf")
    asyncio.run(check())


def test_video_decoder_reads_complete_frame_boundaries():
    import io

    from computer_use_harmonyos.mirror import _png
    from PIL import Image

    async def check():
        buffer = io.BytesIO()
        Image.new("RGB", (20, 40)).save(buffer, "PNG")
        data = buffer.getvalue()
        reader = asyncio.StreamReader()
        reader.feed_data(data + data + data[:-1])
        reader.feed_eof()
        assert await _png(reader) == data
        assert await _png(reader) == data
        with pytest.raises(EOFError):
            await _png(reader)

    asyncio.run(check())


def test_video_cancellation_during_start_releases_only_its_forward(tmp_path, monkeypatch):
    from computer_use_harmonyos import mirror

    async def check():
        device = Device("test", "hdc", False, False)
        lib = tmp_path / "library"
        lib.write_bytes(b"test")
        monkeypatch.setattr(mirror, "LIBRARY_SHA256", mirror.hashlib.sha256(b"test").hexdigest())
        device.shell = AsyncMock(side_effect=["", asyncio.CancelledError()])
        device.hdc.run_hdc = AsyncMock(return_value=b"Forwardport result:OK")
        device.hdc.remove_temporary = AsyncMock()
        device.hdc.shell = AsyncMock(return_value="")
        client = mirror.VideoMirror(device, lib, "ffmpeg")
        device.frames.mirror = client
        with pytest.raises(asyncio.CancelledError):
            await device.frames.read()
        device.hdc.remove_temporary.assert_awaited_once()
        commands = {call.args[0]: call for call in device.hdc.run_hdc.await_args_list}
        assert commands["mirrorRelease"].args[3:] == commands["mirrorForward"].args[2:]
        assert commands["mirrorRelease"].kwargs["cleanup"]

    pytest.importorskip("grpc")
    pytest.importorskip("google.protobuf")
    asyncio.run(check())


def test_retail_library_matches_working_image_and_reaps_only_our_process(monkeypatch):
    from computer_use_harmonyos import mirror

    assert "unix_6.8-" in mirror.LIBRARY_NAME
    assert mirror.LIBRARY_SHA256 == "05ba3a6893bf518ff7e01ef6dc9ca96a325db2374e36dce80ff22eb179fbc458"

    async def check():
        device = Device("test", "hdc", False, False)
        device.hdc.shell = AsyncMock(return_value="")
        client = mirror.VideoMirror(device, None, None)
        client.name = "cua_" + "a" * 32 + ".z.so"
        client.pid = "789"
        await client.close()
        call = device.hdc.shell.await_args
        assert call.kwargs["cleanup"]
        script = call.args[1]
        assert "cua_" + "a" * 32 + ".z.so" in script and "789" in script and "kill -TERM 789" in script
        assert "killall" not in script

    asyncio.run(check())
