# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Capture the default Windows microphone as 16 kHz mono PCM."""

from __future__ import annotations

import asyncio
from array import array
from collections.abc import AsyncIterator

RATE = 16_000
BLOCK = 1_600  # 100 ms at 16 kHz
_BACKOFF = (0.15, 0.4, 0.9)


class MicrophoneError(RuntimeError):
    pass


class _Resampler:
    """Keep a device-rate mono stream and emit 16 kHz samples."""

    def __init__(self, source_rate: int):
        self.source_rate = source_rate
        self._pending = array("h")
        self._position = 0.0

    def push(self, mono: array) -> bytes:
        if self.source_rate == RATE:
            return mono.tobytes()
        if self.source_rate % RATE == 0:
            factor = self.source_rate // RATE
            self._pending.extend(mono)
            usable = len(self._pending) - len(self._pending) % factor
            averaged = array("h")
            for index in range(0, usable, factor):
                end = index + factor
                averaged.append(int(sum(self._pending[index:end]) / factor))
            del self._pending[:usable]
            return averaged.tobytes()
        self._pending.extend(mono)
        step = self.source_rate / RATE
        emitted = array("h")
        while self._position + 1 < len(self._pending):
            left = int(self._position)
            frac = self._position - left
            sample = self._pending[left] * (1 - frac) + self._pending[left + 1] * frac
            emitted.append(int(sample))
            self._position += step
        consumed = int(self._position)
        if consumed:
            del self._pending[:consumed]
            self._position -= consumed
        return emitted.tobytes()


def to_mono(pcm: bytes, channels: int) -> array:
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % (2 * channels)])
    if channels == 1:
        return samples
    mono = array("h")
    for index in range(0, len(samples), channels):
        end = index + channels
        frame = samples[index:end]
        mono.append(int(sum(frame) / channels))
    return mono


def _wasapi_input(sd):
    """Use the WASAPI microphone. The process default device is often MME and rejects WASAPI settings."""
    for api in sd.query_hostapis():
        if api["name"] == "Windows WASAPI" and api["default_input_device"] >= 0:
            device = api["default_input_device"]
            info = sd.query_devices(device)
            extra = sd.WasapiSettings(exclusive=False) if hasattr(sd, "WasapiSettings") else None
            rate = int(info["default_samplerate"])
            channels = int(info["max_input_channels"])
            return device, extra, rate, channels
    info = sd.query_devices(kind="input")
    return None, None, int(info["default_samplerate"]), max(1, int(info["max_input_channels"]))


def _denied(error: BaseException) -> bool:
    text = str(error).lower()
    return any(word in text for word in ("access", "denied", "permission", "unauthorized", "拒绝"))


async def microphone() -> AsyncIterator[bytes]:
    try:
        import sounddevice as sd
    except ImportError as error:
        raise MicrophoneError("缺少 sounddevice，请安装 voice 组件后再使用语音。") from error
    except OSError as error:
        raise MicrophoneError("无法加载麦克风组件，请检查本机语音依赖后重试。") from error
    except Exception as error:
        if type(error).__name__ != "PortAudioError":
            raise
        raise MicrophoneError("无法加载麦克风组件，请检查本机语音依赖后重试。") from error

    loop = asyncio.get_running_loop()
    attempt = 0
    started = False
    while True:
        queue: asyncio.Queue[bytes | None] = asyncio.Queue()

        def callback(indata, frames, time, status, target=queue):
            loop.call_soon_threadsafe(target.put_nowait, bytes(indata))

        try:
            device, extra, rate, channels = _wasapi_input(sd)
        except Exception as error:
            raise MicrophoneError("无法打开麦克风，请检查系统麦克风权限和默认输入设备。") from error
        resampler = _Resampler(rate)
        try:
            stream = sd.RawInputStream(
                samplerate=rate,
                channels=channels,
                dtype="int16",
                blocksize=max(1, int(rate * 0.1)),
                device=device,
                callback=callback,
                extra_settings=extra,
            )
            stream.start()
        except Exception as error:
            if _denied(error) or attempt >= len(_BACKOFF):
                raise MicrophoneError("无法打开麦克风，请检查系统麦克风权限和默认输入设备。") from error
            await asyncio.sleep(_BACKOFF[attempt])
            attempt += 1
            continue
        started = True
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(queue.get(), 2)
                except TimeoutError as error:
                    raise MicrophoneError("麦克风已打开但没有收到音频，正在重新打开。") from error
                if not chunk:
                    continue
                converted = resampler.push(to_mono(chunk, channels))
                if converted:
                    attempt = 0
                    yield converted
        except MicrophoneError:
            if attempt >= len(_BACKOFF):
                raise
            await asyncio.sleep(_BACKOFF[attempt])
            attempt += 1
        finally:
            stream.stop()
            stream.close()
        if not started:
            raise MicrophoneError("无法打开麦克风。")
