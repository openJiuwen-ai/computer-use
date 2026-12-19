# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import re
import subprocess
import sys
import weakref
from io import BytesIO

from computer_use.client.images import register_image
from computer_use.protocol.png import PNG
from computer_use.session import events
from computer_use_mcp.runtime import Runtime
from PIL import Image


def _window_image(client, *, current=True):
    buffer = BytesIO()
    Image.new("RGB", (80, 60), "white").save(buffer, format="PNG")
    png = PNG(buffer.getvalue())
    register_image(
        png,
        {
            "kind": "window",
            "selector": "example",
            "windows": [9],
            "coordinateController": weakref.ref(client._controller),
            "coordinate_windows": lambda: (9,),
            "current": lambda: current,
            "coordinateTarget": "computer.app('example')",
        },
    )
    return png


async def _show(runtime, execution_id, client, *, current=True):
    runtime.task_namespace["image"] = _window_image(client, current=current)
    answer = await runtime.execute({"code": "print_image(image)", "executionId": execution_id})
    assert not answer.get("isError")
    caption = next(b["_meta"]["computer-use"]["caption"] for b in answer["content"] if b["type"] == "image")
    label = next(b["text"] for b in answer["content"] if b["type"] == "text" and "Window reference" in b["text"])
    return caption, label


async def _exercise():
    runtime = Runtime(lambda _: None)
    namespace = runtime.task_namespace
    try:
        result = await runtime.execute(
            {"code": "from computer_use import Computer\nc = Computer()\ncaptured_computer_1 = 7", "executionId": 1}
        )
        assert not result.get("isError")
        original = namespace["c"]
        caption, label = await _show(runtime, 2, original)
        await runtime.execute({"code": "c = Computer()", "executionId": 3})
        assert namespace["captured_computer_1"] == 7
        assert namespace["c"] is not original
        for text in (caption, label):
            names = re.findall(r"(\w+)\.app\('example'\)", text)
            assert names and "window=9" in text
            assert all(namespace[name]._controller is original._controller for name in names)
        next_caption, next_label = await _show(runtime, 4, original)
        assert next_caption == caption
        assert next_label.partition("\n")[2] == label.partition("\n")[2]
        assert all("computer.app('example')" in text for text in await _show(runtime, 5, namespace["computer"]))
        assert all(".app(" not in text for text in await _show(runtime, 6, original, current=False))
        namespace[names[0]] = "user value"
        rebound, _ = await _show(runtime, 7, original)
        fresh = re.search(r"(\w+)\.app\(", rebound)[1]
        assert fresh != names[0]
        assert namespace[fresh]._controller is original._controller
    finally:
        await runtime.close()
    assert namespace[names[0]] == "user value"
    assert fresh not in namespace


def test_window_hints_keep_the_capturing_session_after_reassignment():
    # Runtime installs process-wide SDK callbacks. Exercise it in its own process
    # so later SDK tests cannot dispatch through a retired MCP executor.
    previous = events._observation_handler
    subprocess.run([sys.executable, __file__], check=True, timeout=30)
    assert events._observation_handler is previous


if __name__ == "__main__":
    asyncio.run(_exercise())
