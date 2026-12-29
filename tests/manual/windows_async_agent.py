"""Exercise the real desktop with two disposable WinForms apps and an offline model.

Run on an unlocked Windows desktop. Leave the mouse and keyboard idle during the test.
Only the model transport is simulated. No API key, persistent logs or clipboard required.
"""

import asyncio
import base64
import ctypes
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from PIL import Image

from computer_use_agent.async_agent import AsyncAgent, agent
from computer_use_agent.async_agent.progress import PROOF

logger = logging.getLogger(__name__)


def foreground():
    pid = ctypes.c_ulong()
    user = ctypes.windll.user32
    user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


def start(stack, exe, state):
    log = exe.with_suffix(".txt")
    process = stack.enter_context(subprocess.Popen([exe, exe.stem, log, state]))
    stack.callback(process.terminate)
    for _ in range(100):
        if log.exists() and log.stat().st_size:
            return process, log
        time.sleep(0.05)
    raise RuntimeError("Fixture did not start")


def reply(text):
    item = {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}
    return httpx.Response(200, content=f"data: {json.dumps(item)}\n\ndata: [DONE]\n\n")


def check_image(parts, state, color):
    """Check the JPEG actually sent to the model, independently of UIA and receipts."""
    url, = (p["image_url"]["url"] for p in parts if p["type"] == "image_url")
    with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
        screen = state["screen"]
        assert image.size == (screen["width"], screen["height"])
        x, y = image.width // 2, image.height // 2
        colors = image.crop((x - 100, y - 100, x + 100, y + 100)).getcolors(40000)
        matched = sum(n for n, rgb in colors if max(abs(a - b) for a, b in zip(rgb, color, strict=True)) <= 12)
        assert matched > 100, "Missing current form indicator in the delivered screenshot"


def compile_fixture(exe):
    """Build a uniquely named disposable application for a desktop test."""
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    source = Path(__file__).parent / "fixtures/AsyncDesktop.cs"
    subprocess.run([compiler, "/nologo", "/target:winexe", f"/out:{exe}", source], check=True)


def exercise(stack, directory):
    prefix = "Probe" + uuid4().hex[:8]
    first, second = (directory / f"{prefix}{suffix}.exe" for suffix in ("One", "Two"))
    compile_fixture(first)
    shutil.copyfile(first, second)
    other, other_log = start(stack, second, "minimize")
    editor, log = start(stack, first, "activate")
    sample = "Hello 世界"
    step = 0
    ref = None
    started = time.perf_counter()

    def answer(request):
        nonlocal step, ref
        messages = json.loads(request.content)["messages"]
        if messages[0]["content"] == PROOF:
            return reply("OK")
        parts = messages[-1]["content"]
        state = json.loads(parts[-1]["text"])["界面"]
        receipts = [
            json.loads(p["text"].removeprefix("实际回执："))
            for p in parts if p.get("text", "").startswith("实际回执：")
        ]
        if foreground() != (other if step in (5, 6) else editor).pid:
            raise RuntimeError("Fixture lost foreground, aborting desktop test")
        indicator = (153, 50, 204) if step in (5, 6) else (50, 205, 50) if step == 2 else (30, 144, 255)
        check_image(parts, state, indicator)
        tree = state["tree"]
        logger.info("Step %d at %.0f ms, %d chars, receipts %s", step, 1000 * (time.perf_counter() - started),
                    len(tree), [r["status"] for r in receipts])
        for row in receipts:
            if row["status"] not in {"verified", "dispatched", "read"}:
                raise RuntimeError(str(row))
        step += 1
        if step == 1:
            assert first.stem in tree
            ref = re.search(r'(?m)^[ \t]*(\d+) .*TestToggle', tree)[1]
            return reply(f'key ctrl+a\ntype "{sample}"')
        lines = log.read_text(encoding="utf-8").splitlines()
        if step == 2:
            assert lines[-1] == sample + "|False", lines
            return reply(f"click {ref}")
        if step == 3:
            assert lines[-1] == sample + "|True", lines
            x, y = receipts[-1]["image_xy"]
            return reply(f"click_xy {x} {y}")
        assert lines[-3:] == [sample + "|" + value for value in ("False", "True", "False")], lines
        if step == 4:
            return reply(f"list_windows {prefix}")
        if step == 5:
            listed = (w for app in receipts[-1]["result"] for w in app["windows"])
            windows = [w for w in listed if w["title"] == second.stem]
            assert len(windows) == 1
            handle = windows[0]["ref"]
            assert re.fullmatch(r"W\d+", handle)
            return reply(f"open {handle}")
        assert other_log.read_text(encoding="utf-8").splitlines() == ["seed|False"]
        if step == 6:
            assert second.stem in tree and "Tree: full" in tree
            handle = re.match(r"Window (W\d+)[:,]", tree)[1]
            return reply(f"open {handle}")
        if step == 7:
            return reply(f'open "{first.stem}"')
        assert first.stem in tree and "Tree: full" in tree
        return reply("done passed")

    def offline(*args):
        return httpx.AsyncClient(transport=httpx.MockTransport(answer))

    async def run():
        with patch.object(agent, "client", side_effect=offline):
            # Use the inline provider so the test requires only the mock chat transport.
            instance = AsyncAgent(scope="desktop", provider="bailian", api_key="offline")
            return await instance.run("Exercise temporary controls")

    result = asyncio.run(run())
    assert result["answer"] == "passed" and result["issued"] == 7, result
    logger.info("%s", result)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    logger.setLevel(logging.INFO)
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        exercise(stack, Path(tmp))
