# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the center pixels of two live WGC windows and an actual button click through the stdio MCP interface."""

import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image
from pydantic import AnyUrl


async def check_frames(client, code, channel):
    # Leave the tool call open to verify viewing is independent of its completion.
    action = asyncio.create_task(client.call_tool("computer_use", {"code": code + "\nimport time\ntime.sleep(4)"}))
    frames = set()
    try:
        while not action.done():
            reply = await client.read_resource(AnyUrl("computer-use-preview://session/frame"))
            payload = json.loads(reply.contents[0].text)["image"]
            if payload and not action.done():
                with Image.open(BytesIO(base64.b64decode(payload))) as image:
                    rgb = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
                if rgb[channel] > 200 and sum(rgb) - rgb[channel] < 60:
                    frames.add(payload)
                    if len(frames) >= 2:
                        break
            await asyncio.sleep(0.12)
    finally:
        receipt = await action
    assert not receipt.isError, receipt.content
    assert len(frames) >= 2, f"Missing live changing frames with primary channel {channel}"


async def check_restore(client, folder):
    async def frame_when(test):
        async with asyncio.timeout(8):
            while True:
                reply = await client.read_resource(AnyUrl("computer-use-preview://session/frame"))
                state = json.loads(reply.contents[0].text)
                if test(state):
                    return state
                await asyncio.sleep(0.04)

    def pixels(state):
        with Image.open(BytesIO(base64.b64decode(state["image"]))) as image:
            return image.convert("RGB").getpixel((image.width // 2, image.height // 2)), image.size

    initial = await frame_when(lambda state: state["available"])
    assert pixels(initial)[0][1] > 200
    (folder / "minimize").touch()
    await frame_when(lambda state: not state["available"])
    (folder / "restore").touch()
    # DWM can present the previous surface during its restore animation. Start
    # the delivery check once the fixture's own window DC shows the new color.
    await frame_when(lambda _: (folder / "restored-pixel").exists())

    def magenta(state):
        if not state["available"]:
            return False
        (red, green, blue), _ = pixels(state)
        return red > 200 and green < 60 and blue > 200

    async with asyncio.timeout(3):
        await frame_when(magenta)
    (folder / "resize").touch()
    resized = await frame_when(lambda state: state["available"] and pixels(state)[1][0] == 800)
    (red, green, blue), (width, height) = pixels(resized)
    assert red > 200 and green < 60 and blue > 200 and width > 2 * height


async def verify(tag, folder):
    await asyncio.sleep(1)
    server = Path(sys.executable).with_name("computer-use-mcp.exe")
    async with (
        stdio_client(StdioServerParameters(command=str(server), env=dict(os.environ))) as (reader, writer),
        ClientSession(reader, writer) as client,
    ):
        await client.initialize()
        for name, channel in (("red", 0), ("blue", 2)):
            code = f"app = computer.app(window_title={tag + ' ' + name!r})\nobserved = app.read()"
            await check_frames(client, code, channel)
        await check_frames(client, 'app.element("Change preview color").click()', 1)
        await check_restore(client, folder)
        count = folder / "click-count"
        assert count.read_text() == "1"
        # The viewer lease expires after three seconds without resource reads.
        await asyncio.sleep(4)
        receipt = await client.call_tool("computer_use", {"code": 'app.element("Change preview color").click()'})
        assert not receipt.isError, receipt.content
        assert count.read_text() == "2"


def run(folder):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    source = Path(__file__).with_name("fixtures") / "WindowPreviewForms.cs"
    binary = folder / "WindowPreviewForms.exe"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:winexe",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            f"/out:{binary}",
            source,
        ],
        check=True,
    )
    tag = "Window preview " + uuid4().hex
    process = subprocess.Popen([binary, tag, str(folder)])
    try:
        asyncio.run(verify(tag, folder))
    finally:
        process.terminate()
        process.wait(timeout=8)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="cua-window-preview-") as tmp:
        run(Path(tmp))
