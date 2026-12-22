# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Read the current MCP preview on demand. No frames leave the session or enter model history."""

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from time import monotonic

from pydantic import AnyUrl


async def _watch(connection, emit, interval):
    previous = session = None
    after = 0
    while True:
        if connection.session is not None and connection.info is not None:
            if session is not connection.session:
                session = connection.session
                capabilities = connection.info.capabilities.experimental or {}
                if capabilities.get("computer-use-preview", {}).get("version") != 2:
                    return
                previous, after = None, 0
            uri = AnyUrl(f"computer-use-preview://session/frame?current=1&after={after}")
            try:
                async with asyncio.timeout(1):
                    response = await session.read_resource(uri)
                frame = json.loads(response.contents[0].text)
                if session is not connection.session:
                    continue
                after = frame["sequence"]
                if not frame["available"]:
                    previous = None
                elif frame["image"]:
                    identity = frame["generation"], hashlib.sha256(frame["image"].encode("ascii")).digest()
                    if previous != identity:
                        emit(
                            "preview_changed",
                            {
                                "generation": identity[0],
                                "sequence": after,
                                "received": monotonic(),
                                "same_target": previous is not None and previous[0] == identity[0],
                            },
                        )
                        previous = identity
            except Exception as exc:  # noqa: BLE001 - optional resource, ordinary SDK observations remain authoritative
                emit("preview_unavailable", {"reason": type(exc).__name__})
                return
        await asyncio.sleep(interval)


@asynccontextmanager
async def observe(connection, emit, *, interval=0.125):
    if connection is None:
        yield
        return
    reader = asyncio.create_task(_watch(connection, emit, interval))
    try:
        yield
    finally:
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)
