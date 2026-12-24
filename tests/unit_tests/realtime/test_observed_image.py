# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind fallback pixels to the latest successful SDK observation in the MCP worker."""

import asyncio
import base64
import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use_mcp.session import ExecutionSession
from desktop_fixture import desktop_call

from computer_use_agent.realtime.executor import DesktopExecutor
from computer_use_agent.realtime.session import FunctionCall

# Keep the SDK's actual read, publication and image delivery paths. Substitute
# only the native directory and capture response so the test never leaves the fixture.
_DRIVER = Path(__file__).resolve().parents[1] / "test_read_projection_budget.py"
_SETUP = """
import sys
from base64 import b64encode
from io import BytesIO
from PIL import Image
from computer_use.native import connection
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.captures import decode_capture

def png(color, size=(160, 120)):
    pixels = BytesIO()
    Image.new("RGB", size, color).save(pixels, "PNG")
    return pixels.getvalue()

async def capture(self, operation, target, *args, **kwargs):
    line = dict(text="Continue", rect=dict(x=10, y=2, width=55, height=15))
    ocr = dict(source="macOSVision", status="complete", language="en-US", truncated=False, lines=[line])
    size = (66, 20) if target.surface == "attached" else (160, 120)
    offset = 10 if target.surface == "attached" else 0
    image = decode_capture(dict(id="capture", kind="window", scope=target.surface, startedAt=1, completedAt=2,
        width=size[0], height=size[1], png=b64encode(png("red", size)).decode("ascii"),
        visualText=ocr), "window", target.surface)
    return dict(image=image, observed=dict(id="read", startedAt=1, completedAt=2),
                coordinates=dict(nativeSpace="surface", toNative=[1,0,0,1,offset,offset]))

capabilities = connection.Connection.capabilities.fget
connection.Connection.capabilities = property(lambda self: capabilities(self) | {"nativeCapture", "nativeVisualText"})
ConnectionPort.capture = capture
connection.native_driver = lambda: dict(command=sys.executable, args=[DRIVER_FILE, '8'])
app = computer.app(computer.list_apps()[0].id)
app.read()
"""

_WITH_CHILD = """
request = connection.Connection.request
async def with_child(self, method, params, *args, **kwargs):
    reply = await request(self, method, params, *args, **kwargs)
    if method != "inspect" or params["query"]["kind"] != "surfaces":
        return reply
    root = dict(reply["surfaces"][0], title=root_title)
    child = dict(root, window="child", title="Overlay", surface="attached", node=None, accessibility=False,
                 parent=root["window"], parentState="known", content=dict(kind="unknown", host=None))
    return dict(reply, surfaces=[root, child])
connection.Connection.request = with_child
"""


async def _follow(raw, *, success=True):
    card = SimpleNamespace(name="computer_use", description="fixture", input_params={})
    result = SimpleNamespace(success=success, data={"content": "read", "mcp_result": raw}, error=None)
    toolkit = SimpleNamespace(tools=[SimpleNamespace(card=card)], call=desktop_call(return_value=result))
    received = []

    def follow(meta, *, reset):
        assert not reset
        received.append(meta)

    executor = DesktopExecutor(toolkit, visual=True, follow_window=follow)
    reply = await executor.execute(FunctionCall("1", "computer_use", {"code": "app.read()"}))
    assert "fallbackPixels" not in reply.content and "observedImage" not in reply.content
    meta = reply.local.get("mcp_result", {}).get("_meta", {}).get("computer-use", {})
    assert "fallbackPixels" not in meta and "observedImage" not in meta
    assert "fallbackPixels" not in raw["_meta"]["computer-use"]
    return received[0].get("fallbackPixels")


