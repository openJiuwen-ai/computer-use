# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Technical MCP fallback probe. Requires an unlocked, dedicated desktop and installed browser + MCP extras.

A private Chrome instance opens the local gift fixture. The client computes a point in the original
window PNG using the fixture color, then deliberately resends the same continuation to test rejection.
This checks the protocol and actual input. It does not measure a model's ability to choose the action.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# The test harness may use PYTHONSAFEPATH. Import the sibling fixture from its explicit source directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_same_page import center, digest, require, site, summary

sys.path.pop(0)


async def exercise(client, url, output, report):
    async def call(label, expected="ok", **action):
        result = await client.call_tool("browser_action", action)
        receipt = result.structuredContent
        require(isinstance(receipt, dict), f"{label}: missing structured result")
        report["receipts"][label] = summary(receipt)
        require(receipt["status"] == expected, f"{label}: unexpected action status")
        require(result.isError == (expected == "blocked"), f"{label}: incorrect MCP error flag")
        require(json.loads(result.content[0].text) == receipt, f"{label}: inconsistent content")
        return receipt, result.content[1:]

    await call("open", kind="navigate", url=url)
    before, _ = await call("before", kind="snapshot")
    binding = {"targetId": before["targetId"], "documentId": before["value"]["documentId"]}
    report["page"] = {key: digest(value) for key, value in binding.items()}
    draft = {"by": "selector", "query": "#draft"}
    await call("fill", kind="type", target=draft, text="给小林", **binding)
    request, images = await call(
        "request",
        "needs_grounding",
        kind="click",
        target={"by": "role", "role": "button", "name": "深蓝色"},
        **binding,
    )
    require(request["targetId"] == binding["targetId"], "Window image refers to a different tab")
    require(
        request["attempts"][0]["route"] == "dom" and request["attempts"][0]["dispatch"] == "notDispatched",
        "Structured click may already have been sent",
    )
    require(
        len(images) == 1 and images[0].type == "image" and images[0].mimeType == "image/png",
        "Expected one unscaled window PNG",
    )
    require(images[0].meta["computer-use"]["imageId"] == request["screenshotRef"], "Incorrect image reference")
    png = base64.b64decode(images[0].data, validate=True)
    (output / "mcp-window.png").write_bytes(png)
    x, y = center(png)
    resume = {"kind": "continue", "continuation": request["continuation"], "x": x, "y": y, **binding}
    dispatched, _ = await call("continue", **resume)
    require(dispatched["actionId"] == request["actionId"], "Continuation started another action")
    require(dispatched["remainingMs"] <= request["remainingMs"], "Continuation reset the timeout")
    require(dispatched["targetId"] == binding["targetId"], "Input went to another tab")
    native = dispatched["attempts"][-1]
    require(
        native["route"] == "native" and native["phase"] == "input" and native["dispatch"] == "dispatched",
        "Missing native dispatch receipt",
    )
    refused, _ = await call("replay", "blocked", **resume)
    require(refused["reason"] == "stale_continuation" and not refused["attempts"], "Unexpected replay result")

    values = {}
    for key, selector in (("draft", "#draft"), ("color", "#result"), ("hits", "#hits")):
        receipt, _ = await call("read_" + key, kind="locate", target={"by": "selector", "query": selector}, **binding)
        require(receipt["targetId"] == binding["targetId"], "Readback came from a different tab")
        values[key] = receipt["value"]["value" if key == "draft" else "text"]
    after, _ = await call("after", kind="snapshot", **binding)
    require(after["value"]["documentId"] == binding["documentId"], "Document changed")
    require(values == {"draft": "给小林", "color": "深蓝色", "hits": "1"}, "Expected the draft and one navy click")
    report["readback"] = values


async def run(output, executable, report):
    args = ["-m", "computer_use_mcp", "--browser", "--browser-timeout-ms", "30000"]
    if executable:
        args.extend(["--browser-executable", executable])
    keys = ("PYTHONPATH", "PYTHONSAFEPATH", "COMPUTER_USE_MACOS_DRIVER", "DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR")
    server = StdioServerParameters(
        command=sys.executable,
        args=args,
        env={key: os.environ[key] for key in keys if key in os.environ},
    )
    with site() as url:
        async with stdio_client(server) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = await client.list_tools()
            require([tool.name for tool in tools.tools] == ["browser_action"], "Expected only browser_action")
            await exercise(client, url, output, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("browser-mcp-" + time.strftime("%Y%m%d-%H%M%S")))
    parser.add_argument("--executable", help="Chrome executable path")
    args = parser.parse_args()
    args.output.mkdir(parents=True, mode=0o700, exist_ok=True)
    require(not any(args.output.iterdir()), "Choose an empty output directory")
    report = {"platform": platform.system(), "mcp": version("mcp"), "receipts": {}, "passed": False}
    try:
        asyncio.run(run(args.output, args.executable, report))
        report["passed"] = True
    finally:
        path = args.output / "report.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sys.stdout.write(f"{path}\n")


if __name__ == "__main__":
    main()
