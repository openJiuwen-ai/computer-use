# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run on an isolated macOS desktop. A two-document app takes focus once for both cases.

Only the public MCP response supplies element numbers and page aliases. The app
records callbacks and the key window independently of SDK dispatch receipts.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from time import monotonic
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from macos_batch_confirmation import sample
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SCRIPT = r"""
import re

row, = [w for w in computer.list_windows(app_name="ChoiceProbe").windows if w.title == title]
app, win = computer.app(row.app_id), row.window_ref
first = app.read(window=win, full=True)
role = "button" if combo else "pop up button"
name = "Zone" if combo else "Departure"
opener, = re.findall(r"(?m)^\s*(\d+) " + role + r"(?: \([^)\n]+\))? " + name + r"(?:,|$)", first.text)
app.element(int(opener), window=win).click()
options = app.read(window=win, full=True)
choice = r"text field (?:\([^)\n]+\) )?Value: Bridge" if combo else r"menu item (?:\([^)\n]+\) )?Dusk"
for page in range(5):
    hits = re.findall(r"(?m)^\s*(\d+) " + choice + r"(?:,|$)", options.text)
    if hits:
        target, = hits
        break
    (owner, cursor), = re.findall(r'Children \[(\d+)\]: app\.element\(\d+\)\.read\(cursor="([^"]+)"\)', options.text)
    options = app.element(int(owner), window=win).read(cursor=cursor)
else:
    raise LookupError("choice missing from the delivered pages")
option = app.element(int(target), window=win)
if explicit:
    option.perform_action("AXPress")
else:
    option.click()
last = app.read(window=win, full=True)
value = "Value: Bridge" if combo else "Value: Dusk"
control = "combo box" if combo else "pop up button"
print("Verified", any(control in line and value in line for line in last.text.splitlines()), "page", page)
"""


def verify(before, after, result, combo):
    assert before["active"] and before["sibling"]["key"] and before["pid"] == after["pid"]
    initial = {"zone": "North", "choices": [], "departure": "Dawn", "presses": []}
    previous = {} if combo else {"zone": "Bridge", "choices": [305]}
    assert before["target"] == {**initial, **previous, "key": False}
    assert before["sibling"] == {**initial, "key": True}
    assert after["active"] and after["sibling"] == before["sibling"]
    expected = {"zone": "Bridge", "choices": [305]} if combo else {"departure": "Dusk", "presses": ["Dusk"]}
    assert after["target"] == {**before["target"], **expected}
    if combo:
        assert after["siblingResigned"] == 0
    assert not result.isError, result.content
    payload = result.meta["computer-use"]
    progress = payload["progress"]
    assert progress["dispatchCount"] == 2
    assert len(payload["receipts"]) == 2
    assert all(item["impact"]["global_input_allowed"] is False for item in payload["receipts"])
    assert progress["completion"] == "finished" and progress["receiptCount"] == progress["stepCount"] == 2
    text = "\n".join(block.text for block in result.content if block.type == "text")
    assert "Verified True page " in text
    last = result.content[payload["observationBlocks"][-1]["index"]].text
    role, state = ("combo box", "Value: Bridge") if combo else ("pop up button", "Value: Dusk")
    assert any(role in line and state in line for line in last.splitlines())
    assert len(after["siblingAwayMs"]) == after["siblingResigned"]


async def run_case(output, title, combo, *, explicit=False):
    directory = output / ("combo" if combo else "menu")
    directory.mkdir()
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "computer_use_mcp", "--no-allow-global-input"], env=dict(os.environ)
    )
    before = await asyncio.to_thread(sample, output)
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        code = f"title = {title!r}\ncombo = {combo!r}\nexplicit = {explicit!r}\n" + SCRIPT
        start = monotonic()
        result = await client.call_tool("computer_use", {"code": code})
        elapsed = monotonic() - start
    after = await asyncio.to_thread(sample, output)
    report = {
        "before": before,
        "after": after,
        "seconds": elapsed,
        "reply": result.model_dump(by_alias=True, mode="json"),
    }
    (directory / "delivery.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    verify(before, after, result, combo)
    sys.stdout.write(f"{directory.name} one call {elapsed:.3f} s, key window losses {after['siblingResigned']}\n")


async def run(options):
    output = options.output.resolve()
    output.mkdir(parents=True)
    bundle = options.fixture or build_fixture(output, "ChoiceProbe", "local.computer-use.choice-probe", ui_element=False)
    if options.build_only:
        return
    title = f"Choice {uuid4().hex}"
    process = await asyncio.create_subprocess_exec(bundle / "Contents/MacOS/ChoiceProbe", output, title)
    try:
        await run_case(output, title, combo=True)
        await run_case(output, title, combo=False, explicit=options.explicit_menu_press)
    finally:
        if process.returncode is None:
            process.terminate()
        await process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--explicit-menu-press", action="store_true", help="Exercise the named AXPress on the menu item")
    asyncio.run(run(parser.parse_args()))
