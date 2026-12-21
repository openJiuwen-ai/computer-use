# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select a clipped button in an offset popover using the PNG actually emitted by the MCP tool."""

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from intent_execution_workflow import read_state
from PIL import Image

from computer_use_agent.config import McpConfig
from computer_use_agent.connection import McpConnection


async def run(output):
    if os.environ.get("COMPUTER_USE_MACOS_DRIVER") != "parent":
        raise ValueError("Run with COMPUTER_USE_MACOS_DRIVER=parent")
    output.mkdir(parents=True)
    title = f"Resized image {uuid4().hex}"
    bundle = await asyncio.to_thread(
        build_fixture, output, "IntentWorkflowProbe", "local.computer-use.resized-image." + uuid4().hex
    )
    recognizer = output / "point-in-image"
    await asyncio.to_thread(
        subprocess.run,
        ["swiftc", Path(__file__).with_name("fixtures") / "IntentImagePoint.swift", "-o", recognizer],
        check=True,
    )
    connection = McpConnection(
        McpConfig(
            command=sys.executable,
            args=("-m", "computer_use_mcp", "--no-allow-global-input"),
            env={"COMPUTER_USE_MACOS_DRIVER": "parent"},
        )
    )
    process = await asyncio.create_subprocess_exec(
        "open", "-gnW", bundle, "--args", output, title, "--resized-image", "--observe-foreground"
    )
    evidence = {"passed": False}

    async def call(code):
        result = await connection.call("computer_use", {"code": code})
        text = "\n".join(block.text for block in result.content if block.type == "text")
        if result.isError:
            raise RuntimeError(text)
        return text, [base64.b64decode(block.data) for block in result.content if block.type == "image"]

    def printed(text):
        match = re.search(r"(?m)^RESULT (.+)$", text)
        if match is None:
            raise AssertionError(f"The MCP call returned no measurement: {text}")
        return json.loads(match[1])

    try:
        initial = await asyncio.to_thread(read_state, output, lambda state: state.get("samples", 0) > 0)
        info, _ = await call(
            "import json, hashlib\nfrom pathlib import Path\nfrom computer_use.paths import native_driver\n"
            "from computer_use import Computer\nclient = Computer(allow_global_input=False)\n"
            f"target, = [w for w in client.list_windows(app_name={bundle.stem!r}).windows if w.title == {title + ' target'!r}]\n"
            "app = client.app(target.app_id)\nref = target.window_ref\n"
            "print('RESULT ' + json.dumps([ref, hashlib.sha256(Path(native_driver()['command']).read_bytes()).hexdigest()]))"
        )
        owner, evidence["driverSha256"] = printed(info)
        await call(
            "app.read(view='tree', window=ref, allow_foreground=False)\napp.element('Options', window=ref).click()"
        )
        opened = await asyncio.to_thread(
            read_state, output, lambda state: state["target"]["open"] and "childFrame" in state["target"]
        )
        evidence["open"] = opened
        # Audit the input and output sizes of this exact normal publication. The model's point below
        # is determined only from the returned ImageContent bytes and caption.
        text, images = await call(
            "obs = app.read(view='image', window=ref, allow_foreground=False)\nprint_image(obs.screenshot)\n"
            "source = print_image.__self__.presentation_images.prepared(obs.screenshot)[1]\n"
            "print('RESULT ' + json.dumps([source.coordinates.source_size, source.coordinates.delivered_size]))"
        )
        evidence["imageCaption"] = text
        original_size, delivered = printed(text)
        (png,) = images
        (output / "delivered.png").write_bytes(png)
        with Image.open(io.BytesIO(png)) as image:
            assert list(image.size) == delivered and original_size[0] > delivered[0] and original_size[1] > delivered[1]
            full = json.loads(await asyncio.to_thread(subprocess.check_output, [recognizer, "Use blue"], input=png))
            boxes = {
                int(ref): tuple(map(int, (left, top, right, bottom)))
                for ref, left, top, right, bottom in re.findall(
                    r"Window (\d+) bounds \((\d+), (\d+)\) to \((\d+), (\d+)\)",
                    text,
                )
            }
            (child,) = [
                ref
                for ref, (left, top, right, bottom) in boxes.items()
                if ref != owner and left <= full[0] <= right and top <= full[1] <= bottom
            ]
            left, top, right, bottom = boxes[child]
            assert left > 0 and top > 0
            # Crop the pixels actually received by the client. Convert back to the published canvas
            # before app.point; a caller-created image has no SDK window coordinate binding.
            crop = image.crop((left, top, right + 1, bottom + 1))
            crop.save(output / "child-crop.png")
        local = json.loads(
            await asyncio.to_thread(
                subprocess.check_output, [recognizer, "Use blue"], input=(output / "child-crop.png").read_bytes()
            )
        )
        xy = [left + local[0], top + local[1]]
        assert max(abs(a - b) for a, b in zip(xy, full, strict=True)) <= 4
        evidence["measurement"] = {
            "sourceSize": original_size,
            "deliveredSize": delivered,
            "owner": owner,
            "child": child,
            "inclusiveChildBounds": [left, top, right, bottom],
            "sourceWholeOCR": full,
            "croppedOCR": local,
            "deliveredPoint": xy,
            "pngSha256": hashlib.sha256(png).hexdigest(),
        }
        label, _ = await call(
            f"outcome = app.click(at=app.point({tuple(xy)}, window=ref), force_pointer=True)\n"
            "print('RESULT ' + json.dumps(dict(outcome), default=dict))"
        )
        receipt = evidence["receipt"] = printed(label)
        final = await asyncio.to_thread(read_state, output, lambda state: "blue" in state["target"]["events"])
        evidence["afterClick"] = final
        assert receipt["target"] == f"Window {child}" and receipt["status"] == "dispatched"
        assert final["target"]["events"] == ["open", "blue"] and final["sibling"] == initial["sibling"]
        (press,) = final["target"]["choiceDowns"]
        assert press["window"] == opened["target"]["childWindow"] and press["insideVisibleControl"]
        assert 0 < press["visibleWidth"] < press["fullWidth"]
        w, h = opened["target"]["childFrame"][2:]
        expected = [local[0] * w / (right - left + 1), h - local[1] * h / (bottom - top + 1)]
        evidence["expectedWindowPoint"] = expected
        assert max(abs(a - b) for a, b in zip(press["windowPoint"], expected, strict=True)) <= 2
        await call("client.close()")
        after = await asyncio.to_thread(read_state, output, lambda state: state["samples"] > final["samples"])
        assert not after["foregroundSeen"] and after["target"]["events"] == ["open", "blue"]
        evidence["passed"] = True
    except Exception as error:
        evidence["failure"] = str(error)
        raise
    finally:
        try:
            await connection.close()
        finally:
            (output / "stop").touch()
            await asyncio.wait_for(process.wait(), timeout=8)
            (output / "evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    asyncio.run(run(parser.parse_args().output.resolve()))
