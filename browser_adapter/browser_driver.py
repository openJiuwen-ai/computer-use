# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Internal driver contract. Third-party handles and CDP sessions never cross this port."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class WebFrame:
    identity: dict
    region: str
    node: int
    crop: tuple[int, int, int, int]
    png: bytes


class BrowserDriver(Protocol):
    async def start(
        self, *, headless: bool, executable: str | None, endpoint: str | None, target_id: str | None
    ) -> None: ...

    async def close(self) -> None: ...

    async def identity(self) -> dict: ...

    async def viewport_png(self) -> bytes: ...

    async def perform(self, action: dict, timeout_ms: int, *, checkpoint: Callable[[], None]) -> dict: ...

    async def observe_region(self, region: str, original: dict) -> WebFrame: ...

    async def click_region(
        self, frame: WebFrame, x: int, y: int, timeout_ms: int, *, checkpoint: Callable[[], None]
    ) -> dict: ...