@pytest.mark.usefixtures("native_read")
def test_worker_associates_only_the_current_observation_image(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:

            async def execute(code):
                result = await session.execute(code)
                assert not result.get("isError"), result["content"]
                return result

            await execute(f"DRIVER_FILE = {str(_DRIVER)!r}\n" + _SETUP)
            read = "obs = app.read(window=0, view='both', visual='always')"
            raw = await execute("print_image(png('blue'))\n" + read + "\nprint_image(png('green'))")
            assert any('v1 "Continue"' in block.get("text", "") for block in raw["content"])
            indices = [i for i, block in enumerate(raw["content"]) if block["type"] == "image"]
            assert len(indices) == 3
            target = raw["content"][indices[1]]
            pixels = base64.b64decode(target["data"])
            meta = raw["_meta"]["computer-use"]
            assert meta["observedImage"] == {
                "index": indices[1],
                "imageId": target["_meta"]["computer-use"]["imageId"],
                "sha256": hashlib.sha256(pixels).hexdigest(),
            }
            assert "observedImage" not in meta["progress"]
            assert await _follow(raw) == pixels
            assert await _follow(raw, success=False) is None
            target["data"] = raw["content"][indices[2]]["data"]
            assert await _follow(raw) is None
            for code in (
                "print_image(obs.screenshot)",
                read + "\napp.read(window=0, view='tree')",
                read + "\nfrom computer_use.session.events import action_completed\n"
                "action_completed(dict(target='fixture', status='dispatched', detail='sent'))",
            ):
                stale = await execute(code)
                assert "observedImage" not in stale["_meta"]["computer-use"]
                assert await _follow(stale) is None
            # Equal deliveries coalesce, and a catalogue read inserts extra text before them.
            image = await execute("computer.list_apps()\n" + "app.read(window=0, view='image')\n" * 2)
            assert sum(block["type"] == "image" for block in image["content"]) == 1
            assert await _follow(image)
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("title", ["Fixture window", ""])
def test_attached_pixels_belong_to_the_explicit_root_only(monkeypatch, tmp_path, title):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            setup = await session.execute(
                f"DRIVER_FILE = {str(_DRIVER)!r}\nroot_title = {title!r}\n" + _SETUP + _WITH_CHILD
            )
            assert not setup.get("isError"), setup["content"]
            scoped = await session.execute("app.read(window=0, view='both', visual='always')")
            assert not scoped.get("isError"), scoped["content"]
            labels = "\n".join(block.get("text", "") for block in scoped["content"])
            assert "Window references: 0, 1" in labels, labels
            assert await _follow(scoped)
            assert scoped["_meta"]["computer-use"]["observedWindow"]["title"] == title
            wide = await session.execute("app.read(view='both', visual='always')")
            assert not wide.get("isError"), wide["content"]
            assert await _follow(wide) is None
            if not title:
                tree = await session.execute("app.read(window=0)")
                assert tree["_meta"]["computer-use"]["observedWindow"] is None
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.usefixtures("native_read")
def test_hidden_window_uses_own_screenshot_without_rebinding_to_an_ax_namesake(monkeypatch, tmp_path):
    from computer_use_agent.realtime.follow import FollowingVision
    from computer_use_agent.realtime.metrics import RealtimeMetrics
    from computer_use_agent.realtime.vision import Frame, WindowSource

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.setenv("COMPUTER_USE_REALTIME_WINDOW_CATALOGUE", "1")
    capture = AsyncMock(return_value=Frame(b"other", 1, (1, 1), (1, 1), 2, 3))
    monkeypatch.setattr(WindowSource, "capture", capture)

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            setup = await session.execute(f"DRIVER_FILE = {str(_DRIVER)!r}\n" + _SETUP)
            assert not setup.get("isError"), setup["content"]
            # Only a different window with the same title is visible to the catalogue.
            raw = await session.execute("""
from computer_use.interaction.read.acquisition.directory.service import NativeDirectory
async def catalogue(self, app_name):
    window = dict(window="other", instance="instance", surface="peer", title="Fixture window", nativeWindow=True)
    peer = dict(selector="app", window=window, appIsForeground=True)
    return dict(session="fixture", appName=app_name, observed=dict(id="c", startedAt=1, completedAt=2),
                windows=[peer], stopReasons=[])
NativeDirectory.window_catalogue = catalogue
app.read(window=0, view="image")
""")
            assert not raw.get("isError"), raw["content"]
            vision = FollowingVision(None, 1, RealtimeMetrics(), "", "")
            pixels = await _follow(raw)
            assert pixels
            vision.follow({**raw["_meta"]["computer-use"], "fallbackPixels": pixels})
            frame = await vision.sample_final(force=True)
            assert frame.origin == "fallback"
            assert await vision.sample_final(force=True) is None
            capture.assert_not_awaited()
        finally:
            await session.close()

    asyncio.run(run())
