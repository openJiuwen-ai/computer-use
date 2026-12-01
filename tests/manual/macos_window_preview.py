# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check actual app pixels, stacking, idle retention, app switching and session teardown on macOS."""

import asyncio
import base64
import json
import plistlib
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

from computer_use import Computer
from computer_use_mcp.preview import window_preview
from PIL import Image


def build_fixture(folder):
    name = "BackgroundKeyboardProbe"
    bundle = folder / f"{name}.app"
    binary = bundle / "Contents/MacOS" / name
    binary.parent.mkdir(parents=True)
    source = Path(__file__).with_name("fixtures") / f"{name}.swift"
    subprocess.run(["swiftc", source, "-o", binary], check=True)
    (bundle / "Contents/Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": "local.computer-use.preview-test",
        "CFBundleName": name, "CFBundleExecutable": name, "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1", "LSUIElement": True,
    }))
    subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=True)
    return bundle


def read_state(folder, matches):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            state = json.loads((folder / "state.json").read_bytes())
        except FileNotFoundError:
            pass
        else:
            if matches(state):
                return state
        time.sleep(0.05)
    raise AssertionError(f"Preview fixture did not reach the expected state in {folder}")


def samples(frame):
    if not frame["image"]:
        return ()
    with Image.open(BytesIO(base64.b64decode(frame["image"]))) as image:
        rgb = image.convert("RGB")
        colors = []
        for x in (0.15, 0.5, 0.85):
            pixel = rgb.getpixel((int(rgb.width * x), int(rgb.height * 0.7)))
            channel = max(range(3), key=pixel.__getitem__)
            colors.append("RGB"[channel] if pixel[channel] - min(pixel) > 100 else "-")
        return "".join(colors)


async def image_when(preview, colors):
    seen = {}
    try:
        async with asyncio.timeout(10):
            while True:
                state = await preview.snapshot()
                pixels = samples(state)
                if pixels == colors:
                    return state
                seen[pixels] = (state["generation"], state["name"], state["sequence"])
                await asyncio.sleep(0.08)
    except TimeoutError as error:
        raise AssertionError(f"Expected {colors}, received {seen}") from error


async def verify_two_displays(preview, folder, generation):
    state = await asyncio.to_thread(read_state, folder, lambda _: True)
    if not state["multipleDisplays"]:
        return
    (folder / "move-sibling").touch()
    moved = await asyncio.to_thread(read_state, folder, lambda s: s["rects"] != state["rects"])
    rects = moved["rects"]
    left, top = min(r[0] for r in rects), min(r[1] for r in rects)
    width = max(x + w for x, _, w, _ in rects) - left
    height = max(y + h for _, y, _, h in rects) - top
    async with asyncio.timeout(10):
        while True:
            frame = await preview.snapshot()
            if frame["image"]:
                with Image.open(BytesIO(base64.b64decode(frame["image"]))) as image:
                    if abs(image.width / image.height - width / height) < 0.02:
                        colors = [image.getpixel((int((x + w / 2 - left) * image.width / width),
                                                  int((y + h / 2 - top) * image.height / height)))
                                  for x, y, w, h in rects]
                        red, blue = colors
                        if red[0] - max(red[1:]) > 120 and blue[2] - max(blue[:2]) > 120:
                            assert frame["generation"] == generation
                            return
            await asyncio.sleep(0.1)


async def verify(folder, fixture):
    target_dir, cover_dir = folder / "target", folder / "cover"
    processes = []
    try:
        for path, flag in [(target_dir, "--stacked-windows"), (cover_dir, "--cover")]:
            path.mkdir()
            processes.append(await asyncio.create_subprocess_exec("open", "-gnW", fixture, "--args", path, path.name, flag))
            await asyncio.to_thread(read_state, path, lambda _: True)
        with Computer(allow_global_input=False) as computer:
            async with window_preview(computer) as preview:
                windows = (await asyncio.to_thread(computer.list_windows, app_name=fixture.stem)).windows
                target, sibling, cover = [next(row for row in windows if row.title == title)
                                          for title in ("target target", "target sibling", "cover cover")]
                app = computer.app(target.app_id)
                await asyncio.to_thread(app.read, window=target.window_ref)
                before = await image_when(preview, "RRB")
                original = before["generation"]
                await asyncio.to_thread(app.read, window=sibling.window_ref)
                assert (await preview.snapshot())["generation"] == original
                await asyncio.to_thread(computer.list_windows, app_name=fixture.stem)
                assert samples(await preview.snapshot()) == "RRB"
                # Keep a viewer connected while the agent is idle beyond a normal viewer lease.
                for _ in range(5):
                    await asyncio.sleep(0.8)
                    assert samples(await preview.snapshot()) == "RRB"
                (target_dir / "raise-sibling").touch()
                reordered = await image_when(preview, "RBB")
                assert reordered["generation"] == original
                await asyncio.to_thread(app.type_text, "LIVE PREVIEW ", window=target.window_ref)
                await asyncio.to_thread(read_state, target_dir, lambda s: "LIVE PREVIEW " in s["models"]["target"]["text"])
                await verify_two_displays(preview, target_dir, original)
                (target_dir / "close-sibling").touch()
                assert (await image_when(preview, "RRR"))["generation"] == original
                (target_dir / "hide-all").touch()
                await asyncio.to_thread(read_state, target_dir, lambda s: s["visibleCount"] == 0)
                for _ in range(4):
                    await asyncio.sleep(0.25)
                    held = await preview.snapshot()
                    assert samples(held) == "RRR", (samples(held), held["available"], held["generation"], held["sequence"])
                other = computer.app(cover.app_id)
                await asyncio.to_thread(other.read, window=cover.window_ref)
                assert (await image_when(preview, "GGG"))["generation"] > original
                await asyncio.to_thread(computer.close)
                assert not (await preview.snapshot())["available"]
    finally:
        for path in (target_dir, cover_dir):
            if path.exists():
                (path / "stop").touch()
        for process in processes:
            await asyncio.wait_for(process.wait(), 8)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="cua-window-preview-") as tmp:
        folder = Path(tmp)
        asyncio.run(verify(folder, build_fixture(folder)))
