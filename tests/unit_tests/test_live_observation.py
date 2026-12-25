# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local preview changes must not confer authority to dispatch desktop input."""

import asyncio
import json
from types import SimpleNamespace

from computer_use_agent.live.observation import observe


def test_preview_deduplicates_and_never_uses_the_tool_queue():
    async def run():
        events = []
        finished = asyncio.Event()
        stopped = asyncio.Event()
        frames = iter([(1, 1, "a"), (1, 2, "a"), (1, 3, "b"), (2, 4, None), (2, 5, "b")])

        async def read_resource(uri):
            assert "current=1" in str(uri)
            item = next(frames, None)
            if not item:
                finished.set()
                try:
                    await asyncio.Future()
                finally:
                    stopped.set()
            generation, seq, image = item
            frame = {"generation": generation, "sequence": seq, "available": bool(image), "image": image}
            return SimpleNamespace(contents=[SimpleNamespace(text=json.dumps(frame))])

        connection = SimpleNamespace(
            session=SimpleNamespace(read_resource=read_resource),
            info=SimpleNamespace(capabilities=SimpleNamespace(experimental={"computer-use-preview": {"version": 2}})),
        )
        async with observe(connection, lambda kind, details: events.append((kind, details)), interval=0):
            await asyncio.wait_for(finished.wait(), 1)
        assert stopped.is_set()
        assert [e["sequence"] for _, e in events] == [1, 3, 5]
        assert all("image" not in event for _, event in events)

    asyncio.run(run())


def test_unsupported_preview_keeps_desktop_turn_usable():
    async def run():
        connection = SimpleNamespace(
            session=object(), info=SimpleNamespace(capabilities=SimpleNamespace(experimental={}))
        )
        events = []
        async with observe(connection, lambda *args: events.append(args)):
            await asyncio.sleep(0)
        assert not events

    asyncio.run(run())


def test_ordinary_preview_consumes_only_metadata_when_supported():
    async def run():
        events = []
        requests = []
        finished = asyncio.Event()

        async def read_resource(uri):
            requests.append(str(uri))
            index = len(requests)
            if index > 3:
                finished.set()
                await asyncio.Future()
            frame = {"available": True, "generation": 1, "sequence": index, "contentVersion": "a" if index < 3 else "b"}
            return SimpleNamespace(contents=[SimpleNamespace(text=json.dumps(frame))])

        caps = {"computer-use-preview": {"version": 2, "metadata": True}}
        connection = SimpleNamespace(
            session=SimpleNamespace(read_resource=read_resource),
            info=SimpleNamespace(capabilities=SimpleNamespace(experimental=caps)),
        )
        async with observe(connection, lambda kind, details: events.append((kind, details)), interval=0):
            await asyncio.wait_for(finished.wait(), 1)
        assert all("metadata=1" in uri for uri in requests)
        assert [row["sequence"] for _, row in events] == [1, 3]

    asyncio.run(run())
