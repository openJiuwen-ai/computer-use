# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Overlapped driver pipes, with a process lifetime independent of the IO completion port."""

import asyncio
import threading


class _Output(asyncio.StreamReaderProtocol):
    def __init__(self, reader):
        super().__init__(reader)
        self.finished = asyncio.Event()

    def eof_received(self):
        # StreamReaderProtocol normally leaves the write half open. These
        # are unidirectional outputs, so finish the transport at EOF.
        super().eof_received()
        return False

    def connection_lost(self, exc):
        try:
            super().connection_lost(exc)
        finally:
            self.finished.set()


class _Driver:
    def __init__(self, process):
        self.process = process
        self.pid = process.pid
        self.stdin = None
        self.stdout = asyncio.StreamReader()
        self.stderr = asyncio.StreamReader()
        self._pipes = []
        self._outputs = []
        self._exit = asyncio.get_running_loop().create_future()

    @property
    def returncode(self):
        return self.process.returncode

    def poll(self):
        return self.process.poll()

    def kill(self):
        self.process.kill()

    def close_pipes(self):
        for pipe in self._pipes:
            pipe.close()

    def close_startup_pipes(self):
        self.close_pipes()
        # A partially connected driver still owns any unwrapped Popen handles.
        pipes = (self.process.stdin, self.process.stdout, self.process.stderr)
        for pipe in pipes[len(self._pipes):]:
            pipe.close()

    async def connect(self):
        loop = asyncio.get_running_loop()
        self.stdin, _ = await loop.connect_write_pipe(asyncio.Protocol, self.process.stdin)
        self._pipes.append(self.stdin)
        for stream, handle in ((self.stdout, self.process.stdout), (self.stderr, self.process.stderr)):
            protocol = _Output(stream)
            pipe, _ = await loop.connect_read_pipe(lambda reader=protocol: reader, handle)
            self._pipes.append(pipe)
            self._outputs.append(protocol.finished)
        # A lost process notification can leave IocpProactor.close polling
        # forever even after poll() confirms exit. Own the one blocking wait
        # separately. A host's executor shutdown must never precede stdin EOF.
        threading.Thread(target=self._wait_process, args=(loop,), daemon=True, name="computer-use-driver-exit").start()

    def _wait_process(self, loop):
        try:
            code = self.process.wait()
        except OSError as error:
            publish, value = self._exit.set_exception, error
        else:
            publish, value = self._exit.set_result, code
        try:
            loop.call_soon_threadsafe(publish, value)
        except RuntimeError:
            if not loop.is_closed():
                raise

    async def wait(self):
        code = await asyncio.shield(self._exit)
        # Deliver the final reply and diagnostics before announcing exit.
        for finished in self._outputs:
            await finished.wait()
        return code


async def start_windows_driver(*command, **options):
    """Keep the normal Proactor pipes and wait on the original Popen handle."""
    from asyncio.windows_utils import Popen

    process = Popen(command, **options)
    driver = _Driver(process)
    try:
        await driver.connect()
        return driver
    except BaseException:
        # Startup failed before hello. No input can have been requested.
        driver.close_startup_pipes()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=1)
        raise
