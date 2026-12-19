# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check real submissions and recovered receipts after cancelling the reference client.

Run in an isolated macOS session with the agent dependencies. Only the disposable
fixture accepts input. A normal run deliberately submits twice. In all other runs
cancel after the first witnessed submission, then use a read-only recovery request.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import anyio
from background_keyboard_workflow import build_fixture
from macos_batch_confirmation import sample, verify_delivery

from computer_use_agent.config import McpConfig
from computer_use_agent.connection import McpConnection

LOOKUP = """
choice, = [w for w in computer.list_windows(app_name="BatchProbe").windows if w.title == title]
app, win = computer.app(choice.app_id), choice.window_ref
first = app.read(window=win, full=True)
"""
# The fixture never produces a new receipt. The second press is a canary to
# distinguish an interrupted client waiter from a stopped worker script.
SUBMIT = """
save = app.element("Save cargo", window=win)
receipt = app.element("Receipt", window=win)
save.click()
receipt.read(until_text="New receipt", timeout_ms=2200)
save.click()
"""


async def progress(client):
    resource = await client.session.read_resource("computer-use://execution/progress")
    return json.loads(resource.contents[0].text)["progress"]


def verify(record):
    normal = record["mode"] == "normal"
    expected = 2 if normal else 1
    before, after = record["before"], record["after"]
    assert before["pid"] == after["pid"] and before["original"] == before["front"] == after["front"] > 0
    assert not after["activations"] and after["pid"] != after["front"]
    assert not before["submits"] and not after["toggles"]
    assert after["submits"] == [{"reference": "LOCK-7", "destination": "", "checked": False}] * expected
    verify_delivery(after, ["submit"] * expected)
    assert before["status"] == after["status"] == "Saved DEADBEEF old on"
    assert before["status"] in record["text"] and record["cancelled"] is not normal
    interrupted = record["next"].get("interruptedProgress")
    end = record["end"]
    assert end["executionId"] == record["active"]["executionId"] != record["next"]["progress"]["executionId"]
    assert record["next"]["progress"]["receiptCount"] == 0
    assert end["receiptCount"] == end["dispatchCount"] + end.get("verifiedCount", 0) == expected
    if normal:
        assert interrupted is None and end["completion"] == "finished"
    else:
        assert interrupted["executionId"] == end["executionId"] and interrupted["receiptCount"] == expected
        assert interrupted["completion"] == end["completion"]
        assert all(not row.get("deliveredBlocks") for row in interrupted["receipts"])


async def exercise(directory, title, mode):
    cfg = McpConfig(
        command=sys.executable,
        args=("-m", "computer_use_mcp", "--no-allow-global-input"),
        env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
    )
    client = McpConnection(cfg)
    lookup = {"code": f"title = {title!r}\n" + LOOKUP}
    before = await asyncio.to_thread(sample, directory)
    loop = asyncio.get_running_loop()
    previous = loop.get_task_factory()
    request = None
    try:
        ready = await client.call("computer_use", lookup)
        assert not ready.isError, ready.content
        ready_id = ready.meta["computer-use"]["progress"]["executionId"]
        if mode == "eager":
            loop.set_task_factory(asyncio.eager_task_factory)
        scope = anyio.CancelScope()

        async def execute():
            with scope:
                return await client.call("computer_use", {"code": SUBMIT})

        request = asyncio.create_task(execute())
        async with asyncio.timeout(18):
            while True:
                active = await progress(client)
                if active["executionId"] != ready_id and active["receiptCount"] == 1:
                    witnessed = await asyncio.to_thread(sample, directory)
                    if len(witnessed["submits"]) == 1:
                        break
                assert not request.done(), request.result()
                await asyncio.sleep(0.04)
        if mode == "scope":
            scope.cancel()
        elif mode != "normal":
            await client.cancel_current()
        try:
            reply = await request
            cancelled = reply is None
            assert cancelled or not reply.isError, reply.content
        except asyncio.CancelledError:
            cancelled = True
        if cancelled:
            # Wait past the second press before doing anything that might reset
            # or terminate the worker. Count actual effects independently.
            await asyncio.sleep(2.8)
        end = await progress(client)
        live = await asyncio.to_thread(sample, directory)
        recovered = await client.call("computer_use", lookup)
        assert not recovered.isError, recovered.content
        after = await asyncio.to_thread(sample, directory)
        report = {
            "mode": mode,
            "before": before,
            "active": active,
            "cancelled": cancelled,
            "end": end,
            "live": live,
            "after": after,
            "next": recovered.meta["computer-use"],
            "text": "\n".join(item.text for item in recovered.content if item.type == "text"),
        }
        (directory / "recovery.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        assert live["submits"] == after["submits"]
        verify(report)
        sys.stdout.write(f"{mode} {end['completion']} {end['receiptCount']} {len(after['submits'])}\n")
    finally:
        loop.set_task_factory(previous)
        if request is not None and not request.done():
            request.cancel()
            await asyncio.gather(request, return_exceptions=True)
        await client.close()


async def run(options):
    output = options.output.resolve()
    output.mkdir(parents=True)
    bundle = options.fixture or build_fixture(output, "BatchProbe", "local.computer-use.batch-probe")
    failures = []
    for mode in ["normal", "cancel", "scope", *(["eager"] if hasattr(asyncio, "eager_task_factory") else [])]:
        directory, title = output / mode, f"Cancel {uuid4().hex}"
        directory.mkdir()
        process = await asyncio.create_subprocess_exec(
            bundle / "Contents/MacOS/BatchProbe", directory, title, "appkit", "off", "-1"
        )
        try:
            await exercise(directory, title, mode)
        except Exception as error:  # noqa: BLE001 - preserve other trials for comparison
            failures.append(error)
            sys.stderr.write(f"{mode} {type(error).__name__}\n")
        finally:
            if process.returncode is None:
                process.terminate()
            await process.wait()
    if failures:
        raise ExceptionGroup("Submission cancellation failed", failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixture", type=Path, help="Existing BatchProbe.app")
    asyncio.run(run(parser.parse_args()))
