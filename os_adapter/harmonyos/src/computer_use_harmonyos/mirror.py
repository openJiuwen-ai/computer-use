# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Optional HOScrcpy video frames on phones that require a signed UITest extension."""

import asyncio
import hashlib
import os
import shutil
import socket
import struct
from contextlib import suppress
from functools import cache
from pathlib import Path, PurePosixPath
from uuid import uuid4

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError

# OpenHarmonyToolkitsPlaza/HOScrcpy v1.0.17-beta, hosScrcpy-1.0.20-beta.jar.
# Keep the vendor library separate from this package. Never use its input agent.
LIBRARY_NAME = "libscrcpy_server_unix_6.8-20260801.z.so"
LIBRARY_SHA256 = "05ba3a6893bf518ff7e01ef6dc9ca96a325db2374e36dce80ff22eb179fbc458"
_SOCKET = "localabstract:scrcpy_grpc_socket"
_SERVERS = "ps -A -o PID,ARGS | grep -E '^[ ]*[0-9]+ +([^ ]*/)?uitest start-daemon .*--extension-name' || true"


@cache
def _reply():
    # Only the three length-delimited fields used by ScrcpyService.onStart.
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

    proto = descriptor_pb2.FileDescriptorProto(name="video.proto", syntax="proto3")
    value = proto.message_type.add(name="Value")
    value.field.add(name="data", number=5, type=12, label=1)
    pair = proto.message_type.add(name="Pair")
    pair.field.add(name="key", number=1, type=9, label=1)
    pair.field.add(name="value", number=2, type=11, type_name="Value", label=1)
    reply = proto.message_type.add(name="Reply")
    reply.field.add(name="payload", number=3, type=11, type_name="Pair", label=3)
    files = descriptor_pool.DescriptorPool().Add(proto)
    return message_factory.GetMessageClass(files.message_types_by_name["Reply"])


async def _png(reader):
    # PNG IDAT payloads may contain arbitrary bytes, including an IEND string.
    data = bytearray(await reader.readexactly(8))
    if data != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid video decoder output")
    while True:
        header = await reader.readexactly(8)
        length, tag = struct.unpack(">I4s", header)
        if len(data) + length > 128 * 1024 * 1024:
            raise ValueError("Oversized display frame")
        data += header
        data += await reader.readexactly(length + 4)
        if tag == b"IEND":
            return bytes(data)


