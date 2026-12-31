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
    ) -> None:
        """Start an owned instance or attach to the requested tab."""
        ...

    async def close(self) -> None:
        """Release the session and any owned resources."""
        ...

    async def identity(self) -> dict:
        """Return evidence for the current tab, document and layout."""
        ...

    async def wait_scene(
        self, snapshot: str, records: bool, *, final: bool = False, ref: str | None = None
    ) -> bool | str:
        """Wait for an effective change to a private document projection."""
        ...

    async def viewport_png(self) -> bytes:
        """Capture the current web viewport as PNG bytes."""
        ...

    async def perform(self, action: dict, timeout_ms: int, *, checkpoint: Callable[[], None]) -> dict:
        """Run one structured action within the supplied budget."""
        ...

    async def observe_region(self, region: str, original: dict) -> WebFrame:
        """Capture a named region in the verified document."""
        ...

    async def click_region(
        self, frame: WebFrame, x: int, y: int, timeout_ms: int, *, checkpoint: Callable[[], None]
    ) -> dict:
        """Revalidate a captured frame before dispatching the point."""
        ...


class FileChooserDriver(BrowserDriver, Protocol):
    """Optional headed capability, currently implemented by the direct Chromium driver."""

    async def has_empty_file_controls(self, document_id: str) -> bool:
        """Read only readiness, never the path, name or contents of a local file."""
        ...
