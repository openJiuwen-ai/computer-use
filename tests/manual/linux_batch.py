# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One public workflow exercised directly and through the standard stdio MCP server."""

import asyncio
import hashlib
import inspect
import json
import os
import sys
from datetime import timedelta


def bind(computer):
    (target,) = [item for item in computer.list_apps() if item.is_running and item.display_name == "batch-parcels"]
    app = computer.app(target.id)
    before = app.read(full=True)
    assert "Parcel code" in before.text and before.read_details(length=512).total > 0
    assert app.element("Commit draft").state_in(before).enabled is False
    names = ("Parcel code", "Bay Cedar", "Mark ready", "Commit package", "Clear dispatch")
    return app, before, [app.element(name) for name in names]


def submit(before, controls, *, scripted=True):
    field, bay, ready, save, _ = controls
    assert bay.state_in(before).toggle == ready.state_in(before).toggle == "off"
    results = [field.type_text("M3-Ω-271", replace=True), bay.click(), ready.click(), save.click()]
    expected = "not_requested" if scripted else "available"
    assert [r.observation_status for r in results[:-1]] == [expected] * 3
    final = results[-1]
    assert final.observation_status == "available", final.observation_status
    assert "Committed M3-Ω-271" in final.observation.text
    assert bay.state_in(final.observation).toggle == ready.state_in(final.observation).toggle == "on"
    assert ready.state_in(before).toggle == "off"
    return final.observation


def restore(controls, submitted):
    _, bay, ready, _, clear = controls
    result = clear.perform_action("click")
    assert result.observation_status == "available", result.observation_status
    assert "Dispatch cleared" in result.observation.text
    assert bay.state_in(result.observation).toggle == ready.state_in(result.observation).toggle == "off"
    assert ready.state_in(submitted).toggle == "on"


def check_delivery(payload, count, expected):
    meta = payload["_meta"]["computer-use"]
    progress = meta["progress"]
    receipts = progress["receipts"]
    assert progress["receiptCount"] == count == len(meta["receipts"])
    assert all(item["status"] in ("dispatched", "verified") for item in meta["receipts"])
    assert [item["number"] for item in receipts] == list(range(1, count + 1))
    (block,) = meta["observationBlocks"]
    assert block["capturedAfterAction"] == count
    assert receipts[-1]["deliveredBlocks"] == [block["index"]]
    assert all(not item.get("deliveredBlocks") for item in receipts[:-1])
    text = payload["content"][block["index"]]["text"]
    assert hashlib.sha256(text.encode()).hexdigest() == block["sha256"]
    assert expected in text


async def via_mcp(folder):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "computer_use_mcp", "--no-allow-global-input"],
        env={**os.environ, "COMPUTER_USE_LOG_DIR": str(folder / "logs")},
    )
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=45)) as client,
    ):
        await client.initialize()
        for function, code, count, expected in (
            (bind, "_, before, controls = bind(computer)", 0, ""),
            (submit, "submitted = submit(before, controls)", 4, "Committed M3-Ω-271"),
            (restore, "restore(controls, submitted)", 1, "Dispatch cleared"),
        ):
            args = {"title": function.__name__, "code": inspect.getsource(function) + "\n" + code}
            reply = await client.call_tool("computer_use", args)
            assert not reply.isError, reply.content
            payload = reply.model_dump(mode="json", by_alias=True, exclude_none=True)
            (folder / f"{function.__name__}.json").write_text(json.dumps(payload, indent=2))
            if count:
                check_delivery(payload, count, expected)


def run_batch(folder):
    from computer_use import Computer

    with Computer(allow_global_input=False) as computer:
        _, before, controls = bind(computer)
        submitted = submit(before, controls, scripted=False)
        restore(controls, submitted)
    asyncio.run(via_mcp(folder))
    effects = [json.loads(line) for line in (folder / "effects.jsonl").read_text().splitlines()]
    assert effects == [["commit", "M3-Ω-271", 2, True], ["clear", "Draft", 0, False]] * 2
    return {"effects": effects}