class VideoMirror:
    @classmethod
    def available(cls, device):
        folder = Path.home() / ".local/share/computer-use/harmonyos"
        library = Path(os.environ.get("CUA_HARMONYOS_MIRROR", folder / LIBRARY_NAME))
        decoder = shutil.which(
            "ffmpeg", path=os.pathsep.join(os.get_exec_path() + ["/opt/homebrew/bin", "/usr/local/bin"])
        )
        if not library.is_file() or not decoder:
            return None
        return cls(device, library, decoder)

    def __init__(self, device, library, decoder):
        self.device = device
        self.library = library
        self.decoder = decoder
        self.forward = self.channel = self.proc = self.pending = None
        self.tasks = []
        self.name = self.pid = self.latest = None

    @property
    def active(self):
        return bool(self.tasks) and not any(task.done() for task in self.tasks)

    def _video_channel(self):
        import grpc

        port = self.forward.split(":")[1]
        return grpc.aio.insecure_channel(f"127.0.0.1:{port}", options=(("grpc.enable_http_proxy", 0),))

    async def _open(self):
        try:
            import grpc

            reply = _reply()
            if not grpc.aio:
                raise ImportError("Missing gRPC AsyncIO")
        except (ImportError, AttributeError) as error:
            raise OSError("Install the HarmonyOS mirror dependencies") from error
        if hashlib.sha256(self.library.read_bytes()).hexdigest() != LIBRARY_SHA256:
            raise ValueError("Unexpected HOScrcpy extension")
        # This service owns a single device socket. Never replace or connect
        # to a different tool's running session.
        if (await self.device.shell("mirrorCheck", _SERVERS, standalone=True)).strip():
            raise OSError("UITest extension already active")
        name = f"cua_{uuid4().hex}.z.so"
        path = str(PurePosixPath("/data/local/tmp", name))
        hdc = self.device.hdc
        with socket.socket() as endpoint:
            endpoint.bind(("127.0.0.1", 0))
            port = endpoint.getsockname()[1]
        self.forward = f"tcp:{port}"
        result = await hdc.run_hdc("mirrorForward", "fport", self.forward, _SOCKET)
        if b"OK" not in result:
            self.forward = None
            raise OSError("Cannot forward video")
        try:
            compress = ("-z",) if hdc.remote_tcp else ()
            await hdc.run_hdc("mirrorStage", "file", "send", *compress, str(self.library), path, network_limit=45)
            self.name = name
            await self.device.shell(
                "mirrorStart",
                f"uitest start-daemon singleness --extension-name {name} -scale 1 -frameRate 10 "
                "-bitRate 12000000 -p 5000 -iFrameInterval 500 -repeatInterval 33",
                standalone=True,
            )
            await asyncio.sleep(0.14)
            active = (await self.device.shell("mirrorActive", _SERVERS, standalone=True)).strip().splitlines()
            if len(active) != 1 or name not in active[0]:
                raise OSError("Video service did not start")
            self.pid = active[0].split()[0]
            self.channel = self._video_channel()
        finally:
            await hdc.remove_temporary("mirrorRemove", path)
        call = self.channel.unary_stream("/ScrcpyService/onStart", response_deserializer=reply.FromString)
        self.proc = await asyncio.create_subprocess_exec(
            self.decoder,
            "-nostdin",
            "-loglevel",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-threads",
            "1",
            "-flags",
            "low_delay",
            "-probesize",
            "32",
            "-analyzeduration",
            "0",
            "-f",
            "h264",
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "png",
            "-threads",
            "1",
            "-compression_level",
            "1",
            "-pix_fmt",
            "rgb24",
            "-fps_mode",
            "passthrough",
            "-f",
            "image2pipe",
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={k: v for k, v in os.environ.items() if k != "FFREPORT"},
        )
        self.tasks = [
            asyncio.create_task(self._decode(call(b"", wait_for_ready=True))),
            asyncio.create_task(self._deliver()),
        ]

    async def _decode(self, stream):
        async for reply in stream:
            for item in reply.payload:
                if item.key == "data" and item.value.data:
                    self.proc.stdin.write(item.value.data)
                    await self.proc.stdin.drain()

    async def _deliver(self):
        while True:
            data = await _png(self.proc.stdout)
            if self.pending and not self.pending.done():
                self.latest = None
                self.pending.set_result(data)
            else:
                self.latest = data

    async def _next(self):
        self.pending = asyncio.get_running_loop().create_future()
        try:
            done, _ = await asyncio.wait([self.pending, *self.tasks], return_when=asyncio.FIRST_COMPLETED)
            if any(task in done for task in self.tasks):
                raise OSError("Video stream ended")
            return self.pending.result()
        finally:
            self.pending = None

    async def read(self):
        # Static screens can stop producing video indefinitely. An explicit
        # observation must get a new frame, even if it requires a fresh stream.
        if self.tasks:
            try:
                async with asyncio.timeout(0.45):
                    return await self._next()
            except OSError:
                await self.close()
        # Cold start includes a library upload, remote service startup and a
        # forwarded gRPC handshake, all before the first frame can arrive.
        async with asyncio.timeout(self.device.hdc.time_limit(4, network=60)):
            await self._open()
            return await self._next()

    async def _release_service(self):
        # onEnd stops the stream but retail UITest can keep the extension
        # running. Match both PID and this session's unique name in the same
        # device shell. No other UITest or desktop mirroring session is ours.
        if self.name and self.pid and self.pid.isdecimal():
            script = (
                f"if ps -A -o PID,ARGS | grep -F -- '--extension-name {self.name} ' "
                f"| grep -Eq '^ *{self.pid} +([^ ]*/)?uitest start-daemon '; then kill -TERM {self.pid}; fi"
            )
            try:
                await self.device.hdc.shell("mirrorStop", script, cleanup=True, boot=self.device.boot_guard)
            except ComputerUseError:
                diagnostic({"kind": "harmonyos_mirror_cleanup_failed"})
        self.name = self.pid = self.latest = None

    async def close(self):
        if self.name and not self.pid:
            # Cancellation may arrive after the phone has already loaded the extension.
            with suppress(ComputerUseError):
                active = await self.device.hdc.shell("mirrorOwner", _SERVERS, cleanup=True, boot=self.device.boot_guard)
                for owner in active.splitlines():
                    if self.name in owner:
                        self.pid = owner.split()[0]
                        break
        if self.channel:
            import grpc

            with suppress(grpc.RpcError, asyncio.InvalidStateError):
                await self.channel.unary_unary("/ScrcpyService/onEnd")(b"", timeout=0.45)
            await self.channel.close()
            self.channel = None
        await self._release_service()
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks.clear()
        self.latest = None
        if self.proc:
            with suppress(ProcessLookupError):
                self.proc.kill()
            await self.proc.communicate()
            self.proc = None
        if self.forward:
            try:
                result = await self.device.hdc.run_hdc(
                    "mirrorRelease", "fport", "rm", self.forward, _SOCKET, cleanup=True
                )
                if b"[Fail]" in result:
                    diagnostic({"kind": "harmonyos_mirror_cleanup_failed"})
            except ComputerUseError:
                diagnostic({"kind": "harmonyos_mirror_cleanup_failed"})
            self.forward = None
