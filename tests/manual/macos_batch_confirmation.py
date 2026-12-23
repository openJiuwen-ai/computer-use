# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One real MCP call per fresh AppKit or WebKit form on an isolated macOS desktop.

Use an empty output directory. The local test app owns all UI, changes no user files and
starts behind the current foreground. Each successful save generates a fresh receipt code.
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
from time import monotonic
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from intent_execution_workflow import read_state
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# The script receives the window title and the requested value only. The host
# determines the initial state, completion time and receipt independently.
SCRIPT = r"""
import re

choice, = [w for w in computer.list_windows(app_name="BatchProbe").windows if w.title == title]
app, win = computer.app(choice.app_id), choice.window_ref
first = app.read(window=win, full=True)
destination = app.element("Destination", window=win)
express = app.element("Express", window=win)
save = app.element("Save cargo", window=win)
receipt = app.element("Receipt", window=win)
initial = express.state_in(first).toggle
print("Initial Express", initial)
if initial not in ("on", "off"):
    raise ValueError("No explicit toggle state")
destination.type_text(goal, replace=True)
if initial == "off":
    express.click()
result = save.click()
latest = result.observation.text if result.observation is not None else ""
pattern = re.compile(r"Saved [0-9A-F]{8} " + re.escape(goal) + r" on\b")
current = pattern.search(latest)
if not current and goal + " on" not in first.text:
    latest = receipt.read(until_text=goal + " on", timeout_ms=1600).text
    current = pattern.search(latest)
if current and current.group() not in first.text:
    print("Observed", current.group())
else:
    print("Submission unconfirmed")
print("Captured Express", express.state_in(first).toggle)
"""


def sample(directory):
    (directory / "state.json").unlink(missing_ok=True)
    (directory / "sample").touch()
    return read_state(directory, lambda _: True, timeout=10)


def verify_delivery(state, actions):
    """Check the receiver while each input or semantic action was being handled."""
    assert [entry["action"] for entry in state["callbacks"]] == actions
    assert all(
        event["active"] and event["front"] == state["original"] != state["pid"]
        for event in (*state["inputs"], *state["callbacks"])
    )


def verify(before, after, reply, initial, delay):
    assert before["pid"] == after["pid"] and before["original"] == after["front"] == before["front"] > 0
    assert before["pid"] != before["front"] and not after["activations"], "Unexpected foreground change"
    assert before["checked"] is initial and before["destination"] == "" and before["reference"] == "LOCK-7"
    assert not before["submits"] and not before["toggles"]
    assert before["status"] == "Saved DEADBEEF old on"
    order = {"reference": "LOCK-7", "destination": "LakeX", "checked": True}
    assert after["submits"] == [order] and all(after[key] == value for key, value in order.items())
    assert after["toggles"] == int(not initial)
    verify_delivery(after, ["submit"] if initial else ["toggle", "submit"])
    assert after["active"] and after["resignations"] == 0
    assert not reply.isError, reply.content
    meta = reply.meta["computer-use"]
    progress = meta["progress"]
    assert progress["completion"] == "finished"
    expected = 2 + int(not initial)
    assert progress["receiptCount"] == len(meta["receipts"]) == progress["stepCount"] == expected
    assert progress["dispatchCount"] + progress.get("verifiedCount", 0) == expected
    observations = meta["observationBlocks"]
    assert 2 <= len(observations) <= 3 and "capturedAfterAction" not in observations[0]
    assert [item["capturedAfterAction"] for item in observations if "capturedAfterAction" in item] == [expected]
    assert observations[1]["capturedAfterAction"] == expected
    receipts = progress["receipts"]
    assert receipts[-1]["number"] == expected and receipts[-1]["deliveredBlocks"] == [observations[1]["index"]]
    assert all(not entry.get("deliveredBlocks") for entry in receipts[:-1])
    for entry in observations:
        block = reply.content[entry["index"]]
        assert hashlib.sha256(block.text.encode()).hexdigest() == entry["sha256"]
    text = "\n".join(block.text for block in reply.content if block.type == "text")
    toggle = "on" if initial else "off"
    assert f"Initial Express {toggle}" in text and f"Captured Express {toggle}" in text
    evidence = f"Saved {after['code']} LakeX on"
    if delay < 0:
        assert after["status"] == before["status"] and evidence not in text and "Observed Saved" not in text
        assert "Submission unconfirmed" in text
    else:
        assert after["status"] == evidence and f"Observed {evidence}" in text and "Submission unconfirmed" not in text


async def run_case(output, binary, host, initial, delay):
    directory = output / f"{host}-{'on' if initial else 'off'}-{delay}"
    directory.mkdir()
    title = f"Batch {uuid4().hex}"
    process = await asyncio.create_subprocess_exec(
        binary, directory, title, host, "on" if initial else "off", str(delay)
    )
    try:
        before = await asyncio.to_thread(sample, directory)
        config = StdioServerParameters(
            command=sys.executable, args=["-m", "computer_use_mcp", "--no-allow-global-input"], env=dict(os.environ)
        )
        async with stdio_client(config) as (incoming, outgoing), ClientSession(incoming, outgoing) as client:
            await client.initialize()
            code = f"title = {title!r}\ngoal = 'LakeX'\n" + SCRIPT
            start = monotonic()
            reply = await client.call_tool("computer_use", {"code": code})
            elapsed = monotonic() - start
            await asyncio.sleep(0.25)
            after = await asyncio.to_thread(sample, directory)
        (directory / "delivery.json").write_text(
            json.dumps(
                {
                    "before": before,
                    "after": after,
                    "seconds": elapsed,
                    "reply": reply.model_dump(by_alias=True, mode="json"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        verify(before, after, reply, initial, delay)
        sys.stdout.write(f"{directory.name} one call {elapsed:.3f} s\n")
    finally:
        if process.returncode is None:
            process.terminate()
        await process.wait()


async def run(options):
    output = options.output.resolve()
    output.mkdir(parents=True)
    bundle = options.fixture or build_fixture(output, "BatchProbe", "local.computer-use.batch-probe")
    if options.build_only:
        return
    binary = bundle / "Contents/MacOS/BatchProbe"
    failures = []
    for host in options.host:
        for delay in options.delay:
            for initial in (False, True):
                try:
                    await run_case(output, binary, host, initial, delay)
                except Exception as error:  # noqa: BLE001 - preserve every trial in the report
                    failures.append(error)
                    sys.stderr.write(f"{host} {initial} {delay} {type(error).__name__}\n")
    if failures:
        raise ExceptionGroup("One-call submission checks failed", failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--host", nargs="+", choices=["appkit", "web"], default=["appkit", "web"])
    parser.add_argument(
        "--delay", nargs="+", type=int, default=[0, 850, -1], help="Milliseconds, negative for no receipt"
    )
    parser.add_argument("--fixture", type=Path, help="Prebuilt BatchProbe.app")
    parser.add_argument("--build-only", action="store_true")
    asyncio.run(run(parser.parse_args()))
