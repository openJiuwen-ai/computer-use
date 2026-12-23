# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Each desktop call publishes its title and step number to the activity banner."""

import asyncio

from computer_use_mcp.session import ExecutionSession


class Banner:
    def __init__(self):
        self.shows = []
        self.resets = 0

    def start(self):
        return None

    def show(self, execution_id, on_stop, *, title=None, step=None):
        self.shows.append((execution_id, title, step))

    def finish(self, execution_id):
        return None

    def reset(self):
        self.resets += 1


class Writer:
    def __init__(self, session):
        self.session = session
        self.closed = False
        self.release = asyncio.Event()

    def write(self, value):
        return None

    async def drain(self):
        await self.release.wait()
        self.session._finish(dict(content=[dict(type="text", text="executed")]))

    def close(self):
        self.closed = True


class Session(ExecutionSession):
    def __init__(self, banner):
        super().__init__(banner=banner)
        self.startup = asyncio.Event()
        self.startup.set()
        self.writer = Writer(self)

    async def _start(self):
        self.writer.closed = False
        self._writer = self.writer


def test_operation_start_shows_the_call_title_and_step():
    async def scenario():
        banner = Banner()
        session = Session(banner)
        first = session.execute("read()", title="打开浏览器")
        await asyncio.sleep(0)
        session._announce_operation(session._pending)
        assert banner.shows == [(1, "打开浏览器", 1)]
        session.writer.release.set()
        assert not (await first).get("isError")

        session.writer.release = asyncio.Event()
        second = session.execute("read()", title="搜索天坛")
        await asyncio.sleep(0)
        session._announce_operation(session._pending)
        assert banner.shows[-1] == (2, "搜索天坛", 2)
        session.writer.release.set()
        assert not (await second).get("isError")

        await session.reset()
        assert banner.resets == 1
        assert session._step == 0
        await session.close()

    asyncio.run(scenario())
