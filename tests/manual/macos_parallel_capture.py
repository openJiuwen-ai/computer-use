# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Two independent, parent-authorized SDKs capture different apps on one macOS desktop."""

import asyncio
import base64
import os
import sys
import tempfile
from pathlib import Path

from computer_use import Computer
from computer_use_mcp.preview import window_preview
from macos_window_preview import build_fixture, image_when, read_state, samples


async def open_target(computer, title):
    windows = (await asyncio.to_thread(computer.list_windows, app_name="BackgroundKeyboardProbe")).windows
    window = next(item for item in windows if item.title == title)
    return computer.app(window.app_id), window.window_ref


async def check_image(app, window, color):
    observation = await asyncio.to_thread(app.read, view="image", window=window)
    assert observation.screenshot, observation.text
    assert samples({"image": base64.b64encode(observation.screenshot)}) == color


async def first_sdk():
    with Computer(allow_global_input=False) as computer:
        # The original timeout occurred when a second driver joined a live desktop capture client.
        assert (await asyncio.to_thread(computer.read, view="image")).screenshot
        async with window_preview(computer) as preview:
            app, window = await open_target(computer, "cover cover")
            await check_image(app, window, "GGG")
            await image_when(preview, "GGG")
            sys.stdout.buffer.write(b"ready\n")
            sys.stdout.buffer.flush()
            await asyncio.to_thread(sys.stdin.buffer.read, 1)


async def verify(folder):
    fixture = await asyncio.to_thread(build_fixture, folder)
    processes = []
    worker = None
    try:
        for label, flag in (("target", "--stacked-windows"), ("cover", "--cover")):
            path = folder / label
            path.mkdir()
            process = await asyncio.create_subprocess_exec("open", "-gnW", fixture, "--args", path, label, flag)
            processes.append((process, path))
            await asyncio.to_thread(read_state, path, lambda _: True)
        worker = await asyncio.create_subprocess_exec(
            sys.executable, __file__, "--first-sdk", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
        )
        assert await asyncio.wait_for(worker.stdout.readline(), 40) == b"ready\n"
        with Computer(allow_global_input=False) as computer:
            async with window_preview(computer) as preview:
                app, window = await open_target(computer, "target target")
                await check_image(app, window, "RRR")
                await image_when(preview, "RRB")
                worker.stdin.close()
                assert await asyncio.wait_for(worker.wait(), 10) == 0
                (folder / "target" / "raise-sibling").touch()
                await image_when(preview, "RBB")
                # A live viewer can outlast the 30-second request that started it.
                # Removing a window changes the app's capture geometry and restarts its native stream.
                end = asyncio.get_running_loop().time() + 31
                while asyncio.get_running_loop().time() < end:
                    assert samples(await preview.snapshot()) == "RBB"
                    await asyncio.sleep(0.5)
                (folder / "target" / "close-sibling").touch()
                await image_when(preview, "RRR")
                await check_image(app, window, "RRR")
    finally:
        if worker is not None and worker.returncode is None:
            worker.stdin.close()
            try:
                await asyncio.wait_for(worker.wait(), 5)
            except TimeoutError:
                worker.kill()
                await worker.wait()
        for process, path in processes:
            (path / "stop").touch()
        for process, _ in processes:
            await asyncio.wait_for(process.wait(), 8)


if __name__ == "__main__":
    os.environ["COMPUTER_USE_MACOS_DRIVER"] = "parent"
    if sys.argv[1:] == ["--first-sdk"]:
        asyncio.run(first_sdk())
    else:
        with tempfile.TemporaryDirectory(prefix="cua-parallel-capture-") as directory:
            asyncio.run(verify(Path(directory)))
